# 11단계 S1 실행 전 검토 — 준비본, 실측 미완료

상태: `T08 READY_FOR_USER_REVIEW_AND_EXECUTION`. 이 문서는 장애 시험의 실행 결과가 아니다.
10단계 기준: 앱2대·동기 DB, 20고객/40계좌, 이체805/원장1610. 현재 값은 실행 전 다시 읽는다.

## 검토할 중단 범위

| 항목 | 실행할 내용 |
|---|---|
| 소유 배포 | vb-t05-a832d26f5cb0, Solid Cloud VPN의 기존 가상 인터넷뱅킹 |
| 대상 | app1/app2의 기존 Compose `app` 컨테이너만 |
| 비교 A | app2를 관리상 중지하여 앱1대 제공 상태를 만든다. 정상60초 후 app1을 `docker stop --time 0`으로 강제 중단, 120초 후 시작, 정상 구간 약60초 관찰 |
| 비교 B | 앱2대 제공 상태에서 동일20업무/s. 정상60초 후 app1만 같은 방식으로 중단, 120초 후 시작 |
| 예상 영향 | A는 약2분 동안 업무 중단이 예상된다. B도 감지·전환 중 일부 요청 실패/미확정이 가능하다. 두 비교 사이 앱2대를 복구·검증한다 |
| 가상 자금 | 기존 합성 고객이 자기 계좌 사이 가상1원을 방향 교대로 이체한다. 거래 이력은 누적된다 |
| 변경 제외 | VM 전원·Terraform·DB 역할·Edge 설정·이미지·방화벽·데이터 초기화·복원·Git 변경 없음 |
| 예상 시간 | 약10~13분, 실제 소요에 따라 달라진다. 부하 구간은240초×2. 이전10단계10분 상한을 이번 단계에 적용하지 않음 |

**VM 전원 장애가 아니라 앱 컨테이너의 갑작스러운 종료 시험이다.** 물리 서버·OS·네트워크 장애 내성이나 Edge SPOF 해결을 주장하지 않는다. `docker stop --time 0`을 사용하여 기존 unless-stopped 자동 재시작과 구분하고 장애를 유지한다. 단일 앱 비교는 할당 VM 수를 줄이는 것이 아니라 앱2를 중지한 제공 상태 비교이다. 코드/Terraform 변경이 없으므로 TF diff는 없음으로 기록하며 실행 타임라인의 운영 명령을 설계 비교 근거로 쓴다.

## 실행 전 검사와 복구 경로

- VM의 노드/역할 파일·배포 경로·Compose 라벨·현재 T06 이미지 ID·restart policy를 확인한다. 알려진 상태와 다르면 중단한다.
- DB 동기복제·총액400억 가상 원·정합성, 디스크90% 미만·OOM 없음, 30분 이내 보호 백업의 파일 해시, 기존 PC의 복호화 개인키 존재를 확인한다. 키 내용은 출력하지 않는다. 키와 백업의 실제 복호화 일치 검증은9단계 증거이며 이번에는 재복원을 하지 않는다.
- 중단 전에 해당 VM에 **10분 뒤 정확한 기존 컨테이너를 시작하는 systemd timer**를 예약하고 active를 확인한다. PC/VPN이 끊겨도 VM이 살아 있으면 동작한다. VM 또는 systemd 자체 장애에는 이 복구 장치가 작동하지 않는다.
- 정상 경로에서는120초 후 컨테이너를 시작한다. 종료·오류·Ctrl+C에서도 양쪽 앱 시작을 시도하고, 시작 확인이 실패하면 예약 timer를 남긴다.
- DB 정합성 오류·동기복제 소실·디스크90%·OOM·관측 불가 시 중단하고 복구한다. 예상 장애 구간에는 정상 시험의 실패율10% 규칙을 그대로 적용하지 않는다. 그 밖의 오류는 즉시 중단한다.
- 기존 SSH/호스트키/인증자료를 그대로 사용한다. 키 ACL 변경이나 새 권한 요청을 수행하지 않는다.

## 실행

기존 사용자 PowerShell에서 VPN을 유지한다. 아래 준비본 경로가 존재하는 상태에서 실행한다.

읽기 전용 사전 점검(중단·부하 없음):

```powershell
& 'C:\workspace\virtualbank-stage11-20261212\Run-Stage11.ps1'
```

위 중단 범위를 확인하고 S1 실행을 승인할 때:

```powershell
& 'C:\workspace\virtualbank-stage11-20261212\Run-Stage11.ps1' -Execute -Approval 'S1-APP-CONTAINERS-ONLY'
```

실행 명령도 사전 검사를 다시 수행한다. 검사 실패 시 장애를 주입하지 않는다. `STAGE11_MEASUREMENT_COMPLETE`는 관측 자료 수집·정합성 확인 완료이며 목표30초 달성과 구분한다. 목표 실패를 성공으로 바꾸지 않는다.

비상 복구(실행 출력 또는 results/latest.json의 실제 token 대입):

```powershell
& 'C:\workspace\virtualbank-stage11-20261212\Run-Stage11.ps1' -RecoverOnly -Token '<실제 t08-... token>'
```

이는 컨테이너 시작만 한다. SSH가 불가능하면 VPN을 복구하고 재시도하거나 각 VM 콘솔에서 다음을 실행한다.

```bash
# app1 VM에서. app2 VM에서는 경로의 app1을 app2로 바꾼다.
sudo docker compose -f /opt/virtualbank/t05/vb-t05-a832d26f5cb0/app1/compose.yaml start app
```

복구 뒤에는 서비스 write-ready·양쪽 앱 분산과 DB 정합성을 다시 확인해야 한다. `-RecoverOnly` 자체는 컨테이너 시작 확인까지만 수행한다.

## 측정과 결과 해석

- 기존 CA 검증을 유지하는 Node HTTPS open-arrival20업무/s, 조회50%·내역30%·이체20%. 로그인·probe·by-key 결과조회·중복방지 재요청은 업무 분모에서 제외한다. k6 결과라고 쓰지 않는다.
- 독립 연결 풀의 write-ready probe를1초마다 예약한다. 느린 probe는 중복 실행하지 않아 간격이 길어질 수 있으며 원자료에 남는다. 연속성 판정은 실패 또는1.75초 초과 간격에서 초기화한다.
- 장애 요청 시각→성공 probe10회 연속 완료가 전환 시간이다. B는 살아 있는 app2의 응답만 인정한다. 첫 성공 시각·수동 복구 후10회 완료도 별도로 계산한다. 기준 시각은 동일 PC 시계이므로 VM 간 시계 차이로 전환 시간을 계산하지 않는다.
- 전/장애/후 구간의 RPS·TPS·HTTP/의미 오류·operation별 전체/성공 p95, scheduled/dropped를 보존한다. dropped가 생기면20RPS 제공 성공이라고 단정하지 않는다.
- 10초 간격 전VM CPU/RAM·DB/복제·Ops 경보와 정합성을 수집한다. 부하계 CPU는 한 코어 대비 값이다. Edge에서 실제 backend DOWN/UP 로그의 시각·대상·상태만 추출하며 원문 접근 로그는 제출하지 않는다.
- 성공 응답 transfer ID 및 장애 후 by-key로 회수한 성공ID를 DB에서 검사한다. 미확정 요청은 key 조회만 수행한다. 404는 조회 시점 최종 결과 없음이며 미실행/rollback 보장은 아니다. 별도1개 성공 key를 동일 본문으로 재요청하여 같은 transfer ID와200 응답을 확인한다. 강제 commit 전/후 hook 검증이나 모든 미확정의 영구 부재를 입증하는 시험은 아니다.
- 각 조건 종료 뒤 양쪽 앱을 시작하고 HTTPS 마지막20회 성공·양쪽 앱 관측·거래 정합성을 확인한다. 설정 해시가 처음과 같아야 완료된다.

## 증거와 후속 작업

`results/latest.json`이 최근 실행 결과를 가리킨다. run 폴더에는 사전 검사, identity-before/after, 실제 timeline.jsonl/md, 조건별 requests/probes/resources.jsonl, summary.json, analysis.json, reconciliation.json, final-invariants.json, restored-https.json을 남긴다. 인증자료·계좌·key·성공ID는 `local-private`에만 남긴다.

완료 후 `results/<token>/Stage11-Execution-Review.json`의 안전 JSON을 전달한다. 실측을 감사한 뒤 전후 비교·분 단위 타임라인·근본 원인/재발방지 포스트모템·완료 ZIP/인계/최종 검사를 생성한다. 지금은 실측 전이므로 이들을 완료로 작성하지 않는다. 비교는 한 쌍이며 반복 재현성이나 장시간 SLO를 주장하지 않는다.

## Revision 1 — backup preflight fix

Corrected the backup receipt field to filename and file location to t06-ops/backups, matching the deployed T06 writer. Twelve local tests pass. The 23:33 KST attempt stopped before any interruption. Existing approval scope and execution command are unchanged.
