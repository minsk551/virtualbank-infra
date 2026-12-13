# T02 네트워크·접근·비밀 설계

2026-12-11 KST / 논리 통제 계약. 실제 보안그룹/ACL/라우팅 적용·차단 시험은 미수행이다.

5단계 로컬 예외: Compose backend 내부 App→DB는 평문5432, App→공개 cache는 HTTP8081/각 요청150ms이다. host에는 App의 loopback8443/8444만 publish한다. 아래 클라우드 TLS6380/ACL/circuit breaker 계획을 로컬에서 구현·검증한 것으로 보지 않는다. Solid 설정은 HTTPS cache URL만 허용하지만 cache 앞의 TLS/접근통제 어댑터·CA 신뢰·회로 차단은 후속 구현이다. ADR-004와 stage5-docker.md 참조.

## 1. 경로와 적용 방식

기본 설계는 기존 제공 Shared Network의 VM 주소를 VPN PC에서 사용하는 경로를 대상으로 한다. 실제 주소/CIDR·VM ID·CA 키는 문서에 복사하지 않는다. 사용자 VPN→Edge443, 운영자 VPN→SSH22/SSH tunnel, Edge→App8443, App→Primary5432를 구분한다. 같은 물리 망을 쓰더라도 역할별 허용 목록으로 east-west 접근을 제한한다. 이것은 별도 subnet/라우터 세 개를 만들었다는 뜻이 아니다.

T04에서 네트워크 offering과 적용 가능한 보안 수단을 확인한다. SG 지원이면 Terraform SG/rule을 사용한다. VPC ACL/VR 방화벽만 가능한 경우 북남 통제와 VM 간 통제의 차이를 확인한다. 호스트 방화벽은 역할별 bootstrap 설정으로 관리하며 Docker published port를 포함한다. Provider가 지원하는 클라우드 통제를 수동 콘솔 설정으로 대체하지 않는다. 호스트 설정은 VM 자원 생성과 구분해 배포 코드로 재현한다.

## 2. 허용 통신 표

표의 source는 실제로 확인된 특정 주소/최소 CIDR/지원 SG 참조로 구현한다. 기본 ingress deny, established 응답 허용. 모든 사용자와 운영자가 같은 VPN 주소로 보이면 네트워크만으로 두 역할을 식별한다고 주장하지 않고 SSH key·앱 권한·tunnel로 보완한다.

| 출발 | 목적 | TCP 포트 | 용도·제약 |
|---|---|---|---|
| 허용된 사용자·k6 VPN 경로 | Edge | 443 | private CA 신뢰·호스트명 검증. 80은 기본 닫음 |
| 운영자 VPN 경로 | 각 VM | 22 | 소유 키, root 직접·비밀번호 로그인 제한, 최소 허용 범위 |
| Edge | App A/B | 8443 | 앱 TLS 및 /health/ready. CA·SAN 검증 |
| App A/B, S2 App C | 현재 Primary | 5432 | TLS verify-full, 앱 역할. Standby 직접 업무 접근 금지 |
| DB A/B | DB A/B | 5432 | 지정 복제 역할·TLS, 승격 시 방향 변경 고려 |
| Ops | Primary | 5432 | 최소 백업·관측 역할, 읽기 범위 제한 |
| App A/B/C | Ops cache | 6380 | TLS·ACL·단기 timeout, 공개 상품/공지 키만 |
| Ops | App | 8443 | /metrics·ready, 운영 경로만 |
| Ops | 각 VM | 9100 | node exporter, 지정 source만 |
| Ops | DB exporter | 9187 | 관측 전용 역할, 비밀번호 label 금지 |
| Ops | Edge exporter | 9101 | HAProxy 지표, 관리 API 공개 금지 |
| 운영자 | Ops loopback | SSH tunnel | Grafana3000/Prometheus9090은 VM 외부 publish 금지 |
| 운영자 | 임시 복구 DB | SSH tunnel /5432 | 복구 시험 전용 허용. 일반 App source는 차단 |

cache는 초기 접속/명령 timeout 각100ms·재시도 없음·연속 실패 시30초 circuit open으로 DB 우회한다. 우회 시 DB 과부하 가능성을 관측한다. 인증·멱등성·잔액을 cache에 의존시키지 않는다.

egress는 실제 DNS53/시간동기UDP123, 패키지·이미지 저장소HTTPS443, 위 내부 경로를 확인해 허용한다. 시간동기·DNS 대상은 실제 제공값을 쓴다. 무조건 0.0.0.0/0 허용을 최소 권한이라 부르지 않는다. 이미지 저장소 접근이 막히면 검증된 archive를 VPN으로 전송하는 대안을 T04에서 구성한다. 서비스의 타 클라우드 배포로 대체하지 않는다.

## 3. Docker·TLS·비밀

published port는 역할에 필요한 VM 인터페이스에만 바인딩한다. DB/cache/exporter를 0.0.0.0에 무제한 publish하지 않는다. Docker가 생성한 forwarding/NAT 규칙 때문에 UFW 설정만으로 접근 차단이 완성됐다고 판단하지 않는다. 실제 iptables/nftables backend에 맞는 통제와 외부 출발점의 허용·차단 검증이 필요하다. Docker daemon 제어 포트는 공개하지 않는다.

개발 CA는 운영자 보호 경로에 보관하고 CA 개인키를 서버에 배포하지 않는다. 각 VM leaf key와 신뢰 CA만 전달한다. Edge→App, App→DB, 복제·백업 DB 접속, App→cache는 TLS·호스트명 검증을 설계한다. k6의 insecureSkipTLSVerify/브라우저 인증서 무시를 통과 증거로 쓰지 않는다.

DB 계정은 app runtime / migration / replication / backup / monitoring으로 분리한다. runtime에 superuser·DDL 권한을 주지 않는다. migration·seed는 운영 명령 한 곳에서 한 번만 실행한다. 비밀번호·키는 cloud-init user-data/Terraform 변수·outputs에 넣지 않고 보호된 로컬 파일에서 SSH/SFTP로 전달해 root 소유0600 파일과 읽기전용 secret mount로 주입한다. .env나 compose의 보간 전체 출력으로 값을 노출하지 않는다.

native volume 암호화 지원은 미확인이다. v1은 암호화 백업·전송 TLS를 요구하고 DB data at rest의 native 암호화를 구현 완료로 주장하지 않는다. 추가 guest 암호화를 선택하면 무인 재기동·키 복구·부팅 지연까지 별도 설계/검증한다. 실습을 금융 규제 준수 환경으로 표현하지 않는다.

## 4. 최소 검증 행렬

| 증거 ID | 허용/거절 검사 | 수용 기준 |
|---|---|---|
| V-NET-A | VPN PC→Edge443, Edge→App8443, App→Primary5432 | TLS 검증 성공·업무 smoke 성공 |
| V-NET-B | 사용자 경로→App8443/DB5432/cache6380/exporter | 모두 차단. 같은 VPN 관리자 예외가 있으면 별도 명시 |
| V-NET-C | App→다른 VM SSH/DB 관리권한 | 네트워크 또는 역할 권한으로 거절 |
| V-NET-D | Ops→필요 지표/백업 경로 | 허용, 비필요 쓰기·DDL은 거절 |
| V-NET-E | 허용 안 된 자체 시험 출발점→DB/cache/운영 UI | 차단 확인. 출발점이 없으면 미검증으로 남김 |
| V-SEC01 | 인증/CSRF/잘못된 Origin/만료·변조 토큰 | 정해진 401/403, 거래 변경 없음 |
| V-SEC02 | 타 사용자 계좌·내역·key 조회 | 404, 타 정보 비노출 |
| V-SEC03 | 본인 프로젝트 로그·캡처·제출 파일 점검 | 비밀·IP·계정·거래 본문 마스킹 |

이것은 본인 서비스의 제한된 기능·접속 검사 계획이다. 포트 스캔·공격 도구·타인 대상 시험은 포함하지 않는다. 검사 결과의 PASS/FAIL·출발 역할·시각·run_id를 마스킹 기록으로 남긴다.
