"""Audit recorded T08 only and produce a cumulative, sanitized handoff; no network calls."""
from pathlib import Path
import collections
import csv
import datetime as dt
import hashlib
import json
import math
import shutil
import statistics
import zipfile
from analyze import analyze,stamp

HERE=Path(__file__).resolve().parent
RUN=HERE/'results/t08-20261212T143712'
def load(p):return json.loads(Path(p).read_text('utf-8-sig'))
def rows(p):return [json.loads(s) for s in Path(p).read_text('utf-8').splitlines() if s]
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,ensure_ascii=False,indent=2),'utf-8')
def pct(v,q):return sorted(v)[math.ceil(len(v)*q)-1] if v else None
def kst(s):return dt.datetime.fromtimestamp(stamp(s),dt.timezone(dt.timedelta(hours=9))).isoformat()
def main():
    report=load(RUN/'Stage11-Execution-Review.json');assert report['status']=='STAGE11_MEASUREMENT_COMPLETE'
    assert report['approval_received'] and not report['terraform_changes']
    assert all(sha(HERE/n)==h for n,h in report['source_sha256'].items())
    before=load(RUN/'identity-before.json');after=load(RUN/'identity-after.json')
    assert all(after[n]['config_sha256']==before[n]['config_sha256'] for n in before)
    assert all(after[n]['running'] for n in ('app1','app2')) and all(v['running'] for v in report['cleanup'])
    events=rows(RUN/'timeline.jsonl');audits=[];resources={};summaries={};newtransfers=0
    prior=next(v for v in load(RUN/'preflight.json') if v['node']=='db1')['invariants']
    assert prior['transfers']==805
    for condition in ('single','dual'):
        folder=RUN/condition;s=load(folder/'summary.json');data=rows(folder/'requests.jsonl');probes=rows(folder/'probes.jsonl')
        assert s['tls_ca_verified'] and not s['aborted'] and s['rate']==20 and s['measurement_s']==240
        assert len(data)==s['attempted'] and s['scheduled']==4800 and s['scheduled']==len(data)+s['dropped_iterations']
        assert len({x['index'] for x in data})==len(data)
        assert sum(x['ok'] for x in data)==s['success'] and s['success_ratio']==s['success']/len(data)
        assert s['achieved_rps']==s['success']/240
        for op,v in s['operations'].items():
            q=[x for x in data if x['operation']==op];assert len(q)==v['attempted'] and sum(x['ok'] for x in q)==v['success']
            for quant,key in [(.5,'p50_ms'),(.95,'p95_ms'),(.99,'p99_ms')]:assert abs(pct([x['duration_ms'] for x in q],quant)-v[key])<1e-7
        for app,count in s['app_requests'].items():assert sum(x['app']==app for x in data)==count
        analysis=analyze(folder,[e for e in events if e.get('condition')==condition],condition)
        assert analysis==load(folder/'analysis.json')==next(x for x in report['runs'] if x['condition']==condition)
        final=load(folder/'final-invariants.json');i=final['invariants']
        assert all(i[k]==0 for k in ('negative_accounts','unbalanced_transfers','bad_ledger_direction','balance_mismatch','missing_request','bad_request'))
        assert i['total_balance']==i['total_opening']=='40000000000'
        assert final['database']['sync'] and final['database']['synchronous_commit']=='on' and final['missing_acknowledged']==0
        assert final['acknowledged_count']==s['operations']['transfer']['success']
        assert i['transfers']-prior['transfers']==final['acknowledged_count'] and i['ledger_entries']-prior['ledger_entries']==2*final['acknowledged_count']
        newtransfers+=final['acknowledged_count'];prior=i
        restored=load(folder/'restored-https.json');assert restored['status']=='PASS'
        assert all(x['ok'] for x in restored['observations'][-20:]) and {x['app'] for x in restored['observations'][-20:]}=={'app1','app2'}
        rec=load(folder/'reconciliation.json');assert rec['lookup_failed']==rec['replay_failed']==0 and rec['replay_checked']==1
        samples=rows(folder/'resources.jsonl');assert all(len(x['nodes'])==6 and all(v['status']=='PASS' for v in x['nodes']) for x in samples)
        db=[v for x in samples for v in x['nodes'] if v['node']=='db1'];assert all(x['database']['sync'] for x in db)
        assert all(all(d['used_fraction']<.9 for d in v['disks'].values()) and not any(c['oom_killed'] for c in v['containers']) for x in samples for v in x['nodes'])
        resources[condition]={'samples':len(samples),'db_connections_peak':max(x['database']['connections'] for x in db),'db_waiting_locks_peak':max(x['database']['waiting_locks'] for x in db),'db_replication_lag_peak_bytes':max(int(x['database']['lag_bytes']) for x in db),'db_sync_all_samples':True,'nodes':{n:{'cpu_peak_pct':max(v['cpu_pct'] or 0 for x in samples for v in x['nodes'] if v['node']==n),'memory_peak_mib':max(v['memory_used_bytes']/1048576 for x in samples for v in x['nodes'] if v['node']==n)} for n in ('app1','app2','db1','db2','edge1','ops1')}}
        audits.append({'condition':condition,'raw_rows':len(data),'probe_rows':len(probes),'http_status_counts':dict(collections.Counter(x['status'] for x in data)),'scheduled':s['scheduled'],'dropped':s['dropped_iterations'],'success':s['success'],'summary_percentiles_windows_recovery_recomputed':'PASS','resources':resources[condition]})
        summaries[condition]=s
    assert newtransfers==1440 and prior['transfers']==2245 and prior['ledger_entries']==4490
    elapsed=stamp(report['finished_at_utc'])-stamp(report['started_at_utc'])
    audit={'stage':'T08','status':'PASS','audit_type':'offline recomputation of user-executed measurements','run_id':report['token'],'elapsed_seconds':elapsed,'runs':audits,'runtime_source_hash_match':True,'configuration_hash_unchanged':True,'acknowledged_transfers':1440,'missing_acknowledged_transfers':0,'final_invariants':prior,'new_cloud_changes_this_audit':False,'new_load_sent_this_audit':False}
    dest=HERE/'completed-delivery';dest.mkdir(exist_ok=True);source=dest/'VirtualBank_Stage11_Source'
    assert not source.exists(),'FRESH_COMPLETION_DIRECTORY_REQUIRED'
    previous=Path('C:/workspace/virtualbank-stage10-20261212/completed-delivery/VirtualBank_Stage10_Source');shutil.copytree(previous,source)
    tools=source/'scripts/stage11';tools.mkdir()
    names=['Run-Stage11.ps1','run-stage11.py','guest-control.py','guest-read.py','invariants.sql','s1-load.mjs','verify-final.mjs','analyze.py','test_stage11.py','README-Stage11.md','ai-log-stage11.md','finalize-stage11.py']
    for name in names:shutil.copyfile(HERE/name,tools/name)
    shutil.copytree(RUN,source/'results/T08'/RUN.name)
    evidence=source/'evidence/T08';evidence.mkdir(parents=True)
    shutil.copyfile(RUN/'Stage11-Execution-Review.json',evidence/'Stage11-Execution-Review.json');save(evidence/'Stage11-Raw-Audit.json',audit)
    s=summaries['single'];d=summaries['dual'];single=report['runs'][0];dual=report['runs'][1]
    md=['# VirtualBank 11단계 S1 완료 및 12단계 인계','',
        '**T08 / 11단계 DONE — 앱 컨테이너 장애 비교 범위 완료** (`STAGE11_MEASUREMENT_COMPLETE`). VM 전원/호스트 장애 시험은 아니다.',
        f'실제 구간(KST): {kst(report["started_at_utc"])} ~ {kst(report["finished_at_utc"])}. 소요 {elapsed:.3f}초(약9분34초).',
        '실행: 사용자 VPN 연결 PC PowerShell. 이 AI 세션은 기록된 원자료를 감사했으며 부하·장애를 다시 실행하지 않았다.','',
        '## 비교 결과','',
        '| 항목 | 단일 제공 앱 | 이중 제공 앱 |','|---|---:|---:|',
        f'| 본시험 구간 | 240초 | 240초 |',
        f'| 예정 / 실제 시작 / dropped | 4800 / {s["attempted"]} / {s["dropped_iterations"]} | 4800 / {d["attempted"]} / {d["dropped_iterations"]} |',
        f'| 전체 업무 성공 / 실패 | {s["success"]} / {s["attempted"]-s["success"]} | {d["success"]} / {d["attempted"]-d["success"]} |',
        f'| 실제 시작 요청 대비 성공률 | {s["success_ratio"]*100:.4f}% | {d["success_ratio"]*100:.4f}% |',
        f'| 예정 요청 대비 성공률(drop 포함) | {s["success"]/4800*100:.4f}% | {d["success"]/4800*100:.4f}% |',
        f'| 전체 구간 성공 RPS / 신규 이체 TPS | {s["achieved_rps"]:.4f} / {s["transfer_tps"]:.2f} | {d["achieved_rps"]:.4f} / {d["transfer_tps"]:.2f} |',
        '| 장애 구간 업무 실패(중단 요청→시작 요청) | 2330 | 11 |',
        '| 장애 구간 이체 성공 / 시도 | 0 / 480 | 480 / 480 |',
        '| 장애 후 정상 probe10회 연속 완료 | 133.104초(수동 기동 포함) | 9.293초(app2 응답) |',
        '| 전체 / 장애 구간 probe 실패 | 121 / 118 | 0 / 0 |',
        '| 수동 시작 요청 후10회 정상 완료 | 13.035초 | 9.084초 |',
        '| 신규 성공 이체 / 확인 시 누락 | 480 / 0 | 960 / 0 |','',
        '중단은 `docker stop --time 0`으로 약120초 유지했다. 단일 구성은 app2를 먼저 관리상 중지한 상태이며 할당 VM 수 자체를 줄이지 않았다. 이중 구성은 app1 중단 중 app2만 성공 응답을 제공했다. TF/Edge/이미지 설정은 변경하지 않았고 비교 전후 해시가 같다.','',
        '**전환 시간 해석:** 9.293초는 PC의 장애 명령 요청부터 app2 write-ready probe10회 연속 완료까지의 사전 정의된 관측 지표이다. probe가 한 번도 실패하지 않았으므로 실제 불가용 시간9.293초를 뜻하지 않는다. 첫 성공0.227초는 컨테이너 중단 확인 이전이기도 하므로 실제 감지/복구 시간으로 해석하지 않는다. 단일 조건의 첫 성공0.277초도 같은 한계가 있다. 30초 목표는 이 지표에서 충족했다.','',
        '**부하 한계:** dropped60/41이 있으므로20RPS 완전 전달·dropped0 목표는 미달이다. scheduler_late_drops는 양쪽0이며 도구 코드상 바쁜 고정 사용자에 배정된 요청은 시작하지 않고 버린다. 응답 지연과 사용자별 직렬 실행 제한의 영향을 포함한다. 부하계 한 코어 대비 최고CPU는 단일8.44%, 이중7.79%이며 이것만으로 PC/VPN 병목을 확정하지 않는다.','',
        '## 실제 타임라인(KST)','',
        '| 시각 | 실제 이벤트 |','|---|---|']
    for e in events:md.append('|'+kst(e['at_utc'])+'|'+e['event']+' / '+e.get('condition','')+'|')
    md+=['','분 단위 표는 results/T08의 timeline.md에, 세부 UTC는 timeline.jsonl에 보존한다. 예정 시각을 실측처럼 생성하지 않았다.','',
        '## p95와 자원','',
        '| 전체240초 operation | 단일 전체시도 p95(ms) | 이중 전체시도 p95(ms) |','|---|---:|---:|']
    for op in ('accounts','history','transfer'):md.append(f'|{op}|{s["operations"][op]["p95_ms"]:.3f}|{d["operations"][op]["p95_ms"]:.3f}|')
    md+=['','단일 조건은 빠른503 실패가 섞여 p95가 작게 보일 수 있다. 이를 성능 우위로 해석하지 않는다. analysis.json은 전/장애/후 구간별 전체 및 성공 응답 p95를 따로 보존한다.','',
        '| 자원 표본 | 단일 | 이중 |','|---|---:|---:|',
        '| 전VM 표본수 | 22 | 21 |','| DB 동기복제 | 모든 표본 true | 모든 표본 true |','| DB 연결 최고 /100 | 7 | 6 |','| 대기lock / 복제lag 최고 | 0 / 0bytes | 0 / 0bytes |','| app2 CPU 최고표본 | 2.44% | 35.00% |','',
        'CPU는 약200ms를 약10초 간격으로 읽은 표본의 최고값이며 지속 포화/평균이 아니다. 전체 노드의 RAM/CPU 요약은 Stage11-Raw-Audit.json에 있다. Ops 경보는 단일에서 app1/app2 unhealthy, 이중에서 app1 unhealthy를 실제 기록했다. 정밀 경보 탐지시간은 수집 주기 영향을 받으며30초 목표를 별도로 확정하지 않는다.','',
        '## 거래·복구·운영 상태','',
        '20고객/40계좌 유지, 이체805→1285→2245, 원장1610→2570→4490. 성공 응답 이체1440건이 각 조건 종료 시 DB에 존재했고 불변식 위반0·총액40,000,000,000가상 원 유지. 동일 성공key replay는 조건별1개씩200/동일transfer ID이며 신규 이체를 추가하지 않았다.',
        '단일 조건의 미확정480건은 종료 후 by-key 조회404(최종 결과 없음)이고 이중은 미확정0. 404는 영구 미실행 보장이 아니다. DB 증가분은 관측 성공1440건과 일치하지만480건 모두의 commit 경계를 제어하거나 개별적으로 영구 부재를 증명한 시험은 아니다.',
        '양쪽 앱 시작·각 조건 마지막20회 HTTPS성공/양쪽 앱 분산·DB 정합성 확인을 통과했다. 각 VM의10분 자동 시작timer를 중단 전에 예약했다. 정상 경로에서 수동 시작 후timer 해제를 시도했으며 PC연결 단절을 유도하여timer실행을 입증한 것은 아니다. timer 해제 명령 결과를 별도로 저장하지 않아 최종 inactive 증거는 없다. 해당timer가 남아도 기존 컨테이너 start만 수행한다.',
        '최종 Edge 로그에는 app1 UP의 동일 사건 두 줄만 남고 DOWN은 tail2000 범위에서 확보하지 못했다. 요청/probe/노드상태로 장애를 검증했으며 backend DOWN의 정확한 감지시간을 꾸미지 않았다.','',
        '## 포스트모템','',
        '- 상황/영향: 소유 앱을 강제 종료한 통제 실험이다. 단일 제공 앱은 예비처리경로가 없어 업무가 중단됐다. 이중 제공 앱은 app2로 업무를 이어갔지만 전환 초기에503 11건이 발생했다.',
        '- 직접 원인: 단일 구성에서 유일한 앱 종료. 이중의 초기503은 중단 직후 기존 backend 판단/진행 요청이 남은 전환 구간과 일치한다. 상세 요청별 원인과 내부 retry 동작을 추가 계측하지 않아 더 좁은 원인으로 확정하지 않는다.',
        '- 대응: 백업파일해시/키존재/동기복제/정합성 확인→복구timer예약→통제중단→정해진120초 후 시작→HTTPS/정합성/설정해시 검증. TF 변경은 없으며 운영 중단/시작 기록과 단일/이중 구성 차이를 증거로 제시한다.',
        '- 개선 효과: 장애 구간 실패2330→11(약99.53% 감소), 장애 구간 신규 이체0→480. 요청 분모와drop 차이가 있어 이 비율만으로 모든 부하 조건의 가용성을 일반화하지 않는다.',
        '- 재발 방지(본인 담당, 계획): 앱2대 유지/readiness 감지(현재 구현·이번 검증); backend health 이벤트 별도보존(미구현, DOWN/UP시각 확보가 완료조건); S2 전 발생기 사용자/연결풀·drop 원인 점검(미완료, 실제 시작200RPS와drop 공개가 완료조건). 무조건 retry나 금융POST 재시도로 오류를 숨기지 않는다.',
        '- 잔여 위험: Edge SPOF·독립 장애 도메인 미확인·DB자동승격/VM전원/호스트 장애 미시험. 한 쌍의 짧은 시험이며 통계적 재현성·정상30분SLO·무중단·손실0의 보편 보장은 아니다.','',
        '## 12단계 입력과 인계','',
        '다음은 T09 / S2 20→200업무요청/s이다. 현재 App2/동기DB·20고객/40계좌·2245이체/4490원장을 시작점으로 삼고 실제 상태·백업을 다시 확인한다.10단계는 축약 측정 완료이며30분SLO는 여전히 미검증이다.13단계 정식RPO/RTO·destroy→apply도 미실행이다.',
        '현재 Node 도구는 안전상 rate20 상한·사용자20명 고정·maxSockets20이므로 단순히200을 대입하면 안 된다. 발생기/VU/연결풀·업무비율·인증·요청키를 사전 점검하고20/200의 실제 시작량·drop·자원을 함께 기록한다. 필요 조치는 병목 증거를 보고 선택하며 Terraform 증설은 구체적plan을 사람이 확인한 뒤 수행한다. 이번S1승인은S2증설/apply승인이 아니다.',
        '운영 소스 D:\\College\\Uni.3-2\\[Infra]_Final_Task는 수정하지 않았다. 실행·원자료 C:\\workspace\\virtualbank-stage11-20261212. 누적ZIP은 D:전체 덮어쓰기용이 아니다. 인증·호스트키·state·기존CA·합성fixture·백업복호화키는 기존 비공개 경로를 보존한다. 인계ZIP만으로 기존 자원 소유권/인증을 복구할 수 없다.',
        '제출형 raw에는 key·성공ID·계좌·인증자료를 넣지 않았다. local-private는 제외했다. 소스/lockfile/기존라이선스는 누적 보존한다. ZIP검사는 제한된 패턴/알려진실제비밀 검사이며 전체라이선스·시크릿감사를 보장하지 않는다.','',
        '## 증거','',
        'evidence/T08/Stage11-Execution-Review.json, Stage11-Raw-Audit.json; results/T08/t08-20261212T143712의조건별 requests/probes/resources.jsonl·analysis/summary/final-invariants/restored-https.json·실제timeline. 원자료9499행·probe477행·전VM43표본·실행sourceSHA256을 대조했다.','',
        '실제 AI오류는 기존10단계 preflight 출력경로 재사용 및11단계 백업메타데이터 필드/경로 불일치로 기록했다. 후자는 사용자 첫실행을 장애 전 차단했고 수정 후12개로컬시험 및이번실측을 통과했다. 계획fixture나 가상오류를 실제사례로 만들지 않았다.']
    text='\n'.join(md)+'\n';reportpath=dest/'VirtualBank_Stage11_Completion_and_Stage12_Handoff_20261212.md';reportpath.write_text(text,'utf-8')
    (source/'docs/stage11-handoff.md').write_text(text,'utf-8')
    (source/'scenarios/S1').mkdir(parents=True,exist_ok=True);(source/'scenarios/S1/postmortem.md').write_text(text,'utf-8')
    shutil.copyfile(HERE/'README-Stage11.md',source/'scenarios/S1/plan.md');shutil.copyfile(RUN/'timeline.md',source/'scenarios/S1/timeline.md')
    (source/'docs/task-status.md').write_text('# 최신 상태 — 11단계 S1 앱 컨테이너 장애 비교 완료\n\nT00~T06 기존 완료 유지. T07 축약 측정 완료(30분SLO미검증). T08 DONE, 2026-12-12 23:46:46 KST. T09~T11 TODO.\n\n실제근거 evidence/T08·results/T08. 단일/이중 비교,10회정상확인133.104/9.293초,drop60/41 공개,거래위반0,성공1440건누락0,양쪽앱복구. 상세 docs/stage11-handoff.md.\n\n다음12단계 S2. D:자동병합/Git쓰기/새TF실행 없음.\n\n## 이전 상태\n\n'+(source/'docs/task-status.md').read_text('utf-8'),'utf-8')
    with (source/'ai-log.md').open('a',encoding='utf-8') as f:f.write('\n\n'+(HERE/'ai-log-stage11.md').read_text('utf-8')+'\n실행 후 감사:9499업무행·477probe·43자원표본 재계산PASS. 측정결과와drop/로그/미확정한계를 그대로 보존했다.\n')
    with (source/'README.md').open('a',encoding='utf-8') as f:f.write('\n\n## 11단계 최신 결과\nT08 앱 컨테이너 장애 비교 완료. docs/stage11-handoff.md 및 evidence/T08 참조. 이중앱10회정상확인9.293초;drop41·503 11건을 보존. 다음12단계S2는 미실행. 이ZIP은운영D:전체덮어쓰기용이아니다.\n')
    with (source/'results/T08/summary.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['condition','scheduled','attempted','success','failed','dropped','success_rps','transfer_tps','probe_ten_success_seconds'])
        for cond,r in zip(('single','dual'),report['runs']):
            v=summaries[cond];w.writerow([cond,v['scheduled'],v['attempted'],v['success'],v['attempted']-v['success'],v['dropped_iterations'],v['achieved_rps'],v['transfer_tps'],r['recovery']['ten_consecutive_complete_seconds']])
    files=sorted(v for v in source.rglob('*') if v.is_file());private=Path('D:/College/Uni.3-2/[Infra]_Final_Task/local-private/T05/services-a832d26f5cb0')
    fixture=load(private/'fixture.json');secrets={v['password'].encode() for v in fixture['users'] if len(v.get('password',''))>=12}
    for p in [private/'operations-token',Path('C:/workspace/virtualbank-stage9-20261212/local-private/T06-ops/vb_backup-password'),Path('C:/workspace/virtualbank-stage9-20261212/local-private/T06-ops/vb_monitor-password')]:
        if p.is_file() and len(p.read_bytes().strip())>=12:secrets.add(p.read_bytes().strip())
    forbidden={'.git','.terraform','node_modules','local-private','__pycache__'}
    markers=[b'-----BEGIN '+k+b' PRIVATE KEY-----' for k in (b'RSA',b'OPENSSH')]+[b'-----BEGIN '+b'PRIVATE KEY-----']
    for p in files:
        rel=p.relative_to(source);b=p.read_bytes()
        assert not forbidden.intersection(rel.parts) and '.tfstate' not in p.name.lower() and p.name.lower() not in ('plan.json','fixture.json','.env') and not p.name.endswith('.tfvars'),str(rel)
        assert not any(v in b for v in markers),'PRIVATE_KEY_MARKER'
        assert not any(v in b for v in secrets),'KNOWN_SECRET_FOUND'
    save(source/'stage11-manifest.json',{p.relative_to(source).as_posix():sha(p) for p in files})
    archive=dest/'VirtualBank_Stage11_Completed_20261212.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for p in sorted(v for v in source.rglob('*') if v.is_file()):z.write(p,p.relative_to(source))
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        for name in z.namelist():assert z.read(name)==(source/name).read_bytes()
        count=len(z.namelist())
    checks={'stage':'T08','runtime_status':report['status'],'completion_scope':'ONE_SINGLE_DUAL_PAIR_APP_CONTAINER_INTERRUPTION_NOT_VM_FAILURE','elapsed_seconds':elapsed,'raw_rows_recomputed':9499,'probe_rows_recomputed':477,'resource_samples':43,'dual_ten_probe_completion_seconds':9.293308019638062,'target_30s_met':True,'full_20rps_delivery_target_met':False,'single_dropped':60,'dual_dropped':41,'single_fault_window_failures':2330,'dual_fault_window_failures':11,'acknowledged_transfers':1440,'missing_acknowledged_transfers':0,'final_invariants':'PASS','apps_restored':'PASS','config_hash_unchanged':'PASS','runtime_source_hash_match':'PASS','archive_bytes':archive.stat().st_size,'archive_sha256':sha(archive),'file_count':count,'archive_reopen_and_byte_comparison':'PASS','excluded_paths_private_key_marker_known_secret_scan':'PASS','scan_limit':'Targeted paths, private key markers, live fixture passwords and selected tokens; not a complete secrets or license audit.','D_project_changes':False,'new_cloud_execution_this_finalization':False}
    checkpath=dest/'Stage11_Completion_Checks_20261212.json';save(checkpath,checks)
    print(json.dumps({'archive':str(archive),'report':str(reportpath),'checks':str(checkpath),'audit':'PASS','files':count,'bytes':archive.stat().st_size}))
if __name__=='__main__':main()
