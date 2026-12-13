# VirtualBank 13단계 복원·재생성 검증 완료 및 14단계 인계

**T10 복원 및 동일 Terraform 소스의 전체 삭제→재생성→서비스 검증 완료.** 상태 `STAGE13_RESTORE_RECREATE_COMPLETE_WITH_LIMITATIONS`.
추가 클라우드 실행 없이 사용자 VPN PowerShell 실행 자료·현재 로컬 state·보호된 복구 자료를 최종 감사했다. 완료는 2026-12-13 02:27:32 KST의 실제 서비스 검증을 근거로 한다. 최종 감사가 추가 장애 시험이나 재측정을 뜻하지 않는다.

## 핵심 실측

| 항목 | 결과 |
|---|---|
| 별도 격리 DB 복원 소요 | 19.062초 |
| 해당 백업 스냅샷 노후도 | 204.918437초(참조 DB 시각 기준) |
| 전체 계획 중단→최종 업무/정합성/접근 검증 | 1825.891347초 = 30분25.891초 |
| 최종 checkpoint 복원 | 이체40,840 / 원장81,680, 누락0, 행 fingerprint 일치 |
| 복구 후 업무 smoke | 신규 37가상원 이체1건, 같은 키 양앱 replay, 원장2행만 증가 |
| 최종 이체 / 원장 | 40,841 / 81,682 |
| 총 잔액 | 40,000,000,000가상원 유지 |
| 금융 정합성 | 6개 불변식 위반 모두0 |
| 새 인프라 | VM6 + 데이터 볼륨3, 기존 ID와 모두 다름 |
| Terraform | 원본6개 .tf 해시가 destroy/create/전달본에서 동일 |
| 재생성 후 HTTPS | 실제 업무25개 검사 PASS, CA 검증, 양앱 분산/멱등성 |
| 접근 차단 | VPN PC→App1/2:8443, DB1:5432, Ops1:6380 모두 차단 |
| DB 복제 | DB2 streaming/sync, FIRST 1 (db2), synchronous_commit=on |
| 새 백업 | 새 Ops1 암호화 백업·timer·경보·collector·dashboard 재구성, 새 백업 자체 격리 복원 PASS |
| Pilot | 별도2개 state 해시 불변, 삭제 범위 제외 |

19.062초는 백업 선택/PC 다운로드/인증 복호화/격리 DB 초기화/pg_restore/검증 소요이며 운영 서비스 장애 복구 RTO가 아니다. 전체 중단 시간은 plan·호스트키 검토 대기, Windows keyscan 호환성 진단, AI NameError 수정·재개를 포함한다. 자동 재해 페일오버나 무중단 재배포 성능으로 쓰지 않는다. 동결된 쓰기 checkpoint의 관찰 유실0건은 확인했지만, 지속 쓰기 시 RPO0초·유실 commit 시간은 미측정이다. 해당 시간값은 null을 유지한다.

## 실제 과정과 예외

1. 기존서비스의 Edge/App1/App2 쓰기를 정지하고 최신 백업을 PC에 보존·인증한 뒤 격리 복원과 checkpoint를 대조했다.
2. 소유 컨테이너를 정지하고 데이터 mount를 해제한 뒤 실제 full backend의 저장된 destroy plan을 적용했다. 관리 state가 비었음을 확인했다.
3. expunge=false인 원본소스를 유지하기 위해, Terraform state에서 제거된 기존6개 Destroyed VM ID에만 승인된 expunge API를 후속 실행했다. 새 인프라는 모두 Terraform으로 생성했다. 이 수동 API 회수 예외/이유를 최종 리포트에 숨기지 않는다.
4. 실제 quota 반환을 확인한 뒤 예상 quota 리허설 대신 실제 create-only plan을 사용자 검토·승인 후 적용했다.
5. 새 VM6/볼륨3/API IP/태그/호스트키를 확인했다. Windows OpenSSH9.5p2 keyscan이 sntrup KEX를 처리하지 못해, 인증방법을 끈 기존 ssh.exe+Curve25519로 검토용 키를 수집했다. 사용자 `restore -Approval`이 해당 키 파일의 신뢰 승인이었다. 콘솔 독립 대조를 실제 관찰한 것으로 쓰지 않는다.
6. 고정 이미지와 기존 CA/인증자료/합성 fixture를 보존하고 새 IP SAN과 역할별 네트워크 설정을 생성했다. 새 볼륨만 검증·초기화했다. seed는 호출하지 않고 최종 백업을 빈 새 DB schema에 복원했다.
7. --no-acl 복원이 권한 복구를 대신하지 않으므로 최소 권한 runtime과 boolean SECURITY DEFINER helper의 vb_owner 소유·고정 pg_catalog 경로·PUBLIC execute 회수·runtime execute를 실제 SQL로 검증했다. runtime의 superuser/bypassRLS/광범위 통계 권한은 false다.
8. DB2 동기복제, 앱 require_sync, Ops 백업/복원/경보/대시보드를 복구하고 Edge를 기동해 업무25개와 최종 거래/접근 차단을 확인했다.

## 실제 관찰된 AI 오류와 처리

- 최초 격리 복원의 pg_isready 단독 판정은 임시 initdb 서버를 ready로 오인했다. controller ready가 실제 init complete보다 앞선 로그를 확인했다. PID1 postgres+SQL 응답 확인 후 복원이 성공했다. 최초 stderr는 누락돼 정확한 pg_restore 오류 전체를 단정하지 않는다.
- 함수 분리 후 setup의 identities 변수를 재로딩하지 않아 실제 NameError가 발생했다. 6VM 실제 bootstrap 읽기 검사 뒤 원격 설치 인자 평가 전에 멈췄다. 동결 원본은 보존하고 한 줄 재로딩만 추가한 별도 helper와 제한적 재개 wrapper로 성공했다. 수정 helper SHA256: a5498c1f349c5ab4c38d7d72f3cd8f7cb68715ef655aee9faea4a844b3cd7659.
- NameError 회귀 시험의 경로를 잘못 지정해 기존 로컬 bootstrap 진단6개를 mock 출력으로 덮어썼다. mock 파일은 private 경로에 격리하고 실제 증거로 사용하지 않았다. 재개 시 6대를 실제로 다시 조회해 새 proof를 작성했고 최종 감사는 node/role/checks가 있는 새 proof6개만 사용했다. 서버/백업 데이터 변경은 없었다.
- 추가 로컬 Windows PostgreSQL 통합 시험은 initdb180초 timeout으로 서버 기동 전에 막혔다. 성공 시험으로 세지 않았다. 실제 새 DB 복원/권한 SQL 검증·금융 검증이 이후 사용자 클라우드 실행에서 통과했다.

실패/수정/재개의 원자료를 보존한다. 성공한 것처럼 과거 실패 JSON이나 레거시 도구의 고정 stage/full_deployment_complete=false 필드를 수정하지 않는다. 이 문서와 Stage13 최종 검사 영수증이 최신 감사 결론이며, Cycle-Service-Review의 final_audit_pending=true는 감사 이전의 원본 관측 기록이다.

## 현재 접속과 관리 경로 — 가장 중요

현재 서비스 URL: **https://192.0.2.8** (기존 Lab CA 사용, VPN 내부). 과거 URL https://192.0.2.9 은 현재 DB2 IP이므로 웹서비스 주소로 재사용하지 않는다.

| 역할 | 현재 IP | 신규 VM ID |
|---|---|---|
|edge1|192.0.2.8|79566c1b-385b-49ce-a6fb-d2c83a1e10d1|
|app1|192.0.2.6|149ed513-3bf1-4c06-bdb2-2c60339aa90f|
|app2|192.0.2.15|804cf0ce-031f-48d9-9550-ec6bd7488c9b|
|db1|192.0.2.5|2ded85dc-ce9f-4e4c-91e2-b02ba0e8fb62|
|db2|192.0.2.9|9d303ebd-1380-4c0e-94aa-8aae461979d0|
|ops1|192.0.2.7|b3dc9b07-51e1-4e4f-80a4-47e3b1761e89|

현재 full Terraform state는 D:/College/Uni.3-2/[Infra]_Final_Task/local-private/T04/state/full/terraform.tfstate로 사용자 실행이 갱신했다. D: 소스는 수정하지 않았다. 최신 재생성 관리자료는 `C:/workspace/virtualbank-stage13-20261213/local-private/cycle-20261212T165243479344Z`의 context.json, new-inventory.json, new-known-hosts, services/deployment.json, services/pki 및 고정 이미지/암호화 백업이다. 실제 비밀 값·state·plan·키·dump는 전달 ZIP에서 제외했다.

기존 D:의 local-private/T05/services-a832d26f5cb0/deployment.json과 full-known-hosts는 원본 배포의 과거 기록이며 자동 갱신하지 않았다. 기존 8~13단계 실행기의 고정 origin/old manifest 경로를 그대로 다시 사용하지 않는다. 다음 AI는 반드시 최신 cycle manifest와 새 known-hosts를 기준으로 접속한다. 같은 deployment_id를 guest 경로 호환용으로 유지했지만 새 인프라 증거는 새로운 VM ID와 신규 plan SHA다.

## 14단계 입력·남은 작업

누적 ZIP은 12단계 소스/증거와 이번 T10 코드·실측을 포함한다. 13단계 복원·재생성 실행은 완료로 인계하되, 시간/방법 한계를 유지한다. 이후 T11: 비용·성장/위험 분석, 최종 REPORT.md/PDF 일치, 아키텍처/요청·배포·대응 도식, S1/S2 포스트모템 정리, 실제 AI 오류 기록, THIRD_PARTY 라이선스, 전체 제출 시크릿·마스킹 감사, 제출 ZIP 재검사가 남는다. 학번/이름은 사용자 확인 후 사용한다. 공개 Git 업로드는 별도 사용자 지시 없이는 하지 않는다.

이번 ZIP은 **단계 인계용**이며 최종 LMS 제출본이 아니다. 최종 보고서 PDF/REPORT.md를 완성한 것으로 표시하지 않는다. 실제 비밀/키/fixture/복구 자료는 보호된 기존 PC 경로를 유지한다. ZIP만으로 CloudStack 인증과 운영 권한이 복구되지는 않는다. 운영 종료 정리는 증거/필요 백업 보존 후 별도 검토·승인 대상으로 남긴다.

## 증거와 검증 범위

evidence/T10: standalone19.062초 복원, final frozen backup, destroy/create review, 회수 capability 및 신규host 검토, 실제 event/minute timeline, 6VM runtime proof, 새 DB/권한/복제, 새 백업 격리복원, HTTPS 업무25개 proof, 재개 결과. 실제 plan/state/원문 private 로그/키/암호화 backup/fixture 비밀번호는 포함하지 않는다.

최종 패키지는 CRC·원본파일 byte 대조, 제외 경로·private key 블록·알려진 앱/fixture 비밀 값 검사를 수행한다. 이는 모든 API키/미지 시크릿과 전체 라이선스 감사를 완료했다는 뜻이 아니며 최종 제출 감사는14단계에서 계속한다.
