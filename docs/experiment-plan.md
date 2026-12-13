# T02 SLO·실험·증거 수집 계획

2026-12-11 KST. 모든 시험 NOT_RUN. 목표·절차이며 결과·타임라인·성공 횟수가 아니다. 실제 측정은 T07~T10, 기능 시험은 T03 이후에 수행한다.

## 1. 공통 조건

- run_id는 날짜/시험/trial을 구분한다. manifest에는 코드 commit(없으면 archive SHA256), 이미지 digest, Provider/도구 버전, 프로파일·app_count·VM/볼륨 사양, DB 설정/size, seed/hash, 인증 조건, k6 위치·VPN 경로, clock offset, cache 조건, 변경점을 기록한다.
- 데이터는 매 trial 전 같은 snapshot으로 복원하거나 동일 seed로 재생성한다. 10,000고객/20,000계좌/과거이체200,000건, 초기 계좌당1,000,000,000원 가상 자금. seed 완료 후 불변식과 전체 합계를 확인한다.
- 서로 다른 시험 계정의 계좌쌍으로 금액100원을 양방향 순환 이체해 고갈을 피한다. 정상 부하에서 의도한 잔액 부족/4xx가 발생하면 데이터·권한 조건부터 검토한다. hot account 경합은 별도 시험이다.
- 1 iteration=1 업무 요청. 잔액/내역/이체를 각각 arrival-rate 시나리오로 분리해 10/6/4 및100/60/40 요청/s를 적용한다. setup/login/CSRF/재로그인·독립probe·by-key retry는 별도 operation/tag로 집계한다.
- VU별 인증 쿠키와 synthetic user fixture를 사용한다. JWT15분 만료 때문에 장시간 시험은 약10분마다 정상 재로그인/CSRF 재발급을 수행하고 auth 트래픽을 따로 보고한다. 새 VU 인증 시간·제한에 따른 dropped 발생도 기록한다. 정상 이체 POST에 업무 retry를 섞지 않는다.
- key는 run/scenario/iteration마다 UUID로 고유하게 생성하고 재시도 시험만 같은 key를 사용한다. 부하계의 key·응답 성공 ID 원본은 비공개 보존하며 제출용은 가상 ID/요약으로 마스킹한다.
- PC와 VM 시간동기 상태를 확인한다. 각 호스트 wall clock offset이 허용범위(목표100ms)를 넘으면 교차 로그의 정확도 한계를 표시한다. 로컬 경과시간은 monotonic clock을 쓴다.

## 2. 지표·산식·목표

| 지표 | 산식/집계 | 목표·주의 |
|---|---|---|
| 시도 업무 rate | 실제 시작한 업무 요청 / 측정초 | 목표20/200과 함께 표시 |
| 업무 성공률 SLI | status·schema·업무 검증 성공 / 실제 시도 | 정상30분 ≥99.9%, S2 ≥99% |
| 제공 부하 충족률 | 실제 시작 iteration / 예정 iteration | dropped_iterations 별도, 성공률과 함께 공개 |
| 예정 업무 대비 성공률 | 성공 업무 / (시작 iteration+dropped) | 도구 미발생 요청을 숨기지 않는 보조 지표 |
| 성공 RPS / 이체 TPS | 성공 업무 건수 /초, 신규 성공 transfer 수/초 | 성공 key replay는 신규 TPS에서 제외 |
| 조회/내역 p95 | operation별 end-to-end 업무 지연 | 정상≤300ms, S2≤700ms |
| 이체 p95 | operation별 end-to-end 업무 지연 | 정상≤500ms, S2≤1,000ms |
| HTTP 오류·업무 오류 | 각각 별도 counter | 5xx·timeout·잘못된 body·미확정·429 분리 |
| cache hit | hit/(hit+miss) | warm 상품 시험 ≥80% 목표, bypass/error 별도 |
| 앱 전환 시간 | 장애 시각→정상 probe 10회 연속 완료 | 1초간격, ≤30초 목표 |
| 전체 복구 RTO | 장애 시각→서비스/정합성 복구 선언 | 백업 복구≤30분 목표 |
| 복구 RPO | 장애 시각−복구된 연속 거래 경계 | ≤15분 목표, 손실 거래 개수 병기 |

HTTP 200만으로 업무 성공으로 집계하지 않는다. 이체201/동일key200을 구분하고 실제 DB의 transfer/원장과 대조한다. 지연은 성공 응답만의 p95와 전체 시도 지연을 둘 다 보존해 빠른 실패가 지연 개선처럼 보이지 않게 한다. 전체 p95가 필요하면 합칠 수 있는 원시 histogram/sample에서 다시 계산하며 trial별 p95 평균을 전체 p95라 부르지 않는다.

정상30분은 예정36,000업무이며99.9%의 수학적 오류 예산은36건이다. 실제 시도 수가 다르면 그 분모로 다시 계산하고 drop도 별도로 표시한다. 이 산술은 실측 성공률이 아니다.

## 3. 부하 발생과 유효성

smoke: 1~5VU·1분. 파일럿: 5/10/20/50/100/200 요청/s를 짧게 상승시켜 인증·VU·PC/VPN/서버 포화를 확인한다. 본 비교는 warmup60초 제외 + steady300초 + cooldown60초, 조건별3회. 정상 SLO는 별도20 요청/s steady1,800초 1회 이상이다. 장애 시험은 정상 steady와 분리한다.

k6 constant-arrival-rate를 사용하고 응답이 느려져도 목표 도착률을 유지하도록 VU를 산정한다. 초기 sizing은 operation rate×관측 iteration시간×여유율로 계산한다. 예를 들어200/s×5초=1,000개의 동시 iteration 요구는 상한 계산일 뿐, PC가 이를 감당한다고 가정하지 않는다. 파일럿으로 preAllocatedVUs/maxVUs를 정하고 실행 중 maxVUs 변경을 숨기지 않는다. rate pacing을 위한 sleep을 iteration 끝에 추가하지 않는다.

steady 중 dropped=0을 목표로 한다. drop이 생기면 PC CPU/메모리/VPN·VU 사용과 서버 지연을 함께 확인한다. PC CPU 지속80% 초과·VPN 포화·VU 설정 부족 run은 생성기 한계로 표기한다. 서버 지연 때문에 VU가 고갈됐을 수도 있으므로 모든 drop을 도구 탓으로 돌리지 않는다. 200을 실제 제공하지 못한 run을 200 달성으로 보고하지 않는다.

중단 조건: 정합성 오류1건 즉시 중단·증거 보존, DB/VM disk90% 이상, OOM, 업무 실패율10% 초과60초, 프로젝트 밖 영향 발견. 중단된 run도 결과로 남긴다. 실행 허용·대상·복구 경로는 해당 후속 단계에서 확인한다.

## 4. 기능·정합성 시험

| ID | 입력/상황 | 판정 |
|---|---|---|
| V-F01 | 정상/오류 로그인·logout·만료·CSRF | 계약 status, 권한 없는 거래 없음 |
| V-F02 | 타 고객 계좌/내역/key | 404, 정보·잔액 노출 없음 |
| V-F03 | 정상 본인 출금→가상 수취 | 한 transfer·두 원장·양쪽 잔액 변화 |
| V-F04 | 잔액 부족, 수취 상한 | 거절 결과 보존, 잔액/원장 불변 |
| V-F05 | 동일 actor/key 동시100회 | 성공 transfer1건, 동일 결과 회수 |
| V-F06 | 동일 key 다른 payload, 다른 actor 같은 key | 앞은409, 뒤는 격리된 범위 |
| V-F07 | 역방향 동시 이체·hot account | 음수/불균형 없음, 제한된 DB 재시도 |
| V-F08 | commit 전 종료 / commit 후 응답 전 종료 | 전자는 rollback 확인, 후자는 같은key 결과 회수. 미확정 구간 별도 |
| V-F09 | 0/음수/소수/지수/상한 초과 금액 | 400, DB 변경 없음 |
| V-F10 | 오류/HTTP/DB 로그 검토 | 토큰·본문·계좌·key 원문 없음 |
| V-PAGE | 같은 시각 항목·페이지 이동·limit 초과 | keyset의 누락/중복·권한 검사, 크기 제한 |
| V-INV | 모든 시험 전후 일관 snapshot | database.md의 I01~I08, 성공ID 대조 |

V-F08의 제어된 종료 hook은 시험 전용으로 설계한다. live 서비스에서 임의 프로세스 종료를 이번 문서만으로 실행하지 않는다.

## 5. V-BASE·V-SLO·V-CACHE

V-BASE: App2에서 정상20업무/s·3회. CPU·RAM·DB connections/locks·WAL·disk IO·네트워크·앱 지연을 수집하고 병목 가설을 기록한다. 인덱스 등 개선 시 한 번에 한 변수만 바꿔 동일 조건 재시험한다. V-SLO는 별도30분 실행이다.

V-CACHE: 금융 혼합 부하와 분리한 /products100요청/s의 전용 비교. 같은 상품 집합·순서·DB snapshot으로 OFF/ON을 각각3회 측정한다. ON은 namespace 새로 생성한 cold60초와 이후 warm300초를 분리하고 TTL60초를 유지한다. TTL·cache 제품 버전·명령 timeout·hit/miss/bypass·DB query 수·CPU·p95를 기록한다. cache가 정상일 때만 hit ratio로 분류하고 장애 우회는 별도 조건으로 시험한다. 개선율이 양수일 것으로 미리 쓰지 않는다.

## 6. V-S1 — 앱 서버 장애

비교 A: Edge1/App1/동일 DB·Ops, B: Edge1/App2/동일 DB·Ops. app_count와 Edge backend 변경을 Terraform/설정 diff에 연결한다. App 단일 장애만 주입하며 Edge/DB는 유지한다. 두 조건 모두 같은20업무/s와 독립1초 probe로 실행한다.

사전 계획 순서: ready/복제·백업·불변식 확인 → 부하 안정60초 → 대상 App의 VM 중지(1차) → 관측120초 → 사용자가 복구 → 거래·probe 회복 확인. A는 예비 App이 없으므로 수동 기동 전까지 지속 중단될 수 있다. B는 자동 backend 제외·전환 시간을 측정한다. 컨테이너 종료로 대체하면 VM 장애와 다른 시험임을 제목에 표시한다.

HAProxy 초깃값은 health check2초/fall2/rise2이며 실제 감지시간을 보장하지 않는다. readiness 실패를 감지하고 신규 요청을 정상 App에 보내도 진행 중 응답은 유실될 수 있다. 이체 retry/중복 검사는 별도 V-F08/미확정 회수로 추적한다.

목표: B의 전환≤30초, A 대비 장애구간 실패/지연 감소, 정합성 오류0. 측정: 장애 시각·backend down/up·첫 성공·10회 연속 성공 완료·불가용 probe수·실패업무수·RPS/TPS·p95·성공응답ID 보존. 연속 probe가 중간 실패하면 카운트를 다시 시작한다.

자동 전환 시간과 수동 복구 전체 시간, read probe와 실제 이체 성공률을 구분한다. 기본 경로의 Edge SPOF는 이 시험으로 해소되지 않는다. 시나리오 산출물은 scenarios/S1/{run_id}/에 실제 타임라인·마스킹 로그·diff·요약·포스트모템을 둔다.

## 7. V-S2 — 동일 업무의 10배 증가

비교 순서: A=App2/20 → B=App2/200 → C=선택 개선/200. 각 조건300초×3회, 같은 seed·거래 비율·인증·VPN·DB/monitoring 조건 유지. B가 이미 목표를 만족하면 그 결과를 기록하고 개선을 꾸미지 않는다. 성장 비용·여유를 확인하는 별도 App3 비교는 가능하다.

B에서 App CPU/queue가 주 병목이면 app_count2→3의 Terraform plan/diff를 기본 후보로 사용한다. DB lock/IO/connection이 병목이면 인덱스·pool·query 최적화를 우선 선택하고 App 추가가 해결책이라고 단정하지 않는다. 사이징 변경을 선택하면 실제 허용 offering과 교체/중단 위험을 먼저 plan으로 확인한다.

C는 동일200목표의 실제 발생rate/drop·성공률·operation p95·RPS/TPS·CPU/RAM/DB 대기·월 자원 비용·사용자당 비용을 B와 비교한다. 성공률은 %p 차이, 처리량은 증가율, 지연/비용은 감소율로 표시한다. 이전값0이면 비율을 계산하지 않고 절대차를 사용한다. TF 변경이 없는 최적화라면 그 이유와 설정/코드 diff를 제시한다. scenarios/S2/{run_id}/에 실제 근거를 남긴다.

## 8. V-RESTORE — 복구·RPO/RTO

기본10분 dump schedule에서 전송/암호화 완료와 snapshot 시각을 각각 기록한다. 백업실패/지연과 마지막 유효 snapshot age를 경보한다. period만 보고 RPO를 확정하지 않는다.

실험 중 독립 PC에서5초마다 순차 marker 이체를 보내 요청 시작·성공 응답 수신 시각과 transfer_id를 기록한다. 일반 부하의 성공ID도 별도 보존한다. 사용자가 지정한 가상 장애시각 이후 원본을 보존하고, 가장 최신의 완성·해시 검증된 백업을 별도 임시 DB에 복원한다. 복호화 키·역할/권한·설정·앱 접속 재구성 시간도 RTO에 포함한다.

복원된 marker의 가장 긴 연속 접두부를 구하고 마지막 marker의 요청시작~응답수신 구간을 실제 commit 경계의 관측 범위로 사용한다. RPO의 하한=tfailure−ack_received, 상한=tfailure−request_started를 제시하고 시계오차를 더해 보수적으로 판정한다. 단일 최대 recorded_at만으로 무손실을 주장하지 않는다. 일반 성공ID 집합의 누락수·금액 합계·불변식을 함께 검증한다.

전체RTO=장애→업무/정합성 검증 완료. restore 명령시간·임시VM 준비시간·앱 재연결시간을 하위 항목으로 기록한다. live DB overwrite나 live Standby에 restore하지 않는다. DB 수동 승격은 별도 선택 run이며 fencing·새 동기 파트너 구성 시간을 포함한10분 목표를 두되 달성 근거가 없으면 미달/미실시로 보고한다.

## 9. V-OBS·V-STATIC·V-REPRO·V-COST

- V-OBS: 15초 scrape, 외부1초 probe. App/backend down, Primary/복제 불가, backup snapshot age>15분, disk70/80%, connection/pool 사용을 대시보드와 경보 이력에서 확인한다. App down은30초 내 로컬 경보 목표. 타인에게 메시지를 보내지 않고 로컬 대시보드/본인 승인 수신 경로만 사용한다.
- V-STATIC: T04에서 fmt/validate/Checkov·비밀 검사를 실제 실행해 결과·조치·잔여 항목·Provider 검사 한계를 기록한다. Checkov 성공 명령은 environment.md의 가상환경 Python 형식을 사용한다. 사용자 정책을 추가하면 최소2개와 정상/위반 fixture를 시험한다. 정적 CI와 사용자정책을 필수와 혼동하지 않는다.
- V-REPRO: T10에서 프로젝트 소유·backup·state·증거 보존 후 plan을 검토하고 destroy→동일 코드apply→핵심업무/접근/정합성 smoke를 실행한다. 소요시간·잔류자원·새 seed/restore 경로를 구분한다.
- V-COST: [cost-model.md](cost-model.md)의 실제 자원량·단가·사용시간·실제/가정 청구 구분으로 계산한다. 가격 미확인은 null로 유지한다.

## 10. 결과 파일·미실행 표시

비공개 원자료는 local-private/results/{run_id}/에 둔다. 제출용 results/{run_id}/에는 비밀을 제거한 manifest.json, summary.csv/json, operation별 지연/histogram, 마스킹timeline.csv, invariant-check.json, 비용 산정 근거를 둔다. evidence/{run_id}/에는 마스킹 캡처·실제 명령/검사 결과를 둔다.

요약 열: run_id, condition, trial, target_rate, attempted_rate, successful_rate, transfer_tps, success_ratio, dropped_iterations, p95_by_operation, CPU/RAM/DB/WAL/disk/cache, recovery_seconds, data_loss_count, result_status. 미실행 수치는 null, result_status=NOT_RUN이다. 이번 T02에서는 측정 결과 파일을 채우지 않는다.
