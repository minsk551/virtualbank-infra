# 9단계 T06: 진행 상태와 구현 검토안

2026-12-12 KST. 상태: **IN_PROGRESS / 현재 세션 SSH 접근 차단**.
8단계 실제 완료 증거는 확인했다. 9단계의 복제·백업·복원·경보 실행 성공은 아직 확인하지 못했다.

## 확인한 기준

- 실제 서비스는 edge1, app1/app2, db1, db2, ops1의 기존 6대다. 새 VM을 생성하지 않는다.
- 운영 db1의 PostgreSQL 18 데이터는 보존한다. 재시드·재포맷·원 생성 plan 재적용을 금지한다.
- db2는 복제용 예약 상태다. db2/ops1의 예약 볼륨은 실제 디스크 상태와 Terraform 소유 UUID 대조 후에만 사용한다.
- T05 원격 배포 디렉터리: `/opt/virtualbank/t05/vb-t05-a832d26f5cb0/<node>`.
- 기존 DB 설정에는 WAL replica, sender/slot 각 5, slot WAL 상한 2GB, db2 전용 replication HBA가 있다. 이것만으로 복제가 실행된 것은 아니다.
- 앱은 require_sync 검사와 동기 파트너 부재 시 쓰기 거절 로직을 이미 구현했다. 현재 T05는 require_sync=false다.
- D:의 task-status는 6~7단계 상태다. 최신 T05 완료 JSON과 완료 인계문을 우선한다. D: 파일은 이번 세션에서 변경하지 않았다.

## 다음 변경의 구체적 범위

| 대상 | 구현 내용 | 검증 및 복구 경로 |
|---|---|---|
| db2 | Terraform state의 볼륨 UUID와 lsblk serial 일치, root 제외, 서명/마운트 확인. 비어 있는 소유 볼륨에만 복제 데이터 생성 | 기존 파일/서명 발견 시 중단. db1 데이터는 변경하지 않음 |
| db1→db2 | 전용 vb_replication LOGIN REPLICATION, SCRAM, db2 /32 HBA, verify-full TLS. pg_basebackup -R로 standby 생성 | db2 recovery=true, receiver streaming, db1 application_name=db2 및 sync_state=sync 확인 |
| db1 | db2가 따라잡은 후 synchronous_standby_names='FIRST 1 (db2)', synchronous_commit=on 유지 | 복제 확인 전 동기 대기 강제 금지. 변경 전 설정 파일과 역할 상태 보존 |
| app1/app2 | 한 대씩 require_sync=true 및 T06 설정으로 전환 | 각 앱 readiness·업무 smoke 확인 후 다음 앱. standby 부재 시 이체 503, 읽기 정책 명시 |
| 암호화 백업 | 전용 vb_backup 최소 SELECT/필수 시퀀스 권한, DB 밖 ops1에 암호화 저장. 백업 키는 백업 파일과 분리, 제출 제외 | snapshot/완료시각, 암호화 파일 SHA256·크기, 주기·보존, 실패 경보 기록 |
| 샘플 복원 | ops1 용량/메모리 확인 후 외부 포트 없는 격리 PostgreSQL 18 인스턴스. 운영 db1과 standby를 덮어쓰지 않음 | 복원 종료 후 총액·원장·행수·제약 검사. 백업 snapshot 기준 비교, 현재 primary와 무조건 동일하다고 가정하지 않음 |
| 모니터링 | 앱 요청/오류/캐시, VM CPU/RAM/디스크, DB 연결·복제·백업 최신성 대시보드. 내부 접근으로 제한 | 테스트용 경보 조건을 실제 발동·해제하고 시각·수신 로그 기록. 서비스 중단을 경보 시험으로 쓰지 않음 |

동기 standby 장애 시 성공 응답한 이체의 내구성을 우선하여 신규 이체를 거절한다. 자동 비동기 전환·자동 승격은 구성하지 않는다. 기존 primary fencing 없는 승격은 하지 않는다. 동기 복제는 백업을 대신하지 않는다. 독립 장애 도메인이나 자동 DB HA를 검증 완료로 주장하지 않는다.

## 점검 실행

VPN이 연결된 기존 일반 사용자 PowerShell에서 다음 한 명령을 실행한다.

```powershell
& 'C:\workspace\virtualbank-stage9-20261212\Inspect-Stage9.ps1'
```

이 명령은 기존 SSH 키와 고정 known_hosts를 사용한다. 호스트키 검증을 끄거나 권한을 변경하지 않는다. 여섯 VM의 노드/역할, 디스크·여유 공간, 실행 컨테이너 이미지 ID, db1의 읽기 전용 DB 상태를 확인한다. SELECT/SHOW 이외 SQL과 배포·포맷·재시작은 실행하지 않는다.

CloudStack 인증 환경변수가 현재 PowerShell에 있으면 자신의 계정 quota만 조회한다. 없으면 NOT_QUERIED로 남기고 키 입력이나 공유를 요구하지 않는다. quota 미조회 상태는 새 자원 사용 승인으로 취급하지 않는다.

공유할 결과는 `results/Stage9-Preflight-Review.json` 하나다. 비밀번호·연결 문자열·키·환경변수·고객별 데이터·원시 오류는 출력하지 않는다. SSH 장애이면 경로별 BLOCKED 원인 코드만 남긴다.

## 단계 완료 조건

- [ ] 실제 db1/db2 streaming 및 동기 확인, 양쪽 앱 T06 설정 일치
- [ ] 암호화 백업 DB 밖 보관, 키 분리, 주기 작업 성공
- [ ] 별도 샘플 복원과 거래/원장 정합성 확인
- [ ] 실제 대시보드·경보 발동/해제 증거
- [ ] 설정 변경·롤백·원자료 해시·라이선스·AI 오류 기록

이 문서는 9단계 완료 보고가 아니다. 10단계 부하 시험, 11~12단계 장애 주입, 13단계 destroy/apply 및 정식 RPO/RTO 시험은 실행하지 않았다.
