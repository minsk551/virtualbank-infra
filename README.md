# VirtualBank — 가상 인터넷뱅킹 인프라 최종 과제

## 공개 저장소

https://github.com/minsk551/virtualbank-infra

제출용 ZIP과 동일한 코드, 보고서, 실험 자료를 공개한다. 대부분은 이 저장소의 파일로 열람할 수 있다. 아래 대용량 원자료 3개는 연결 도구의 단일 요청 크기 제한 때문에 개별 파일 대신 전체 제출 ZIP 안에 원본 그대로 제공한다.

- [전체 제출 ZIP 다운로드](https://github.com/minsk551/virtualbank-infra/raw/refs/heads/main/submission/32220623_김민수_최종과제.zip)
- ZIP 안의 대용량 원자료: results/T09/t09-20261212T150707-before/peak200-trial1/requests.jsonl, peak200-trial2/requests.jsonl, peak200-trial3/requests.jsonl
- submission-manifest.json은 전체 제출 ZIP의 599개 파일 중 자기 자신을 제외한 598개 원본 파일을 검증하는 목록이다. 저장소의 submission/ZIP 파일은 배포 편의를 위한 추가 사본이며 ZIP 안에 다시 포함하지 않는다.

대용량 원자료의 내용이나 측정값은 줄이거나 변경하지 않았다. 보고서나 과거 작업 기록의 공개 Git 미실행 표현은 해당 기록 작성 당시의 상태이며, 현재 공개 주소는 이 절을 기준으로 한다.


32220623 김민수 | Solid Cloud DKU | VM6·Docker Compose | 가용성1·보안2 | 합성 데이터만 사용

## 제출물 읽기 순서

1. [최종 보고서 PDF](docs/REPORT.pdf) / [동일 내용 Markdown](docs/REPORT.md): 본문14쪽, 부록5쪽, 총19쪽.
2. [최종 재현 안내](docs/reproduce-final.md): 로컬 기능, Solid 신규 환경 준비, 기존 복구 절차와 실행 경계.
3. [S1 포스트모템](scenarios/S1/postmortem.md) / [S2 포스트모템](scenarios/S2/postmortem.md): 실제 대응·타임라인·수치.
4. [현재 상태](docs/task-status.md), [이번 최종 검사](evidence/submission-review/final-validation.json), [제출 파일 해시 목록](submission-manifest.json).

## 주요 결과와 증거

| 평가 영역 | 대표 결과·보고서 위치 | 근거 찾기 |
|---|---|---|
| 기획·요구 | 가용성1/보안2, 고객·규모·요청산식 — 1~2절 | docs/requirements.md |
| 설계 | 6VM·11vCPU·22GiB·180GiB, 요청/배포/대응 도식 — 3~7절 | diagrams/final-*.png, evidence/T11/resource-capacity.json |
| 구축·재현 | 실제 Terraform 삭제→재생성, 신규VM6/data3, HTTPS25검사 — 7절·15쪽 | terraform/, evidence/T10/Stage13-Audit-Result.json |
| 검증·수치 | 금융20RPS·4TPS 120초, 별도상품cache180초; S1 단일/이중, S2 200RPS×300초×3 — 9~15절 | results/T07~T09/, evidence/T07~T10/ |
| 보안·정책 | 역할별 host firewall/TLS/최소권한, 정적4 checks·의도위반4차단 — 6·8절 | security/, evidence/submission-review/, evidence/final-review/captures/ |
| AI 활용 | 사전명세·실제오류2건이상·수정/검증 — 17절 | ai-log.md, AGENTS.md, scripts/stage13/Restore-Fix-Notes.md |
| 비용·성장 | 가정 월부분합130,420원, MAU/증분·민감도·미산정범위 — 16·18절 | docs/cost-final.md, costs/, THIRD_PARTY.md |
| 시나리오 | S1장애구간실패2330→11·이체0→480, S2성공179995/180000 — 11~14절 | scenarios/S1/, scenarios/S2/, results/T08~T09/ |

![실제 구성도](diagrams/final-architecture.png)

## 실행 진입점

Node22.21.x/npm11.7, Python3.12, Docker/Compose와 Terraform/Provider 등 실제 준비물·명령은 docs/reproduce-final.md를 따른다. 로컬은 새 빈 전용폴더에서 npm ci → typecheck/build → scripts/prepare-compose.py → Compose → scripts/verify-compose.mjs 순서다. 기존 동명볼륨·보호자료를 덮어쓰지 않는다.

정적검사는 terraform fmt/validate, tests/infra, security/scan_secrets.py, security/checkov 정상·의도위반 입력으로 수행한다. actual API/state와 분리한 캐시·환경을 사용한다. Solid 실제 접속은 VPN·보호된 인증·새 inventory/known-hosts/CA가 필요하고, Terraform 계획을 사람이 검토한 뒤 해당 변경을 적용한다. 제출본의 문서용 IP는 접속주소가 아니다. 공개키는 cloud-init/bootstrap으로 주입하며 미사용 레거시 ssh_keypair_name은 null이다.

## 측정 범위와 남은 한계

정상금융120초는 자체 정상30분 목표의 검증이 아니다. S1은 앱컨테이너 중단이며 VM/호스트 전원장애가 아니다. 9.293초는 정상probe10회 완료지표다. S2는 목표10배 부하에서 구성유지를 선택했으며 개입 후 개선 재시험은 하지 않았다. checkpoint유실0·격리복원19.062초·전체계획중단1825.891초는 서로 다른 지표다. RPO시간은 미측정이고 Edge 진입점 SPOF가 남는다. 실제청구는 미확인이며 비용은 가정 부분합이다. 세부는 REPORT와 docs/follow-up-experiments.md를 따른다.

## 파일·증거 보존 정책

이번 최종본에서는 과거 AI 인계 스냅샷36개, 단계별 누적manifest5개, 동일 내용 S1/S2 인계2개만 제외했다. 원본 ZIP은 별도 보존한다. 앱·Terraform·전체 실행 scripts·테스트·실험 raw·실제 오류/복구·현재 캡처는 보존했다. exact 목록과 원본SHA는 evidence/submission-review/cleanup-record.json에 있다. 과거 사건의 해시/시각/당시파일수는 변경하지 않았다.

이번 패키지 검사는 evidence/submission-review, 앞선 실제 캡처·보완 당시 검사는 evidence/final-review, 당시 용량·마스킹 이력은 evidence/T11/source-redactions.json을 참조한다. 과거20쪽/597파일 또는625파일 영수증을 현재 최종 파일 수로 읽지 않는다. 현재 파일 수·크기·SHA는 submission-manifest.json 및 외부 최종검사 영수증을 기준으로 한다.

실제 tfvars/state/.env/키·인증쿠키/plan/userdata/dump/.terraform/node_modules/.git는 제외한다. 라이선스·출처는 THIRD_PARTY.md를 따른다. 실제 키를 넣어 재현 편의를 높이지 않는다.

## 보고서 재생성·제출

REPORT.md가 단일 원문이다. ReportLab4.4.9/pypdf6.21.4와 Windows 맑은 고딕이 준비된 Python에서 python scripts/stage14/render-report.py를 실행한다. 생성기는 현재 문단수/페이지수·문단/표 일치를 검사하고 evidence/submission-review/pdf-checks.json을 만든다. 그림 재생성 소스는 scripts/stage14/render-figures.py다.

최종 파일명은 32220623_김민수_최종과제.zip이다. [마감 확인 상태](docs/deadline.md)를 참고해 실제 LMS 설정을 확인한 뒤 ZIP1개를 업로드한다. LMS 제출과 자원 정리는 별도이며, 공개 저장소는 위 주소를 따른다. 점수/만점도 보장하지 않는다.
