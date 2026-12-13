# T02 요구·구현·증거 추적표

2026-12-11 KST. 모든 구현 경로·증거 경로는 예정 위치다. 파일 존재/실행 PASS와 구분한다.

T03 전반 구현/검증 갱신: 아래 표는 T02 설계 당시의 예정 위치다. 현재 F01은 app/src/auth/, F02/F04는 app/src/accounts/service.ts, F03은 app/src/transfers/service.ts, migration/seed/독립 검사는 app/db/migrations 및 app/scripts, 실제 시험은 tests/*.test.ts·tests/crash-worker.ts와 evidence/T03이다. 세부 실제 매핑·한계는 stage4-validation.md를 따른다. 웹·캐시·관측·배포/성능의 예정 경로를 구현 완료로 해석하지 않는다.

| 요구·완료 조건 | 설계 문서 | 후속 구현 예정 경로 | 시험·증거 ID / 예정 위치 |
|---|---|---|---|
| 고객·규모·우선순위·목표 | requirements.md | app/fixtures/, tests/load/ | V-BASE/V-SLO, results/{run_id}/ |
| F01 인증 | api.md | app/src/auth/, app/web/ | V-F01/V-SEC01, tests/functional/ |
| F02 소유 계좌·잔액 | api.md/database.md | app/src/accounts/ | V-F02/V-SEC02 |
| F03 원자적·멱등 이체 | api.md/database.md | app/src/transfers/, app/migrations/ | V-F03~V-F09/V-INV |
| F04 내역·페이지 | api.md/database.md | app/src/transactions/ | V-PAGE/V-F02 |
| F05 공개정보 cache | architecture.md/experiment-plan.md | app/src/products/, config/cache/ | V-CACHE, results/{run_id}/ |
| F06 상태·지표·로그 | api.md/experiment-plan.md | app/src/observability/, config/monitoring/ | V-OBS/V-F10 |
| 이중화·분산·SPOF·대안 | architecture.md/ADR-002 | config/haproxy/, terraform/ | V-S1, scenarios/S1/{run_id}/ |
| 네트워크·보안 경계 | network.md | terraform/security.tf, config/firewall/ | V-NET-A~E/V-SEC01~03 |
| DB 복제·백업·복구 | database.md/experiment-plan.md | config/postgres/, scripts/backup/, scripts/restore/ | V-RESTORE/V-INV |
| 요청/배포/대응 도식 | workflows.md, diagrams/*.mmd | 배포·실험 runbook | V-REPRO/V-S1/V-S2 |
| Provider·변수·출력·재현 | stage3-inputs.md/architecture.md | terraform/{versions,providers,variables,outputs}.tf | V-STATIC/V-REPRO |
| 정적 분석·CI | experiment-plan.md | .github/workflows/, security/ | V-STATIC, evidence/{run_id}/ |
| S2·성장 대응 | experiment-plan.md/cost-model.md | tests/load/, terraform/app_count | V-S2, scenarios/S2/{run_id}/ |
| 비용·상용화 | cost-model.md | 자원 manifest/단가 근거 | V-COST, docs/cost.md(후속) |
| AI 사전 명세·실제 오류 | ai-log.md, stage3-inputs.md | AI 기록 | 과거 관측 오류 보존 + 이번 검토 근거 |
| 리포트·제출 | 요구 원문/전체 추적표 | docs/REPORT.md/PDF, 최종 ZIP | T11. 이번 설계 패키지와 최종 제출본 구분 |

## G1 설계 검토 기준

- F01~F06 각각 입력·권한·결과·실패·검증 ID 연결.
- 금액 표현·원자성·잠금·멱등성·timeout·불변식 정의.
- 기본/성장/복구 용량 산술 및 quota 근거 구분.
- 구성·망 표·3종 workflow의 역할/포트·책임 일치.
- 정상·cache·S1·S2·복구 각각 조건·목표·분모·반복·원자료·판정 정의.
- SPOF/미확인·배포 gate·다음 단계 연결. 실제 지원·배포·측정을 성공으로 주장하지 않음.

G1은 설계 문서 검토 기준이다. 문서 링크/산술 검사는 실제 서비스·보안·HA의 검증을 대신하지 않는다. 검토 결과는 evidence/T02/design-review.json을 따른다.
