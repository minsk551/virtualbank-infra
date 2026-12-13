# 9단계: 백업·샘플 복원·모니터링 적용 검토

2026-12-12 KST. **DB 복제 완료, 본 변경은 PREPARED_NOT_APPLIED.**

## 확인된 완료 증거

21:33:10 KST 사용자 실행 결과에서 db2 streaming/sync, lag_bytes=0, db1 synchronous_commit=on 및 FIRST 1 (db2), app1/app2 T06 require_sync=true/readiness=true를 확인했다. PC의 변경 전 AES-256-GCM 안전 사본도 복호화 해시 검증을 통과했다. 이 결과만으로 백업·모니터링 전체 완료를 선언하지 않는다.

## 이번 변경

| 대상 | 변경 | 보호 조건 |
|---|---|---|
| ops1 데이터 볼륨 | state UUID `69ebedd0-7361-4b9e-b7d5-e7a863b5fb46`, 20GiB를 ext4로 초기화·영구 마운트 | state 연결/serial 일치, root/boot 제외, 파티션·서명 없음 재검사. 기존 데이터가 있으면 중단 |
| db1 역할 | vb_backup: schema SELECT 및 기본 읽기 전용. vb_monitor: pg_monitor 및 기본 읽기 전용 | 기존 ops1 /32 TLS HBA를 확인. 타 작업의 기존 계정이면 중단. runtime/owner 비밀번호 변경 없음 |
| 백업 | ops1에서 15분 간격 논리 백업. 동일 exported snapshot의 행수/총액과 pg_dump를 연결 | pg_dump→메모리 스트림→AES-256-GCM. 매 백업 AES 키는 RSA-OAEP-SHA256로 감쌈. 평문 dump 파일 생성 없음 |
| 복호화 키 | 보호된 PC 경로 `local-private/T06-ops/keys/backup-decryption-private.pem` | ops1에는 공개키만 전송. 개인키·덤프·인증 자료는 제출/공유 금지 |
| 샘플 복원 | 인증·복호화 성공 후 SSH stdin으로 별도 ops1 PostgreSQL에 복원 | network=none, 외부 포트 없음, 메모리512MiB/CPU0.5. db1/db2 덮어쓰기·승격 없음 |
| 검증 | snapshot 기준 행수·총액, 음수·원장 방향/합계·잔액·이체요청 연결 검사 | 현재 primary와 snapshot을 무조건 동일 비교하지 않음. 완료 후 샘플 컨테이너 stop, 데이터는 보존 |
| 수집 | 30초 간격 앱 상태/요청/오류/캐시/RSS, DB sync/lag/slot/연결, ops CPU/RAM/디스크 | 기존 허용된 내부 TLS 경로 사용. 방화벽/공개 ingress 확대 없음 |
| 대시보드 | ops1의 `127.0.0.1:9090`, 15초 화면 갱신, 24시간 수집 기록 상한 | SSH 터널로만 접근. 외부 CDN·분석기·알림 연동 없음 |
| 경보 | 앱/DB 동기상태, 지연16MiB 초과, slot lost, 백업20분 초과, 디스크10% 미만, ops 메모리90% 초과 | 로컬 영속 이벤트 로그·journal·대시보드로 확인. 이메일/Slack 발송 없음 |
| 시험 | 5초 일회성 systemd 예약 백업, 전용 경보 조건 FIRING→RESOLVED | 실제 운영 서비스 장애는 주입하지 않음. 시험 경보임을 명시. 정기15분 전체 간격 관찰과 구분 |
| 업무 smoke | 로그인→계좌→가상37원 이체/동일키 재시도→내역→로그아웃→live 불변식 | 합성 고객/자금만 사용. 새로운 부하·장애 실험 아님 |

새 VM/볼륨/Terraform apply는 없다. ops1의 기존 캐시와 db1/db2의 데이터·복제를 유지한다.

## 실행

`Stage9-Ops-Change-Review.json`을 검토한 뒤, 그 파일의 정확한 SHA256을 넣어 실행한다. SHA256 없이 실행하면 검토본만 준비하며 실제 원격 변경은 하지 않는다. 코드·state·payload 변경 또는 2시간 경과 시 적용을 거절한다.

```powershell
& 'C:\workspace\virtualbank-stage9-20261212\Run-Stage9Ops.ps1' -ReviewedSha256 '<검토 JSON SHA256>'
```

한 번 실패하면 표시된 `results/Stage9-Ops-Execution-Review.json`을 먼저 확인한다. 자동 포맷 재시도·백업 덮어쓰기·역할 삭제를 하지 않는다. 운영 상태를 읽고 필요한 phase만 복구해야 한다.

## 대시보드 접속 (적용 성공 후)

새 PowerShell 창에서 실행하고 창을 유지한다. 호스트키 검증을 끄지 않는다.

```powershell
ssh -N -o ExitOnForwardFailure=yes -o StrictHostKeyChecking=yes `
  -o 'UserKnownHostsFile=D:\College\Uni.3-2\[Infra]_Final_Task\local-private\T05\full-known-hosts' `
  -i "$env:USERPROFILE\.ssh\finsh_bastion" `
  -L 127.0.0.1:19090:127.0.0.1:9090 vbadmin@192.0.2.12
```

브라우저: http://127.0.0.1:19090

개인키는 `C:\workspace\virtualbank-stage9-20261212\local-private\T06-ops\keys\backup-decryption-private.pem`에 있다. 이 키를 잃으면 ops1의 암호화 백업을 복원할 수 없다. 제출물과 분리한 보호된 키 복구 사본을 유지한다. 키 내용은 대화에 보내지 않는다.

## 중단·복구와 한계

- 필요 시 `vb-t06-backup.timer`, `vb-t06-collect.timer`, `vb-t06-dashboard.service`를 stop/disable한다. 복제·앱의 T06 설정을 비동기로 되돌리지 않는다.
- backup 파일·개인키·ops1 데이터 볼륨·sample restore 데이터는 보존한다. 자동 데이터/역할/볼륨 삭제는 구성하지 않는다.
- 이번 프로젝트에서는 백업을 모두 보존하고 디스크 임계치를 경보로 감시한다. 장기 자동 retention 삭제는 미구성이다. 규모 확대 시 백업 증가량·보존 기간·비용을 다시 정해야 한다.
- 하나의 ops VM과 로컬 키 사본은 독립 리전 재해복구가 아니다. Windows PC가 없어도 암호화 백업과 수집은 계속되지만 복호화에는 PC의 개인키가 필요하다.
- 복원 평문은 PC 메모리에 최대512MiB까지만 허용한다. 더 큰 백업은 스트리밍 인증 후 안전한 임시 복원 처리로 확장해야 한다.
- 샘플 복원은 데이터 검증이며 서비스 재개까지 포함한 정식 RPO/RTO는 13단계에서 측정한다. 앱 전체 VM의 OS CPU/RAM, p95와 처리량은 10단계 측정 대상이다.

## 검증·출처

로컬32개 시험 통과 및 Node 구문 검사 통과. 변조된 암호문·metadata, 잘못된 키·비정상 헤더·메모리 한도·기존 백업 덮어쓰기를 거절하는 시험 포함. 실제 타이머/복원/경보 성공은 사용자 실행 증거를 받은 뒤 판단한다.

- PostgreSQL 18 pg_dump / exported snapshot: https://www.postgresql.org/docs/18/app-pgdump.html
- PostgreSQL snapshot functions: https://www.postgresql.org/docs/18/functions-admin.html
- cryptography GCM: https://cryptography.io/en/latest/hazmat/primitives/symmetric-encryption/
- cryptography: Apache-2.0 OR BSD-3-Clause, https://github.com/pyca/cryptography . ops1의 실제 설치 버전은 실행 결과 package 목록에서 확인한다.
- Python 표준 라이브러리: PSF License. PostgreSQL: PostgreSQL License. Docker/Moby·Compose: Apache-2.0. 기존 이미지 ID를 재사용하며 설치된 Ubuntu 패키지 버전은 실행 증거에 기록한다.
- 대시보드 HTML/JS와 암호화 envelope 코드는 이번 프로젝트에서 작성했으며 외부 디자인·차트 라이브러리를 복제하지 않았다. 기존 THIRD_PARTY.md와의 최종 병합은 완료 인계에 포함한다.

이번 로컬 검증에서 Windows cp949 기본 decoding 때문에 UTF-8 소스 검사 1건이 실패했고 명시적 UTF-8로 수정 후32/32 재검증했다. 실제 원격 장애나 성공으로 꾸미지 않는다.
