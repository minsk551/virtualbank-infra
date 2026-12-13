# T03 전반 검증 매핑

실행 결과는 evidence/T03/test-summary.json, seed-manifest.json, invariants.json이 기준이다. 테스트 소스는 tests/core.test.ts, tests/integration.test.ts, tests/crash-worker.ts다. 고정 테스트 입력·의도한 실패 fixture를 실제 AI 오류로 세지 않는다.

| ID | 실제 검증 대상 |
|---|---|
| V-F01 | 정상/오류 로그인, JWT 서명·알고리즘·issuer/audience/만료/kid, Secure·HttpOnly·Strict 쿠키, CSRF Origin·cookie·session 결합·회전·두 App, logout, 로그인 rate limit |
| V-F02 | 내 계좌만 반환, 타 고객 계좌/내역/출금/key 404, actor 입력 거절 |
| V-F03 | 이체 1건, 원장 2건, 양쪽 잔액 변화, 동일 결과 replay |
| V-F04 | 잔액 부족·수취 잔액 상한, 거절 결과 보존, 충전 후에도 동일 key 거절 유지 |
| V-F05 | 2개 HTTPS App에 동일 actor/key 동시100요청, 최초201 1개·replay200 99개·transfer_id 1개 |
| V-F06 | 같은 key 다른 payload409, 서로 다른 actor는 같은 key 사용 가능 |
| V-F07 | 역방향·공유 계좌 동시60건, 일관된 UUID 잠금 순서, 전후 불변식 |
| V-F08 | 미완료 claim 잠금 timeout503 RESULT_UNKNOWN·동일key 회수, 실제 로컬 subprocess COMMIT 전71/후72 종료와 rollback/결과 회수 |
| V-F09 | 0/음수/소수/지수/상한/숫자형 금액, unknown field, key, 같은계좌, 없는수취, JSON/16KiB 제한, 변경 없음 |
| V-F10 | API/DB 로그에서 비밀번호·인증/CSRF 토큰·계좌번호·key·본문 원문 제외, 서버 request_id |
| V-PAGE | 같은 시각·마이크로초 차이, keyset 누락/중복 없음, 계좌/actor 결합 서명 cursor, limit/중복query 제한 |
| V-INV | 일관 snapshot의 I01~I08, 성공 응답 ID 대조, 없는 ack ID를 주었을 때 검사기가 FAIL하는 negative test |
| V-DB | migration 재실행 checksum, 빈DB seed/덮어쓰기 거절, deferred trigger의 NULL commit 거절·최종 UPDATE 재조회, DB 단절503 |
| V-SEC01/02 | 단독 DB에서 sync-required 쓰기 거절, runtime role의 DDL/DELETE/사용자 변경/opening balance 변경 거절 |

실제 소켓 HTTPS와 테스트 인증서 신뢰 검증을 사용한다. 브라우저의 실제 쿠키 처리·UI 통합은 5단계에서 별도 확인한다. 테스트는 기능/경합 검증이며 정상20/s·성장200/s 또는 p95 목표 달성을 측정한 부하 실험이 아니다.

의도한 DB 장애·오류는 격리 로컬 시험 자원에서만 발생했다. S1 VM 장애나 클라우드 장애 주입이 아니다. 동기 복제 중단/COMMIT 대기 취소의 실환경 race는 T06/T08에 남는다.
