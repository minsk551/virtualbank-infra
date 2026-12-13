# T06 DB 복제 적용 검토

상태: PREPARED_NOT_APPLIED. 이번 세션에서 클라우드/게스트 변경은 실행하지 않았다.

## 관찰 결과

2026-12-12 21:15 KST 사용자 PC 점검: 6대 PASS, quota 조회 PASS.
db1 PostgreSQL 18.7 primary, 동기 커밋 on, 복제 파트너 없음.
가상 고객 20, 계좌 40, 이체 204, 원장 408, 음수 잔액 0, 총잔액=초기 총액.
이는 현 배포 데이터이며 full seed 10,000 고객이 배포됐다는 뜻이 아니다.

db2 추가 볼륨 `11524afc-c71d-45c9-ae92-b10cc26eb2e6`은 state상 db2 VM에 device_id=1로 연결됐고, 20글자로 잘린 virtio serial의 해시와 일치한다. 현재 파일시스템/마운트 없음. 포맷 전 실제 root ancestry·blkid·wipefs를 추가 확인한다.
ops1 예약 볼륨도 state UUID와 serial 해시가 일치한다. 이번 복제 적용에서는 ops1을 변경하지 않는다.

잔여 quota: vCPU 1, RAM 2048MiB, Primary 20GiB, VM 8, 볼륨 5. 이번 적용은 기존 자원만 사용한다. 패키지 설치와 이미지 적재는 db2 내부에서 이루어진다.

## 적용 범위

1. 기존 SSH/Unix socket 관리자 연결로 db1 논리 백업을 읽어 PC 메모리에서 AES-256-GCM 암호화하고 파일·키를 별도 비공개 디렉터리에 저장한다. 평문 dump는 디스크나 로그에 기록하지 않는다. 즉시 복호화 해시를 검증한다. 이 안전 사본을 정기 백업·복원 시험 완료로 세지 않는다.
2. db2 대상 볼륨의 UUID, 크기, root/boot ancestry, 파티션, 서명을 확인한다. 완전히 빈 대상만 ext4로 초기화하고 영구 마운트를 설정한다. 소유권/서명 충돌이나 부분 복제 데이터가 있으면 보존하고 중단한다.
3. db1에 전용 vb_replication 계정을 만들고 db2 /32 TLS HBA를 확인한다. 기존 계정이 다른 작업에서 만들어져 있으면 덮어쓰지 않고 중단한다.
4. db2에 Ubuntu 서명 패키지의 Docker를 설치하고 8단계 PostgreSQL의 동일 image ID를 검증해 적재한다. 사설 CA의 db2 인증서를 사용한다.
5. TLS verify-full pg_basebackup -R -X stream과 물리 slot `vb_t06_db2`를 사용한다. 기존 primary의 slot WAL 상한 2GB를 유지한다. basebackup 완료와 standby streaming을 확인한다.
6. db1을 `FIRST 1 (db2)`로 reload하고 실제 sync_state=sync를 확인한다. PostgreSQL 서비스 전체를 재시작하지 않는다.
7. app1, app2 순서로 require_sync=true / T06 설정 후 재시작·readiness를 확인한다.

이체는 동기 복제본을 요구한다. 복제본이 사라지면 신규 이체는 503으로 거절한다. 비동기 모드로 자동 완화하거나 DB를 승격하지 않는다. 이미 진행 중인 트랜잭션은 동기 커밋 대기/불확정 응답 가능성이 있으므로 동일 멱등키 조회·재시도 정책을 유지한다. 자동 장애 전환을 구현했다고 주장하지 않는다.

## 실행

`Stage9-Replication-Change-Review.json`의 대상과 변경 순서를 먼저 검토한다. 그 파일의 현재 SHA256을 `-ReviewedSha256`에 전달해 실행하면 검토한 변경을 승인한 것으로 처리한다. 코드·state·비공개 payload가 달라지거나 2시간이 지나면 적용하지 않는다.

```powershell
& 'C:\workspace\virtualbank-stage9-20261212\Run-Stage9Replication.ps1' -ReviewedSha256 '<검토 JSON의 SHA256>'
```

적용 없이 새 검토본만 준비하려면 같은 명령을 SHA256 인자 없이 실행한다. 새 검토본은 준비시각이 달라져 해시도 달라진다. 만료된 경우 Inspect-Stage9.ps1부터 새로 실행한다.

적용 결과는 `results/Stage9-Replication-Execution-Review.json`만 공유한다. 실제 비밀, DB dump, local-private, guest 실행 로그는 공유하지 않는다.

## 중단·복구

게스트 변경 전 원본 config는 각 노드 `/opt/virtualbank/t06/replication-v1/rollback`에 보존한다. 실패 시 어느 phase까지 성공했는지 JSON에 기록한다. 자동으로 디스크·slot·계정을 지우지 않고 내구성을 낮추는 롤백도 하지 않는다.

검토 후 복구가 필요하면 앱의 이전 T05 설정을 먼저 복원·확인한 후, db1의 이전 synchronous_standby_names 설정을 복원/reload하는 순서다. 이 변경은 동기 내구성 요건을 완화하므로 별도 복구 결정과 기록이 필요하다. db2 볼륨/부분 백업은 삭제하지 않는다. 운영 db1을 dump로 덮어쓰지 않는다.

## 남은 9단계

이번 실행이 성공해도 T06 전체는 IN_PROGRESS다. 이후 전용 최소 권한 백업 계정·ops1 암호화 정기 백업·키 분리·격리 샘플 복원·대시보드·경보 발동/해제·거래 smoke/전체 정합성 증거가 필요하다. 부하 시험, S1/S2, destroy/apply는 이번 범위에서 실행하지 않는다.

## 검증과 AI 오류 기록

- 로컬 단위 시험 18/18 PASS. 실환경 적용은 아직 미실행이다.
- 관찰된 AI 오류: 첫 점검 도구에서 lsblk JSON이 NAME 없이 평평하게 출력되는 경우 root 디스크와 파티션의 관계를 잃었다. 그 결과 data-disk 판단이 모호하거나 root 디스크를 blank-looking 후보로 표시했다. 이 관찰 결과로 포맷한 적은 없다.
- 수정: 점검에 NAME을 포함해 계층 출력을 유도했다. 실제 변경 도구는 serial 소유권에 더해 findmnt + lsblk -s로 root/boot ancestry를 독립 검증하고, 평평한 PKNAME 참조의 파티션도 거절한다. 두 형태의 위험 사례를 회귀 시험으로 확인했다.

## 공식 근거

- PostgreSQL 18 pg_basebackup: https://www.postgresql.org/docs/18/app-pgbasebackup.html
- PostgreSQL 18 standby/synchronous replication: https://www.postgresql.org/docs/18/warm-standby.html
- PostgreSQL 18 logical dump: https://www.postgresql.org/docs/18/backup-dump.html

구현에 Python 표준 라이브러리와 기존 cryptography 패키지를 사용한다. 이 단계에서 새 패키지를 제출 의존성에 추가하지 않았다. 실제 설치 Docker 패키지 버전은 실행 후 기존 프로젝트 THIRD_PARTY.md에 반영할 대상이다.
