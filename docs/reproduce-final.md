# 최종 제출본 재현 안내

작성일: 2026-12-13 KST. 이 문서는 로컬 기능 재현, Solid 신규 환경 준비, 기존 환경 복구를 한 곳에서 안내한다. 이번 보완에서 새 클라우드 배포를 수행한 것은 아니다. 기존 실제 재생성은 evidence/T10의 DESTROY_COMPLETE → CREATE_COMPLETE → RECREATED_SERVICE_VALIDATED 기록을 참조한다.

## 1. 시작과 실행 경계

새 빈 작업폴더에 ZIP을 풀고 README와 docs/REPORT.md, docs/task-status.md를 읽는다. 운영 중인 D: 프로젝트나 기존 state/CA/백업을 이 제출본으로 덮어쓰지 않는다. 과거 단계 스크립트의 고정 IP와 날짜 디렉터리는 당시 실행 기록이다. 제출본 문서용 IP는 실제 접속 주소가 아니다.

필요 도구: Node/npm(package.json의 버전 범위 및 lockfile), Python3.12, Docker/Compose, Terraform1.16.2/CloudStack Provider0.5.0. 계획 준비 Python은 PyYAML/python-hcl2를, Checkov 환경은 Checkov3.4.14를 구분해 준비한다. PDF 재생성은 ReportLab/pypdf 및 Windows 맑은 고딕이 필요하다. 정확한 당시 도구 버전은 THIRD_PARTY.md와 versions.lock.md를 확인한다.

## 2. 로컬 기능 재현

같은 이름의 Compose 프로젝트/볼륨이 없는 전용 작업폴더에서만 수행한다. 다음은 로컬 합성 데이터 환경이며 Solid 배포를 대신하지 않는다.

```powershell
npm ci
npm run typecheck
npm run build
python scripts/prepare-compose.py
docker compose -f compose.local.yaml up -d --build
node scripts/verify-compose.mjs
```

prepare-compose.py는 새 local-private/compose에 임의 비밀·CA·로컬 설정을 만든다. 이미 폴더가 있으면 중단하므로 재실행 전에 원인과 기존 자료를 확인한다. 결과와 종료/볼륨 정리는 docs/stage5-docker.md를 따른다. 실제 비밀과 생성 파일은 제출하지 않는다. 위 명령은 안내이며 이번 보완에서 Docker를 새로 실행하지 않았다.

## 3. 오프라인 정적 검사

```powershell
terraform -chdir=terraform init -backend=false
terraform -chdir=terraform fmt -check -recursive
terraform -chdir=terraform validate -no-color
python -m unittest discover -s tests/infra -p 'test_*.py'
python security/scan_secrets.py --root .
```

init는 Provider 다운로드/캐시가 필요하며 실제 보호된 backend/state로 연결하지 않는다. 이미 설치된 Provider를 별도 TF_DATA_DIR에 복사한 경우 init 없이 해당 캐시로 validate할 수 있다. Checkov는 Python 환경을 구분하여 실행한다.

```powershell
python -m checkov.main --framework terraform --external-checks-dir security/checkov --skip-download --compact -o cli -d terraform --var-file tests/infra/static-inputs.fixture.hcl
python -m checkov.main --framework terraform --external-checks-dir security/checkov --skip-download --compact -o cli -d tests/infra/checkov-negative
python -m checkov.main --framework terraform --external-checks-dir security/checkov --skip-download --compact -o cli -d tests/infra/checkov-host-negative
```

첫 명령은 exit0/4 checks, 뒤 두 명령은 의도적 위반을 각각2개 검출하는 exit1이 예상 결과다. 적용 규칙0을 통과로 세지 않는다. CloudStack 리소스의 모든 위험을 기본 검사로 전수 점검했다는 의미는 아니다. 조치/미조치는 security/stage67-findings.md에 있다.

## 4. Solid 신규 환경: 입력을 새로 준비하는 순서

1. VPN, 계정 소유권, 콘솔 복구, 현재 quota/역할별 offering, template/UserData 정책, Shared Network/SG 미지원 여부를 읽기 확인한다. 과거 수치·ID를 현재 확인값으로 재사용하지 않는다.
2. 인증은 기존 보호된 프로세스 환경으로 주입한다. API 키를 명령행 인자·보고서·실제 tfvars에 적지 않는다. Read-SolidInputs.ps1/Get-SolidInventory.py의 읽기 범위와 출력 보호를 먼저 검토한다.
3. config/solid/full-inputs.example.json은 Terraform용 구조 예시다. local-private/T04 아래에 별도 actual-full.tfvars.json으로 복사한 뒤 검증한 값만 채운다. REPLACE/null/false는 계획 차단용이며 통과를 위해 임의 true로 만들지 않는다. 기존 terraform.tfvars.example은 pilot 기본 예시로 유지했다.
4. 관리용 SSH 키를 준비하고 비밀키는 보호 경로에 둔다. 공개키는 cloud-init/bootstrap authorized_keys에 주입한다. 현재 Terraform은 CloudStack keypair 등록/attachment를 사용하지 않으며 ssh_keypair_name은 미사용 레거시 입력이다. CloudStack 키 등록은 실제 지원·필요 경로를 확인한 경우에만 별도로 판단한다. 서버 콘솔/승인된 신뢰 경로로 host key를 확인하여 새 known-hosts를 만든다. StrictHostKeyChecking을 끄지 않는다.
5. bootstrap 전략을 정한다. scripts/Prepare-SolidPilot.py는 선택 템플릿/UserData ID를 상수로 확인한다. 새 환경이 다르면 소스의 TEMPLATE/USERDATA 계약을 검토·갱신해야 하며 기존 값이 범용 자동탐색이라고 가정하지 않는다.
6. standalone full은 실제 pilot runtime evidence가 필요하다. 새 pilot을 먼저 부팅해 cloud-init·키로그인·방화벽·root/경로를 관찰한다. 이를 새 VM 전체의 runtime 성공으로 대체하지 않는다.

scripts/Plan-Solid.ps1의 실제 인자 예시는 다음과 같다. 실제 입력과 보호된 공개키 경로, PyYAML/python-hcl2 환경을 먼저 준비해야 한다.

```powershell
$actualVars = '.\local-private\T04\actual-full.tfvars.json'
$planPython = '.\local-private\T04\plan-python\Scripts\python.exe'
$publicKey = '.\local-private\keys\operator.pub'
$pilotProof = '.\local-private\T04\actual-pilot-runtime.json'
.\scripts\Plan-Solid.ps1 -VarFile $actualVars -Mode full -BootstrapStrategy standalone -Python $planPython -PublicKeyFile $publicKey -PilotRuntimeEvidence $pilotProof
```

Plan-Solid는 Prepare-SolidPilot.py를 호출해 local-private/T04/bootstrap/full-standalone에 merged-userdata.txt/bootstrap-receipt.json/bootstrap.auto.tfvars.json을 생성한다. init/plan/show와 정책검사까지 수행하고 자동 apply하지 않는다. state/full과 state/pilot은 분리된다. 생성된 실제 plan/JSON/UserData/키/state는 제출 제외다. 사람이 정확한 자원 수·주소/소유 대상·용량·삭제/교체 유무·백업/복구를 검토한 뒤 해당 계획을 적용한다.

## 5. VM 생성 후 서비스 준비·검증

Terraform의 node_addresses/node_ids는 sensitive 출력이다. 보호된 파일에서 읽어 새 inventory/manifest에 연결하고 전체를 대화나 캡처에 출력하지 않는다. 실제 VM6의 역할과 DNS/주소·이미지 ID·볼륨 장치를 확인한다.

| 준비물 | 생성·확인 방법과 주의 |
|---|---|
| 역할 inventory | config/solid/inventory.example.json 구조에 실제 주소/DNS/불변 이미지 ID를 보호 경로에서 채움 |
| 런타임 비밀 | config/solid/app-secrets.example.json 구조, 임의 owner/runtime/ops/signing 값 생성·권한 보호 |
| CA/노드 인증서 | 각 실제 DNS/SAN을 포함하도록 생성, CA 개인키와 복호화 개인키는 VM 배포/제출에서 제외 |
| DB/Ops data | 장치/UUID/소유권을 확인하고 기존 파일시스템만 prepare-data.sh로 마운트. 포맷 명령은 포함하지 않음 |
| 역할 bundle | render.py의 --inventory/--app-secrets/--output 사용. output 경로에는 local-private 구성요소가 필수 |

```powershell
python scripts/solid/render.py --inventory local-private/T05/inventory.json --app-secrets local-private/T05/app-secrets.json --output local-private/T05/bundles
```

render.py 성공은 RENDERED_NOT_DEPLOYED이며 DB2 복제는 T06_BLOCKED로 남는다. VM에 bundle와 필요한 최소 비밀을 배치하고 node/role/IP, 불변 이미지, 볼륨, host firewall 복구 timer를 검토한 뒤 deploy-role.sh가 실행하는 Compose를 시작한다. verify-role.sh는 역할 bundle 디렉터리와 앱/캐시 DNS 인자를 받는다. 이 절차는 원격 변경이므로 계획/소유 대상 검토가 선행된다.

기존 scripts/Deploy-Stage8Services.ps1 및 solid/Deploy-Stage8Services.py는 --project-root와 --infrastructure-run을 지원하지만 과거 run 디렉터리·state proof·키 이름 계약도 검사한다. 신규환경에서 그대로 범용배포기라고 실행하지 않는다. 새 infrastructure-run/proof/known-hosts를 명시적으로 연결하고 source의 guard를 검토해야 한다. T05는 동기복제 완료를 의미하지 않는다.

복제·Ops·백업은 scripts/stage9의 Prepare/Run/Verify 절차와 docs/stage9-handoff.md를 함께 읽는다. 마지막에는 db2 streaming/sync, runtime 최소권한, 직접 내부포트 차단, CA검증 HTTPS, 양앱 요청, 멱등 이체와 금융 불변식을 확인한다. 합성 테스트 이체는 쓰기이므로 새 업무검증 범위에 포함해 관리한다.

## 6. 기존 환경 복구·재생성

scripts/stage13/Stage13-Cycle-Runbook-20261213.md는 실제 수행한 기존 환경 복구 인계다. 원래 보호된 state·백업·복호화키·CA·manifest가 있어야 하며, 날짜/경로가 고정된 보조 스크립트를 새 환경에 그대로 실행하지 않는다. 이번 문서 정리만으로 새 재생성/복구 실측을 했다고 표시하지 않는다.

시작 전 확인: 소유 VM/볼륨·state해시·복구키·백업해시·격리복원·금융checkpoint·원본보존·복구 경로. 그 후 사람의 구체 plan 검토를 거쳐 삭제/재생성을 실행한다. T10 기존 증거는 삭제하지 않고 새 실행은 별도 타임라인/해시로 남긴다.

## 7. 최종 제출

REPORT.md/PDF 일치, 새 이미지·링크·검사 결과, manifest 파일수/해시, 제외 파일·비밀·라이선스를 새 ZIP을 다시 풀어 검사한다. 실제 비밀을 넣어 재현을 편하게 만드는 방식은 금지한다. 이번 보완 완료 범위는 docs/task-status.md 및 evidence/submission-review, 미실측 항목은 docs/follow-up-experiments.md에 구분했다.
