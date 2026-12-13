# 13단계 전체 삭제·재생성 실행 절차

현재 상태: 격리 DB 복원 실측 성공, quota/권한/이미지 확인 성공, 전체 재생성 코드는 **실행 전 검토 상태**다. 전체 삭제·재생성 완료가 아니다.

## 확정 범위와 영향

- 서비스 VM: app1/app2/db1/db2/edge1/ops1 6대. DB1/DB2/Ops1 데이터 볼륨 3개. 별도 pilot 2대는 제외한다.
- 이 단계는 예정된 전체 서비스 중단이다. Edge와 양쪽 앱을 정지한 후 최종 백업을 만든다. DB1·동기 DB2·Ops1은 최종 백업/격리 복원까지 유지한다.
- 전체 destroy와 잔류 VM expunge 후 원본 데이터 볼륨·루트 볼륨으로의 롤백을 보장할 수 없다. 복구 원본은 PC 암호화 백업과 PC 전용 복호화 키다.
- 기존 원본 Terraform 6개 .tf 파일을 별도 C: 작업 경로에 복사해 사용한다. destroy와 create에서 같은 소스 해시를 사용한다. expunge=false 설정을 임의로 바꾸지 않는다.
- Terraform의 기존 full backend(state)는 D: 경로를 사용하며 실행 시 state가 갱신된다. D: 소스 파일은 수정하지 않는다. C:와 D:를 자동 동기화하지 않는다.
- 기존 plan의 expunge=false로 Destroyed 잔류 VM이 남으면, 승인 대상에 포함된 **기존 6개 ID에만** `expungeVirtualMachine`을 요청한다. Terraform state에서 이미 제거된 잔류 VM의 최종 회수 작업이며 콘솔로 새 인프라를 만드는 절차가 아니다. 사용자 API capability true를 실제 확인했지만 API 성공·반환 시간을 미리 보장하지 않는다.
- 실제 quota가 반환되기 전에는 생성하지 않는다. 리허설의 예상 quota/plan을 apply하지 않는다.

## 준비 자료

2026-12-13 01:27:42 KST 자료에서 CloudStack 4.19.2.0, user_expunge_recover_allowed=true, destroyed_vm_visible_to_user=true를 확인했다. app1/app2는 모두 `sha256:f1c8bc9e3d2c5c0cba15d3bf113e2824b540ad710c908c68b5184d15309ba4d5`다. 수정 archive SHA256은 `1cd7fa3505d29b4c7bb58b7c7cdface6da9394e8ed84168599471303d8de52b2`다.

기존 CA/인증자료/합성 fixture, PostgreSQL·HAProxy·기본 캐시 이미지와 수정 앱 이미지, snapshot-consistent 백업/복호화 키를 보존한다. 비밀 값은 보고서·콘솔 출력·전달 ZIP에 넣지 않는다.

## 단계별 명령

실행 전 VPN·기존 SSH 키·CloudStack 인증 환경변수가 있는 일반 사용자 PowerShell을 유지하고 다른 부하·배포·Terraform 실행을 중지한다. 각 단계 결과를 검토하고 다음 단계로 진행한다. `<HASH>`는 설명용 표기이며 실제 결과의 정확한 SHA256으로 대체한다.

### 1. 최종 검토 plan 준비 — 지금 실행 가능

```powershell
& 'C:\workspace\virtualbank-stage13-20261213\Run-Stage13Cycle.ps1' -Action prepare
```

이 명령은 소스와 도구 해시를 동결하고, 실제 기존 full backend에 대해 정상 plan 변화0건과 정확한 full destroy 대상을 검사한다. **조회·plan만 수행한다. 서비스 중단·apply·destroy는 없다.** 결과는 `results/Cycle-Approval-Review.json`. 기존 6VM/3data disks ID와 해시, 예정 중단·영구 손실·복구 경로를 사용자가 검토한다.

### 2. 중단·최신 백업·격리 복원 — 검토 후 승인 필요

```powershell
& 'C:\workspace\virtualbank-stage13-20261213\Run-Stage13Cycle.ps1' -Action begin -Approval '<destroy plan HASH>'
```

Edge→App1→App2를 정지하고 최신 스냅샷 백업을 PC에 보존·인증한다. 새 격리 DB에 복원해 동일 snapshot 행 수/원장 불변식/이체 ID/행 fingerprint를 검증한다. 운영 데이터가 바뀌거나 백업 검증에 실패하면 삭제하지 않는다. 결과 `results/Cycle-Final-Backup-Review.json`을 확인한다. 이 단계가 성공한 동안 서비스는 정지 상태다.

삭제 전 중단을 취소하려면 같은 해시로 `-Action abort`를 사용한다. 앱·Edge를 재시작하고 최종 백업 검증 승인을 무효화한다. destroy 시도 후에는 자동 재시작 abort를 금지한다. 부분 삭제 후 상태가 불명확한 VM을 임의로 기동하지 않는다.

### 3. Terraform full destroy — 명시적 실행

```powershell
& 'C:\workspace\virtualbank-stage13-20261213\Run-Stage13Cycle.ps1' -Action destroy -Approval '<destroy plan HASH>'
```

30분 이내 검증된 최종 백업·동일 PC 암호화 파일·동일 원본 state/plan·중단된 writer·변하지 않은 DB를다시 확인한다. 이어 Ops timer/service와 각 기존 VM의 소유 컨테이너만 정지하고 sync·데이터 mount 해제를 수행한 뒤 저장된 정확한 plan을 적용한다. 소유하지 않은 컨테이너가 있거나 mount를 해제하지 못하면 중단한다. Terraform destroy 완료 후 full state가 비었는지 확인한다. quiesce/destroy 시도 marker가 있으면 자동 재실행하지 않는다. 오류 시 보호된 로그와 실제 state/CloudStack API를 대조해 부분 상태부터 확인한다. quiesce를 시작한 뒤의 abort 재시작도 자동으로 허용하지 않으며 DB/복제 상태부터 확인한다.

### 4. 잔류 VM 회수·실제 생성 plan

```powershell
& 'C:\workspace\virtualbank-stage13-20261213\Run-Stage13Cycle.ps1' -Action reclaim-plan -Approval '<destroy plan HASH>'
```

성공한 destroy 기록 이후, 기록된 기존6개 ID가 Destroyed일 때만 잔류 VM expunge를 요청한다. 다른 ID/Running VM/새 VM에는 요청할 수 없다. 이미 보낸 job은 새로 제출하지 않고 상태를 조회한다. VM마다 최대10분 관찰 후 미완료면 중단한다. 실제 quota는 VM6/vCPU11/RAM22528MiB/볼륨9/Primary200GiB(20GiB reserve 포함) 이상이어야 한다. 반환 지연·권한 실패 때 임의 할당·한도 우회·추가 삭제를 하지 않는다. 필요하면 관리자에게 기록된 old ID와 job을 확인 요청한다.

이후 **실제 잔여 quota**와 existing_owned_capacity=0으로 create-only plan을 생성한다. 원본6개 소스는 바꾸지 않는다. `results/Cycle-Create-Review.json`의 6VM/3data disks/3local gates 및 새 plan 해시를 사용자가 검토한다.

### 5. 새 생성 plan 적용

```powershell
& 'C:\workspace\virtualbank-stage13-20261213\Run-Stage13Cycle.ps1' -Action create -Approval '<create plan HASH>'
```

저장된 실제 plan만 적용한다. 실패 후 자동 두 번째 apply를 하지 않는다. 원본과 구분되는 신규 ID 및 서비스 동작이 확인되기 전 재생성 완료로 기록하지 않는다.

### 6. 신규 VM·호스트키 검토

```powershell
& 'C:\workspace\virtualbank-stage13-20261213\Run-Stage13Cycle.ps1' -Action inspect
```

state/API의 새 VM6개 ID·태그·network ID/IP·새 데이터 볼륨3개 attachment를 대조한다. 새 호스트키는 API로 식별한 새 IP에서 수집하고 원본 known-hosts를 수정하지 않는다. `results/Cycle-New-Hosts-Review.json`의 fingerprint를 각 VM 콘솔 또는 별도 신뢰 경로와 비교한다. SSH keyscan만으로 호스트 신원을 보장하지 않는다. 검토가 끝난 뒤 새 known-hosts 파일 해시로 다음 단계에 승인한다.

### 7. 서비스·데이터·복제·백업·모니터링 복구

```powershell
& 'C:\workspace\virtualbank-stage13-20261213\Run-Stage13Cycle.ps1' -Action restore -Approval '<new host keys file HASH>'
```

실제 새 VM에서 cloud-init/노드·역할·SSH 정책·방화벽·root20GiB를 검사한다. 기존 CA로 새 IP SAN leaf 인증서를 발급하고 역할별 네트워크 주소/규칙을 다시 렌더링한다. 원래 이미지 해시와 수정 앱 이미지 해시를 사용한다. 새 볼륨 ID/serial·root제외·크기·시그니처 검사를 통과한 빈 데이터 볼륨만 초기화한다.

새 DB1은 **빈 schema만** 허용하며 최종 백업에서 복원한다. seed와 기본 init 도구를 호출하지 않는다. 원래 runtime 비밀번호로 최소 권한 role을 생성하고 schema/table/sequence 권한을 설정한다. 복원된 동기복제 boolean helper 소유자를 vb_owner로 하고 PUBLIC EXECUTE를 회수한 뒤 vb_runtime에만 허용한다. 원래 합성 fixture를 유지한다.

원장/이체/잔액과 snapshot/행 fingerprint를 확인한 후 db2를 새 pg_basebackup으로 구성하고 동기복제를 확인한다. 양앱 require_sync=true, ops 암호화 백업·timer·collector·경보·dashboard를 구성하고 **재생성한 백업 자체도 격리 복원**으로 검증한다. 그 후 Edge를 기동한다.

실제 HTTPS 로그인/계좌/37가상원 이체/같은 키의 양앱 재시도/내역/로그아웃과 내부 포트 차단을 확인한다. smoke가 새 이체1/원장2행만 추가했고 checkpoint의 성공 이체를 잃지 않았는지 검사한다. pilot state 및 Terraform 소스 해시를 다시 확인한다. 결과 `results/Cycle-Service-Review.json`과 timeline을 감사한 후 T10 완료 보고를 별도로 만든다.

## 측정·완료 판정

격리 복원 실측 19.062초는 이미 확인된 결과다. 전체 서비스 중단에서 최종 business/정합성/접근 검증까지의 시간은 이번 실행에서 별도 측정하며 plan·호스트키 검토 대기시간을 포함한다. 자동 재해 페일오버 RTO나 무중단 재배포 시간으로 쓰지 않는다. 쓰기 정지 checkpoint의 누락0건을 지속 쓰기 RPO0초로 확대하지 않는다.

회귀 시험27개와 새 IP를 가정한 인증서 SAN/복구 tar/파일 해시 및 Compose 설정5개를 로컬에서 검증했다. 추가 로컬 Windows PostgreSQL 통합 시험은 initdb가180초에 시간 초과돼 서버 기동 전 중단됐으며 성공으로 세지 않았다. DB 권한 재설정은 실제 restore 단계의 SQL 메타데이터·PUBLIC 권한·runtime 권한 검사로 검증하고 증거를 남긴다.

실제 클라우드 전체 cycle은 아직 미실행이다. 런타임의 새 IP/권한/이미지 로딩/설치/자원 회수에서 실패할 수 있다. 실패 시 해당 단계에서 멈추고 private 로그와 실제 자원을 확인한다. 코드 변경 시 승인 hash와 동결 tool hash가 무효화되므로 무검토 계속 실행을 허용하지 않는다.

## 새 채팅 인계

누적 기본 입력은 12단계 완료 ZIP이다. 이번 cycle 코드/계획/실행 evidence를 함께 사용한다. 기존 D: 배포 문서나 과거 T05 성공 JSON을 신규 자원 성공 증거로 대체하지 않는다. 복구 후 실제 관리 경로는 `Cycle-Approval-Review.json`의 run과 그 services/deployment.json, new-known-hosts 및 갱신된 D: full state다. 기존 배포 manifest와 known-hosts는 보존된 과거 기록이므로 새 자원에 자동 적용하지 않는다. 모든 private 자료·실제 plan·state·키·인증·dump는 전달/제출 ZIP에서 제외한다.
