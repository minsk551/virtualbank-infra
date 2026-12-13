# 삭제 plan 감사 및 재생성 준비

T10 전체 미완료. 복원 실측은 성공했고, 전체 삭제 plan은 조회로 준비됐다. 아직 인프라를 삭제하지 않았다.

## 확인한 삭제 plan

정상 plan 변화 0건. 서비스 VM 6대(app1/app2/db1/db2/edge1/ops1), 데이터 볼륨 3개(db1/db2/ops1) 및 terraform_data 게이트만 삭제 대상으로 확인됐다. pilot state는 제외한다. plan SHA256은 `728a8c18222babca769147dba20711452a4b05665e7b9c9d817d4609052a0e8c`다. 원본 state와 별도로 복사한 조회용 state에서 생성했으므로 이 plan 자체를 운영 backend에 apply하지 않는다.

기존 공개 JSON의 VM data_loss=false는 데이터 볼륨 구분 필드로 사용됐던 값이며, VM 삭제 시 루트 디스크/컨테이너 설정 손실이 없다는 뜻이 아니다. 루트 디스크와 VM의 복구·최종 제거 시점은 CloudStack 동작에 따라 확인해야 한다. db1/db2/ops1 데이터 볼륨 삭제는 DB와 서버 측 백업 저장소 손실을 수반한다. expunge=false에서 자원 회수 시점과 quota 반환을 미확인 상태로 둔다.

## 다음 사용자 PC 명령

기존 인증 환경변수가 있는 VPN PowerShell에서 다음을 실행한다.

```powershell
& 'C:\workspace\virtualbank-stage13-20261213\Prepare-Stage13Rebuild.ps1'
```

이 명령은 read-only API 3종(listAccounts/listVirtualMachines/listVolumes)만 호출한다. 현재 실제 소유 VM/볼륨/할당량을 확인하고, PC 암호화 백업을 다시 인증하며, 기존 CA/자격증명/합성 fixture와 고정 이미지 archive 해시를 확인한다. 원문 인증자료를 공개 결과에 넣지 않는다.

이어 기존 Terraform 소스를 바꾸지 않고 빈 임시 state에서 생성 전용 plan을 만든다. quota 입력은 **현재 available + 해당 배포의 소유 자원이 전부 반환된다는 가정**이다. 이 예상 값은 실측 잔여량과 별도 필드로 표시하며 확정 사실로 쓰지 않는다. 이 생성 plan도 리허설 전용이고 실제 apply에 사용하지 않는다. 모든 자원이 실제로 회수되기 전 VM/스토리지가 확보된다고 보장하지 않는다.

전달할 파일은 `results/Rebuild-Preparation-Review.json`이다. 키/원문 API 응답/암호화 백업/복호화 키/원본 plan·state는 전달하지 않는다. 삭제·apply·서비스 중단은 실행하지 않는다. D: 코드/state를 변경하지 않으며 작업자료는 C: 별도 보호 경로에 기록한다.

## 재생성 절차의 남은 구체화 항목

1. 현재 quota와 expunge/주소 할당 동작을 근거로 전체 삭제·재생성 실행 전략을 확정한다. 충분한 잔여량이 확인되면 기존 서비스를 보존하는 별도 재현 환경도 대안으로 비교하되, 사용자 결정 없이 범위를 바꾸지 않는다.
2. 삭제 전 쓰기를 중지하고 최종 암호화 백업·PC 보존·실제 복원을 다시 확인한다. 이번 성공 백업은 40,840이체가 담긴 복구 checkpoint이며 최종 삭제 시점의 최신 백업을 대신한다고 간주하지 않는다.
3. 실제 운영 backend의 승인용 destroy plan과 모든 삭제 대상·영향·복구 한계를 제시한다. 구체적 실행 승인 전 삭제하지 않는다.
4. 동일 소스 재생성 후 새 VM ID/IP·실제 quota·root/data volume을 조회하고 bootstrap 완료·키 기반 SSH·default deny를 검증한다. 신규 호스트키는 별도 신뢰 기록으로 확인한다.
5. 새 주소에 맞는 인증서 SAN·역할별 접속 규칙·DB/캐시/Edge 주소를 생성하고 이미지 해시를 확인한다. 기존 VM ID/배포 marker를 새 성공 증거로 재사용하지 않는다.
6. 새로 생성된 빈 데이터 볼륨만 검증·초기화한다. 기존 백업을 임의로 기존 DB에 덮어쓰지 않는다. DB schema/권한을 복구하고 데이터를 restore한 뒤 40,840이체/81,680원장 등 최종 checkpoint의 정합성·멱등 결과를 대조한다. seed 초기화를 복원과 혼동하지 않는다.
7. db2 동기복제·ops 백업/복원·모니터링을 재구성한 뒤 Edge를 공개하고 실제 로그인/조회/이체/내역·양앱 분산·접근 차단을 검증한다. 최종 서비스 복구 시간과 실제 타임라인을 별도 측정한다.

이 목록은 남은 구현/검증 범위를 명시한 것이며 실행 완료된 runbook이 아니다. 이번 산출물에는 destructive 실행 도구가 없다. 다음 AI는 사용자 PC에서 생성되는 실제 준비 결과를 바탕으로 재생성 실행 코드를 완성한다. 전체 재생성/서비스 검증 전 T10 DONE을 표시하지 않는다.
