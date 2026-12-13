# AI 활용 기록 — T02 통합본

2026-12-11 KST. 아래 T00/T01 기록은 작성 당시 이력이다. 현재 T00/T01은 사용자 보고 기준 DONE, T02는 설계 완료이며 실제 배포·측정은 미수행이다. 과거 상태 문구를 최신 판정으로 재사용하지 않는다.

## 과거 C: T00 기록 보존

# AI 활용 기록

## 2026-12-11 KST / T00

- 사전 명세: 기존 가상 인터넷뱅킹·Solid Cloud 한정·가용성/보안 우선·S1/S2 유지. T00의 U01~U08, environment/ADR/deadline/quota 초안 작성.
- 사용자 역할 변경: 사용자가 Solid Cloud 설정을 직접 진행하기로 함. AI는 조사·코드·검증 절차·보고서 작성.
- 수행: 계획·안내서·실습·Provider 자료 열람, 비밀 없는 로컬 읽기 확인, 자원 산술 재검산, 상태·출처 구분, 보고서 및 인계 문서 작성.
- 검증: 원문 직접 열람, 로컬 명령의 실제 출력 기록, 미확인 null 유지, PDF 텍스트·렌더·마스킹·패키지 검사. 상세 결과는 evidence/T00 및 output/stage1-review 참조.
- 클라우드 자원 생성/삭제·실제 부하·장애 시험 없음.

### 실제 관찰된 AI 오류 1건

| ID | AI 오류 | 발견 근거 | 수정 | 재확인 |
|---|---|---|---|---|
| AI-T00-001 | rg가 설치되어 있다고 가정하고 첫 탐색 명령 실행 | PowerShell에서 rg 인식 불가, exit 1 | Get-ChildItem/Select-String로 전환 | AGENTS.md 및 계획서·파일 목록 조회 성공 |

### 오류와 구분한 실행 제약

- 브라우저 초기화 오류와 Windows 앱 제어 실행 환경 오류로 인증된 화면 미열람.
- 어댑터/라우트 조회 권한·환경 제약, HTTPS 읽기 실패로 PC VPN 및 서비스 장애를 단정하지 않음.
- 시스템 Python에 보고서 패키지가 없어 별도 경로 설치를 시도했으나 DNS 제약으로 실패. 기존 번들 런타임으로 생성.
- W3의 PC→VIP 그림과 격리망 라우팅 설명 불일치는 원문 검증 문제이며 AI 오류로 계수하지 않음.

실제 AI 오류 2건 요건은 아직 미충족이다. 이후 관찰된 별도 오류만 추가한다.


## 2026-12-11 / 사용자 화면·일정 후속 반영

- 사용자 확인: VPN 과거 성공 PASS 수용, quota·이미지·사양·네트워크 선택지 열람, 마감2026-12-13(일)23:59KST 확정. 계정·학번·리소스ID는 전사하지 않음.
- AI-T00-002 실제 오류: Override root disk size를 펼칠 수 있는 설정으로 단정하고 클릭·펼침을 안내했다. 사용자가 “그냥 글씨”라고 지적해 오류를 발견했다. 클릭 안내를 철회하고 현 화면의 변경 가능 여부는 미확인으로 정정했다. 재확인: 최신 절차서에서 해당 클릭·펼침 요구를 제거함. 실제 디스크 변경 성공은 주장하지 않음.
- 앞 절의 “AI 오류1건/2건 미충족”은 최초 작성 시점 상태다. 현재는 위 실제 사용자 지적으로 관찰된 오류를 포함해 2건을 기록했다. 코드·배포의 정확성을 뜻하지 않으며 최종 보고서에서는 각 오류의 범위와 검증 근거를 설명한다.
- 화면을 바탕으로 Primary120GiB·볼륨8이 기존 제안과 맞지 않음을 확인. 실제 증설·배포·테스트는 수행하지 않음.

## 2026-12-11 / T00 증설 전 준비 한정

- 사전 명세: T00의 자원 산정·축소안·지원 조사·문의문·조회용 코드·직접실행 안내·상태 문서만 수행. 앱/DB/Compose와 실제 배포는 제외.
- 수행: 역할별7개 구성 산술, DB 데이터 볼륨 분리 시 수량 보정, 공식 Provider0.5.0 문서/소스·CloudStack 서명 문서 확인, 문의문에 실제 quota 기입, 읽기10종 allowlist와 data-only Provider probe, 사용자 순서와 U01~U08 상태 작성.
- 검증: 자원/문서 일치·data-only·allowlist·더미 서명·Python구문·fmt 등9개 오프라인 검사 PASS, PowerShell2개 구문 PASS. Provider init은 실제 Registry DNS 오류로 차단, validate는 Provider 부재로 차단. 사용자 API 키를 받거나 값 출력하지 않음. 클라우드 변경 없음.
- AI-T00-003 실제 오류: 사용자의 '1단계에서 최대한'을 후속 구현까지 확장해 앱/DB/Compose 초안을 작성했다. 사용자가 '아니1단계 최대한하라고'라고 범위를 정정해 발견했다. 후속 작업을 중단하고 해당 초안을 output/deferred-implementation으로 분리했다. 최신 작업 상태에 후속 단계 완료로 기록하지 않았으며, T00 전달본 allowlist에서 제외해 검증한다.
- 조회 도구 검토 중 잘못된 응답 구조를 성공으로 해석할 수 있는 경로를 발견해 기대 response key/형식 검사를 추가하고 단계1용 초기화 스크립트 이름을 수정했다. 실제 API 성공으로 주장하지 않음.
- 최종 확인: evidence/T00/pre-expansion/verification.json. 남은 사용자 작업: 문의 전송·VPN/로컬 인증·읽기 조회·비밀 없는 결과 전달. G0는 NOT_PASSED 유지.


## 최신 D: T01 기록 보존

# AI 활용 기록

## 2026-12-11 / T01 개발 환경 준비

- 사전 명세: 사용자는 첨부 절차 7번까지 완료했다고 전달하고, 8번부터 기존에 적절히 완료된 항목은 유지하고 잘못되거나 누락된 항목만 보완하도록 요청했다.
- 범위: 예시 파일 검토, 도구 버전 기록, 환경·상태 문서 보완, Git 초기화 및 제외 규칙 검증.
- 유지: `.env.example`, `terraform/terraform.tfvars.example`, `.gitignore`, `.dockerignore`, 기존 가상환경 및 의존성 잠금 파일.
- 변경: `versions.lock.md`에 실제 출력 기록. 누락된 `docs/environment.md`, `docs/task-status.md`, `ai-log.md` 생성. README 문서 링크 정리.
- 검증: 도구 버전, Docker Server 연결, hello-world 성공, k6 실행, 가상환경 Python을 통한 Checkov 3.4.14 실행 확인.
- Git: main 브랜치 초기화, 비공개 경로 6개 제외 및 예시 파일 2개 포함 확인. 스테이징·커밋·업로드 미수행.
- 결과: 첨부 절차 8~10번 완료. T01은 요청된 IN_PROGRESS 유지. 기존 실행 계획·T00 기록은 현재 프로젝트에서 찾지 못하여 미확인으로 기록했다.
- 한계: Checkov 실행 파일 형식이 첨부 절차와 달라 동작하는 명령을 환경 문서에 기록했다. 인프라 배포 및 성능·장애 시험은 수행하지 않았다.


## 2026-12-11 / T02 설계 확정

- 사전 명세: 사용자3단계 지시와 T00/T01 완료 보고서를 기준으로 요구·API·DB·아키텍처·망·워크플로우·SLO/실험·비용을 작성. Solid만, 가용성/보안 우선, S1/S2 유지. 앱 구현/설치/cloud변경/Git쓰기 제외.
- 입력: 최신 D: versions.lock·README·환경/상태·ai-log·제외 규칙 및 지정 구현 폴더의 비밀 없는 파일 목록 직접 읽기. 실제 인증 값·private/state/plan·원본로그를 열람하지 않음.
- 근거 처리: 최신 T00 보고서가 과거 T01의 T00미확인/구quota를 갱신. T00/T01을 DONE 유지. G0 실제 경로는 T04/T05 검증으로 분리.
- 설계: Edge1/App2/DB2/Ops1 기본, App3 성장, DB 동기복제·수동승격, key범위/순서잠금/원장·미확정응답, 금융cache 제외, 정상/장애/복원 시험·분모 정의.
- 검토 중 보완: 금액 예시의 UUID 형식을 정상 계약에 맞췄고, key 선점의 미완성 행이 commit되지 않도록 지연 commit 검사 계약을 명시했다. 도식 수를 실제5개로 정정하고 기능검증 ID 연결을 보완했다.
- 검증: scripts/Review-Stage3.py로 문서/링크·6개 자원산술·한도/예비량·도식원본일치·기능추적을 검사. 실제 결과와 실행 시각은 evidence/T02/design-review.json. ZIP은 allowlist로 생성·다시 풀어 바이트 비교/제외파일 확인, package-review.json에 기록.
- 범위 한계: Mermaid 실제 렌더링·기능/보안분석·HA/성능/복구·Provider/API 재실행 없음. 외부 Provider 문서 일부는 접근 오류로 본문 미확보, 이번 신규 지원 확정 근거로 사용하지 않음.
- 보존: 기존 실제 관찰 AI-T00-001~003 오류 기록을 유지. 이번에 관찰되지 않은 오류/실험 결과를 채우지 않음.
- 실제 작업본: D:는 읽기만 했으며 수정하지 않음. 현재 C:와 전달 ZIP에서 설계·병합본 제공. Git staging/commit/upload 없음.


## 2026-12-11 / T03 전반 — 핵심 API·DB

- 사전 명세: 사용자 4단계 지시, D: 기존 파일과3단계 설계 비교·병합, 최신 버전 확인, API/DB/seed/정합성만 수행. 웹·클라우드·Git 쓰기 제외.
- AI 작업: TS API, SQL migration/deferred trigger, runtime role, 작은/full seed 생성기, 기능/소유권/경합/종료/페이지/로그/독립 불변식 검사, 전달 패키지.
- 검증: typecheck/build/lockfile offline ci, PostgreSQL18.6 격리 클러스터·신뢰 검증 HTTPS·29개 시험·독립 snapshot I01~I08. 17/full seed/복제/성능은 미수행.
- 실제 오류 A: 계좌/이체 검사기의 I07 SQL에서 `FROM unnest(...) id`와 내부 `t.id=id`를 작성했다. 이름이 내부 열로 해석돼 없는 성공 ID도 PASS로 오판했다. 의도한 missing-ack negative test가 PASS != FAIL로 실패해 발견했다. `AS ack(expected_id)`와 `t.id=ack.expected_id`로 수정, 같은 negative test는 FAIL/i07=1을 확인하고 정상 성공ID 집합은 PASS로 재검증했다. 증거: verification-history.json의29개 중1개 실패→최종29/29 PASS, tests/integration.test.ts, invariants.ts.
- 실제 오류 B: runtime용4초 transaction_timeout을 seed 관리 연결에도 적용하고 seed에서 해제하지 않았다. 첫 통합 setup이 FATAL terminating connection due to transaction timeout으로 실패해23개 통합 case가 hookFailed였다. seed의 빈 전용DB 관리 트랜잭션에만 SET LOCAL transaction_timeout=0을 적용하고 runtime 제한은 유지했다. 같은 seed/setup과 전체 기능 시험을 다시 실행해 통과했다. 증거: verification-history.json 첫28개 중23개 실패→수정 후28/28, seed.ts.
- 추가 관찰: Windows pg_ctl 실행기의 pipe close 대기로 다음 단계가 진행되지 않아 stdio ignore/프로세스 exit 대기로 수정했다. 타입 정의에 없는 query_timeout fresh literal은 typecheck에서 발견해 실제 드라이버 지원 옵션을 별도 probe 객체로 전달했다. OpenSSL(MSYS)의 권한 오류는 기존 Python cryptography로 시험 인증서 생성 경로를 변경해 해결했다. 환경 오류 자체를 AI 코드 오류2건에 추가 산입하지 않는다.
- 의도한 부정 입력/DB constraint fixture·로컬 subprocess 종료는 사전 정의된 테스트이며 AI 실수로 기록하지 않는다.
- 결과: D: 원본 읽기만 함. 별도 작업본 구현·시험·패키지, Git staging/commit/upload 없음. 최종 증거와 미수행 gate는 stage4-handoff.md를 따른다.


## 2026-12-11 / 5단계 T03 후반

- 사전 명세: 4단계 ZIP과 최신 D: 비교·병합, 웹/공개캐시/health·metrics/Compose, 17 재검증 가능성·full seed 실제 실행. 사용자 후속 지시: 별도17 없음, 현재18로 계속; 17 필수 근거 확인; Docker 변경/설치는 이유·방법 설명. 클라우드/Git 쓰기 금지.
- 구현: 최소 정적 웹, 탭 단위 미확정 key/payload 보존·동일key 조회/명시적 재전송, 공개 정보 고정-key TTL60 cache·DB fallback, health 분리·보호 metrics, 로컬 Compose/init/검증기. 추가 npm 의존성 없음. 기존 Python native Argon2를 seed 준비에만 사용.
- 검증: PostgreSQL18.6 격리 DB의 금융29/29+신규8/8, 기존 Chrome 새 프로파일 세부13개, full10000/20000/200000/400000·I01~I08 위반0. typecheck/build/Composeconfig 및 최종 패키지·병합 fixture 검사는 evidence/T03-stage5 참조.
- 실제 오류 AI-T03-005-01: 이전 AI의 4단계 ZIP에서 보고서가 참조한 core.test.ts/integration.test.ts/crash-worker.ts가 누락됐다. 새 폴더 재현에서 Node가 Could not find로 종료해 발견했다. 동일 보존 작업본에서 세 소스를 복구하고 이번 package 필수 목록/해시 검사에 추가했다. 원래 ZIP을 수정하지 않았으며 정상37개 시험으로 재검증했다.
- 실제 오류 AI-T03-005-02: full-validation.ts에 status를 직접 쓴 뒤 status가 있는 result를 spread해 TypeScript TS2783이 발생했다. 중복 속성을 제거하고 typecheck/build를 통과했다. 실제 full seed 결과는 별도 JSON에 보존했다.
- 실제 오류 AI-T03-005-03: 브라우저 시험의 문자열 wait_for_function이 CSP unsafe-eval 차단으로 실패했다. 제품 CSP를 완화하지 않고 DOM locator expect로 수정해 같은 UI 흐름을 통과했다. evidence/T03-stage5/verification-history.json의 FAIL→PASS를 따른다.
- 환경 차이: Playwright 기본 bundled browser 경로 부재를 기존 Google Chrome의 새 임시 profile로 해결했다. Docker named pipe 거부와17 미설치는 AI 코드 오류로 세지 않는다. D: 읽기만 수행, 별도 병합본·해시 확인 적용기 제공. Docker 그룹/ACL/설치·cloud·Git 쓰기 없음.
- 안내서 p1~7 확인 결과 PostgreSQL17 필수 조건 없음. ADR-004로 이번 로컬 기준을18.6으로 갱신하고17 호환성은 NOT_VERIFIED. T03전체/G2는 실제 Compose 실행 전 IN_PROGRESS.

- 실제 오류 AI-T03-005-04: 첫 5단계 packager의 확장자 allowlist에서 .html/.css를 빠뜨렸다. 필수 app/web/index.html의 압축 해제 검사가 AssertionError로 실패해 전달 전에 발견했다. 두 확장자를 허용하고 CSS도 필수 목록에 추가한 뒤 최종 ZIP의 전체 해시·브라우저 자원 포함을 재검증했다. 첫 실패 ZIP은 전달하지 않았다.


## 2026-12-11 / 5단계 최종 갱신

- 사용자요청: 본채팅최종결과로 기존구현ZIP·보고인계·최종검사3개를갱신.
- 실제자료: 사용자D: verify-compose.stdout의15PASS·Chrome13PASS·I01~I08모두0·종료0. D:절대경로JSON을읽어동일내용확인. tested_at13:15:12.790Z, 소규모20/40/208/416,잔액40000000000원.
- 원본141파일대조에서139동일·compose와runtime2변경,백업journal131항목을확인. 최종compose의App frontend연결을수용하고실측파일을바이트그대로포함.
- 과거BLOCKED는역사로보존하고T03/G2로컬범위완료를기록. Windows회귀/full과Compose를별도run으로표시. 상대Get-Content실패는절대경로파일직접확인으로해소.
- 검증은최종패키지의CRC·압축해제·해시·제한된비밀검사다. 금융/Chrome/full/Compose를이번에재실행한것처럼쓰지않음. 새로운AI오류를꾸미지않음. D:수정·Docker명령·cloud·Git쓰기·설치·권한변경없음.


## 2026-12-11 / T04 전반·후반 — 실제 관찰

- 맡긴 범위: D최신↔최종 ZIP/manifest 대조, Solid Provider0.5.0 Terraform·게스트 설정·정적 CI·검사·가능 범위 plan. 사전 명세: apply/destroy/cloud/Git쓰기/장애금지, 비밀제외, 미확인값 gate, T03완료유지.
- 검증: 원본 SHA/162파일, 설치Provider schema, fmt/validate/mock6, Checkov16+위반2, 정책/렌더/병합/조회18, Compose config5, PowerShell parser·시크릿 검사. 실제 plan과 원격CI/Linux validator 미실행을 분리했다.
- 오류 T04-A: AI가 external Checkov dir에 __init__.py를 빠뜨려 CLI exit0이지만 검사0건. JSON summary를 확인해 발견했다. 파일 추가·재실행 후 정책이 실제 로드됨을 확인했다. exit0 단독으로 통과 처리하지 않았다.
- 오류 T04-B: AI custom check가 set CIDR을 중첩 list로만 가정해 SSH 판정이 UNKNOWN으로 빠졌고, 동적 포트 문자열을 관련 없는 포트로 잘못 통과시켰다. 15판정과 fixture conf를 직접 비교해 발견했다. 입력 정규화·명시적인6개 역할규칙·미해석 값거절로 수정했다. 최종16판정, public SSH/DB 각실패와 실제 mock plan의 P1/P2통과를 재검증했다.
- 오류 T04-C: 새 배포 설정에 vb_app 역할을 가정했으나 기존 grant-runtime.ts는 vb_runtime을 생성한다. 기존 소스 대조에서 발견했다. 새 설정/HBA/예제/시험만 vb_runtime으로 맞추고 기존 금융 소스는 보존했다. 단위/Compose config 재검증했다.
- 도구 실패는 별도 기록: 최초 schema 요청의 backend 초기화/UTF8 캡처 문제를 로컬 init/명시UTF8로 수정했다. Git Bash의 NtCreateDirectoryObject 0xC0000022는 세션 보안 차단이며 source 오류로 세지 않는다. 권한변경·재설치로 우회하지 않았다.
- 사용자 후속: D기존문서/조회코드부터 확인하고, 기존 인증PowerShell에서 읽기조회→키없는 검토파일을 전달하도록 정확한 명령을 요구했다. Read-SolidInputs/Get-SolidInventory와 허용목록 mock시험을 추가했다. 실제 입력을 받기 전 plan성공을 꾸미지 않는다.
- 작업본 C:\workspace\virtualbank-stage67, D읽기만. commit 없음. 실제 cloud create/API query/HA/성능/복제/백업/시나리오 측정 없음.


## Solid pilot compatibility revision - 2026-12-12 KST
Scope: SG-free Terraform, public-key bootstrap, original UserData preservation, host firewall and pilot plan preparation.
Observed AI error: tuple/list type mismatch in the receipt CIDR guard rejected valid mock input. Fixed with explicit tolist conversion; regression verified by 8 Terraform mock tests.
Verification: local static/synthetic checks only. Original shared UserData body and actual Solid plan remain unverified without existing process credentials. No apply/destroy/cloud/Git/private-key reads.


## 2026-12-12 / 최신 pilot 결과 확인·마감 작업

- 사용자 요청: 남은 T04 검사·문서·최종ZIP을 신속 진행. D공개소스·선별된 사용자 결과를 읽어 새 C작업본 작성. 실제 tfvars/state/plan/UserData/API원문/개인키는 열거나 복사하지 않았다.
- 관찰: 최신 D코드는 SG없는host firewall/pilot 구조다. 사용자 실제 plan은 standalone·원본미보존·runtime미검증이며 정책4PASS다. 기존 23:39LinuxPASS는 이 수정 이전이라 최신 성공으로 재사용할 수 없다.
- 시행: 최신fmt/validate/mock8/기존29+standalone2=31/Checkov4 및 의도위반4/Composeconfig5를 실행했다. 공개 synthetic8개bootstrap 형태와 역할별설정을 생성하는 최신Linuxvalidator를 추가했다.
- 차단: Docker daemon named pipe Access is denied, dockerexit125. Bash도 세션 보안거절. 권한/ACL변경·설치·다른실행경로 우회는 하지 않았다. fixture/Python계약PASS와 실제Linux미실행을 나눠 기록했다. 일반사용자PowerShell용 한 명령을 남겼다.
- 실제 AI오류 정리: 이전인계의 SG지원/이전quota·인증없음상태·원본보존필수 서술이 후속pilot수정/실제plan 결과보다 오래됐다. 새현재인계에서는 SG제거·최신보고quota·standalone원본미보존·실제pilotplan과미검증runtime을 명시했다. 기존 정적runner의 solid_plan=NOT_RUN은 그 정적실행만의 사실이며 consolidated-status에서 사용자 실제plan과 분리했다.
- D이번쓰기/클라우드/Git쓰기없음. 새정책/성능/시나리오/부팅성공을 꾸미지 않았다. 최신Linux가미완료인한T04전체PASS라고 쓰지 않는다.


## 2026-12-12 / T04 최종 종료

- 사용자실행latestLinuxPASS(exit0)를실제C결과JSON·로그에서확인했다. sourcehash7개를C/D와대조하고shell22/schema8/nft14/HAProxy2성공수를세었다. 이전BLOCKED가해소됐으며이전실행증거는그대로보존한다.
- 실제AI오류: 검사기기본write_text가Windows에서CRLF셸을생성해line18unexpectedEOF/exit2. 같은실패를모의에서재현한후생성3곳에LF를명시했다. 모의bash-n22/22, 추가회귀포함단위32/32, 사용자컨테이너전체PASS를확인했다.
- T04배포전범위DONE으로현재문서·상태·manifest·ZIP갱신. full실제plan은pilotruntime/fullbootstrap준비후T05조건으로기록하고원격CI는CONFIGURED_NOT_RUN으로유지했다. 실행하지않은apply/부팅/성능을완료로꾸미지않았다.
- 이번최종문서·추가시험은C작업본에만기록했다. D직접쓰기/클라우드/Git쓰기없음. 실제비밀자료미열람·미복사. 다음T05는별도배포지시를기다린다.


## 2026-12-12 T06 실제 오류·수정·검증



앱 역할은 다른 역할의 복제 세션 통계를 읽지 못해 direct_sync=false였다. 같은 시각 owner는 sync=true였음을 실제 비교했다. 고정 search_path의 제한된 SECURITY DEFINER boolean 함수로 바꾸고 앱에 광범위 통계권한을 주지 않았다. 앱 전환 검증이 읽기 ready만 확인하던 문제도 write-ready 검증으로 보완했다. collector가 readiness HTTP 오류로 metrics까지 건너뛰던 관측 오류를 독립 수집으로 수정했다.


맡긴 범위: 복제·백업·복원·관측. 사전 명세: 데이터/키 보존, 사람 변경 검토, 동기 내구성 유지, 격리 복원. 검증:36 로컬시험, 사용자 실제 복제/스케줄/경보/복원/HTTPS25/정합성 JSON. commit 없음.


## 2026-12-12 T07
사용자10분 상한에 맞춰 공개 명세를 사전 축약했다. 사용자 PC 실제420.922초 결과를 raw7800행·p95·정합성·SHA256으로 사후 검증했다. 캐시p95 악화를 그대로 보고하고30분SLO미검증을 남겼다.
실제 AI오류: 패키지 검사에서 plan.json 부분일치가 정상 설계 문서 capacity-plan.json을 오탐했고, 키 marker 검색은 검사기 자신의 문자열을 오탐했다. 압축 전 실제 AssertionError로 발견했다. 정확한 금지 basename 판정 및 검사기 marker 문자열 분할 구성으로 수정하고 모든 파일을 다시 검사했다. 실제 키가 발견됐다는 뜻은 아니다.


# T08 AI 작업 기록 (준비 단계)

요청: 10단계 완료본을 이어받아11단계 S1 수행. 사전 명세: Solid Cloud 기존 소유 서비스, 단일/이중 앱 비교,20RPS,거래 정합성 유지,구체적 장애 범위 사전 검토.

수행: 기존 소스/실제 인계/안내서 확인, 컨테이너 종료 시험 도구·읽기 검사·독립 복구timer·원자료/타임라인·분석 작성. 로컬 시험과 실측을 구분. SSH 조회 차단으로 실제 장애는 미실행.

실제 관찰 오류: 읽기 전용 preflight를 기존10단계 controller로 호출하면 기존 results의 요약/보고서 경로를 재사용하여 이전 결과를 덮어쓰는 것을 확인했다. 새11단계 진단을 별도 경로에 보존하고 완료 ZIP 기반 원래 JSON/MD를 복구했다. 기존 완료ZIP의SHA256 876f27f7d67c561ed93c10b75765654dc478012b1566f2bec5e4bb80d5427992는 유지했다. 새로운11단계 도구는 실행token별 폴더를 만들고 충돌 시 거부한다. 오류를 장애 시험 결과나 새 성공 증거로 사용하지 않는다.

검증: Python/Node 문법, 승인 없는 실행 차단, timer 실패 시 중단 명령 차단, 잘못된 대상 거절, 복제/성공ID 누락 거절, probe 연속성과 간격 시험. 시험 결과는 Stage11-Preparation-Checks.json에 기록한다. 실환경 timer/복구/Node 부하는 실행 전 미검증이다.

## User execution blocked before mutation — 2026-12-12 23:33 KST

Actual preflight: db1/db2/app1/app2/edge1 PASS; ops1 guest exit1. Root cause in AI code: used receipt field file_name instead of filename, and omitted backups subdirectory. Corrected to the existing T06 writer contract. Added valid-receipt, corruption, and path-escape tests. All12 local tests PASS. No interruption or load occurred. AI session read-only retry remains SSH exit255; corrected runtime preflight still needs user PowerShell.

실행 후 감사:9499업무행·477probe·43자원표본 재계산PASS. 측정결과와drop/로그/미확정한계를 그대로 보존했다.


## 2026-12-13 T09

사전명세:소유HTTPS경로에20/40/100/200RPS,금융정합성/TLS/동기복제/백업/상한감시유지. AI:발생기동시요청·연결수와수집/검증도구구현. Python4+Node3모의시험후사용자VPN PC실측. raw/quantile/ack/자원/소스해시를독립재계산. 실제AI오류:100RPS예정3000개중2999개스케줄,drop0.시간종료루프경계에서남은슬롯집계누락발견.영향은100RPS0.033333%미전송으로기록;200RPS각60000은일치.원본실행소스보존,수정/재시험미수행.후속종료슬롯집계와분모불변식검사필요. 서버5건HTTP0은AI오류/서버과부하원인으로단정하지않음.서버변경필요근거미확인으로구성유지;개선후재시험미수행을명시.


# T10 실제 검증/오류 기록

## 실제 관찰된 AI 오류와 처리

- 최초 격리 복원의 pg_isready 단독 판정은 임시 initdb 서버를 ready로 오인했다. controller ready가 실제 init complete보다 앞선 로그를 확인했다. PID1 postgres+SQL 응답 확인 후 복원이 성공했다. 최초 stderr는 누락돼 정확한 pg_restore 오류 전체를 단정하지 않는다.
- 함수 분리 후 setup의 identities 변수를 재로딩하지 않아 실제 NameError가 발생했다. 6VM 실제 bootstrap 읽기 검사 뒤 원격 설치 인자 평가 전에 멈췄다. 동결 원본은 보존하고 한 줄 재로딩만 추가한 별도 helper와 제한적 재개 wrapper로 성공했다. 수정 helper SHA256: a5498c1f349c5ab4c38d7d72f3cd8f7cb68715ef655aee9faea4a844b3cd7659.
- NameError 회귀 시험의 경로를 잘못 지정해 기존 로컬 bootstrap 진단6개를 mock 출력으로 덮어썼다. mock 파일은 private 경로에 격리하고 실제 증거로 사용하지 않았다. 재개 시 6대를 실제로 다시 조회해 새 proof를 작성했고 최종 감사는 node/role/checks가 있는 새 proof6개만 사용했다. 서버/백업 데이터 변경은 없었다.
- 추가 로컬 Windows PostgreSQL 통합 시험은 initdb180초 timeout으로 서버 기동 전에 막혔다. 성공 시험으로 세지 않았다. 실제 새 DB 복원/권한 SQL 검증·금융 검증이 이후 사용자 클라우드 실행에서 통과했다.

실패/수정/재개의 원자료를 보존한다. 성공한 것처럼 과거 실패 JSON이나 레거시 도구의 고정 stage/full_deployment_complete=false 필드를 수정하지 않는다. 이 문서와 Stage13 최종 검사 영수증이 최신 감사 결론이며, Cycle-Service-Review의 final_audit_pending=true는 감사 이전의 원본 관측 기록이다.



## T11 최종 보고·제출 감사 (2026-12-13)
사용자 명세:14단계 보고/PDF/ZIP. 원본 stage13 누적570파일을 기반으로 실제근거를 재확인했다. 계획240GiB와 실배포180GiB 차이를 state 허용필드로 확인했다. S2 구성유지·복구30분초과·정상30분미검증을 유지했다. 마스킹본과 원본의 해시를 분리하고 REPORT.md에서PDF를 생성했다. 클라우드변경·D:쓰기·Git업로드·LMS제출 없음. 최종검증은 evidence/T11 참조.

## 2026-12-13 최종 제출본 보완
사전명세: D 지시서의 T1~T9, 원본 보존·로컬 사본·실측/시점/원인 조작금지. AI는 재현안내·입력예시·민감도·미실측 명세와 PDF/ZIP 검사를 맡았다. Checkov를 새로 실행하고 실제 출력/원자료를 headless Chromium에서 열어 viewport를 캡처했다. CSV 직접 열람이 다운로드로 처리되어 바이트동일.txt 사본으로 수정했고 source/view SHA로 동일성을 검증했다. 새 서비스UI나 과거 장애화면을 만든 것이 아니다. 기존실제AI오류사례는유지했다. 원격실험·발생기변경·HA배포는이번실행범위가아니므로완료로표시하지않았다.

## 최종 제출용 선별·정합성 검토
A는누락/문서정합성,B는G01~G29,C는실제의존에따른파일선별,D는통합지시를맡았다. 이번루트작업은43개포장사본만후보에서제외하고실행코드/실측/실제오류를보존했다. 실제발견한부록2→5오기·최신검사경로·금융120초/캐시180초분모·미사용keypair설명을정정했다. PDF/MD텍스트일치만으로같은문장안의수치오기까지검증된것은아님을확인했다. 새클라우드/개선실측을창작하지않고최종검사결과로패키지를검증한다. 과거사건에서참조한history사본은원본ZIP에별도보존한다.


## 2026-12-13 보고서 설명 보완 및 제출 재검증

사용자 요청에 따라 우선순위 선정 이유, S2 구성 유지·가정 비용 비교와 재현 한계를 보강했다. 미측정 결과는 그대로 유지했다. 추가 클라우드 작업·실험은 수행하지 않았다. PDF·Markdown 본문/표 일치, 23쪽 구성, ZIP CRC 및 전체 파일 manifest 해시를 재검증했다. 과거 정적검사·실험 영수증은 당시 기록으로 유지한다.


## 2026-12-13 보고서 문체·서식 수정

사용자 요청으로 문체·중복 표현과 페이지 배치를 정리했다. 기술 설정·실측·AI 공개·실패/미측정은 유지했다. 표25개 원문과 그림10개 바이트 보존, PDF/Markdown 일치 및 전체 페이지 렌더 검사를 수행했다. 최신 보고서는 본문14쪽·부록5쪽이다. 새 클라우드 작업·실험 없이 보고서·manifest·검사 기록을 갱신했다.


## 2026-12-13 보고서 근거 문단 삭제 및 띄어쓰기 정리

사용자 요청으로 보고서의 근거 표기 문단18개를 삭제하고 가운데점을 쉼표나 연결 표현으로 바꿨다. 숫자, 단위, 기술 용어 주변 띄어쓰기를 정리했다. PDF와 Markdown 내용 일치, 표 수치 보존, 원본 이미지 유지, 본문 가운데점과 근거 표기 부재를 검사했다. 원래 실행 증거는 보존하고 보고서, manifest 및 최신 검사 기록을 갱신했다. 추가 클라우드 작업이나 실험은 수행하지 않았다.
