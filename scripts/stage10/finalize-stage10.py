"""Audit already recorded T07 measurements and create a safe cumulative handoff. No cloud calls."""
from pathlib import Path
import datetime as dt
import hashlib
import json
import math
import shutil
import statistics
import zipfile

HERE=Path(__file__).resolve().parent
def load(p):return json.loads(Path(p).read_text('utf-8-sig'))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,v):
    p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2,ensure_ascii=False),encoding='utf-8')
def pct(a,p):return sorted(a)[max(0,math.ceil(len(a)*p)-1)]
def main():
    report=load(HERE/'results/Stage10-Execution-Review.json')
    assert report['status']=='STAGE10_SHORT_MEASUREMENT_COMPLETE'
    assert report['elapsed_seconds']<600
    rawdir=Path(report['results_directory']);manifest=load(rawdir/'manifest.json')
    audits=[];steady_total=warm_total=0;business_transfers=warm_transfers=0
    for r in report['runs']:
        folder=rawdir/r['run_id'];assert load(folder/'summary.json')==r
        rows=[json.loads(s) for s in (folder/'requests.jsonl').read_text('utf-8').splitlines()]
        steady=[v for v in rows if v['phase']=='steady'];warm=[v for v in rows if v['phase']=='warmup']
        assert len(steady)==r['attempted']==r['rate']*r['measurement_s']
        assert len(warm)==r['warmup']['attempted']==200
        assert all(v['ok'] for v in rows) and r['success_ratio']==1 and r['dropped_iterations']==0
        assert len({v['index'] for v in rows})==len(rows)
        assert r['tls_ca_verified'] and not r['aborted']
        assert r['app_requests']['app1']==r['app_requests']['app2']==len(steady)//2
        for op,s in r['operations'].items():
            a=[v for v in steady if v['operation']==op];assert len(a)==s['attempted']==s['success']
            for q,key in [(.5,'p50_ms'),(.95,'p95_ms'),(.99,'p99_ms')]:assert abs(pct([v['duration_ms'] for v in a],q)-s[key])<1e-7
        if r['mode']=='business':
            assert [r['operations'][v]['attempted'] for v in ['accounts','history','transfer']]==[400,240,160]
            business_transfers+=160;warm_transfers+=40
        else:
            assert r['public_product_sha256']==report['cache_comparison']['same_product_set_sha256']
            for key,value in r['cache_states'].items():assert sum(v['cache']==key for v in steady)==value
        steady_total+=len(steady);warm_total+=len(warm)
        audits.append({'run_id':r['run_id'],'raw_rows':len(rows),'steady_rows':len(steady),'summary_recomputed':'PASS'})
    assert len(audits)==9 and steady_total==6000 and warm_total==1800
    assert all(sha(HERE/n)==v for n,v in manifest['source_sha256'].items())
    final=report['final_invariants'];before=next(v for v in report['preflight'] if v['node']=='db1')['invariants'];after=final['invariants']
    assert before['transfers']==205 and after['transfers']==805
    assert after['transfers']-before['transfers']==final['acknowledged_count']==business_transfers+warm_transfers==600
    assert after['ledger_entries']-before['ledger_entries']==1200
    assert final['missing_acknowledged']==0 and after['total_balance']==after['total_opening']=='40000000000'
    assert all(after[k]==0 for k in ['negative_accounts','unbalanced_transfers','bad_ledger_direction','balance_mismatch','missing_request','bad_request'])
    samples=[json.loads(s) for s in (rawdir/'resources.jsonl').read_text('utf-8').splitlines()]
    assert len(samples)==report['sample_count']==38
    assert all(len(s['nodes'])==6 and all(v['status']=='PASS' for v in s['nodes']) for s in samples)
    assert report['database_summary']['db_sync_all_samples'] and report['database_summary']['waiting_locks_peak']==0
    dest=HERE/'completed-delivery';dest.mkdir(exist_ok=True)
    source=dest/'VirtualBank_Stage10_Source'
    previous=Path(r'C:\workspace\virtualbank-stage9-20261212\completed-final\VirtualBank_Stage9_Source')
    assert not source.exists(),'Use a fresh completion directory; no overwrite.'
    shutil.copytree(previous,source)
    tools=source/'scripts/stage10';tools.mkdir(parents=True,exist_ok=True)
    for name in ['benchmark.mjs','guest-read.py','invariants.sql','run-stage10.py','Run-Stage10.ps1','benchmark.test.mjs','test_controller.py','README-Stage10.md','finalize-stage10.py']:
        shutil.copyfile(HERE/name,tools/name)
    evidence=source/'evidence/T07';evidence.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(HERE/'results/Stage10-Execution-Review.json',evidence/'Stage10-Execution-Review.json')
    results=source/'results/T07'/rawdir.name;shutil.copytree(rawdir,results)
    for name in ['Stage10-Summary.csv','Stage10-Report.md']:
        shutil.copyfile(HERE/'results'/name,source/'results/T07'/name)
    hit=sum(v['cache_states']['HIT'] for v in report['runs'] if v['mode']=='cache-on')
    oncount=sum(v['attempted'] for v in report['runs'] if v['mode']=='cache-on')
    started=dt.datetime.fromisoformat(report['started_at_utc']).astimezone(dt.timezone(dt.timedelta(hours=9))).isoformat()
    finished=dt.datetime.fromisoformat(report['finished_at_utc']).astimezone(dt.timezone(dt.timedelta(hours=9))).isoformat()
    md=['# VirtualBank 10단계 축약 측정 완료 및 11단계 인계','',
        '**T07 / 10단계: 사용자 지정 최대10분 축약 범위 완료** (`STAGE10_SHORT_MEASUREMENT_COMPLETE`). 원래 장시간 프로토콜 전체 완료와 구분한다.',
        f'실제 구간(KST): {started} ~ {finished}. 소요 {report["elapsed_seconds"]:.3f}초(약7분1초).',
        '실행 주체: 사용자의 VPN 연결 PC PowerShell. 이 AI 세션은 저장된 결과를 사후 감사했으며 새 부하·클라우드 변경을 수행하지 않았다.','',
        '## 실측 결과','',
        '| 항목 | 실제 결과 |','|---|---|',
        '| 금융 혼합 | 20업무요청/s, 조회50%·내역30%·이체20%; 40초×3회 |',
        '| 공개 상품 | cache OFF/ON 각각30초×3회; 각 trial 워밍업10초 제외 |',
        '| 전체 steady | 6000/6000 성공, 오류0, dropped0; 금융2400+상품3600 |',
        '| 워밍업 | 별도1800/1800 성공; steady의 분모에 미포함 |',
        '| 금융 RPS / 이체 TPS | 매 trial 20 RPS / 4 TPS |',
        '| 양쪽 앱 분산 | 금융 trial마다 app1/app2 각각400요청; 상품 각각300요청 |',
        f'| cache ON 적중률 | {hit}/{oncount} = {100*hit/oncount:.4f}% |',
        '| 상품 p95 평균 | OFF19.0115ms → ON20.2557ms; 약6.54% 증가 |',
        '| 정합성 | 전후 위반0, 총액40,000,000,000원 유지; 성공응답 이체600건 모두 존재 |',
        '| DB | 동기복제38표본 유지; 연결최대6/100, 대기lock최대0, 관측복제lag최대0bytes |','',
        '## 반복별 p95 (ms)','',
        '| 항목 | 1회 | 2회 | 3회 |','|---|---:|---:|---:|']
    for op,label in [('accounts','계좌 조회'),('history','거래 내역'),('transfer','이체')]:
        values=report['groups']['business']['trial_p95_ms'][op]
        md.append('|'+label+'|'+'|'.join(f'{v:.3f}' for v in values)+'|')
    for mode,label in [('cache-off','상품cache OFF'),('cache-on','상품cache ON')]:
        md.append('|'+label+'|'+'|'.join(f'{v:.3f}' for v in report['groups'][mode]['trial_p95_ms']['products'])+'|')
    md+=['','p95는 각 trial의 원자료에서 nearest-rank로 재계산했다. 표의 평균은 trial p95의 산술평균이며 pooled p95가 아니다.',
        '캐시 HIT는 확인됐지만 이 부하·데이터 크기에서 지연 개선은 확인되지 않았다. 추가 네트워크 경유 등은 가능한 설명이며 원인으로 확정하지 않는다. DB쿼리 감소율이나 최대 처리량을 추정 실측으로 바꿔 쓰지 않는다.','',
        '## 자원과 병목 해석','',
        '| 노드 | OS CPU 최고표본(%) | RAM 최고(MiB) | 표본수 |','|---|---:|---:|---:|']
    for node,v in report['resource_summary'].items():md.append(f'|{node}|{v["cpu_peak_pct"]:.2f}|{v["memory_peak_bytes"]/1048576:.2f}|{v["samples"]}|')
    md+=['','CPU는 약200ms 구간을 약10초 간격으로 읽은 표본이다. 실행 전체(인증/워밍업 포함)의 최고값이므로 steady 평균이나 지속 포화를 뜻하지 않는다. 최고는 app2 47.62%이고 DB 연결/lock 표본에서도 포화 근거가 없다. 20 RPS에서 병목이 확정됐다고 주장하지 않으며 근거 없는 인덱스/풀 변경을 하지 않았다.',
        '부하 생성기 CPU는 각 trial Node프로세스의 한 코어 대비 값이며 전체 PC CPU가 아니다. 원자료는 각 generator-resources.json에 있다.','',
        '## 상태·운영 데이터·안전','',
        '9단계의20고객/40계좌를 유지했다. 이체205→805, 원장410→1610. steady 이체480건+warmup120건=600건이 추가됐다. 각 고객 자신의 두 계좌 사이 가상1원 방향 교대 이체이며 고객 간 송금 분포를 대표하지 않는다. DB 초기화/복원·cache flush·앱 중단·Terraform apply/destroy·Git 쓰기는 하지 않았다. TLS CA검증과 정상 쿠키/CSRF 인증을 사용했다.',
        '기존 운영 프로젝트는 D:\\College\\Uni.3-2\\[Infra]_Final_Task. 이번 실행/원자료는 C:\\workspace\\virtualbank-stage10-20261212. D: 소스와 문서는 자동 병합하지 않았다. 운영 이미지/접속 경로/개인키 보존은9단계 인계를 따른다. 이 누적 소스ZIP은 D: 전체 덮어쓰기용이 아니다.',
        'local-private의 요청키·인증자료·성공응답 이체ID 목록은 제출에서 제외했다. 결과에는 정합성 검사의 집계만 포함한다. 공개 키/템플릿 예시는 기존 정책을 따른다.','',
        '## 미검증과 11단계 입력','',
        '- **연속30분 정상 SLO 미검증**. 사용자 최신10분 상한으로 steady300초/30분 계획을 축약했다. 짧은 구간의 목표 충족만 확인했으며 월간/연간 SLA가 아니다.',
        '- 10초 워밍업, cooldown 생략, 동일snapshot 초기화 없이 거래이력 누적. 시험 중 배경 백업/관측 작업의 영향도 통제하지 않았다. 짧은 기간의 차이에 통계적 유의성을 부여하지 않는다.',
        '- 강제 cold cache 미수행. ON warmup첫회 MISS1, ON steady2회 MISS1 등 실제 HIT/MISS를 원자료로 보존했다. 금융 데이터 캐시는 없다.',
        '- 단일App 비교·장애·10배 부하·정식RPO/RTO·destroy→apply는 미실행이다.',
        '- 다음은11단계(T08) S1 서버 장애 시험이다. 현재 App2/동기DB 구성과 증가한805이체/1610원장을 시작점으로 사용한다.',
        '- S1 실행 전 소유 대상·최신 백업·복구 경로와 구체적 중단/원상복구 변경을 사람이 검토해야 한다. 이번 결과 전달은 장애 주입이나 Terraform 변경 승인으로 간주하지 않는다.',
        '- 10분 제한은 이번10단계의 명시 요구다. 후속 단계의 시간·실험을 승인 없이 같은 제한으로 단정하지 않는다.',
        '- 부하 엔진은 Node HTTPS open arrival이며 k6를 사용한 결과라고 쓰지 않는다. rate·업무분모·TLS·의미 검증·raw·p95를 직접 검증했다.','',
        '## 재검증과 증거','',
        'evidence/T07/Stage10-Execution-Review.json, Stage10-Raw-Audit.json; results/T07/20261212T140417의 trial별 requests.jsonl·summary.json·generator-resources.json 및 resources.jsonl.',
        '9개 trial raw 총7800행의 성공수·업무비율·p50/p95/p99·cache상태·양쪽App분산을 summary와 대조했다. 실행 manifest의 소스SHA256도 현재 도구와 일치한다. 실행은 이미 끝났으므로 부하를 반복하지 않았다.',
        '코드 사전 로컬검사6개 PASS와 운영 부하/정합성 검사를 구분한다. AI 오류는 기존 실제 관찰 기록을 보존하며 이번 성공 결과에 맞춰 새로운 오류 사례를 만들지 않았다.']
    text='\n'.join(md)+'\n'
    reportpath=dest/'VirtualBank_Stage10_Completion_and_Stage11_Handoff_20261212.md';reportpath.write_text(text,encoding='utf-8')
    (source/'docs/stage10-handoff.md').write_text(text,encoding='utf-8')
    status=source/'docs/task-status.md'
    old=status.read_text('utf-8-sig')
    status.write_text('# 최신 상태 — 10단계 사용자 제한 축약 측정 완료\n\nT00~T06 기존 완료 유지. T07 SHORT_MEASUREMENT_COMPLETE (2026-12-12 23:11:16 KST), 연속30분 SLO 미검증. T08~T11 TODO.\n\n20RPS·4TPS, 9회 성공률100%·dropped0, 최종 정합성PASS. cache p95 개선 없음. docs/stage10-handoff.md 및 evidence/T07를 기준으로11단계 검토부터 재개한다. D: 변경·새 클라우드 실행 없음.\n\n## 이전 인계 기록\n\n'+old,encoding='utf-8')
    with (source/'ai-log.md').open('a',encoding='utf-8') as f:f.write('\n\n## 2026-12-12 T07\n사용자10분 상한에 맞춰 공개 명세를 사전 축약했다. 사용자 PC 실제420.922초 결과를 raw7800행·p95·정합성·SHA256으로 사후 검증했다. 캐시p95 악화를 그대로 보고하고30분SLO미검증을 남겼다.\n실제 AI오류: 패키지 검사에서 plan.json 부분일치가 정상 설계 문서 capacity-plan.json을 오탐했고, 키 marker 검색은 검사기 자신의 문자열을 오탐했다. 압축 전 실제 AssertionError로 발견했다. 정확한 금지 basename 판정 및 검사기 marker 문자열 분할 구성으로 수정하고 모든 파일을 다시 검사했다. 실제 키가 발견됐다는 뜻은 아니다.\n')
    audit={'stage':'T07','status':'PASS','audit_type':'offline recorded-evidence recomputation','raw_rows':7800,'steady_rows':6000,'warmup_rows':1800,'runs':audits,'source_hashes_match_runtime_manifest':True,'acknowledged_count':600,'db_transfer_delta':600,'raw_resource_samples':38,'new_load_sent':False,'new_cloud_changes':False}
    save(evidence/'Stage10-Raw-Audit.json',audit)
    files=sorted(v for v in source.rglob('*') if v.is_file())
    forbidden_dirs={'.git','.terraform','node_modules','local-private','__pycache__'}
    for p in files:
        rel=p.relative_to(source)
        assert not forbidden_dirs.intersection(rel.parts),str(rel)
        assert '.tfstate' not in p.name.lower() and p.name.lower() not in ['plan.json','fixture.json'],str(rel)
        assert p.name!='.env' and not p.name.endswith('.tfvars'),str(rel)
        markers=[b'-----BEGIN '+kind+b' PRIVATE KEY-----' for kind in [b'RSA',b'OPENSSH']]+[b'-----BEGIN '+b'PRIVATE KEY-----']
        assert not any(k in p.read_bytes() for k in markers),str(rel)
    # Test against known live credential values in memory; never print/export values.
    private_root=Path(r'D:\College\Uni.3-2\[Infra]_Final_Task\local-private\T05\services-a832d26f5cb0')
    fixture=load(private_root/'fixture.json')
    secrets={u['password'].encode() for u in fixture['users'] if len(u.get('password',''))>=12}
    for p in [private_root/'operations-token',Path(r'C:\workspace\virtualbank-stage9-20261212\local-private\T06-ops\vb_backup-password'),Path(r'C:\workspace\virtualbank-stage9-20261212\local-private\T06-ops\vb_monitor-password')]:
        if p.is_file() and len(p.read_bytes().strip())>=12:secrets.add(p.read_bytes().strip())
    for p in files:
        content=p.read_bytes();assert not any(v in content for v in secrets),'KNOWN_SECRET_FOUND:'+str(p.relative_to(source))
    filemanifest={str(p.relative_to(source)).replace('\\','/'):sha(p) for p in files}
    save(source/'stage10-manifest.json',filemanifest)
    archive=dest/'VirtualBank_Stage10_Completed_20261212.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for p in sorted(v for v in source.rglob('*') if v.is_file()):z.write(p,p.relative_to(source))
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        for name in z.namelist():assert z.read(name)==(source/name).read_bytes()
        count=len(z.namelist())
    checks={'stage':'T07','runtime_status':report['status'],'completion_scope':'USER_APPROVED_MAX10MIN_SHORT_MEASUREMENT_ONLY','elapsed_seconds':report['elapsed_seconds'],'trials':9,'steady_requests':6000,'steady_success':6000,'dropped_iterations':0,'business_rps':20,'transfer_tps':4,'cache_hit_ratio':hit/oncount,'cache_p95_latency_improved':False,'final_invariants':'PASS','acknowledged_transfers':600,'missing_acknowledged_transfers':0,'raw_rows_recomputed':7800,'resource_samples_per_node':38,'normal_30min_SLO':'NOT_MEASURED','source_runtime_hash_match':'PASS','archive_bytes':archive.stat().st_size,'archive_sha256':sha(archive),'file_count':count,'archive_reopen_and_byte_comparison':'PASS','excluded_paths_private_key_marker_known_secret_scan':'PASS','scan_limit':'Targeted paths/markers/live fixture passwords and selected tokens; not a complete secrets or license audit.','D_project_changes':False,'new_cloud_execution_this_finalization':False}
    checkpath=dest/'Stage10_Completion_Checks_20261212.json';save(checkpath,checks)
    print(json.dumps({'archive':str(archive),'report':str(reportpath),'checks':str(checkpath),'audit':'PASS','file_count':count,'bytes':archive.stat().st_size}))

if __name__=='__main__':main()
