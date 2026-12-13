---
document_type: stage_completion_and_ai_handoff
project: virtual-internet-banking-infrastructure
report_date: 2026-12-11
timezone: Asia/Seoul
stage_number: 3
task_id: T02
task_name: design_and_contract_definition
status: DONE
completion_scope: DESIGN_ONLY
deployment_and_measurement: NOT_PERFORMED
---

# VirtualBank 3단계 완료 보고서·후속 인계

## 1. 완료 결론

3단계(T02)는 설계 산출물 작성·정합성 검토 범위에서 완료했다. 사용자 최신 인계를 따라 T00/T01은 DONE(사용자 실행 보고 기준)을 유지한다. 다음은 4단계(T03 전반), 핵심 API·DB 구현이다. 이번 요청을 근거로 다음 구현을 자동 착수하지 않았다.

| 항목 | 설계 결정 |
|---|---|
| 기본 구성 | Edge1/App2/DB2/Ops1, P-EDGE-LIMITED |
| 규모 | 고객10,000/계좌20,000/과거이체200,000 가정 |
| 핵심 계약 | 금액 정수 문자열, 단일 DB 이체·순서 잠금·멱등key·원장2건 |
| 데이터 경로 | VPN PC→Edge443→App8443→Primary5432, 금융 cache/Standby 읽기 없음 |
| 정상/S2 | 20→200업무/s, 잔액/내역/이체50/30/20%, 목표·반복·분모 정의 |
| 장애·복구 | 단일App 대 App2의 App 장애 비교, 별도DB backup restore의 RPO/RTO |
| 용량 | root20GiB 가정 시 기본240GiB/S2 260GiB, 실제 offering·잔여량은 배포 전 확인 |

## 2. 산출물

| 문서 | 담은 계약 |
|---|---|
| [requirements.md](requirements.md) | 고객·기능·규모·목표·수용 기준 |
| [api.md](api.md) | 인증/CSRF·권한·오류·금액·멱등성·결과조회 |
| [database.md](database.md) | 테이블·제약·트랜잭션·잠금·불변식·복제·백업 |
| [architecture.md](architecture.md) | 구성도·사양·용량·SPOF·대안·진입점 |
| [network.md](network.md) | 역할/포트·통제 방식·TLS·비밀·접근 검사 |
| [workflows.md](workflows.md) | 요청/배포/대응 도식·실제 기록 형식 |
| [experiment-plan.md](experiment-plan.md) | 기능·정상SLO·cache·S1/S2·복구·측정 정의 |
| [cost-model.md](cost-model.md) | 실제 청구/가정 비용·산식·성장 위험 |
| [ADR-002](decisions/ADR-002.md) | 기본안 선택·대안·재검토 조건 |
| [stage3-inputs.md](stage3-inputs.md) | 최신 인계와 직접 확인 범위·미확인 gate |
| [traceability.md](traceability.md) | 요구→예정 구현 경로→증거 ID 연결 |
| [stage3-sources.md](stage3-sources.md) | 원문·공식기술자료·접근 한계 |
| [capacity-plan.json](capacity-plan.json) | 기본/성장/조건부HA/임시복구의 산술 입력 |

diagrams/에는 문서에서 추출한 Mermaid 원본5개를 함께 제공한다. 문서·산술49항목은 PASS다. 검토 결과는 evidence/T02/design-review.json, 패키지 검사는 evidence/T02/package-review.json이다. 이 검사들은 문서·산술 검토이며 앱 테스트가 아니다.

## 3. 열린 조건과 정직한 한계

- Edge는 단일 장애점이다. App2만으로 전체 서비스 HA를 달성했다고 쓰지 않는다. 가용성·SPOF 평가에서 부분 충족 위험이 남는다.
- 관리형 HA LB/Edge2+VIP는 확인되면 채택하는 확장이다. 현재 미확인이지 미지원 판정이 아니다.
- root/data offering·용량 단위·실제 잔여 quota·VM 간 통제·동일 HTTPS 진입 경로는 T04/T05에서 실제 검증한다.
- native volume 암호화·물리 호스트 분산·가격은 미확인이다. 동기 DB는 Standby 장애 때 쓰기 가용성을 양보한다.
- 기존 G0의 실제 최종 경로 검증까지 PASS로 표시하지 않는다. 이번 G1은 설계 문서 검토다.
- 코드·앱 동작·거래 검사·정적 보안분석·CI·Terraform 생성/삭제·HA·성능·복구는 이번 미수행이다.

## 4. 작업본 반영

이번 AI는 최신 D: 파일을 읽었지만 D:를 변경하지 않았다. 산출물은 현재 편집 가능한 C: 작업본과 별도 전달 ZIP에 작성했다. D:와 자동 동기화됐다고 가정하지 않는다.

ZIP은 3단계 문서 전달본이며 LMS 최종 ZIP이 아니다. README_STAGE3.md의 파일 목록과 상태 병합 안내를 확인한다. docs/environment.md·docs/task-status.md·ai-log.md는 최신 D: 내용과 이번 인계를 반영한 병합용 문서다. 기존 D: 파일은 먼저 보존한 뒤 차이를 확인하여 반영한다. .env/실제tfvars/state/plan/키/원본로그·앱 구현·deferred 초안은 포함하지 않는다. 덮어쓰기·apply·Git 작업 명령을 자동 실행하는 설치 스크립트는 제공하지 않는다.

## 5. 후속 AI 시작 지시

사용자가 4단계를 지시하면 최신 D: 작업본과 이번 설계 문서가 반영됐는지 확인하고 T03 전반의 API·migration·seed·정합성 시험부터 진행한다. T00/T01 재설치·재접속 절차를 반복하지 않는다. 설치 계열과 Checkov 명령은 versions.lock.md/environment.md를 유지한다. T03 완료는 V-F01~F10/V-PAGE/V-INV의 실제 실행 결과로 판단한다. 아직 없는 script나 명령을 실행하라고 안내하지 않는다.

Solid Cloud 한정·가용성/보안 우선·S1/S2·가상 데이터·마감2026-12-13 23:59KST를 유지한다. 실제 plan은 사람이 검토 후 적용하며 destroy/장애 주입/복구 덮어쓰기는 별도 대상·백업·복구 경로 확인이 필요하다. 비밀 값을 대화로 요청하지 않는다. Git staging/commit/upload는 이번 승인 범위가 아니다.
