# VirtualBank 8단계 완료 및 9단계 인계

## 상태
T05 / 8단계 완료. 실제 실행 결과 STAGE8_COMPLETE, full_deployment_complete=true.
완료 시각: 2026-12-12 20:56:17 KST (11:56:17 UTC).
이 패키지는 기존 6~7단계 공개 소스에 8단계 최종 적용 소스를 반영한 누적 인계본이다. 실행 증거는 사용자 PC의 완료 JSON을 읽어 포함했다.

## 실제 서비스
- URL: https://192.0.2.9 (Solid Cloud VPN 필요)
- edge1 192.0.2.9: HAProxy HTTPS
- app1 192.0.2.14 / app2 192.0.2.10: 앱 2대
- db1 192.0.2.11: PostgreSQL 18 primary, PRIMARY_WAL_ON
- db2 192.0.2.13: 9단계 복제용 예약; 아직 복제 아님
- ops1 192.0.2.12: 공개 상품 캐시
- VM 6대, 루트 각 20GiB, db1/db2/ops1 데이터 디스크 각 20GiB. 기존 pilot 2대 보존.
- db1 디스크는 초기화 및 데이터 저장 완료. 재포맷·재시드 금지. db2/ops1 디스크는 9단계 사용 전 실제 상태 확인.

## 실제 검증 통과
HTTPS 업무 검사 25개, 실제 Chrome 브라우저 검사 13개, DB 정합성 PASS.
로그인·계좌/잔액·소유권·내부 이체·중복 방지·동일 키 양쪽 앱 재시도·거래 내역·로그아웃을 확인했다.
두 앱 응답과 공유 캐시/우회 검증 통과. VPN 클라이언트에서 앱 8443, DB 5432, 캐시 6380 직접 접근 차단 통과.
사설 실습 CA 검증 통과. 브라우저 인증서 예외는 새 테스트 컨텍스트에만 적용했고 OS 신뢰 저장소는 변경하지 않았다.

## 8단계에서 해결한 문제와 코드 반영
- VPN SNAT 후 VM에서 보이는 관리자 출발지는 192.0.2.2/32. PC의 10.8.0.x 주소와 구분한다.
- cloud-init/nftables/sshd 초기화 및 정상 로그인 복구, 6대 런타임 검증 완료.
- Provider 60초 타임아웃으로 VM 생성이 부분 실패로 기록됐으나 실제 6대 생성 확인. 기존 VM을 state로 복구하고 태그와 데이터 디스크만 적용했다. 원래 생성 plan 재적용 금지.
- Provider timeout 900초 및 userdata 변경으로 인한 재시작 방지 반영.
- T05만 비동기 primary 기준 허용. 이체의 synchronous_commit=on 유지. T06 기본 동기 복제 요구는 유지한다.
- DB 초기화 도구의 runtime 계정 검사 위치 수정. pg_hba runtime 허용 출발지는 app1/app2로 제한한다.
- 병렬 SSH 표준입력 분리, keepalive, 명령별 시간 제한 추가 후 배포 성공.

## 9단계 범위와 시작점
다음 작업은 DB 복제, 암호화 백업, 모니터링 대시보드/경보, 샘플 복원이다. 성능·장애주입·destroy/apply 시험은 이후 단계다.
1. 기존 서비스·데이터·Terraform state를 보존하고 현 상태를 확인한다. 새 VM 생성부터 시작하지 않는다.
2. db2와 예약 디스크를 확인하고 db1→db2 복제를 구성한다. 동기/비동기 선택과 장애 시 쓰기 정책을 명시하고 앱의 T06 설정과 일치시킨다.
3. 실제 여유 quota를 다시 조회한다. 마지막 확인치는 1vCPU/2GiB RAM/20GiB primary 여유였으며 현재값으로 간주하지 않는다.
4. 암호화 백업, 키의 분리 보관, 복원 검증을 구성한다. 운영 db1을 덮어쓰지 않는 샘플 복원을 수행한다.
5. 메트릭·대시보드·경보를 연결하고 실제 발동 증거를 남긴다. 아직 DB HA/복구 검증 완료로 기재하지 않는다.

## 사용자 PC 경로 및 비공개 자료
프로젝트: D:\College\Uni.3-2\[Infra]_Final_Task
배포 도우미: C:\workspace\virtualbank-stage8-20261212
완료 증거: local-private/T05/services-a832d26f5cb0/T05-Stage8-Completion-Review.json
데모 로그인: 같은 폴더 Demo-Login-PRIVATE.txt (사용자 PC에만 존재; 공유 금지)
서비스 비밀/설정/CA/이미지 기록: 같은 폴더. 비밀번호·키·원시 로그는 패키지에서 제외했다.
Terraform state: local-private/T04/state/full/terraform.tfstate (비공개, 패키지 제외)
인프라 근거: local-private/T04/plan-full-20261212T072644506Z/recovery-20261212T080853481Z
원 생성 plan SHA256: a4915ce3cccdbbf86b4565dae82e52642a953998a19baf52c62dc4995f3b1e5f
복구 plan SHA256: a832d26f5cb05708898b5e55c5e64acc0f2effba128f7ef1a77c544aadcf8125
SSH: vbadmin / 사용자 기존 ~/.ssh/finsh_bastion, 고정 known_hosts 기록 유지.

## 패키지 사용
ZIP은 공개 소스·설계·검증·인계 자료다. 비공개 state나 인증 자료가 없어 단독으로 현재 클라우드 소유권을 복원할 수 없다.
기존 사용자 PC 프로젝트가 운영 기준이다. ZIP 전체를 덮어쓰거나 배포/초기화 명령을 자동 재실행하지 말고 필요한 변경만 검토해 반영한다.
