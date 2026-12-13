# T02 요청·배포·대응 워크플로우

2026-12-11 KST. 도식은 후속 구현/운영 절차이며 수행한 타임라인이 아니다.

## 1. 이체 요청

```mermaid
sequenceDiagram
    participant U as 브라우저
    participant E as Edge
    participant A as App
    participant D as Primary
    participant S as Standby
    U->>E: 인증·CSRF·key·이체 요청
    E->>A: 준비된 App으로 TLS 전달
    A->>A: 인증·소유권 입력 검증
    A->>D: BEGIN · key 선점 · 순서 잠금
    alt 같은 key의 최종 결과 존재
        D-->>A: hash 비교 · 기존 결과
    else 신규 정상 이체
        A->>D: 양쪽 잔액 · 원장2건 · 결과 기록
        D->>S: WAL commit 기록
        S-->>D: durable 확인
        D-->>A: COMMIT 성공
    end
    A-->>U: 최초201 / 재요청200
    Note over U,A: 응답 유실 시 같은 key로 결과 확인
```

거절·오류와 DB 미확정 응답은 [api.md](api.md)의 표를 따른다. DB 응답 성공과 브라우저가 성공을 관찰한 시점은 다를 수 있다. 성공/거절 모두 최종 DB 결과가 확정돼야 한다.

## 2. 배포·재현

```mermaid
flowchart TD
    Spec["설계·버전·대상 확인"] --> Static["fmt · validate · Checkov · 비밀 검사"]
    Static --> Pass{"검사 통과·예외 근거?"}
    Pass -->|"아니오"| Fix["수정·재검사"]
    Fix --> Static
    Pass -->|"예"| Plan["VPN PC plan · 변경/비용/백업 확인"]
    Plan --> Review{"사람의 plan 검토"}
    Review -->|"수정"| Spec
    Review -->|"적용 결정"| Apply["사용자 apply · bootstrap"]
    Apply --> Config["보호 파일 주입 · DB 설정 · 단일 migration"]
    Config --> Apps["App 한 대씩 배포 · readiness · TLS"]
    Apps --> Test["기능·정합성·접근 smoke · 증거"]
    Test --> Accepted{"수용 기준 통과?"}
    Accepted -->|"아니오"| Rollback["이전 digest/설정 복구 · 원인 기록"]
    Accepted -->|"예"| Record["manifest · 상태 · 관측 기록"]
```

정적 CI는 인증정보 없이 검사만 수행한다. init 다운로드는 필요할 수 있지만 VPN의 실제 cloud plan/apply와 분리한다. CI 공개·push·runner 생성은 이번 T02에서 수행하지 않는다. Provider 미지원 항목은 자원명·사유·대체 코드·정리 방법을 기록한다.

App 업데이트는 backend drain → 진행 중 요청 대기 → 한 대 교체 → ready/smoke → 복귀 → 다음 App 순서다. 앱 호환 schema를 먼저 적용하고 파괴적 migration은 별도 변경으로 분리한다. VM 교체가 포함되면 Terraform 계획의 중단 시간을 다시 검토한다. 임의로 무중단 배포를 보장하지 않는다.

destroy/reapply는 T10에서 대상 소유·백업·비공개 state·증거 보존을 확인하고 변경 목록을 보여준 뒤 진행한다. seed 재생성과 보존 거래 restore는 서로 다른 재현 경로로 구분한다.

## 3. 시나리오 대응

```mermaid
flowchart TD
    Detect["독립 probe · 지표 · 실패 감지"] --> Classify{"증상/범위 확인"}
    Classify -->|"App 한 대 장애"| App["불량 backend 제외 · 나머지 App 요청"]
    Classify -->|"요청 10배 증가"| Load["도구/CPU/DB/지연 병목 확인"]
    Classify -->|"DB 역할 이상"| Fence["쓰기 차단 · fencing 확인"]
    Load --> Change["단일 개선안 · TF diff · plan 검토"]
    Change --> Retest["동일 200 요청/s 재측정"]
    Fence --> DB["검증된 수동 전환/복구 절차"]
    App --> Verify["probe 연속 성공 · 거래 불변식"]
    Retest --> Verify
    DB --> Verify
    Verify --> Post["실제 타임라인 · 전후 비교 · 포스트모템"]
```

기본 S1은 App VM/서비스 한 대 장애만 포함한다. Edge·DB는 별도 run_id의 선택 시험이다. 감지→조치→복구 확인 시각을 원본에서 수집한다. 도식의 순서를 실제 사건 타임라인으로 채워 넣지 않는다.

## 4. 시나리오 기록 형식

각 run은 run_id, 시각(ISO8601+timezone), 경과초, 관측, 조치, 실제 명령/변경 식별자, 마스킹 근거 경로, 업무 지표를 기록한다. 보고서에는 실제 초 단위 원자료를 바탕으로 분 단위 타임라인도 제시한다. 사전 절차의 T+60초 같은 계획값과 관측값을 구분한다.

포스트모템에는 영향·탐지·근본 원인·기여 조건·복구·Terraform/설정 변경·전후 수치·재발 방지의 담당/예정 검증을 적는다. 변경이 없으면 TF 변경 없음과 이유를 적고 가짜 diff를 만들지 않는다.
