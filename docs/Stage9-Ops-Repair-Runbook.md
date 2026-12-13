# 9단계 쓰기 준비 상태 수정 및 재개

상태: PREPARED_NOT_APPLIED. 로컬 회귀 시험36개 PASS.

## 실제 관찰과 원인 가설

사용자 진단 JSON에서 암호화 백업 PASS, DB sync=true/lag=0, 두 타이머 active, 대시보드 active를 확인했다. 두 앱의 write-ready HTTP 요청은 오류였다. 아직 두 앱 계정으로 직접 통계 가시성 차이를 비교하지 않았으므로 원인을 실환경에서 확정했다고 쓰지 않는다.

앱은 vb_runtime으로 `pg_stat_replication.state/sync_state`를 직접 검사한다. PostgreSQL은 일반 사용자가 다른 역할 세션의 통계 일부를 읽을 때 NULL을 반환한다. db2 WAL sender의 역할은 vb_replication이며, vb_runtime에 광범위 통계 조회 권한은 없다. owner/monitor는 sync를 보면서 앱만 false를 보는 현상을 설명하는 원인이다.

수정 실행은 먼저 실제 app1/app2에서 runtime 직접 조회 false, broad_stats=false, require_sync=true, primary/on/partner 존재를 확인한다. db1 owner가 db2 streaming/sync를 확인해야 다음 변경으로 진행한다. 예상과 다르면 변경하지 않고 진단 JSON으로 중단한다.

## 수정 범위

1. 인자 없는 `virtualbank.synchronous_replica_ready()`를 만든다. SECURITY DEFINER 소유자는 vb_owner, search_path는 pg_catalog로 고정하고 db2 streaming/sync 여부만 boolean으로 반환한다. PUBLIC 실행권한을 회수하고 vb_runtime에만 실행권한을 준다. pg_monitor/pg_read_all_stats를 앱에 부여하지 않는다.
2. PC에 있는 기존 앱 image ID에서 실제 service.js를 읽고, 복제 검사 SQL 표현식 **한 곳만** 함수 호출로 바꾼 파생 이미지를 만든다. 기존 의존성·계정·인증·이체 로직·require_sync를 유지한다. 외부 패키지 다운로드는 없다. 실제 image ID와 원본/수정 JS 해시를 증거로 남긴다.
3. app1→app2 순서로 이미지를 전환한다. 변경 전 compose를 보존하고 매 앱마다 실제 write-ready=200/synchronous-required를 확인한다. 한 앱이 실패하면 다음 앱을 바꾸지 않는다.
4. ops collector가 readiness와 metrics를 독립적으로 수집하고 각각 HTTP 상태코드를 기록하도록 수정한다. write-ready503 때문에 정상 metrics까지 false로 처리하던 관측 오류를 수정한다.
5. 디스크 초기화·패키지 설치·역할 생성을 **건너뛰고** ops1/start부터 이어간다. 예약 백업·경보 발동/해제·인증 복호화·격리 복원·HTTPS 업무·live 정합성을 수행한다.

기존 DB 데이터·복제 설정·키·백업 자격증명·방화벽을 변경하지 않는다. DBhelper 생성은 유일한 새 DB schema 변경이며 업무 데이터는 보존한다. 가상37원 업무 smoke는 기존 검토 범위와 같다.

## 실행

`Stage9-Ops-Repair-Review.json`의 SHA256을 사용한다.

```powershell
& 'C:\workspace\virtualbank-stage9-20261212\Repair-Stage9Ops.ps1' -ReviewedSha256 '<복구 검토 SHA256>'
```

처음 수정 단계에서 멈추면 `results/Stage9-Ops-Repair-Execution-Review.json`을 확인한다. 남은 9단계 시험에서 멈추면 `results/Stage9-Ops-Execution-Review.json`을 확인한다. 출력되는 안전 JSON 경로 하나만 공유하면 된다.

`Run-Stage9Ops.ps1` 원래 명령은 다시 실행하지 않는다. 일부 단계가 이미 수행됐고 소스도 수정됐다. 이번 전용 재개 경로만 사용한다.

## 보존·인계

- 원본 compose와 collector: 각 게스트 `/opt/virtualbank/t06/repair-v1`.
- PC 파생 이미지·원본/수정 code·이미지 manifest: 보호된 `local-private/T06-ops`.
- D:의 소스는 이번 세션에서 읽기만 했다. TS 수정본은 `source-fix/app/src/transfers/service.ts`, DB 운영 migration은 `003_sync_ready.sql`로 인계한다. SQL은 vb_runtime 생성 **후** T06 운영 단계에서 실행한다. 초기 부트스트랩 migration 목록에 무조건 넣지 않는다.
- 이미지/compose 변경은 제출 소스와 배포 manifest에 최종 병합해야 한다. 이전 이미지 ID가 최신이라고 인계하지 않는다.
- 실패 시 디스크/부분복원/역할/키를 삭제하거나 동기 요구를 낮추지 않는다. 백업과 복구 경로를 보존하고 실제 성공 phase를 확인한다.

## 관찰된 AI 오류

1. 일반 앱 역할이 복제 세션 통계를 모두 볼 것이라고 가정하여 require_sync=true에서 정상 복제를 거절하는 검사식을 작성했다. 실제 owner/monitor sync=true와 앱 HTTP 오류가 불일치를 드러냈다. 실행 전 역할별 조회 차이를 확인하고 제한된 boolean 함수를 사용하도록 수정했다.
2. 앱 전환 후 health/ready만 검사하여 write-ready 오류를 놓쳤다. 이후 ops collector가 이를 발견했다. 전환 완료 조건을 write-ready200/synchronous-required로 강화하고 동기 미충족·standby·read-only·durability-off·partner 없음 거절 회귀를 추가했다.

증거: 진단 JSON, 복구 실행 JSON의 runtime_before/owner_before, 최종 write-ready와 HTTPS 업무 검사. 실행 전에는 runtime_before 증거를 이미 얻었다고 기록하지 않는다.

공식 근거: https://www.postgresql.org/docs/18/monitoring-stats.html (Viewing Statistics). Python/Node/cryptography 및 기반 앱 이미지의 기존 라이선스·의존성을 유지한다.
