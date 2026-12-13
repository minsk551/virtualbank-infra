"""Offline audit and cumulative handoff packaging; no additional cloud execution."""
from pathlib import Path,PurePosixPath
import datetime as dt
import hashlib
import json
import re
import shutil
import zipfile
HERE=Path(__file__).resolve().parent
def load(p):return json.loads(Path(p).read_text('utf-8-sig'))
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''):h.update(b)
    return h.hexdigest()
def save(p,v):Path(p).parent.mkdir(parents=True,exist_ok=True);Path(p).write_text(json.dumps(v,ensure_ascii=False,indent=2),'utf-8')
def main():
    review=load(HERE/'results/Cycle-Service-Review.json');run=Path(review['run']);ctx=load(run/'context.json');root=Path(ctx['root']);services=run/'services'
    resumed=load(HERE/'results/Restore-Resume-Review.json')
    assert resumed['status']=='RESTORE_RESUME_COMPLETE_FINAL_AUDIT_PENDING'
    assert ctx['destroy_done'] and ctx['new_apply_done'] and ctx['services_recovered'] and len(ctx['expunged_old_ids'])==6
    assert review['https_business']['status']=='PASS' and len(review['https_business']['checks'])==25 and review['https_business']['tls_ca_verified']
    assert set(review['https_business']['app_instances'])=={'app1','app2'} and all(review['internal_ports_denied'].values())
    for n,h in ctx['tool_hashes'].items():assert sha(HERE/n)==h
    for n,h in ctx['pilot_state_hashes'].items():assert sha(Path(n))==h
    for n,h in ctx['recovery_input_hashes'].items():assert sha(Path(n))==h
    assert sha(run/'final-recovery.vbk')==ctx['final_cipher_sha256']
    assert sha(run/'new-known-hosts')==ctx['new_host_keys_sha256']
    assert sha(HERE/'recover-cycle-identities-fix.py')==resumed['patch_sha256']==ctx['resume_patch_sha256']
    base=(HERE/'recover-cycle.py').read_text('utf-8');old='    def setup(self):\n        self.render()\n'
    assert (HERE/'recover-cycle-identities-fix.py').read_text('utf-8')==base.replace(old,old+"        identities=load(self.run/'image-identities.json')\n")
    sourcehashes=ctx['source_hashes']
    for n,h in sourcehashes.items():assert sha(root/'terraform'/n)==sha(run/'terraform'/n)==h
    state=load(root/'local-private/T04/state/full/terraform.tfstate');original=load(run/'original-state.json')
    def resources(s,t):return {i['index_key']:i['attributes'] for r in s.get('resources',[]) if r['type']==t for i in r['instances']}
    vm=resources(state,'cloudstack_instance');disks=resources(state,'cloudstack_disk');oldvm=resources(original,'cloudstack_instance');olddisks=resources(original,'cloudstack_disk')
    assert set(vm)=={'app1','app2','db1','db2','edge1','ops1'} and set(disks)=={'db1','db2','ops1'}
    assert not {v['id'] for v in vm.values()}&{v['id'] for v in oldvm.values()}
    assert not {v['id'] for v in disks.values()}&{v['id'] for v in olddisks.values()}
    assert all(v['virtual_machine_id']==vm[n]['id'] for n,v in disks.items())
    inventory=load(run/'new-inventory.json');deployed=load(services/'deployment.json')
    assert inventory['nodes']==deployed['nodes'] and all(inventory['nodes'][n]['vm_id']==v['id'] and inventory['nodes'][n]['ip']==v['ip_address'] for n,v in vm.items())
    assert deployed['origin']==review['new_origin']=='https://'+vm['edge1']['ip_address']
    runtime={n:load(services/(n+'-runtime-proof.json')) for n in vm}
    assert all(v['node']==n and v['status']=='VM_RUNTIME_PASS' and all(v['checks'].values()) for n,v in runtime.items())
    restored=load(services/'restored-data-proof.json');backuprestore=load(services/'recreated-backup-restore-proof.json');priv=load(services/'restored-privilege-proof.json');rep=load(services/'replication-proof.json')
    assert restored['same_snapshot'] and restored['same_fingerprints'] and restored['missing_transfers']==0 and restored['seed_invoked'] is False
    assert all(backuprestore[k] for k in ('authenticated','snapshot_counts_match','same_fingerprints','isolated_target_stopped'))
    assert priv=={'helper_owner':'vb_owner','helper_definer':True,'fixed_search_path':True,'public_execute':False,'runtime_execute':True,'runtime_superuser':False,'runtime_bypassrls':False,'runtime_broad_stats':False}
    assert rep['partners']=='FIRST 1 (db2)' and rep['synchronous_commit']=='on' and any(v['state']=='streaming' and v['sync_state']=='sync' for v in rep['peers'])
    snapshot=load(run/'final-backup-receipt.json')['snapshot'];final=review['financial_invariants']
    errors=('negative_accounts','unbalanced_transfers','bad_ledger_direction','balance_mismatch','missing_request','bad_request')
    assert all(final[k]==0 for k in errors) and final['total_balance']==snapshot['total_balance']=='40000000000'
    assert final['transfers']==snapshot['transfers']+1==40841 and final['ledger_entries']==snapshot['ledger_entries']+2==81682
    reference=load(run/'final-reference.json');acks=load(services/'acknowledged.json');assert len(acks)==1 and acks[0] not in reference['transfer_ids']
    duration=(dt.datetime.fromisoformat(ctx['recovered_at_utc'])-dt.datetime.fromisoformat(ctx['maintenance_started_at_utc'])).total_seconds()
    assert abs(duration-review['maintenance_start_to_final_validation_seconds'])<.001
    events=[json.loads(x) for x in (run/'timeline.jsonl').read_text('utf-8').splitlines() if x.strip()]
    required=('FINAL_BACKUP_RESTORE_PASS','TERRAFORM_DESTROY_COMPLETE','ACTUAL_CREATE_PLAN_READY','TERRAFORM_CREATE_COMPLETE','NEW_HOST_KEYS_READY_FOR_REVIEW','NEW_PRIMARY_DATA_RESTORED_AND_VALIDATED','RECREATED_BACKUP_ISOLATED_RESTORE_VERIFIED','RECREATED_SERVICE_VALIDATED')
    assert all(any(v['event']==name for v in events) for name in required)
    basezip=Path('C:/workspace/virtualbank-stage12-20261212/completed-delivery-v2/VirtualBank_Stage12_Completed_20261213.zip')
    assert sha(basezip)=='b2e8791a84c8c7851f9ef0896c2f8165e9878f84b939a75d4a5c315097fcef37'
    out=HERE/'completed-delivery';out.mkdir(exist_ok=True);src=out/'VirtualBank_Stage13_Source'
    if src.exists():raise ValueError('OUTPUT_ALREADY_EXISTS_PRESERVE_BEFORE_NEW_FINALIZATION')
    src.mkdir()
    with zipfile.ZipFile(basezip) as z:
        for info in z.infolist():
            parts=PurePosixPath(info.filename).parts
            assert parts[0]=='VirtualBank_Stage12_Source' and '..' not in parts
            dest=src.joinpath(*parts[1:]);assert dest.resolve().is_relative_to(src.resolve())
            if info.is_dir():dest.mkdir(parents=True,exist_ok=True)
            else:dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(z.read(info))
    for n,h in sourcehashes.items():assert sha(src/'terraform'/n)==h
    scriptdir=src/'scripts/stage13';scriptdir.mkdir(parents=True)
    for f in HERE.iterdir():
        if f.is_file() and f.suffix in ('.py','.ps1','.mjs','.sql','.md','.json','.txt'):shutil.copyfile(f,scriptdir/f.name)
    assets=scriptdir/'cycle-assets';assets.mkdir()
    for f in (HERE/'cycle-assets').iterdir():
        if f.is_file() and f.suffix in ('.py','.mjs'):shutil.copyfile(f,assets/f.name)
    evidence=src/'evidence/T10';evidence.mkdir(parents=True)
    for f in (HERE/'results').iterdir():
        if f.is_file() and f.suffix=='.json':shutil.copyfile(f,evidence/f.name)
    isolated=evidence/'isolated-restore';isolated.mkdir()
    for f in (HERE/'results/t10-20261212t160506522570z').iterdir():
        if f.is_file() and f.suffix in ('.json','.jsonl'):shutil.copyfile(f,isolated/f.name)
    for name in ('restored-data-proof.json','restored-privilege-proof.json','replication-proof.json','ops-proof.json','recreated-backup-restore-proof.json','https-business-review.json'):
        shutil.copyfile(services/name,evidence/name)
    for n in vm:shutil.copyfile(services/(n+'-runtime-proof.json'),evidence/(n+'-runtime-proof.json'))
    shutil.copyfile(run/'timeline.jsonl',evidence/'timeline.jsonl')
    tz=dt.timezone(dt.timedelta(hours=9));timeline=['# T10 actual timeline (KST)','','| Time | Event | Node / phase |','|---|---|---|']
    timeline += ['|'+dt.datetime.fromisoformat(v['at_utc']).astimezone(tz).isoformat()+'|'+v['event']+'|'+str(v.get('node',v.get('phase','')))+'|' for v in events]
    (evidence/'timeline.md').write_text('\n'.join(timeline)+'\n','utf-8')
    origin=review['new_origin'];current_rows='\n'.join('|'+n+'|'+vm[n]['ip_address']+'|'+vm[n]['id']+'|' for n in ('edge1','app1','app2','db1','db2','ops1'))
    report=f'''# VirtualBank 13단계 복원·재생성 검증 완료 및 14단계 인계

**T10 복원 및 동일 Terraform 소스의 전체 삭제→재생성→서비스 검증 완료.** 상태 `STAGE13_RESTORE_RECREATE_COMPLETE_WITH_LIMITATIONS`.
추가 클라우드 실행 없이 사용자 VPN PowerShell 실행 자료·현재 로컬 state·보호된 복구 자료를 최종 감사했다. 완료는 2026-12-13 02:27:32 KST의 실제 서비스 검증을 근거로 한다. 최종 감사가 추가 장애 시험이나 재측정을 뜻하지 않는다.

## 핵심 실측

| 항목 | 결과 |
|---|---|
| 별도 격리 DB 복원 소요 | 19.062초 |
| 해당 백업 스냅샷 노후도 | 204.918437초(참조 DB 시각 기준) |
| 전체 계획 중단→최종 업무/정합성/접근 검증 | {duration:.6f}초 = 30분25.891초 |
| 최종 checkpoint 복원 | 이체40,840 / 원장81,680, 누락0, 행 fingerprint 일치 |
| 복구 후 업무 smoke | 신규 37가상원 이체1건, 같은 키 양앱 replay, 원장2행만 증가 |
| 최종 이체 / 원장 | 40,841 / 81,682 |
| 총 잔액 | 40,000,000,000가상원 유지 |
| 금융 정합성 | 6개 불변식 위반 모두0 |
| 새 인프라 | VM6 + 데이터 볼륨3, 기존 ID와 모두 다름 |
| Terraform | 원본6개 .tf 해시가 destroy/create/전달본에서 동일 |
| 재생성 후 HTTPS | 실제 업무25개 검사 PASS, CA 검증, 양앱 분산/멱등성 |
| 접근 차단 | VPN PC→App1/2:8443, DB1:5432, Ops1:6380 모두 차단 |
| DB 복제 | DB2 streaming/sync, FIRST 1 (db2), synchronous_commit=on |
| 새 백업 | 새 Ops1 암호화 백업·timer·경보·collector·dashboard 재구성, 새 백업 자체 격리 복원 PASS |
| Pilot | 별도2개 state 해시 불변, 삭제 범위 제외 |

19.062초는 백업 선택/PC 다운로드/인증 복호화/격리 DB 초기화/pg_restore/검증 소요이며 운영 서비스 장애 복구 RTO가 아니다. 전체 중단 시간은 plan·호스트키 검토 대기, Windows keyscan 호환성 진단, AI NameError 수정·재개를 포함한다. 자동 재해 페일오버나 무중단 재배포 성능으로 쓰지 않는다. 동결된 쓰기 checkpoint의 관찰 유실0건은 확인했지만, 지속 쓰기 시 RPO0초·유실 commit 시간은 미측정이다. 해당 시간값은 null을 유지한다.

## 실제 과정과 예외

1. 기존서비스의 Edge/App1/App2 쓰기를 정지하고 최신 백업을 PC에 보존·인증한 뒤 격리 복원과 checkpoint를 대조했다.
2. 소유 컨테이너를 정지하고 데이터 mount를 해제한 뒤 실제 full backend의 저장된 destroy plan을 적용했다. 관리 state가 비었음을 확인했다.
3. expunge=false인 원본소스를 유지하기 위해, Terraform state에서 제거된 기존6개 Destroyed VM ID에만 승인된 expunge API를 후속 실행했다. 새 인프라는 모두 Terraform으로 생성했다. 이 수동 API 회수 예외/이유를 최종 리포트에 숨기지 않는다.
4. 실제 quota 반환을 확인한 뒤 예상 quota 리허설 대신 실제 create-only plan을 사용자 검토·승인 후 적용했다.
5. 새 VM6/볼륨3/API IP/태그/호스트키를 확인했다. Windows OpenSSH9.5p2 keyscan이 sntrup KEX를 처리하지 못해, 인증방법을 끈 기존 ssh.exe+Curve25519로 검토용 키를 수집했다. 사용자 `restore -Approval`이 해당 키 파일의 신뢰 승인이었다. 콘솔 독립 대조를 실제 관찰한 것으로 쓰지 않는다.
6. 고정 이미지와 기존 CA/인증자료/합성 fixture를 보존하고 새 IP SAN과 역할별 네트워크 설정을 생성했다. 새 볼륨만 검증·초기화했다. seed는 호출하지 않고 최종 백업을 빈 새 DB schema에 복원했다.
7. --no-acl 복원이 권한 복구를 대신하지 않으므로 최소 권한 runtime과 boolean SECURITY DEFINER helper의 vb_owner 소유·고정 pg_catalog 경로·PUBLIC execute 회수·runtime execute를 실제 SQL로 검증했다. runtime의 superuser/bypassRLS/광범위 통계 권한은 false다.
8. DB2 동기복제, 앱 require_sync, Ops 백업/복원/경보/대시보드를 복구하고 Edge를 기동해 업무25개와 최종 거래/접근 차단을 확인했다.

## 실제 관찰된 AI 오류와 처리

- 최초 격리 복원의 pg_isready 단독 판정은 임시 initdb 서버를 ready로 오인했다. controller ready가 실제 init complete보다 앞선 로그를 확인했다. PID1 postgres+SQL 응답 확인 후 복원이 성공했다. 최초 stderr는 누락돼 정확한 pg_restore 오류 전체를 단정하지 않는다.
- 함수 분리 후 setup의 identities 변수를 재로딩하지 않아 실제 NameError가 발생했다. 6VM 실제 bootstrap 읽기 검사 뒤 원격 설치 인자 평가 전에 멈췄다. 동결 원본은 보존하고 한 줄 재로딩만 추가한 별도 helper와 제한적 재개 wrapper로 성공했다. 수정 helper SHA256: {resumed['patch_sha256']}.
- NameError 회귀 시험의 경로를 잘못 지정해 기존 로컬 bootstrap 진단6개를 mock 출력으로 덮어썼다. mock 파일은 private 경로에 격리하고 실제 증거로 사용하지 않았다. 재개 시 6대를 실제로 다시 조회해 새 proof를 작성했고 최종 감사는 node/role/checks가 있는 새 proof6개만 사용했다. 서버/백업 데이터 변경은 없었다.
- 추가 로컬 Windows PostgreSQL 통합 시험은 initdb180초 timeout으로 서버 기동 전에 막혔다. 성공 시험으로 세지 않았다. 실제 새 DB 복원/권한 SQL 검증·금융 검증이 이후 사용자 클라우드 실행에서 통과했다.

실패/수정/재개의 원자료를 보존한다. 성공한 것처럼 과거 실패 JSON이나 레거시 도구의 고정 stage/full_deployment_complete=false 필드를 수정하지 않는다. 이 문서와 Stage13 최종 검사 영수증이 최신 감사 결론이며, Cycle-Service-Review의 final_audit_pending=true는 감사 이전의 원본 관측 기록이다.

## 현재 접속과 관리 경로 — 가장 중요

현재 서비스 URL: **{origin}** (기존 Lab CA 사용, VPN 내부). 과거 URL https://192.0.2.9 은 현재 DB2 IP이므로 웹서비스 주소로 재사용하지 않는다.

| 역할 | 현재 IP | 신규 VM ID |
|---|---|---|
{current_rows}

현재 full Terraform state는 D:/College/Uni.3-2/[Infra]_Final_Task/local-private/T04/state/full/terraform.tfstate로 사용자 실행이 갱신했다. D: 소스는 수정하지 않았다. 최신 재생성 관리자료는 `{run.as_posix()}`의 context.json, new-inventory.json, new-known-hosts, services/deployment.json, services/pki 및 고정 이미지/암호화 백업이다. 실제 비밀 값·state·plan·키·dump는 전달 ZIP에서 제외했다.

기존 D:의 local-private/T05/services-a832d26f5cb0/deployment.json과 full-known-hosts는 원본 배포의 과거 기록이며 자동 갱신하지 않았다. 기존 8~13단계 실행기의 고정 origin/old manifest 경로를 그대로 다시 사용하지 않는다. 다음 AI는 반드시 최신 cycle manifest와 새 known-hosts를 기준으로 접속한다. 같은 deployment_id를 guest 경로 호환용으로 유지했지만 새 인프라 증거는 새로운 VM ID와 신규 plan SHA다.

## 14단계 입력·남은 작업

누적 ZIP은 12단계 소스/증거와 이번 T10 코드·실측을 포함한다. 13단계 복원·재생성 실행은 완료로 인계하되, 시간/방법 한계를 유지한다. 이후 T11: 비용·성장/위험 분석, 최종 REPORT.md/PDF 일치, 아키텍처/요청·배포·대응 도식, S1/S2 포스트모템 정리, 실제 AI 오류 기록, THIRD_PARTY 라이선스, 전체 제출 시크릿·마스킹 감사, 제출 ZIP 재검사가 남는다. 학번/이름은 사용자 확인 후 사용한다. 공개 Git 업로드는 별도 사용자 지시 없이는 하지 않는다.

이번 ZIP은 **단계 인계용**이며 최종 LMS 제출본이 아니다. 최종 보고서 PDF/REPORT.md를 완성한 것으로 표시하지 않는다. 실제 비밀/키/fixture/복구 자료는 보호된 기존 PC 경로를 유지한다. ZIP만으로 CloudStack 인증과 운영 권한이 복구되지는 않는다. 운영 종료 정리는 증거/필요 백업 보존 후 별도 검토·승인 대상으로 남긴다.

## 증거와 검증 범위

evidence/T10: standalone19.062초 복원, final frozen backup, destroy/create review, 회수 capability 및 신규host 검토, 실제 event/minute timeline, 6VM runtime proof, 새 DB/권한/복제, 새 백업 격리복원, HTTPS 업무25개 proof, 재개 결과. 실제 plan/state/원문 private 로그/키/암호화 backup/fixture 비밀번호는 포함하지 않는다.

최종 패키지는 CRC·원본파일 byte 대조, 제외 경로·private key 블록·알려진 앱/fixture 비밀 값 검사를 수행한다. 이는 모든 API키/미지 시크릿과 전체 라이선스 감사를 완료했다는 뜻이 아니며 최종 제출 감사는14단계에서 계속한다.
'''
    handoff=out/'VirtualBank_Stage13_Completion_and_Stage14_Handoff_20261213.md';handoff.write_text(report,'utf-8')
    (src/'docs/stage13-handoff.md').write_text(report,'utf-8')
    status=src/'docs/task-status.md';previous=status.read_text('utf-8') if status.is_file() else ''
    status.write_text('# 최신 상태 — 13단계 T10 완료 / T11 14단계 대기\n\nT10 STAGE13_RESTORE_RECREATE_COMPLETE_WITH_LIMITATIONS. 동일6개 Terraform 소스 full destroy→실제 quota 반환→create→새6VM/3볼륨→데이터/복제/백업/HTTPS 검증 완료.\n별도복원19.062초, 계획중단1825.891347초(사람 검토/오류수정 포함), checkpoint 누락0. 지속쓰기 RPO시간/자동DR RTO 미측정.\n현재URL '+origin+'; 구주소192.0.2.9은DB2다. 새 cycle manifest/known-hosts를 사용한다. 상세 docs/stage13-handoff.md.\n14단계 비용/최종REPORT.md·PDF/제출감사 남음.\n\n## 이전 상태 원문\n\n'+previous,'utf-8')
    with (src/'ai-log.md').open('a',encoding='utf-8') as f:f.write('\n\n# T10 실제 검증/오류 기록\n\n'+report[report.index('## 실제 관찰된 AI 오류'):report.index('## 현재 접속')])
    checks={'stage':'T10','status':'STAGE13_RESTORE_RECREATE_COMPLETE_WITH_LIMITATIONS','stage13_complete':True,'audit_status':'PASS_RECORDED_SCOPE','isolated_restore_seconds':19.062,'isolated_snapshot_age_seconds':204.918437,'planned_maintenance_seconds':duration,'continuous_write_rpo_seconds':None,'automated_disaster_service_rto_seconds':None,'checkpoint_missing_transfers':0,'checkpoint_transfers':40840,'final_transfers':40841,'final_ledger_entries':81682,'final_financial_violations':0,'total_balance':'40000000000','new_vms':6,'new_data_disks':3,'old_new_ids_disjoint':True,'terraform_sources_same':sourcehashes,'pilot_state_hashes_unchanged':True,'runtime_proofs_actual':6,'https_checks':25,'tls_ca_verified':True,'both_apps':True,'internal_ports_denied':True,'replication':'DB2_STREAMING_SYNC','restored_helper_minimum_privilege':'PASS','new_backup_isolated_restore':'PASS','latest_origin':origin,'host_key_console_comparison':'NOT_OBSERVED_USER_APPROVED_CAPTURED_KEY_FILE','post_success_cloud_actions_by_this_finalization':False,'D_source_changes':False,'D_state_updates':'USER_TERRAFORM_DESTROY_CREATE','stage14':'TODO','final_lms_submission':False,'legacy_raw_evidence_preserved':True}
    save(evidence/'Stage13-Audit-Result.json',checks)
    forbidden_dirs={'.terraform','.git','node_modules','local-private','__pycache__'}
    known=[]
    private=root/'local-private/T05/services-a832d26f5cb0'
    for name in ('owner-password','runtime-password','operations-token','signing-key'):
        b=(private/name).read_bytes().strip()
        if len(b)>=12:known.append(b)
    for u in load(private/'fixture.json').get('users',[]):
        if len(u.get('password',''))>=12:known.append(u['password'].encode())
    for folder in (Path('C:/workspace/virtualbank-stage9-20261212/local-private/T06-ops'),Path('C:/workspace/virtualbank-stage9-20261212/local-private/T06-replication')):
        for f in folder.glob('*password'):
            b=f.read_bytes().strip()
            if len(b)>=12:known.append(b)
    files=[f for f in src.rglob('*') if f.is_file()]
    violations=[]
    for f in files:
        rel=f.relative_to(src);b=f.read_bytes()
        bad=bool(set(rel.parts)&forbidden_dirs) or any(x in f.name for x in ('.tfstate','.tfplan')) or f.name=='.env' or f.suffix.lower() in ('.pem','.key','.vbk','.dump','.pfx','.p12')
        bad=bad or bool(re.search(rb'(?m)^-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----',b)) or any(v in b for v in known)
        if bad:violations.append(str(rel))
    if violations:save(out/'Packaging-Blocked-Paths.json',{'paths':violations});raise ValueError('PACKAGING_SECRET_OR_PATH_SCAN_FAILED')
    manifest={'stage':'T10','status':checks['status'],'input_stage12_sha256':sha(basezip),'files':{f.relative_to(src).as_posix():sha(f) for f in files},'scan':'Excluded paths/private key block starts/known app+fixture+replication+backup role secrets; not complete unknown/API secrets/license audit'}
    save(src/'stage13-manifest.json',manifest)
    archive=out/'VirtualBank_Stage13_Completed_20261213.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for f in sorted(src.rglob('*')):
            if f.is_file():z.write(f,'VirtualBank_Stage13_Source/'+f.relative_to(src).as_posix())
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        for f in src.rglob('*'):
            if f.is_file():assert z.read('VirtualBank_Stage13_Source/'+f.relative_to(src).as_posix())==f.read_bytes()
        count=len(z.namelist())
    checks.update(archive_bytes=archive.stat().st_size,archive_sha256=sha(archive),file_count=count,archive_crc_and_source_byte_comparison='PASS',excluded_paths_private_key_known_secrets='PASS',scan_limit=manifest['scan'])
    receipt=out/'Stage13_Completion_Checks_20261213.json';save(receipt,checks)
    print(json.dumps({'status':checks['status'],'files':[str(archive),str(handoff),str(receipt)],'file_count':count,'archive_bytes':archive.stat().st_size,'archive_sha256':sha(archive)}))
if __name__=='__main__':main()
