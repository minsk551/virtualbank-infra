# VirtualBank 9단계 완료 및 10단계 인계

상태: **T06 / 9단계 DONE**, 사용자 PC 실제 결과 `STAGE9_COMPLETE` 확인.
완료 시각: 2026-12-12T22:31:52.698063+09:00 (KST).

## 실제 검증

| 항목 | 결과 |
|---|---|
| db1→db2 | FIRST 1 (db2), synchronous_commit=on, streaming/sync, 확인 시 lag=0 bytes |
| 양쪽 앱 | require_sync=true / T06, write-ready200, metrics200 |
| 암호화 백업 | ops1에서 RSA-OAEP-SHA256/AES-256-GCM; snapshot 일치; 개인키는 PC만 보관 |
| 주기 작업 | backup15분·collect30초 timer active, 대시보드 loopback HTTP 정상 |
| 예약 시험 | 5초 systemd 예약으로 새 백업 실제 생성; 15분 전체 간격 장시간 관찰은 별도 |
| 샘플 복원 | network=none 별도 DB, 고객20/계좌40/이체204/원장408; snapshot 행수/총액 일치 |
| 샘플·운영 정합성 | 음수·불균형·원장 방향·잔액·요청 연결 위반 모두0, 총액40,000,000,000원 유지 |
| 경보 | 통제된 시험 조건 FIRING→RESOLVED 실제 기록; 서비스 장애 주입/외부 통지는 없음 |
| HTTPS 업무 | 25개 PASS; 로그인·계좌·가상37원 이체·중복방지·내역·로그아웃·양쪽 앱 |
| 운영 최종 데이터 | 고객20/계좌40/이체205/원장410; 복원 snapshot과1개 이체 차이는 이후 업무 smoke 결과 |
| 코드 시험 | 로컬36개 PASS; 운영 financial 전체 회귀 재실행으로 표현하지 않음 |

## 실제 배포 변경

서비스 URL https://192.0.2.9 (Solid Cloud VPN).
db1 192.0.2.11, db2 192.0.2.13, app1 192.0.2.14, app2 192.0.2.10, ops1 10.0.13.119.
새 VM/볼륨/Terraform apply 없이 기존 예약 데이터 디스크를 검증 후 사용했다.
현재 app1/app2 image ID: `sha256:f1c8bc9e3d2c5c0cba15d3bf113e2824b540ad710c908c68b5184d15309ba4d5`.
기존 app 이미지에서 복제 검사 SQL 표현식만 바꾼 파생 이미지다. 이전 `fa79c25...`를 현재 앱 이미지로 재배포하지 않는다.
서비스·Compose는 기존 T05 디렉터리에 있으며 apps의 compose image만 변경됐다.
DB2: `/opt/virtualbank/t06/replication-v1/compose.json`.
Ops: `/opt/virtualbank/t06/ops-v1`, 데이터 `/srv/virtualbank/data/t06-ops`.

## 수정된 실제 AI 오류

앱 역할은 다른 역할의 복제 세션 통계를 읽지 못해 direct_sync=false였다. 같은 시각 owner는 sync=true였음을 실제 비교했다. 고정 search_path의 제한된 SECURITY DEFINER boolean 함수로 바꾸고 앱에 광범위 통계권한을 주지 않았다. 앱 전환 검증이 읽기 ready만 확인하던 문제도 write-ready 검증으로 보완했다. collector가 readiness HTTP 오류로 metrics까지 건너뛰던 관측 오류를 독립 수집으로 수정했다.

## 비공개 자료와 보존

기존 운영 프로젝트: `D:\College\Uni.3-2\[Infra]_Final_Task`.
이번 실행·증거·도우미: `C:\workspace\virtualbank-stage9-20261212`.
백업 복호화 개인키: 위 도우미의 `local-private/T06-ops/keys/backup-decryption-private.pem`.
state·SSH키·CA키·인증·원시 로그·dump·암호화 백업·실제 payload는 제출 패키지에서 제외했다. 개인키를 분리 보존하지 못하면 백업을 복원할 수 없다.
D:의 소스/문서는 자동 병합하지 않았다. 이 누적본은 공개 sourcefix를 적용한 전달본이며 D: 전체 덮어쓰기용이 아니다. `config/solid/t06/003_sync_ready.sql`은 vb_runtime 생성 후 T06에서 실행하는 운영 migration이다.
현재 실환경의 compose, 이미지 manifest, 개인키는 사용자 PC와 VM에 보존돼 있다. 인계 ZIP만으로 기존 자원의 소유권/인증을 복원할 수 없다.

## 한계와 다음 10단계

정식 서비스 RPO/RTO·재생성은13단계, S1/S2는11/12단계다. 자동 DB승격·장애 도메인 독립성·재해복구를 검증했다고 주장하지 않는다. 백업은 schema virtualbank 논리 백업이며 전역 역할·TLS·전체 VM 백업이 아니다. 백업 전부 보존/디스크 경보 상태이며 장기 retention 삭제는 미구성이다. 대시보드는 HTTP endpoint 검증, 브라우저 캡처는 아직 없다.
10단계는 정상 부하·캐시 OFF/ON·RPS/TPS·p95·오류율·자원 사용량을 실제 측정한다. 현재 배포 데이터는20고객/40계좌이며 로컬 full seed10000고객과 혼동하지 않는다. 데이터 규모를 늘리려면 보호 백업·동기 복제 영향·대상 변경을 검토한 뒤 결정한다. 현재 metrics는 counter/sum이며 p95 histogram이 아니다. k6 원자료로 latency 백분위수를 측정하고 부하 요청과 모니터링 요청을 구분한다.
전체 VM OS CPU/RAM은 아직 수집하지 않고 앱 process/DB/ops 자원만 확인했다. 성능 시험 전 필요한 수집을 보완한다. Cloud quota는21:15KST 조회값이 마지막 알려진 값이며 새 자원 변경 전에 다시 조회한다. 이번 단계는 부하·장애·destroy/apply·Git 쓰기를 실행하지 않았다.

## 주요 증거

`evidence/T06/Stage9-Ops-Execution-Review.json`, `Stage9-Ops-Repair-Execution-Review.json`, `Stage9-Replication-Execution-Review.json`.
각 파일은 사용자 PC에서 실제 생성된 안전 JSON을 복사했다. 생성한 타임라인은 이 JSON의 실제 UTC 시각을 변환한 것이며 새로운 실측을 합성하지 않았다.
