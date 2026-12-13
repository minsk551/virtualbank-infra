# 4단계 완료 보고·후속 인계 — T03 전반

2026-12-11 KST. 핵심 API·DB 구현과 격리 로컬 검증 범위다. 최신 실제 작업본은 D:\College\Uni.3-2\[Infra]_Final_Task이며 이번 변경을 D:에 자동 반영하지 않았다.

## 구현

- 로그인/로그아웃·15분 JWT·Argon2id·서명 CSRF·Secure/HttpOnly/Strict 쿠키·로그인 제한.
- 본인 계좌/잔액, 계좌별 keyset 내역, 내부 이체, 사용자+key 결과 조회.
- 금액 문자열/BigInt, 입력 필드 제한, 소유권404, UUID 순서 FOR UPDATE, 단일 트랜잭션·멱등키 선점·성공/거절 결과 보존.
- 이체당 transfer1·원장2·양쪽 잔액, COMMIT 성공 후 응답, timeout/연결 유실의 RESULT_UNKNOWN, 확정 rollback에 한정한 최대2회 재시도.
- SQL migration checksum, commit 시 현재 행을 재조회하는 deferred trigger, 제한된 runtime DB role.
- 고정 금융 workload seed20261211, 고객별 무작위 비밀번호·salt, 작은20명/40계좌/과거이체200건, 독립 I01~I08 검사.

구현 경로는 app/src/{auth,accounts,transfers}, app/db/migrations, app/scripts다. 내역은 app/src/accounts/service.ts에 함께 두었다. 웹·상품 캐시·health/metrics·Compose·클라우드·Terraform 변경·Git 쓰기는 수행하지 않았다.

## 실제 검증과 한계

최종 건수·상태는 [test-summary.json](../evidence/T03/test-summary.json), [seed-manifest.json](../evidence/T03/seed-manifest.json), [invariants.json](../evidence/T03/invariants.json)을 기준으로 한다. 시험별 의미는 [stage4-validation.md](stage4-validation.md)에 연결했다. typecheck·build·lockfile 기반 offline npm ci도 실행했다. 최종 패키지 검사는 evidence/T03/package-review.json에 별도로 남긴다.

Node22.21.0/npm11.7.0, PostgreSQL18.6의 새 loopback 클러스터, 신뢰 검증한 시험용 HTTPS 인증서, 두 App 인스턴스, runtime role로 실행했다. 모든 계좌 합계는 40,000,000,000원이며 이체 성공 후에도 유지돼야 한다. 실제 최종 거래 수는 invariants.json의 counts를 따른다. 원본 TAP·DB 로그·인증 fixture·성공 ID는 비공개 local-private에만 두고 제출본에는 넣지 않는다.

설계 대상 PostgreSQL17에서의 재검증은 미수행이다. Docker 접근 거부·npm DNS 실패는 이번 실행 환경 관측이며, 사용자 보고로 완료된 T00/T01을 실패로 되돌리는 근거가 아니다. 18.6 시험을 17/클라우드/복제/HA/백업/성능 검증으로 확대하지 않는다. 작은 seed는 실행했고 full10,000/20,000/200,000 생성기는 작성했지만 실행 시간·크기·정합성은 아직 미측정이다.

브라우저 쿠키/UI 동작과 실제 HTTPS 진입 경로는 후속 단계에 남는다. logout은 쿠키 삭제이며 복사된 JWT의 전역 즉시 폐기는 구현하지 않았다. App당 로그인 제한은 로컬 메모리이므로 인스턴스 수만큼 합산될 수 있다. Edge IP 제한은 T05에서 구성한다. JS Argon2 비용·네이티브 전환 여부는 ADR-003을 따른다. 계좌/원장 교차행 불변식 전체를 DB CHECK가 강제한다고 주장하지 않는다.

## 다음 단계

T00/T01 DONE(사용자 보고), T02 DONE(설계), 4단계 T03 전반은 구현·로컬 검증 범위로 구분한다. T03 전체/G2 완료는 아니다. 다음 사용자 지시가 5단계이면 이 전달본과 D:를 먼저 비교·병합하고 최소 웹 화면, 공개 상품 캐시, health·metrics, 로컬 Compose 통합을 진행한다. 설치를 반복하거나 클라우드·Git을 자동 시작하지 않는다.

PostgreSQL17 패치/이미지·digest 확정 및 동일 시험, full seed 실제 생성·측정은 T05/T07 이전 gate다. 동기 복제/권한·Standby 단절/COMMIT 대기 race는 T06의 실제 검증 gate다. 미측정 목표20/200업무/s·S1/S2·RPO/RTO·월 비용을 성공으로 채우지 않는다.
