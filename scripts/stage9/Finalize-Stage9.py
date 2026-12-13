"""Package public stage8+stage9 source and actual safe evidence. Never include private runtime state."""
from pathlib import Path,PurePosixPath
import datetime as dt
import hashlib
import json
import shutil
import zipfile

HERE=Path(__file__).resolve().parent
OUT=HERE/'completed-final'
TREE=OUT/'VirtualBank_Stage9_Source'
BASE=Path('C:/workspace/stage8-handoff/VirtualBank_Stage8_Completed_20261212.zip')
def read(p):return json.loads(Path(p).read_text('utf-8-sig'))
def write(p,text):
    p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text,encoding='utf-8')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

r=read(HERE/'results/Stage9-Ops-Execution-Review.json');repair=read(HERE/'results/Stage9-Ops-Repair-Execution-Review.json')
assert r['status']=='STAGE9_COMPLETE'
events={e['phase']:e['result'] for e in r['events']}
assert all(e['status']=='PASS' for e in r['events'])
assert r['https_business']['status']=='PASS' and len(r['https_business']['checks'])==25
assert r['authenticated_decryption']['status']=='PASS'
assert all(events['evidence']['services'].values())
assert not events['evidence']['monitoring']['alerts']
for name in ['restore-verify','live-verify']:
    v=events[name]['invariants']
    assert v['total_balance']==v['total_opening']
    assert all(v[k]==0 for k in ['negative_accounts','unbalanced_transfers','bad_ledger_direction','balance_mismatch','missing_request','bad_request'])
assert all(sha(HERE/n)==h for n,h in r['source_sha256'].items())
assert repair['root_cause_confirmed'] and repair['status']=='REPAIR_COMPLETE_RESUMING_T06'
OUT.mkdir(exist_ok=True)
if TREE.exists():raise RuntimeError('Existing final tree is preserved; use a new delivery directory')
TREE.mkdir()
with zipfile.ZipFile(BASE) as z:
    for item in z.infolist():
        p=PurePosixPath(item.filename)
        if p.is_absolute() or '..' in p.parts:raise ValueError('Unsafe base archive')
        if not item.is_dir():
            target=TREE.joinpath(*p.parts);target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(z.read(item))

history=TREE/'docs/history/pre-stage9-final';history.mkdir(parents=True,exist_ok=True)
for name in ['README.md','docs/task-status.md']:
    p=TREE/name
    if p.exists():shutil.copyfile(p,history/p.name)
shutil.copyfile(HERE/'source-fix/app/src/transfers/service.ts',TREE/'app/src/transfers/service.ts')
scripts=TREE/'scripts/stage9';scripts.mkdir(parents=True)
public=[p for p in HERE.iterdir() if p.is_file() and p.suffix in ['.py','.ps1','.mjs']]
for p in public:shutil.copyfile(p,scripts/p.name)
sql=TREE/'config/solid/t06/003_sync_ready.sql';sql.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(HERE/'003_sync_ready.sql',sql)
evidence=TREE/'evidence/T06';evidence.mkdir(parents=True)
for name in ['Stage9-Preflight-Review.json','Stage9-Replication-Execution-Review.json','Stage9-Ops-Diagnosis-Review.json','Stage9-Ops-Repair-Execution-Review.json','Stage9-Ops-Execution-Review.json']:
    shutil.copyfile(HERE/'results'/name,evidence/name)
for p in HERE.glob('Stage9-*.md'):shutil.copyfile(p,TREE/'docs'/p.name)

completed=dt.datetime.fromisoformat(r['completed_at_utc']).astimezone(dt.timezone(dt.timedelta(hours=9))).isoformat()
handoff=f'''# VirtualBank 9단계 완료 및 10단계 인계

상태: **T06 / 9단계 DONE**, 사용자 PC 실제 결과 `STAGE9_COMPLETE` 확인.
완료 시각: {completed} (KST).

## 실제 검증

| 항목 | 결과 |
|---|---|
| db1→db2 | FIRST 1 (db2), synchronous_commit=on, streaming/sync, 확인 시 lag=0 bytes |
| 양쪽 앱 | require_sync=true / T06, write-ready200, metrics200 |
| 암호화 백업 | ops1에서 RSA-OAEP-SHA256/AES-256-GCM; snapshot 일치; 개인키는 PC만 보관 |
| 주기 작업 | backup15분·collect30초 timer active, 대시보드 loopback HTTP 정상 |
| 예약 시험 | 5초 systemd 예약으로 새 백업 실제 생성; 15분 전체 간격 장시간 관찰은 별도 |
| 샘플 복원 | network=none 별도 DB, 고객20/계좌40/이체204/원장408; snapshot 행수/총액 일치 |
| 샘플·운영 정합성 | 음수·불균형·원장 방향·잔액·요청 연결 위반 모두0, 총액40,000,000,000원 유지 |
| 경보 | 통제된 시험 조건 FIRING→RESOLVED 실제 기록; 서비스 장애 주입/외부 통지는 없음 |
| HTTPS 업무 | 25개 PASS; 로그인·계좌·가상37원 이체·중복방지·내역·로그아웃·양쪽 앱 |
| 운영 최종 데이터 | 고객20/계좌40/이체205/원장410; 복원 snapshot과1개 이체 차이는 이후 업무 smoke 결과 |
| 코드 시험 | 로컬36개 PASS; 운영 financial 전체 회귀 재실행으로 표현하지 않음 |

## 실제 배포 변경

서비스 URL https://192.0.2.9 (Solid Cloud VPN).
db1 192.0.2.11, db2 192.0.2.13, app1 192.0.2.14, app2 192.0.2.10, ops1 10.0.13.119.
새 VM/볼륨/Terraform apply 없이 기존 예약 데이터 디스크를 검증 후 사용했다.
현재 app1/app2 image ID: `{repair['image_patch']['new_image']}`.
기존 app 이미지에서 복제 검사 SQL 표현식만 바꾼 파생 이미지다. 이전 `fa79c25...`를 현재 앱 이미지로 재배포하지 않는다.
서비스·Compose는 기존 T05 디렉터리에 있으며 apps의 compose image만 변경됐다.
DB2: `/opt/virtualbank/t06/replication-v1/compose.json`.
Ops: `/opt/virtualbank/t06/ops-v1`, 데이터 `/srv/virtualbank/data/t06-ops`.

## 수정된 실제 AI 오류

앱 역할은 다른 역할의 복제 세션 통계를 읽지 못해 direct_sync=false였다. 같은 시각 owner는 sync=true였음을 실제 비교했다. 고정 search_path의 제한된 SECURITY DEFINER boolean 함수로 바꾸고 앱에 광범위 통계권한을 주지 않았다. 앱 전환 검증이 읽기 ready만 확인하던 문제도 write-ready 검증으로 보완했다. collector가 readiness HTTP 오류로 metrics까지 건너뛰던 관측 오류를 독립 수집으로 수정했다.

## 비공개 자료와 보존

기존 운영 프로젝트: `D:\\College\\Uni.3-2\\[Infra]_Final_Task`.
이번 실행·증거·도우미: `C:\\workspace\\virtualbank-stage9-20261212`.
백업 복호화 개인키: 위 도우미의 `local-private/T06-ops/keys/backup-decryption-private.pem`.
state·SSH키·CA키·인증·원시 로그·dump·암호화 백업·실제 payload는 제출 패키지에서 제외했다. 개인키를 분리 보존하지 못하면 백업을 복원할 수 없다.
D:의 소스/문서는 자동 병합하지 않았다. 이 누적본은 공개 sourcefix를 적용한 전달본이며 D: 전체 덮어쓰기용이 아니다. `config/solid/t06/003_sync_ready.sql`은 vb_runtime 생성 후 T06에서 실행하는 운영 migration이다.
현재 실환경의 compose, 이미지 manifest, 개인키는 사용자 PC와 VM에 보존돼 있다. 인계 ZIP만으로 기존 자원의 소유권/인증을 복원할 수 없다.

## 한계와 다음 10단계

정식 서비스 RPO/RTO·재생성은13단계, S1/S2는11/12단계다. 자동 DB승격·장애 도메인 독립성·재해복구를 검증했다고 주장하지 않는다. 백업은 schema virtualbank 논리 백업이며 전역 역할·TLS·전체 VM 백업이 아니다. 백업 전부 보존/디스크 경보 상태이며 장기 retention 삭제는 미구성이다. 대시보드는 HTTP endpoint 검증, 브라우저 캡처는 아직 없다.
10단계는 정상 부하·캐시 OFF/ON·RPS/TPS·p95·오류율·자원 사용량을 실제 측정한다. 현재 배포 데이터는20고객/40계좌이며 로컬 full seed10000고객과 혼동하지 않는다. 데이터 규모를 늘리려면 보호 백업·동기 복제 영향·대상 변경을 검토한 뒤 결정한다. 현재 metrics는 counter/sum이며 p95 histogram이 아니다. k6 원자료로 latency 백분위수를 측정하고 부하 요청과 모니터링 요청을 구분한다.
전체 VM OS CPU/RAM은 아직 수집하지 않고 앱 process/DB/ops 자원만 확인했다. 성능 시험 전 필요한 수집을 보완한다. Cloud quota는21:15KST 조회값이 마지막 알려진 값이며 새 자원 변경 전에 다시 조회한다. 이번 단계는 부하·장애·destroy/apply·Git 쓰기를 실행하지 않았다.

## 주요 증거

`evidence/T06/Stage9-Ops-Execution-Review.json`, `Stage9-Ops-Repair-Execution-Review.json`, `Stage9-Replication-Execution-Review.json`.
각 파일은 사용자 PC에서 실제 생성된 안전 JSON을 복사했다. 생성한 타임라인은 이 JSON의 실제 UTC 시각을 변환한 것이며 새로운 실측을 합성하지 않았다.
'''
name='VirtualBank_Stage9_Completion_and_Stage10_Handoff_20261212.md'
write(OUT/name,handoff);write(TREE/'docs/stage9-handoff.md',handoff)
write(TREE/'docs/task-status.md',f'''# 최신 상태 — 9단계 완료

T00~T05 기존 완료 유지. **T06 DONE — {completed}**.
T07~T11 TODO. 10단계(T07) 정상 성능·캐시 측정은 미시작.

실제 근거: evidence/T06/Stage9-Ops-Execution-Review.json (STAGE9_COMPLETE), 복제·복구 실행 JSON.
정합성 위반0, HTTPS25 PASS, 백업/복원/경보/대시보드 확인. 상세 docs/stage9-handoff.md.
공개 누적 코드만 갱신, D: 자동 동기화/덮어쓰기·Git 쓰기 없음. commit 없음.
실제 배포는 파생 app image ID와 boolean DB함수를 사용한다. SQL은 T06 운영 단계에서 적용.
15분 장기 주기 관찰/전VM 자원/p95 측정/정식RPO-RTO/독립DR/자동승격은 별도 미완료.
''')
write(TREE/'README.md','''# VirtualBank — 9단계 완료 인계

Solid Cloud 기반 가상 인터넷뱅킹 과제. **T06/9단계 완료**, 다음은 T07/10단계 정상 성능·캐시 측정이다.

핵심 검증: DB 동기 복제, 암호화 백업·키 분리, 격리 샘플 복원, 내부 대시보드·경보, HTTPS25개 PASS, 거래/원장 정합성 위반0.

- 현재 상태·제약·다음 행동: [9단계 인계](docs/stage9-handoff.md)
- 실행 증거: evidence/T06/
- T06 운영 helper SQL: config/solid/t06/003_sync_ready.sql (runtime 역할 생성 후 적용)
- 공개 실행/복구 코드: scripts/stage9/
- 이 ZIP은 운영 프로젝트 덮어쓰기/기존 apply 재실행용이 아니다. 비공개 state/키/인증/백업은 없다.

기존 README와 상태 문서는 docs/history/pre-stage9-final에 보존했다. 과거 완료 단계의 설명은 최신 완료 판단에 사용하지 않는다. 서비스 재생성·부하·S1/S2·정식RPO/RTO·최종 리포트/LMS ZIP은 아직 후속 단계다.
''')
with (TREE/'AGENTS.md').open('a',encoding='utf-8') as f:f.write('\n\n### 최신 인계 — T06/9단계 DONE\n\n'+handoff.split('## 실제 검증')[0]+'\n최신 상태는 docs/stage9-handoff.md와 docs/task-status.md 및 evidence/T06를 따른다. 과거 T02/T04 범위 메모보다 최신 사용자 작업 지시를 우선한다. 다음10단계는 별도 지시 후 진행한다.\n')
with (TREE/'ai-log.md').open('a',encoding='utf-8') as f:f.write('\n\n## 2026-12-12 T06 실제 오류·수정·검증\n\n'+handoff.split('## 수정된 실제 AI 오류')[1].split('## 비공개')[0]+'\n맡긴 범위: 복제·백업·복원·관측. 사전 명세: 데이터/키 보존, 사람 변경 검토, 동기 내구성 유지, 격리 복원. 검증:36 로컬시험, 사용자 실제 복제/스케줄/경보/복원/HTTPS25/정합성 JSON. commit 없음.\n')
with (TREE/'THIRD_PARTY.md').open('a',encoding='utf-8') as f:f.write('''

## 9단계 실환경 확인

| 구성 | 실제 확인 버전 | 라이선스/출처 |
|---|---|---|
| PostgreSQL | 18.7 / 고정 Docker image ID | PostgreSQL License, https://www.postgresql.org/about/licence/ |
| docker.io (ops1) | 29.1.3-0ubuntu3~24.04.2 | Apache-2.0 등 배포판 구성별 고지, https://github.com/moby/moby |
| docker-compose-v2 (ops1) | 2.40.3+ds1-0ubuntu1~24.04.1 | Apache-2.0, https://github.com/docker/compose |
| python3-cryptography (ops1) | 41.0.7-4ubuntu0.1 | Apache-2.0 OR BSD-3-Clause, https://github.com/pyca/cryptography |
| Python 표준 라이브러리 | Ubuntu 제공 Python3, 정확 patch 미수집 | PSF License, https://docs.python.org/3/license.html |

패키지 버전은 ops1 install 실제 JSON에 근거한다. 파생 앱은 기존 Node 앱 image에 단일 SQL probe 수정만 반영했고 의존성을 새로 설치하지 않았다. VM/도구/이미지 바이너리는 이 ZIP에 포함하지 않는다. 자체 대시보드 HTML/JS 및 운영 코드를 작성했다. 전체 OS 구성물 CVE/NOTICE 감사 완료를 주장하지 않는다.
''')

manifest={p.relative_to(TREE).as_posix():sha(p) for p in sorted(TREE.rglob('*')) if p.is_file()}
write(TREE/'stage9-manifest.json',json.dumps(manifest,indent=2))
forbidden=[];markers=[]
for p in TREE.rglob('*'):
    if not p.is_file():continue
    rel=p.relative_to(TREE).as_posix()
    if any(part in ['local-private','node_modules','.terraform','.git','__pycache__'] for part in p.relative_to(TREE).parts) or p.suffix in ['.vbk','.dump','.pem','.key','.pyc'] or '.tfstate' in p.name:forbidden.append(rel)
    data=p.read_bytes()
    if (b'-----BEGIN '+b'PRIVATE KEY-----') in data or (b'-----BEGIN '+b'RSA PRIVATE KEY-----') in data:markers.append(rel)
assert not forbidden and not markers,(forbidden,markers)
# Compare known actual private values without ever printing their content.
private=HERE/'local-private/T06-ops'
known=[]
for p in [private/'vb_backup-password',private/'vb_monitor-password',private/'keys/backup-decryption-private.pem',HERE/'local-private/T06-replication/replication-password']:
    if p.exists():known.append(p.read_bytes().strip())
oldprivate=Path('D:/College/Uni.3-2/[Infra]_Final_Task/local-private/T05/services-a832d26f5cb0')
for name in ['owner-password','runtime-password','operations-token','signing-key']:
    p=oldprivate/name
    if p.exists():known.append(p.read_bytes().strip())
hits=[]
for p in TREE.rglob('*'):
    if p.is_file() and any(v and v in p.read_bytes() for v in known):hits.append(p.relative_to(TREE).as_posix())
assert not hits,hits
archive=OUT/'VirtualBank_Stage9_Completed_20261212.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
    for p in sorted(TREE.rglob('*')):
        if p.is_file():z.write(p,p.relative_to(TREE).as_posix())
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    for p in TREE.rglob('*'):
        if p.is_file():assert z.read(p.relative_to(TREE).as_posix())==p.read_bytes()
checks={'stage':'T06','runtime_status':r['status'],'completed_at_utc':r['completed_at_utc'],
    'https_business_checks':25,'local_tests_passed':36,'sample_restore':'PASS','live_invariants':'PASS',
    'replication':'streaming/sync; observed lag0','backup_encryption_and_authenticated_decryption':'PASS',
    'controlled_alert':'FIRING then RESOLVED; no actual service fault',
    'periodic_backup':'15min configured/active; 5s scheduled smoke observed','formal_RPO_RTO':'NOT_MEASURED',
    'source_matches_runtime_evidence':True,'archive_bytes':archive.stat().st_size,'archive_sha256':sha(archive),
    'file_count':len(manifest)+1,'archive_reopen_and_byte_verification':'PASS','excluded_private_paths':'PASS',
    'private_key_marker_scan':'PASS','known_T06_secret_value_scan':'PASS',
    'scan_limit':'Targeted path/marker/known-value checks, not a complete secrets or license audit.',
    'D_project_changes_this_finalization':False,'new_cloud_execution_this_finalization':False}
write(OUT/'Stage9_Completion_Checks_20261212.json',json.dumps(checks,indent=2))
print(json.dumps(checks))
