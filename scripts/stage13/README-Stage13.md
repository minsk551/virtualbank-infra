> 최신 전체 재생성 실행 절차: `Stage13-Cycle-Runbook-20261213.md`. 아래는 최초 격리 복원 준비 시점의 기록이다. 현재 다음 명령은 `Run-Stage13Cycle.ps1 -Action prepare`이며 서비스 정지/삭제 전 최종 plan 검토 단계다.

# 13단계 T10 — 복원 측정 준비

상태: `READY_FOR_USER_PC_RESTORE / RECREATION_NOT_EXECUTED`. 13단계 완료가 아니다.

12단계 ZIP의 SHA256 `b2e8791a84c8c7851f9ef0896c2f8165e9878f84b939a75d4a5c315097fcef37`와 현재 남아 있는 동일 ZIP을 대조했다. 12단계 인계·최종 검사·AI 실행 계획과 안내서 3쪽을 실제로 확인했다. D: 운영 프로젝트는 읽기만 했고 자동 동기화하지 않았다.

## 지금 실행할 명령

VPN이 연결된 기존 일반 사용자 PowerShell에서 실행한다.

```powershell
& 'C:\workspace\virtualbank-stage13-20261213\Run-Stage13.ps1' -ExecuteRestore
```

이 명령은 운영 DB 조회, 최신 백업 조회/해시 검사, 암호화 백업의 PC 보존·인증 복호화, ops1의 별도 격리 DB 생성·복원·검증·정지, 운영 HTTPS 확인만 수행한다. Terraform apply/destroy, 운영 DB 덮어쓰기, 디스크 포맷은 하지 않는다. 격리 복원 컨테이너는 RAM 512MiB/CPU 0.5로 제한하고 network=none·포트 미공개로 실행한다. 복원 자료는 보존한다. 최초 실패 후 새 실행은 새 대상에 수행하므로 중단된 자료를 덮어쓰지 않는다.

마지막에 표시되는 `Stage13-Execution-Review.json` 내용만 전달한다. `.vbk`, 복호화 키, state, private 참조 데이터, 비밀번호는 보내지 않는다. 최신 백업이 30분보다 오래됐거나 운영 정합성·동기복제·디스크 여유 검사에 실패하면 복원을 시작하지 않는다. SSH 인증 실패면 VPN/일반 사용자 PowerShell의 기존 키 접근 상태를 확인하고 권한·호스트키 검증을 무작정 완화하지 않는다.

## 측정 정의

- 복원 소요 시간: 백업 선택 직전부터 PC 다운로드·인증 복호화·격리 DB 초기화·pg_restore·행 수/원장 불변식 검증 완료까지의 실제 단조시계 시간. 운영 서비스 장애 복구 RTO로 표시하지 않는다.
- RPO 관련 증거: DB 시계 기준 참조 시각과 백업 스냅샷 시각의 차이, 참조/복원 이체 ID 집합의 누락·추가 수. 스냅샷 노후도는 누락 commit의 시간 간격과 다르다. 거래가 없는 구간에서 누락 0이어도 지속 부하나 재해 시 RPO 0을 보장하지 않는다.
- 복원 행 수는 백업의 동일 스냅샷 수치와 대조한다. 음수 잔액·원장 불균형·잔액 불일치·멱등 요청 이상을 검사한다. 전체 테이블 행 fingerprint도 비교하되, 운영 데이터가 복원 중 변경됐는지를 함께 기록한다.
- 운영 서비스 RTO, 전체 destroy→apply, 재생성 후 서비스 검증은 아직 미수행이다.

## 복원 성공 다음 순서

복원 결과 감사 후 기존 CloudStack 인증 환경변수가 주입된 PowerShell에서 다음 조회 전용 준비를 실행할 수 있다. 아직 삭제 승인을 요청하거나 삭제를 실행하지 않는다.

```powershell
python 'C:\workspace\virtualbank-stage13-20261213\prepare-recreation.py' --restore-review '복원 성공 결과 JSON의 실제 절대 경로'
```

이 준비는 Terraform 코드와 state를 보호된 별도 경로에 복사해 정상 plan의 drift를 확인하고 full destroy plan을 생성한다. 원본 state/코드를 변경하지 않는다. 대상은 서비스 VM 6대와 데이터 볼륨 3개이며 pilot state는 제외한다. plan은 민감한 내용이 있으므로 전달하지 않고 `results/Recreation-Plan-Review.json`만 전달한다. 이 복사 state의 plan을 실제 운영 backend에 직접 apply하지 않는다.

전체 삭제에는 db1/db2 데이터와 ops1의 백업 저장소가 포함된다. 삭제 전 최종 쓰기 중지·최신 PC 백업·복호화 키 보존·복원 검증·재배포 절차를 완성해야 한다. 현재는 재생성 runbook/creation plan이 준비되지 않았으므로 삭제 실행 도구를 제공하지 않는다. `expunge=false`로 삭제된 VM이 quota를 계속 차지할 가능성, 새 IP/호스트키/인증서 SAN/방화벽·복제 주소, 빈 볼륨 초기화, 기존 배포 marker로 인한 잘못된 설치 생략을 먼저 해결한다. 이 단계의 실제 plan과 복구 경로가 구체화된 후 사용자 검토로 삭제/재생성 실행을 결정한다.

## 현재 접근 결과와 한계

현재 AI 실행 세션의 조회 전용 시도는 `SSH_AUTHENTICATION_DENIED`로 중단됐다. 운영 환경의 고장 또는 VPN 단절로 단정하지 않는다. 복원 시간·RPO·destroy/apply 결과를 만들어 기록하지 않았다. 기존 9단계 표본 복원 성공을 이번 13단계 실측 성공으로 재사용하지 않는다.

이 패키지는 실행 준비본이다. 누적 소스·이전 증거는 입력의 12단계 완료 ZIP을 유지한다. 다음 AI는 이번 스크립트/실행 결과와 그 ZIP을 함께 사용한다. 전체 인프라/서비스의 재생성이 확인되기 전 T10 DONE을 표시하지 않는다.
