"""Offline audit of recorded S2 measurements. No load, SSH, deployment or mutations to D:."""
from pathlib import Path
import collections
import csv
import datetime as dt
import hashlib
import importlib.util
import json
import math
import re
import shutil
import zipfile

HERE=Path(__file__).resolve().parent
RUN=HERE/'results/t09-20261212T150707-before'
def load(p):return json.loads(Path(p).read_text('utf-8-sig'))
def rows(p):return [json.loads(x) for x in Path(p).read_text('utf-8').splitlines() if x]
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,ensure_ascii=False,indent=2),'utf-8')
def pct(a,q):return sorted(a)[math.ceil(len(a)*q)-1] if a else None
def kst(s):return dt.datetime.fromisoformat(s.replace('Z','+00:00')).astimezone(dt.timezone(dt.timedelta(hours=9))).isoformat()
def main():
    spec=importlib.util.spec_from_file_location('controller',HERE/'run-stage12.py');c=importlib.util.module_from_spec(spec);spec.loader.exec_module(c)
    report=load(RUN/'Stage12-Execution-Review.json');manifest=load(RUN/'manifest.json')
    assert report['status']=='MEASUREMENT_SET_COMPLETE_REVIEW_REQUIRED'
    assert report['final_service_state']=='HTTPS_AND_BOTH_APPS_AND_CONFIG_HASH_PASS'
    assert not report['server_changes_by_this_tool'] and not report['terraform_changes_by_this_tool']
    assert all(sha(HERE/name)==value for name,value in manifest['source_sha256'].items()),'EXECUTED_SOURCE_CHANGED'
    initial=load(RUN/'preflight.json');final=load(RUN/'final-state.json')
    assert all(c.safe(v) for v in initial+final)
    assert c.invariant_ok(next(v for v in final if v['node']=='db1'))
    for node in c.NODES:
        a=next(v for v in initial if v['node']==node);b=next(v for v in final if v['node']==node)
        assert a['config_sha256']==b['config_sha256']
    current_root=Path('D:/College/Uni.3-2/[Infra]_Final_Task')
    tf_hash_match=all(sha(current_root/name)==value for name,value in manifest['terraform_source_sha256'].items())
    assert tf_hash_match
    prior=next(v for v in initial if v['node']=='db1')['invariants']
    assert prior['transfers']==2245 and prior['ledger_entries']==4490
    private=HERE/'local-private'/report['token']
    known_ids=set();all_errors=[];audits=[];minute=collections.defaultdict(lambda:collections.Counter());totals=collections.Counter();samples_total=0;probe_total=0
    peak_rows=[];raw_hashes={};data_csv=[]
    for summary in report['runs']:
        name=summary['run_id'];folder=RUN/name
        s=load(folder/'summary.json');all_rows=rows(folder/'requests.jsonl');steady=[v for v in all_rows if v['phase']=='steady'];warm=[v for v in all_rows if v['phase']=='warmup']
        assert s['rate'] in (20,40,100,200) and s['tls_ca_verified'] and not s['aborted']
        assert len(all_rows)==len({v['index'] for v in all_rows})
        assert len(steady)==s['attempted'] and sum(v['ok'] for v in steady)==s['success']
        assert s['scheduled']==len(steady)+s['dropped_iterations']
        expected=s['rate']*s['measurement_s'];gap=expected-s['scheduled'];assert gap>=0
        assert (name=='ramp100' and gap==1) or (name!='ramp100' and gap==0)
        for subset,group in ((steady,s),(warm,s['warmup'])):
            assert len(subset)==group['attempted'] and sum(v['ok'] for v in subset)==group['success']
            for op,v in group['operations'].items():
                a=[x for x in subset if x['operation']==op]
                assert len(a)==v['attempted'] and sum(x['ok'] for x in a)==v['success']
                for q,key in ((.5,'p50_ms'),(.95,'p95_ms'),(.99,'p99_ms')):assert abs(pct([x['duration_ms'] for x in a],q)-v[key])<1e-7
        assert s['achieved_rps']==s['success']/s['measurement_s'] and s['started_rps']==len(steady)/s['measurement_s']
        for app,count in s['app_requests'].items():assert sum(v['app']==app for v in steady)==count
        for row in all_rows:
            assert set(row)=={'sent_at_utc','sent_elapsed_ms','at_utc','phase','index','operation','status','ok','duration_ms','scheduler_lag_ms','app','cache'}
            key=kst(row['sent_at_utc'])[:16];minute[key]['warmup' if row['phase']=='warmup' else 'steady']+=1;minute[key]['failures']+=not row['ok']
        final_db=load(folder/'final-invariants.json');assert c.invariant_ok(final_db)
        rec=load(folder/'reconciliation.json');assert rec['lookup_failed']==rec['replay_failed']==0 and rec['replay_checked']==1
        ack=rows(private/(name+'-acks.jsonl'));ids=[x['transfer_id'] for x in ack]
        assert len(ids)==len(set(ids))==final_db['acknowledged_count'] and not known_ids.intersection(ids);known_ids.update(ids)
        assert len(ids)==sum(v['ok'] and v['operation']=='transfer' for v in all_rows)+rec['recovered_success']
        journal=rows(private/(name+'-requests.jsonl'));assert len(journal)==len({x['key'] for x in journal})
        assert len(journal)==sum(v['operation']=='transfer' for v in all_rows)
        inv=final_db['invariants'];assert inv['transfers']-prior['transfers']==len(ids) and inv['ledger_entries']-prior['ledger_entries']==len(ids)*2;prior=inv
        samples=rows(folder/'resources.jsonl');samples_total+=len(samples)
        assert all(len(v['nodes'])==6 and all(c.safe(x) for x in v['nodes']) for v in samples)
        probes=rows(folder/'probes.jsonl');probe_total+=len(probes);assert all(v['ok'] for v in probes)
        errors=[v for v in all_rows if not v['ok']];all_errors.extend([{'run_id':name,**v} for v in errors])
        if s['rate']==200:
            assert expected==60000 and len(steady)==60000 and s['dropped_iterations']==0
            assert s['slo']['success'] and s['slo']['latency'];peak_rows.extend(steady)
        totals.update(raw_rows=len(all_rows),steady_rows=len(steady),warmup_rows=len(warm),successful_steady=s['success'],acknowledged=len(ids),scheduled_gap=gap,dropped=s['dropped_iterations'])
        audit={'run_id':name,'target':s['rate'],'expected':expected,'scheduled':s['scheduled'],'attempted':len(steady),'success':s['success'],'dropped':s['dropped_iterations'],'unaccounted_scheduled_gap':gap,'resources':len(samples),'probes':len(probes),'probe_failures':0,'acknowledged_count':len(ids),'missing_acknowledged':0,'reconciliation':rec,'raw_summary_quantile_recomputation':'PASS'};audits.append(audit)
        for op,v in s['operations'].items():data_csv.append([name,op,s['rate'],s['measurement_s'],v['attempted'],v['success'],s['started_rps'],s['achieved_rps'],s['transfer_tps'],v['p50_ms'],v['p95_ms'],v['p99_ms'],s['dropped_iterations'],gap])
        for f in folder.iterdir():
            if f.is_file():raw_hashes[str(f.relative_to(RUN)).replace('\\','/')]=sha(f)
    assert len(known_ids)==38595 and prior['transfers']==40840 and prior['ledger_entries']==81680
    assert len(peak_rows)==180000 and sum(v['ok'] for v in peak_rows)==179995 and len(all_errors)==5
    assert len([v for v in all_errors if v['operation']=='transfer'])==4 and all(v['status']==0 for v in all_errors)
    https=load(RUN/'final-https.json');assert https['status']=='PASS' and all(v['ok'] for v in https['observations'][-20:])
    assert {v['app'] for v in https['observations'][-20:]}=={'app1','app2'}
    peak_ops={op:{'attempted':len(a:=[v for v in peak_rows if v['operation']==op]),'success':sum(v['ok'] for v in a),'pooled_p95_ms':pct([v['duration_ms'] for v in a],.95),'success_p95_ms':pct([v['duration_ms'] for v in a if v['ok']],.95)} for op in ('accounts','history','transfer')}
    audit={'stage':'T09','status':'PASS_WITH_RECORDED_SCHEDULE_GAP','scope':'RECORDED_CAPACITY_MEASUREMENTS_NO_SERVER_INTERVENTION','run_id':report['token'],'runtime_source_hash_match':True,'terraform_source_hash_match':tf_hash_match,'measured_config_hash_unchanged':True,'totals':dict(totals),'runs':audits,'peak_attempted':len(peak_rows),'peak_success':sum(v['ok'] for v in peak_rows),'peak_success_ratio':sum(v['ok'] for v in peak_rows)/len(peak_rows),'peak_success_rps':sum(v['ok'] for v in peak_rows)/900,'peak_ops':peak_ops,'errors':all_errors,'resource_samples':samples_total,'probe_rows':probe_total,'probe_failures':0,'acknowledged_transfers':len(known_ids),'missing_acknowledged':0,'final_invariants':prior,'raw_sha256':raw_hashes,'new_load_sent_by_finalizer':False,'D_project_changed_by_finalizer':False}
    dest=HERE/'completed-delivery-v2';dest.mkdir(exist_ok=True)
    source=dest/'VirtualBank_Stage12_Source';assert not source.exists(),'FRESH_DELIVERY_REQUIRED'
    old=Path('C:/workspace/virtualbank-stage11-20261212/completed-delivery/VirtualBank_Stage11_Source');shutil.copytree(old,source)
    tools=source/'scripts/stage12';tools.mkdir()
    for name in ('run-stage12.py','Run-Stage12.ps1','s2-load.mjs','guest-read.py','invariants.sql','verify-final.mjs','test_s2.mjs','test_stage12.py','README-Stage12.md','finalize-stage12.py'):shutil.copy2(HERE/name,tools/name)
    shutil.copytree(RUN,source/'results/T09'/RUN.name)
    evidence=source/'evidence/T09';evidence.mkdir(parents=True)
    save(evidence/'Stage12-Raw-Audit.json',audit);shutil.copy2(RUN/'Stage12-Execution-Review.json',evidence/'Stage12-Execution-Review.json')
    save(evidence/'Stage12-Preparation-Checks.json',load(HERE/'ready-delivery/Stage12_Preparation_Checks_20261212.json'))
    peaks=[v for v in report['runs'] if v['rate']==200]
    text=['# VirtualBank 12단계 S2 실측 완료 및 13단계 인계','',
      '**T09: 20→200RPS 용량 검증 완료. 서버 개선·증설 및 변경 후 재시험은 미수행.** 범위 상태 `STAGE12_CAPACITY_MEASUREMENT_COMPLETE_NO_INTERVENTION`.',
      '계획 전체를 그대로 수행한 완료와 구분한다. 서버 설정/증설의 전후 개선 효과를 주장할 수 없으며, 해당 계획 항목은 미수행으로 남긴다.',
      f"실제 구간(KST): {kst(report['started_at_utc'])} ~ {kst(report['finished_at_utc'])}; {report['elapsed_seconds']}초(약19분16초).",
      '사용자 VPN PC 실행 결과를 원자료로 감사했다. 이번 최종화는 추가 부하·서버 변경 없이 로컬에서 수행했다.','',
      '## 결과','', '| 구간 | 본측정 | 실제 시작 RPS | 성공 RPS | 이체 TPS | 실패 | drop / 미스케줄 |','|---|---:|---:|---:|---:|---:|---:|']
    for v,a in zip(report['runs'],audits):text.append(f"|{v['run_id']}|{v['measurement_s']}초|{v['started_rps']:.6f}|{v['achieved_rps']:.6f}|{v['transfer_tps']:.6f}|{v['attempted']-v['success']}|{v['dropped_iterations']} / {a['unaccounted_scheduled_gap']}|")
    text+=['','200RPS 본시험은 300초×3회, 각60,000개·총180,000개 실제 시작, drop0, 성공179,995개(99.997222%), 합산 성공199.994444RPS다. 각 회차 업무 비율50/30/20, 신규 이체 합계35,996개. 기준선은20RPS·4TPS·성공100%다.',
      '200RPS의 각 회차 성공률99.993333% / 99.998333% / 100%, p95 목표 조회/내역300ms·이체500ms를 모두 충족했다. 목표 부하는10배이고 성공 처리량 비율은약9.99972배다. 클라이언트 실제 시작량을 Edge 서버 수신 카운터 실측과 혼동하지 않는다.','',
      '| 구간 | 계좌 p95 ms | 내역 p95 ms | 이체 p95 ms | 이체 p99 ms |','|---|---:|---:|---:|---:|']
    for v in [report['runs'][0],*peaks]:text.append(f"|{v['run_id']}|{v['operations']['accounts']['p95_ms']:.3f}|{v['operations']['history']['p95_ms']:.3f}|{v['operations']['transfer']['p95_ms']:.3f}|{v['operations']['transfer']['p99_ms']:.3f}|")
    text+=['','## 병목 판단과 구성 유지','',
      '현재200RPS에서 서버 증설이 필요한 병목을 확인하지 못했다. 지연·성공률 목표를 충족했고 DB 연결은 최고21/100, 대기lock 표본0, 모든 DB 표본 동기복제 true였다. 이는 지속적인 포화나 더 높은 부하의 한계를 입증한 것은 아니다.',
      '200RPS 표본에서 DB1 CPU 최고37.84/40/50%, App1 최고50/35.90/34.21%, App2 최고43.59/43.90/37.50%였다. CPU는200ms를약10초간격으로읽은표본이고, 인증/워밍업/drain을 포함한다. 단일 코어 포화·순간 경합·VPN 병목의 유무를 이 수치만으로 확정하지 않는다.',
      '판단: 기존 App2/동기DB 구성을 유지한다. Terraform/app/Edge 설정·이미지를 바꾸거나 불필요한 VM을 추가하지 않았다. 실제측정한TF소스/설정해시는 전후 동일하다. 자동확장·증설 성능 개선·변경 후 재시험은 실현된 기능/증거로 기재하지 않는다.',
      '복제lag 최고는10,904 / 2,224 / 54,824bytes, 각 구간 종료0bytes였다. 동기commit설정과관측복제상태를구분하며, 동기복제 true가 replay lag0을 뜻하지 않는다.','',
      '## 오류와 금융 정합성','',
      '5건은 모두HTTP상태0, 즉 클라이언트가 정상HTTP응답을 얻지 못한 관측이다. 1회차에이체4건이같은약0.32초구간에서발생했고,2회차에계좌조회1건이발생했다. 현재발생기는네트워크오류코드를저장하지않아연결초기화/VPN/Edge/서버중어느원인인지확정할수없다.500응답5건또는서버과부하로표현하지않는다.',
      '이체4건은시험종료키조회에서404(최종결과가보이지않음)였다. 영구미실행·나중commit가능성배제의증거로단정하지않는다. 동일키POST를자동재시도하여실패를숨기지않았다. 성공응답이체누락은0이며신규이체증가분은관측성공수와일치한다.',
      '초기이체2245/원장4490 → 최종이체40840/원장81680. 워밍업/모든부하구간포함성공이체38,595개를DB에서확인,조건간ID중복0,총액40,000,000,000가상원유지,불변식위반0. 각6개구간에서성공키1개씩replay하여동일거래이며신규행이추가되지않음을검사했다.',
      f'업무raw {totals["raw_rows"]}행,steady {totals["steady_rows"]}행,warmup {totals["warmup_rows"]}행,probe {probe_total}행(실패0),전VM표본묶음{samples_total}개를감사했다.종료20회HTTPS성공/양쪽앱분산·동기복제·정합성·구성해시를확인했다.','',
      '## 측정 도구의 경계 오류','',
      '40RPS에서스케줄지연drop3개,100RPS에서예정3000개중2999개만스케줄됐다(drop0).100RPS의1개는while루프의시간종료경계에서남은슬롯을집계하지않는실제발생기오류로기록했다.누락분을서버성공이나0개로바꾸지않았다.200RPS3회는각예정/스케줄/실제시작60000개로일치하므로이경계오류가관찰되지않았다.',
      '원본실행소스와원자료를동결보존한다.후속발생기는종료후미스케줄슬롯을별도집계하고expected=started+drop+unscheduled검증을추가하는것을개선과제로남긴다.이번에코드를수정하고재실행한것으로쓰지않는다.','',
      '## 실제 타임라인(KST)','', '| 시각 | 관측 사건 |','|---|---|']
    for e in rows(RUN/'timeline.jsonl'):text.append(f"|{kst(e['at_utc'])}|{e['event']} / {e.get('run_id','')}|")
    text+=['','실제분단위수신전송집계는results/T09의minute-timeline.md,세부UTC요청시각은requests.jsonl에있다.예정행동을실제타임라인으로만들지않았다.','',
      '## 비용·계획 대비 차이','',
      f'실험전후6VM유지,guest vCPU합계{sum(v["vcpus"] for v in initial)}개유지.추가할당VM/vCPU/볼륨0.이는수업자원실제청구액0원또는운영비0원의증명이아니다.가격표/청구자료미확인이므로실제월비용·실험비용은미확인이다.가정단가가동일하면월할당비변화0%이고,10배부하의한정된검증에서성공처리량당할당비는약1/10이된다.이는초당처리율로정규화한비교이며월간평균처리량·실제은행원가는아니다.',
      '계획한증설/설정개선후200RPS재시험과TF변경은수행하지않았다.200RPS목표가현구성에서충족되어추가자원을선택할성능근거가없다는판단으로유지했다.과제의실제부하증가/대응/수치비교증거는있으나,강제된과부하장애나설정개선효과를보여준시험은아니다.계획의해당항목은미수행한계로남기며평가만점/계획전항목충족을보장하지않는다.','',
      '## 포스트모템','',
      '- 상황/목표: 소유가상서비스에20→200업무요청/s.업무비율·TLS·동기복제를유지하고성공률99.9%/조회·내역p95 300ms/이체p95 500ms/금융정합성을확인한다.',
      '- 영향: 200RPS steady 180000건중5건정상HTTP응답미확보.이체4건은조회시최종결과부재.성공응답이체누락0·정합성위반0·probe실패0.',
      '- 대응: 기존백업해시/키보존/소유대상/동기복제/디스크/정합성확인→단계적부하→본시험3회→키조회/replay→DB대조→종료HTTPS/구성해시확인.자원/보안정책은변경하지않았다.',
      '- 원인: 목표200RPS의처리용량부족은입증되지않음.오류5건은전송경계에서관찰됐으나오류코드/서버요청상관ID가없어근본원인미확정.기여요인후보를확정사실로적지않는다.',
      '- 잘된 점: 실제200RPS를3회전달·양앱분산·반복SLO·금융정합성·변경없는자원량근거확보.부하계동시요청/연결수보완을서버성능개선으로혼동하지않음.',
      '- 개선 과제(본인): 네트워크오류코드·socket재사용·요청상관ID를비밀없이기록하고서버측수신량과대조(미구현);발생기종료슬롯완전집계(미구현);오류재현시계층별원인확정후조치.완료조건은동일부하재현에서오류경계/분모를설명할자료확보다.',
      '- 재발 방지: 단계별상한·감시/중단·멱등키저널·금융검증·CPU/연결추세확인을운영기준으로유지한다.서버최대용량·자동확장·독립장애도메인·정상30분SLO는미검증.','',
      '## 13단계 입력','',
      '다음은T10:별도DB복원RPO/RTO실측과동일Terraform코드destroy→apply재생성이다.현재20고객/40계좌/40840이체/81680원장,양앱기동·동기DB가종료관측상태다.실행직전상태/백업을재확인한다.',
      '인증/state/호스트키/기존CA/합성fixture/백업복호화키는기존비공개경로를보존한다.이ZIP만으로기존자원소유권/인증/state를복구할수없다.복원대상은별도안전한DB로정하고기존운영DB를덮어쓰지않는다。',
      'destroy/apply는대상·소유권·증거/백업·복구/롤백·구체적plan을준비해사용자검토후진행한다.이측정승인은삭제/재생성승인이아니다.D:자동동기화/전체덮어쓰기/Git쓰기를하지않는다.',
      '이번누적ZIP은이전단계소스/증거와T09원자료를포함한다.최종제출용정리·PDF/REPORT일치·전체시크릿/라이선스감사는14단계에서별도로수행한다.']
    md='\n'.join(text)+'\n'
    handoff=dest/'VirtualBank_Stage12_Completion_and_Stage13_Handoff_20261213.md';handoff.write_text(md,'utf-8')
    (source/'docs/stage12-handoff.md').write_text(md,'utf-8')
    (source/'AGENTS.md').write_text((source/'AGENTS.md').read_text('utf-8')+'\n\n### 最新 T09 / 2026-12-13\n\n12단계200RPS용량실측완료,서버개선/증설/변경후재시험미수행. docs/stage12-handoff.md와evidence/T09가기준. 이후13단계T10은사용자지시와구체적대상/백업/plan검토로이어간다. S2시험승인은destroy/apply승인이아니다. D:자동동기화/Git쓰기를하지않는다.\n','utf-8')
    previous_status=(source/'docs/task-status.md').read_text('utf-8')
    (source/'docs/task-status.md').write_text('# 最新 상태 — 12단계 S2 용량 실측 완료(구성 유지)\n\nT09 CAPACITY_MEASUREMENT_COMPLETE_NO_INTERVENTION. 2026-12-13 00:26:23 KST. 200RPS×300초×3회, 180000시작/179995성공/drop0. 성공이체누락0·정합성PASS. 서버개선/증설/변경후재시험미수행. T10/T11 TODO. docs/stage12-handoff.md 및 evidence/T09 기준.\n\n## 이전 기록\n\n'+previous_status,'utf-8')
    (source/'ai-log.md').write_text((source/'ai-log.md').read_text('utf-8')+'\n\n## 2026-12-13 T09\n\n사전명세:소유HTTPS경로에20/40/100/200RPS,금융정합성/TLS/동기복제/백업/상한감시유지. AI:발생기동시요청·연결수와수집/검증도구구현. Python4+Node3모의시험후사용자VPN PC실측. raw/quantile/ack/자원/소스해시를독립재계산. 실제AI오류:100RPS예정3000개중2999개스케줄,drop0.시간종료루프경계에서남은슬롯집계누락발견.영향은100RPS0.033333%미전송으로기록;200RPS각60000은일치.원본실행소스보존,수정/재시험미수행.후속종료슬롯집계와분모불변식검사필요. 서버5건HTTP0은AI오류/서버과부하원인으로단정하지않음.서버변경필요근거미확인으로구성유지;개선후재시험미수행을명시.\n','utf-8')
    with (evidence/'Stage12-Summary.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['run_id','operation','target_rps','seconds','attempted','success','started_rps','successful_rps','transfer_tps','p50_ms','p95_ms','p99_ms','dropped','unscheduled_gap']);w.writerows(data_csv)
    minute_text=['# Actual per-minute request starts (KST)','', '| Minute KST | Steady starts | Warmup starts | Responses not successful |','|---|---:|---:|---:|']
    for key,v in sorted(minute.items()):minute_text.append(f"|{key}|{v['steady']}|{v['warmup']}|{v['failures']}|")
    (source/'results/T09/minute-timeline.md').write_text('\n'.join(minute_text)+'\n','utf-8')
    save(source/'stage12-manifest.json',{'stage':'T09','scope_status':'STAGE12_CAPACITY_MEASUREMENT_COMPLETE_NO_INTERVENTION','planned_server_intervention_and_after_retest':'NOT_PERFORMED','plan_full_compliance':False,'raw_audit':str((evidence/'Stage12-Raw-Audit.json').relative_to(source)).replace('\\','/'),'file_sha256':{str(p.relative_to(source)).replace('\\','/'):sha(p) for p in source.rglob('*') if p.is_file()}})
    files=[p for p in source.rglob('*') if p.is_file()]
    passwords=[u['password'].encode() for u in load(current_root/'local-private/T05/services-a832d26f5cb0/fixture.json')['users'] if len(u.get('password',''))>=8]
    for p in files:
        rel=p.relative_to(source);low=[x.lower() for x in rel.parts]
        assert not any(x in ('local-private','.git','.terraform','node_modules','__pycache__') for x in low)
        assert not any(x in p.name.lower() for x in ('.tfstate','.tfvars')) or p.name.endswith('.example')
        assert p.name.lower() not in ('plan.json','tfplan.json','terraform-plan.json') and p.suffix.lower()!='.tfplan'
        assert p.suffix.lower() not in ('.pem','.key','.dump','.pyc','.pfx','.p12')
        assert p.name not in ('.env','fixture.json')
        data=p.read_bytes()
        assert not re.search(rb'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----',data)
        assert not any(x in data for x in passwords)
    archive=dest/'VirtualBank_Stage12_Completed_20261213.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for p in files:z.write(p,Path('VirtualBank_Stage12_Source')/p.relative_to(source))
    with zipfile.ZipFile(archive) as z:
        assert len(z.namelist())==len(files) and z.testzip() is None
        for p in files:assert z.read((Path('VirtualBank_Stage12_Source')/p.relative_to(source)).as_posix())==p.read_bytes()
    checks={'stage':'T09','runtime_status':'STAGE12_CAPACITY_MEASUREMENT_COMPLETE_NO_INTERVENTION','plan_full_compliance':False,'planned_server_intervention_and_after_retest':'NOT_PERFORMED_NO_CAPACITY_CHANGE_JUSTIFIED_AT_TESTED_LOAD','before_measurement_status':report['status'],'audit_status':audit['status'],'raw_rows_recomputed':totals['raw_rows'],'steady_rows_recomputed':totals['steady_rows'],'peak200_attempted':180000,'peak200_success':179995,'peak200_dropped':0,'peak200_success_ratio':179995/180000,'peak200_all_trials_short_slo_met':True,'generator_ramp100_unaccounted_scheduled_gap':1,'generator_ramp40_dropped':3,'acknowledged_transfers':38595,'missing_acknowledged':0,'final_invariants':'PASS','apps_and_https':'PASS','runtime_source_hash_match':True,'configuration_hash_unchanged':True,'terraform_source_hash_match':True,'archive_bytes':archive.stat().st_size,'archive_sha256':sha(archive),'file_count':len(files),'archive_reopen_crc_and_byte_comparison':'PASS','excluded_paths_private_key_marker_known_secret_scan':'PASS','scan_limit':'Targeted paths/private-key markers/known fixture passwords only; not a complete secrets/license audit.','D_project_changes':False,'new_cloud_execution_this_finalization':False,'future_stage13_destroy_apply_approval':'NOT_GRANTED_BY_S2_MEASUREMENT'}
    save(dest/'Stage12_Completion_Checks_20261213.json',checks)
    print(json.dumps({'files':[str(archive),str(handoff),str(dest/'Stage12_Completion_Checks_20261213.json')],'checks':checks},ensure_ascii=False))
if __name__=='__main__':main()
