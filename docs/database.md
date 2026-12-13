# T02 DB·이체 정합성 설계

2026-12-11 KST / PostgreSQL 17 계열 설계. 정확한 패치·이미지 digest·라이선스는 T03/T04에서 고정한다. SQL migration이나 실행 결과를 포함한 문서가 아니다.

5단계 갱신: 과제 안내서에17 필수 조건은 없다. 사용자 후속 지시로 이번 로컬 실측은 PostgreSQL18.6 기준이다. 아래 스키마·정합성 계약은 유지하고 17에서의 실행 호환성은 미검증이다. 실제 결과는 stage5-validation.md, 버전 결정은 ADR-004를 따른다.

## 1. 데이터 모델

| 테이블 | 주요 필드 | 제약·인덱스 |
|---|---|---|
| users | id UUID, login_id, password_hash, created_at | PK id, UNIQUE login_id, NOT NULL |
| accounts | id UUID, user_id, account_number, opening_balance BIGINT, balance BIGINT, currency, created_at | FK user_id, UNIQUE account_number, 0≤balance≤9,000,000,000,000,000, currency='KRW', (user_id,id) |
| transfer_requests | actor_id, idempotency_key UUID, request_hash, outcome, transfer_id nullable, error_code nullable, response_json, recorded_at | PK(actor_id,idempotency_key), FK actor, UNIQUE transfer_id, outcome∈SUCCEEDED/REJECTED |
| transfers | id UUID, actor_id, from_account_id, to_account_id, amount BIGINT, recorded_at | 두 계좌/actor FK, from≠to, 1≤amount≤1,000,000,000 |
| ledger_entries | id BIGINT, transfer_id UUID, account_id UUID, delta BIGINT, balance_after BIGINT, recorded_at | FK transfer/account, delta≠0, UNIQUE(transfer_id,account_id), (account_id,recorded_at DESC,id DESC) |
| products | id, kind, title, description, version, updated_at | 가상 공개 정보만, version cache namespace에 반영 |

opening_balance는 초기 자금 공급의 별도 기준값이다. 과거 이체 seed도 실제 이체와 같은 양쪽 잔액 갱신·원장 규칙을 사용한다. 시작 이후 입출금·수수료·관리자 잔액 수정은 없다. 그래야 전체 잔액 합 보존을 검증할 수 있다.

key 선점 직후 같은 미완료 트랜잭션 안에서는 outcome/response/transfer_id가 임시 NULL일 수 있다. 최종 상태는 deferred constraint trigger로 commit 시 현재 행을 다시 조회해 검사한다. INSERT 때의 NEW 값만 검사하면 이후 UPDATE를 반영하지 못하므로 주의한다. SUCCEEDED는 유효 transfer_id·성공 response, REJECTED는 transfer_id 없음·error_code·거절 response가 필요하다. NULL/미완성 결과의 commit은 거절한다. 단순 NOT NULL을 걸어 첫 선점 INSERT부터 막거나, 미완료 행을 따로 commit하는 구현을 금지한다. 이 commit 검사는 migration·정합성 시험에서 실제 검증할 대상이다.

JavaScript에서는 금액을 Number/parseFloat로 계산하지 않고 BigInt 또는 검증된 정수 문자열로 처리한다. JSON 직렬화는 문자열이다. 누적 합 검증은 PostgreSQL numeric 집계로 overflow를 피한다. 정확한 시각의 commit timestamp로 recorded_at을 오인하지 않는다.

```mermaid
erDiagram
    USERS ||--o{ ACCOUNTS : owns
    USERS ||--o{ TRANSFER_REQUESTS : submits
    TRANSFERS ||--o| TRANSFER_REQUESTS : identifies
    ACCOUNTS ||--o{ LEDGER_ENTRIES : records
    TRANSFERS ||--|{ LEDGER_ENTRIES : balances
```

이 도식은 핵심 관계만 표시한다. transfers의 출금·입금 두 FK는 표에서 정의한다. 성공 transfer당 원장은 반드시 2개이며 ER의 다수 표기만으로 이 조건을 강제했다고 주장하지 않는다.

## 2. 트랜잭션 절차

격리 수준은 READ COMMITTED. 유효한 입력에 대해 다음 전체를 하나의 DB 트랜잭션으로 처리한다.

1. 인증 actor와 정규화된 from/to/amount/currency의 canonical hash를 결정한다.
2. BEGIN 후 actor+key를 UNIQUE INSERT ... ON CONFLICT DO NOTHING으로 선점한다. hash와 최종 결과를 이 트랜잭션 안에서 완성한다. 요청 선점만 별도 commit하지 않는다.
3. 중복이면 INSERT가 다른 트랜잭션의 완료를 기다린 뒤 새 statement로 결과를 조회한다. hash 불일치는 409, 일치하면 기존 결과다. lock timeout은 503 미확정이다. 아직 확인되지 않은 행을 성공으로 만들지 않는다.
4. 출금계좌는 actor 소유 조건으로 조회한다. 수취계좌 ID를 확인한 뒤 두 계좌를 UUID의 일관된 오름차순으로 FOR UPDATE 잠근다. 잠금 뒤 소유권·존재·잔액을 다시 검증한다. v1에서 계좌 소유자 변경·삭제는 제공하지 않는다.
5. 잔액 부족/수취 한도 초과는 잔액·원장 변경 없이 request의 REJECTED 결과를 완성하고 commit한다. commit 결과 불명확이면 거절도 미확정으로 취급한다.
6. 성공이면 출금 balance−amount, 입금 balance+amount, transfers 1행, ledger_entries 2행(−amount,+amount), request SUCCEEDED·불변 응답을 기록한다.
7. COMMIT 성공 및 요구한 동기 내구성 확인 이후에만 201을 반환한다. 연결 소실·commit 대기 취소를 자동 rollback 증거로 삼지 않는다.

CHECK/UNIQUE/FK는 단일 행/참조 조건을 방어한다. 두 원장 합 0·정확히 2행·잔액과의 일치는 일반 CHECK만으로 교차 행에 강제하지 않는다. 단일 트랜잭션과 자동 정합성 검사로 검증하고, 앱 DB 계정의 사용 경로를 제한한다. 추후 DB 함수 전용 권한은 강화 대안이다.

## 3. 불변식과 독립 검증

| ID | 불변식·검증 기준 |
|---|---|
| I01 | 모든 account.balance≥0, 상한 이내 |
| I02 | Σ(balance)=seed 완료 시 전체 잔액 합, 신규 자금 유입 없음 |
| I03 | 각 성공 transfer는 원장 정확히 2행, 합계 delta=0 |
| I04 | 출금 원장은 −amount, 입금 원장은 +amount, 계좌가 transfer의 두 계좌와 일치 |
| I05 | 각 계좌 balance=opening_balance+Σ(delta), 고아 원장/이체 없음 |
| I06 | actor+key마다 성공 transfer 최대 1건, 성공 request와 transfer 1:1 |
| I07 | 클라이언트가 성공 응답을 받은 transfer_id 집합이 장애 후/복원 후 DB에 존재하는지 대조 |
| I08 | REJECTED request에는 해당 transfer·원장이 존재하지 않음 |

검증은 작업을 멈추고 대기 중 요청을 정리한 뒤 consistent snapshot에서 실행한다. 부하 중 각 테이블을 서로 다른 시점에 읽고 불일치로 오판하지 않는다. 복구 시 I07의 누락 건수는 RPO 지표와 함께 보고한다. 백업 복원은 최근 성공 거래 일부가 없어질 수 있으므로 HA의 무손실 목표와 같은 판정으로 섞지 않는다.

## 4. 경합·제한시간·연결

- DB pool은 App당 max 10, 기본 합20·S2 합30. max_connections 초기안100, 운영·복제·백업·exporter용 여유 최소20. 실제 메모리·connection 사용을 측정한 뒤 조정한다.
- 초기값: pool 획득 500ms, lock_timeout 1s, statement_timeout 3s, 요청 전체 5s. Edge 응답 timeout 6s. 최종값은 실제 드라이버·복제 대기 동작을 시험해 고정한다.
- 제한시간이 commit 후 발생할 수 있으므로 statement_timeout을 거래 취소 보장으로 설명하지 않는다. 죽은 연결은 pool에서 제거한다. DB가 불명확한 상태인 연결을 재사용하지 않는다.
- deadlock/serialization 등 DB가 rollback을 확인한 경우에만 동일 key로 전체 트랜잭션 최대2회 재시도한다. timeout을 보고 새 key로 이체하지 않는다.
- hot account 경합 시험은 일반 균등 부하와 별도 run_id. 양방향 이체에 동일 잠금 순서를 사용해 deadlock 가능성을 줄인다.

## 5. 복제·장애·복구 설계

Primary1 + Standby1, streaming replication과 synchronous_standby_names의 지정 Standby, synchronous_commit=on을 설계 기준으로 삼는다. 실제 sync_state와 WAL durable 확인 전 동기 복제 완료라고 쓰지 않는다. 금융 읽기는 Primary만 사용한다. 동기 Standby가 끊기면 쓰기가 대기할 수 있으므로 이체 admission을 중단하고 경보한다. 무단으로 async로 내리지 않는다.

수동 DB 전환은 선택 확장 시험이다. old Primary의 쓰기·앱 접근을 확실히 격리(fencing) → 단일 writer·Standby replay 확인 → 승격 → 모든 App endpoint 전환 및 기존 pool 종료 → 새 동기 Standby 복구 → 쓰기·불변식 확인 순서다. fencing이 불명확하면 승격을 중단한다. 승격만 하고 동기 파트너가 없는 상태에서 쓰기가 재개된다고 가정하지 않는다. 일시 비동기 모드가 필요하면 사용자 결정·위험·구간을 별도 기록하며 무손실 보장을 하지 않는다.

복제는 백업을 대신하지 않는다. 10분마다 일관 snapshot dump를 생성해 Ops의 별도 볼륨에 암호화 보관한다. 평문 파일 대신 암호화 파이프로 전송하고, 종료코드·완성 manifest·해시 확인 뒤 최종 이름으로 확정한다. 기본 보관 최대6세트·24GiB(먼저 도달하는 조건), 신규 성공 확인 전 마지막 유효 세트를 지우지 않는다. 백업 크기/시간이 예산을 넘으면 주기·보관·PITR 대안을 재설계한다.

백업 목표는 dump+전송+암호화 ≤5분이다. 10분 주기+5분 완료가 RPO15분을 자동 보장하지는 않는다. snapshot 시점과 실제 복원된 연속 거래 경계를 측정한다. 복구용 임시 VM은 별도 망 통제·새 data volume에서 사용하며 live DB에 restore하지 않는다. 역할/권한·DB 설정·앱 이미지·암호화 복호화 키도 별도 복구 경로가 필요하다.

공식 참조와 기술적 근거는 [stage3-sources.md](stage3-sources.md)의 P01~P05를 따른다. 위 timeout·용량·pool 값은 이 프로젝트의 초기 설정안이다.
