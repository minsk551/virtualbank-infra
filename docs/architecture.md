# T02 아키텍처와 자원 계획

2026-12-11 KST / 설계 v1.0. 구성은 배포 목표이며 실제 생성·접속·HA·성능 검증 결과가 아니다.

5단계 갱신: 로컬 실제 구현은 Node 내장 HTTPS + 정적 HTML/CSS/JS, PostgreSQL18.6, 고정 공개 데이터 HTTP 캐시다. 초기 Fastify/React/Redis/PG17 선택은 ADR-003/004로 대체·구분했다. 아래 VM·동기복제·망 구성은 클라우드 목표이며 로컬 Compose와 같지 않다. 상세: stage5-handoff.md.

## 1. 선택한 기본 구성

P-EDGE-LIMITED를 기본 프로파일로 선택한다. VPN 개발 PC → Edge1 HTTPS → App A/B → DB Primary 경로다. Standby는 복제·수동 복구용이며 조회 분산에 사용하지 않는다. Ops는 공개 정보 캐시·관측·암호화 백업을 담당한다. Edge1을 선택한 이유는 관리형 LB/VIP의 지원을 새로 가정하지 않고 앱 이중화와 S1/S2를 구현하기 위해서다. Edge의 단일 장애점은 미해결이다.

```mermaid
flowchart TD
    Client["VPN PC · 브라우저 · k6"] -->|"HTTPS 443"| Edge["Edge1 · HAProxy · 단일 장애점"]
    Edge -->|"TLS 8443"| AppA["App A · 웹/API"]
    Edge -->|"TLS 8443"| AppB["App B · 웹/API"]
    AppA -->|"TLS 5432"| DB["DB Primary · 금융 읽기/쓰기"]
    AppB -->|"TLS 5432"| DB
    DB -->|"동기 WAL 복제"| Standby["DB Standby · 수동 승격"]
    AppA -.->|"공개 정보만"| Ops["Ops · 캐시 · 관측 · 백업"]
    AppB -.->|"공개 정보만"| Ops
    DB -.->|"암호화 snapshot backup"| Ops
    Ops -.->|"scrape / probe"| AppA
    Ops -.->|"scrape / probe"| AppB
```

점선은 비금융·운영 경로다. 모든 VM은 Solid Cloud 안에 둔다. 망은 논리 역할 분리이며 실제 subnet이 세 개 생성됐다는 뜻이 아니다. [network.md](network.md)에 Shared Network를 사용할 경우의 보완과 배포 전 조건을 정했다.

## 2. 역할·소프트웨어·장애 영향

| 역할 | 컨테이너·설정 설계 | 상태·지속성 | 장애 영향 |
|---|---|---|---|
| Edge1 | HAProxy, TLS 종료 후 App까지 재암호화, round-robin, readiness 확인 | 인증 세션 보관 안 함, 설정/인증서 보호 | 전체 단일 진입 경로 중단 |
| App A/B | Node.js22 + TypeScript, 내장 HTTPS, HTML/CSS/JS, SQL pg client | 로컬 금융 cache·업로드 없음, 동일 image digest/키/schema. 미확정 요청만 탭에 보존 | 한 대 장애 시 나머지 대로 전환 목표, 진행 중 요청 유실 가능 |
| DB A/B | PostgreSQL18 로컬 검증 / 클라우드 패치·이미지 후속 확정, Primary/동기 Standby 목표 | 각 VM의 별도 data volume | Primary 수동 복구·Standby 장애 시 쓰기 중단 위험. 17 호환성 미검증 |
| Ops | 공개 정보 전용 캐시, Prometheus/Grafana·exporter·백업 후속 | 별도 backup volume, 모니터링은 root 예산 제한 | 캐시는 DB 우회, 금융 경로 유지. 관측/백업 중단 |
| 개발 PC | VPN, k6, 독립 probe, 읽기/검증 도구 | 비공개 성공 응답 ID·원본 결과 | PC/VPN 장애를 서버 장애와 구분 |

Node.js 22는 D: versions.lock.md의 설치 계열을 따른다. 이전 제안의 Node24 설치를 반복 요구하지 않는다. 컨테이너 패치/digest, npm 의존성, 캐시 제품·버전·라이선스, exporter 등은 T03/T04에서 실제 획득·검사 후 잠근다. 현재 설치 확인 버전이 최신 보안 패치 검토 통과를 의미하지 않는다. exact 버전 없는 latest 배포를 허용하는 뜻도 아니다.

## 3. 용량 산정

아래는 요청 사양이다. Edge는 기존 Small(1 vCPU/2GiB), 나머지는 Medium(2 vCPU/4GiB) 계열을 이용하는 안이다. 실제 offering ID/현재 잔여량/루트 크기·디스크 단위는 배포 plan에서 대조한다. 이미지의 root 최소값이 20GiB를 넘으면 산술을 다시 계산한다.

| 역할 | 기본 VM 수 | VM당 vCPU | VM당 RAM GiB | VM당 root GiB | 추가 data GiB | 볼륨 수 |
|---|---:|---:|---:|---:|---:|---:|
| Edge | 1 | 1 | 2 | 20 | 0 | 1 |
| App | 2 | 2 | 4 | 20 | 0 | 2 |
| DB | 2 | 2 | 4 | 20 | 각40 | 4 |
| Ops | 1 | 2 | 4 | 20 | backup40 | 2 |
| 합계 | 6 | 총11 | 총22 | 총120 | 총120 | 9 |

| 프로파일/상태 | VM | vCPU | RAM GiB | 할당 계획 GiB | 볼륨 | 360GiB 대비 산술 여유 |
|---|---:|---:|---:|---:|---:|---:|
| 기본 Edge1/App2 | 6 | 11 | 22 | 240 | 9 | 120 |
| S2 Edge1/App3 | 7 | 13 | 26 | 260 | 10 | 100 |
| VIP 검증 후 Edge2/App2 | 7 | 12 | 24 | 260 | 10 | 100 |
| VIP 검증 후 Edge2/App3 | 8 | 14 | 28 | 280 | 11 | 80 |
| 기본 + 임시 복구 DB1 | 7 | 13 | 26 | 300 | 11 | 60 |
| Edge2 기본 + 임시 복구 DB1 | 8 | 14 | 28 | 320 | 12 | 40 |

한도: VM12/vCPU24/볼륨16/Primary360GiB는 사용자 증설 보고값, RAM64GiB는 기존 기록 유지 가정이다. 현재 Used/Available은 미조회다. S2와 임시 restore 시험은 동시에 하지 않는다. 시스템 VM·snapshot·기존 사용량 등 산입 결과를 포함한 전체 계획에서 최소40GiB 여유를 목표로 한다. 한도와 현재 잔여량을 혼동하지 않는다. 전체 가용 공간이 부족하면 불필요한 snapshot 제거를 자동 실행하지 않고 계획을 조정한다.

임시 복구 DB: 2vCPU/4GiB/root20GiB/data40GiB, 2볼륨. 같은 baseline root 값을 가정한다. 모든 root가 r GiB이면 기본은 6r+120, S2는 7r+120, Edge2 S2는 8r+120이다. 이 공식으로 actual offering을 반영한다. 별도 [capacity-plan.json](capacity-plan.json)은 산술 검사용 설계 입력이다.

기존 제안 320~360GiB에서 축소한 이유는 App의 root40→20, Ops의 별도 backup60→40 등 실제 사용량을 아직 모르는 부분에 여유를 남기기 위해서다. 최소 충분 용량을 실증한 것은 아니다. DB root20+data40 분리를 유지한다.

저장 공간 운영 초깃값: DB data 사용량은 WAL 포함 70% 경고/80% 대응/90% 시험 중단. Ops backup은 최대24GiB, Prometheus 저장 상한2GiB·보관2일, 컨테이너 로그 회전10MiB×3개/컨테이너, 로컬 앱 이미지는 검증된 최근2개를 목표로 한다. 실제 로그량·이미지 크기에 따라 변경하고 OS·Docker 공간을 함께 관측한다. 전체 quota와 VM 내부 filesystem 여유는 별개다.

## 4. 진입점과 HA 확대 조건

기본 서비스 이름은 virtualbank.lab(문서용), 실제 주소는 보호된 로컬 매핑에 둔다. VPN PC가 Edge1의 허용된 VM 주소에 도달하면 private CA를 신뢰한 동일 이름의 443으로 접속한다. 실제 라우팅은 T05에서 검증한다. 검증 전 public URL이나 외부 인터넷 공개를 주장하지 않는다. 인증서 SAN·브라우저·k6 신뢰가 일치해야 한다.

- 관리형 HA LB가 확인되면 실제 health check/TLS/반복 시험/Provider 관리 범위를 비교해 ADR을 갱신한다. LB 리소스 존재만으로 채택하지 않는다.
- Edge2+VIP는 VIP 이동, anti-spoof/VRRP·ARP 동작, VPN PC에서 같은 이름·같은 IP의 연속 요청, 실패 시 rollback 경로를 실제 확인한 뒤 적용한다. Edge2 IP를 나열하거나 DNS 수동 변경만으로 자동 HA라고 하지 않는다.
- 위 확인이 없으면 Edge1 기본안을 유지하며 Edge HA 미충족을 보고한다. 추가 관리자 질문이나 별도 API 일괄 조회를 T00 재완료 조건으로 만들지 않는다.

## 5. 남는 장애점·트레이드오프

| 선택 | 얻는 것 | 양보·한계 | 검증/대안 |
|---|---|---|---|
| Edge1 + App2 | 미확인 VIP에 의존하지 않는 앱 이중화 실험 | Edge SPOF, 전체 서비스 HA 미달 | V-S1은 App 장애만. 관리형 LB/Edge2는 조건부 |
| 동기 DB + 수동 승격 | 승인된 이체의 손실을 줄이는 설계, 단일 writer 절차 명확 | Standby/네트워크 장애 시 쓰기 가용성 저하, 운영자 필요 | 복제·대기 확인, fencing. 자동 DB HA 주장 금지 |
| Ops 단일 VM | 비용·구성 단순화 | cache/백업/관측 동시 손실 | 금융 cache 우회, 독립 PC probe, 복호화 키 별도 보존 |
| Compose/수동 순차 배포 | Kubernetes 제어면 없이 작은 규모 재현 | 자동 스케줄링/롤링 복구 없음 | drain→대기→App 한 대씩 교체, 실패 시 digest rollback |
| 같은 클라우드 백업 | VM 손상·논리 손상 복원 시험 가능 | 리전/계정/공유 스토리지 전체 장애 대응 미검증 | 독립 암호화 사본의 개발 PC 보존 가능, 서비스 배포는 Solid만 |
| 동기 복제 Standby 읽기 미사용 | 잔액·이체 후 조회 일관성 단순 | 읽기 확장성 제한 | DB 병목이면 측정 후 인덱스·pool 개선 |

물리 anti-affinity·독립 호스트·볼륨 암호화·관리형 HA는 미확인이다. 서로 다른 VM이라는 이유로 장애 도메인 분리를 주장하지 않는다. 실행 순서는 [workflows.md](workflows.md), 보안 경계는 [network.md](network.md)를 따른다.
