# T02 API 계약 v1.0

2026-12-11 KST. 구현 명세이며 실행 결과가 아니다. 기본 경로 /api/v1, HTTPS·동일 Origin. API 금액·잔액은 KRW 정수의 문자열, 시간은 UTC ISO 8601이다. 로그 시각은 timezone을 포함한다.

## 1. 인증·공통 규칙

- HttpOnly·Secure·SameSite=Strict 쿠키로 15분 수명의 서명 토큰을 전달한다. 두 App은 동일 키 버전을 보호 파일로 주입받아 로컬 검증한다. Redis·sticky session은 필요 없다.
- 서명 알고리즘 allowlist, issuer/audience/exp/sub 검증. 비밀번호는 Argon2id 해시. 실제 테스트 비밀번호·토큰은 비공개 파일에만 저장한다.
- /auth/csrf가 브라우저용 CSRF 토큰을 발급한다. 로그인·로그아웃·이체는 정확한 Origin과 CSRF 헤더/쿠키 연계를 검증한다. 토큰은 두 App에서 검증 가능하도록 서명한다. login 성공 시 인증 상태에 묶인 새 CSRF 토큰을 발급한다.
- CSRF 토큰만 JS에서 읽을 수 있다. 인증 쿠키는 JS에 노출하지 않는다. CORS는 동일 Origin 기본, 임의 wildcard credentials 금지.
- logout은 쿠키를 제거한다. 이미 복사된 JWT의 전역 즉시 폐기는 v1 범위 밖이다. 만료까지 유효할 수 있다는 한계를 보고한다.
- JSON 본문 최대 16KiB, schema의 unknown field 거절, SQL parameter binding. 클라이언트 제공 actor_id는 받지 않고 인증 sub에서 결정한다.
- 권한 없는 계좌/이체 결과는 404로 통일한다. 인증 없음/만료는 401, CSRF 실패는 403, 형식 오류 400, 한도 초과 429, DB 사용 불가 503이다.
- request_id는 서버가 생성·검증한 값이다. 오류 형식은 {"error":{"code":"...","message":"...","request_id":"..."}}. SQL·스택·계좌 실값은 반환하지 않는다.
- 금융 응답·인증 응답은 Cache-Control: no-store. 에러/메트릭에 비밀번호·쿠키·토큰·Idempotency-Key 원문·요청 본문을 기록하지 않는다.
- 로그인 rate limit 초깃값: Edge에서 IP별 분당 30회, App에서 로그인 ID 해시별 분당 5회. 공유 VPN IP로 부하 setup이 제한되면 인증 전용 setup rate를 낮추고 조건을 기록한다. 인증 우회·시험 중 제한 무단 해제는 하지 않는다.

## 2. 엔드포인트

| Method / path | 입력·권한 | 성공 응답 | 대표 실패 |
|---|---|---|---|
| GET /auth/csrf | same-origin, 인증 불필요 | 200, CSRF 토큰·쿠키 | 429 |
| POST /auth/login | login_id, password, CSRF | 200, user의 비민감 ID·expires_at, auth cookie | 401,403,429 |
| POST /auth/logout | 인증·CSRF | 204, auth cookie 삭제 | 401,403 |
| GET /accounts | 인증, 내 계좌만 | 200, accounts[] {id,account_number,balance,currency} | 401,503 |
| GET /accounts/{id}/transactions | 본인 계좌, limit 기본20/최대100, cursor | 200, items[], next_cursor | 400,401,404,503 |
| POST /transfers | 인증·CSRF·Idempotency-Key, from_account_id,to_account_number,amount | 최초 성공 201, 동일 성공 재요청 200 | 400,401,403,404,409,429,503 |
| GET /transfers/by-key/{key} | 인증 sub + key 범위 | 200, 최종 성공 또는 거절 결과 | 400,401,404,503 |
| GET /products | 공개 가상 상품·공지 | 200, items[], version | 503 |

거래 내역 정렬은 (recorded_at DESC, id DESC)의 keyset pagination. recorded_at은 원장 기록 시각이며 정확한 commit 순서/시각을 보장한다고 부르지 않는다. cursor는 계좌·필터와 묶어 형식 검증한다. 자금/내역 읽기는 Primary만 사용한다. 계좌 번호로 고객 이름이나 잔액을 알아보는 API는 만들지 않는다.

## 3. 이체 요청·응답

입력 예시에는 가상 식별자만 사용한다.

```json
{
  "from_account_id": "00000000-0000-4000-8000-000000000001",
  "to_account_number": "VB-DEMO-0002",
  "amount": "1000"
}
```

위 UUID와 계좌번호는 설명용 가상 값이다. 실제 테스트에서는 seed로 생성한 본인 계좌를 사용한다. Idempotency-Key는 UUID 형식이다. amount는 선행 부호·소수·지수 표기 없는 1 이상 1,000,000,000 이하 정수 문자열이다. 같은 계좌 이체는 400. 알 수 없는 수취계좌는 404이며 수취인 개인정보를 반환하지 않는다.

성공 결과에는 transfer_id, status=SUCCEEDED, amount, currency=KRW, from_account_id, masked_to_account_number, recorded_at을 포함한다. 재요청에서 현재 잔액을 새로 계산해 원래 결과인 것처럼 바꾸지 않는다. UI는 이후 /accounts를 다시 조회한다.

## 4. 멱등성·모호한 결과

| 상황 | HTTP·업무 계약 |
|---|---|
| 같은 actor+key, 같은 정규화 payload | 이전 최종 결과 회수. 성공이면 200 + 동일 transfer_id, Idempotency-Replayed: true |
| 같은 actor+key, 다른 payload | 409 IDEMPOTENCY_CONFLICT. 다른 이체로 재사용 금지 |
| 다른 actor가 같은 key 사용 | 별도 범위. 타 사용자 처리 결과 접근 불가 |
| 잔액 부족·수취 잔액 상한 초과 | 409, 거절 결과도 같은 트랜잭션에서 보존. 같은 key는 이후에도 같은 거절 반환 |
| 형식·인증·CSRF 실패 | 이체 DB 작업 전 거절. 멱등성 레코드 없음 |
| 동시 동일 key 처리 중 대기 제한 초과 | 503 RESULT_UNKNOWN, 동일 key로 확인. 새 key 자동 발급 금지 |
| COMMIT 전후 연결 단절·timeout | 미확정 표시. 실패/rollback/성공 중 어느 것으로도 단정 금지 |
| by-key 404 | 현재 보이는 최종 결과 없음. 처리 중/지연된 commit 가능성이 있어 미실행 보장은 아님 |

UI는 전송 직전에 key를 생성하고 재시도까지 보존한다. timeout 후 by-key 조회와 동일 key 재전송만 허용한다. 자동 재시도는 최대 3회, 지수 대기·jitter·전체 30초 상한으로 제한하고 이후 사용자에게 미확정 상태와 확인 동작을 제공한다. 이 retry 경로는 정상 부하 측정과 분리한다. Edge는 이체 POST를 다른 App으로 자동 재전송하지 않는다.

최종 결과는 성공/거절 모두 최소 과제 실험 기간 동안 삭제하지 않는다. v1에는 온라인 key 정리 작업을 두지 않는다. 처리 중 레코드는 별도 commit하지 않으므로 장애 후 영구 PENDING 상태가 생기지 않게 한다. 상세 DB 경합 규칙은 [database.md](database.md)를 따른다.

## 5. 운영 엔드포인트

| 경로 | 공개 범위 | 의미 |
|---|---|---|
| /health/live | 호스트/내부 | 프로세스 생존, DB 단절과 분리 |
| /health/ready | Edge·Ops | DB에 제한시간 500ms 내 접근 가능, Primary 역할 확인. 200/503, 비밀 없음 |
| /health/write-ready | Ops | 동기 Standby 및 쓰기 수용 조건 확인. 200/503. 일반 readiness와 분리 |
| /metrics | Ops만 | route/operation/status 등 낮은 cardinality. actor/key/계좌/토큰 label 금지 |

동기 복제 불능이면 조회를 유지할 수 있지만 신규 이체는 빠르게 503으로 거절한다. 상태 확인과 commit 사이 race가 있으므로 write-ready가 COMMIT 성공을 보장하지는 않는다. COMMIT 대기 중 timeout은 여전히 미확정 처리한다.
