> 2026-12-11 5단계 최종: 사용자 D: Compose 통합15·Chrome13 PASS, I01~I08위반0·종료0과 실제결과파일을 확인했다. T03/G2 로컬기능·통합 DONE. D:141파일대조/139동일·compose와runtime2갱신·백업journal131항목 확인. 최신인계는 docs/stage5-handoff.md와 task-status.md, 현재스냅샷해시는 stage5-final-manifest.json이다. 아래 D:미반영/Compose BLOCKED/T03 IN_PROGRESS는 과거기록이며 최신상태로 재사용하지 않는다. 이번최종화에서 D:쓰기·Docker재실행·cloud/Git쓰기 없음.

# [인프라설계및구축] 과제 - 프로젝트 공통 작업 지침

이 파일은 이 프로젝트 폴더에서 시작하는 모든 작업·새 채팅이 공유하는 기준이다. 새 작업을 시작할 때 먼저 읽고, 아래 과제 조건과 이미 확정한 결정을 바탕으로 설계·개발·실험·문서화를 진행한다. 상위 시스템/개발자 지침과 사용자의 최신 명시 지시는 이 파일보다 우선한다.

## 1. 과제 원문과 계획서 참조

- 기준 안내서: 「기말과제_안내서_수강생용 (1)(1).pdf」, Library ID `libfile_1f114aa9fc7481919755b0755bf5d4f5`.
- 기준 공지문: 「기말과제_공지문_1p(1).pdf」, Library ID `libfile_85aa876c002c819189ea86a94c3e4163`.
- 안내서 원문 링크: https://chatgpt.com/library?file_id=libfile_1f114aa9fc7481919755b0755bf5d4f5&account_id=personal
- 공지문 PDF 원문 링크: https://chatgpt.com/library?file_id=libfile_85aa876c002c819189ea86a94c3e4163&account_id=personal
- AI 실행 계획서: `output/VirtualBank_AI_Execution_Plan.md`, Library ID `libfile_9f7f9580b2b88191b426544149e53bc7`.
- 사람용 수행 계획서: `output/VirtualBank_Project_Plan.pdf`, Library ID `libfile_7087998b45708191a473ef40f990954a`.
- 안내서 세부 위치: p.2 요구·우선순위·설계·측정, p.3 Terraform·검사·VPN, p.4 시나리오, p.5 제출, p.6 AI·보안·라이선스, p.7 평가 기준.
- 파일이 없거나 변경되었다면 알려진 ID 또는 정확한 파일명으로 최신본을 확인한다. 접근하지 못한 내용을 읽은 것처럼 쓰지 않는다. 원문 확인 없이 기억만으로 새로운 필수 조건을 만들어 내지 않는다.
- 프로젝트 설정에 이 파일을 첨부하는 경우에도 이 지침을 공통 기준으로 사용한다. 이 파일 자체가 ChatGPT 웹의 프로젝트 설정 값을 변경하는 것은 아니다.
- 두 PDF는 이 Markdown에 바이너리나 본문 전문을 내장한 것이 아니라 **원문 참조 문서**로 연결했다. 새로운 작업에서 원문 확인이 필요하면 위 파일의 최신 내용을 실제로 읽는다. 아래 요약이 원문 전체를 대신한다고 간주하지 않는다.

## 2. 이미 확정한 프로젝트 방향

- 주제: **가상 인터넷뱅킹 서비스의 인프라 설계 및 Terraform 구축**.
- 핵심 기능: 테스트 고객 로그인, 내 계좌·잔액 조회, 가상 계좌 간 내부 이체, 거래 내역. 공개 상품·공지 조회는 캐시 실험용 보조 기능.
- 배포 환경: **Solid Cloud 한정**. AWS/GCP/Azure/NCP 등으로 대체 배포하지 않는다. 개발 PC의 편집·로컬 테스트·VPN·부하 시험은 가능하다.
- 우선순위: 1순위 가용성, 2순위 보안. 성능·비용도 측정하고 거래 정합성은 유지한다.
- 기본 수행 방식: VM + Docker Compose. 세부 버전·Provider·quota·LB/VIP·장애 도메인은 실제 환경 확인 후 확정한다. Kubernetes는 필수 아님.
- 기본 시나리오: **S1 서버 장애 + S2 사용자/요청 10배 증가**. S3 가상 규제 요건은 선택 확장이다.
- 기존 서비스 유형을 재현하는 것은 가능하다. 신규 서비스 발명보다 고객·요구·설계 근거·재현성·정량 검증에 집중한다.
- 현재 계획서 생성은 완료했지만 인프라 배포·성능 측정·장애 시험의 완료를 뜻하지 않는다. 작업 상태와 실제 증거를 확인한다.

## 3. 반드시 충족할 과제 조건

1. 개인 과제로 서비스 하나를 정하고 성능·확장/가용성/보안·규제/비용 효율 중 1·2순위를 정한다. 대상 고객·기능·규모 가정·수치 목표·선택 근거와 트레이드오프를 명시한다.
2. 1~7주차 설계 요소인 이중화, 부하 분산, 캐시, 네트워크, 모니터링, 보안을 실제 설계에 반영한다. 구성도와 구현을 일치시키고 SPOF·대안·한계를 기록한다.
3. **Terraform으로 인프라 자원을 만든다.** 삭제 후 같은 코드로 재생성하고 실제 서비스 동작을 확인한다. 콘솔에서 만든 자원은 인정된다고 가정하지 않는다. Provider 미지원 자원만 명칭·사유·대체 스크립트를 기록한다.
4. `terraform fmt`, `terraform validate` 통과. `variables.tf`·`outputs.tf` 분리. 실제 값 대신 `terraform.tfvars.example` 제공.
5. tflint, Trivy config, Checkov 중 **1개 이상 정적 분석**. 결과·조치·미조치 사유를 기록한다. 기본 계획은 Checkov.
6. Policy as Code 또는 파이프라인 자동화는 권장 항목이다. 기본 계획은 정적 CI 자동화. 사용자 정책을 추가하면 2개 이상 작성하고 정상/위반 시험으로 검증한다. 권장과 필수를 혼동하지 않는다.
7. **성능·가용성·보안·비용을 측정**한다. 부하/병목 분석, RPS·TPS·p95·오류율, 장애 주입·페일오버, SLI/SLO, 백업·복구·RPO/RTO, CPU·RAM·캐시·월/사용자당 비용을 서비스에 맞게 다룬다.
8. **시나리오 최소 2개를 본인 환경에서 직접 재현·대응하고, 그중 하나는 S1 또는 S4여야 한다.** 본 계획의 S1+S2를 유지하면 이 조건을 충족한다.
9. 시나리오마다 상황·대응 목표, 실제 분 단위 타임라인, 로그·캡처, 조치·Terraform 변경, 전후 수치 비교, 근본 원인·재발 방지 포스트모템을 남긴다.
10. AI 활용 기록을 `ai-log.md`에 작성한다. 맡긴 범위·사전 명세·검증 방법과 **실제로 관찰된 AI 오류 2건 이상**을 기록한다.
11. 서비스의 비용 구조·규모 증가 시 변화·위험을 분석한다. 수업 제공 자원의 청구와 가정한 운영 비용을 구분하고 단가를 모르면 추정이라고 표시한다.

## 4. 평가 배점

| 항목 | 배점 | 주요 근거 |
|---|---:|---|
| 기획·요구사항 | 8 | 문제/사용자·우선순위/수치·규모 가정 |
| 인프라 설계 | 20 | 도식/구현·이중화/SPOF·분산/확장/캐시·망/접근·대안 |
| 구축·재현성 | 12 | 동작·Terraform 생성/삭제/재생성·기본 검사/변수 |
| 검증·수치 | 15 | 부하/병목·페일오버·SLI/SLO·백업/RPO/RTO |
| 보안·DevSecOps | 10 | 최소 권한·정적 분석/조치·정책 또는 CI·비밀/라이선스 |
| AI 활용 | 8 | 활용/사전 명세·검증·실제 오류 분석 |
| 창의·상용화 | 7 | 문제 선택/차별점 2, 비용 3, 성장/위험 2 |
| 시나리오 대응 | 20 | 설정/목표·실제 증거·개선 전후·포스트모템 |

새로운 서비스라는 별도 필수 조건은 없다. 독창성과 직접 관련된 세부 항목은 문제 선택과 차별점 2점이다. 근거 없이 만점·평가 통과를 보장하지 않는다. 측정값·캡처·코드 없이 설명만 있는 항목은 미충족으로 평가될 수 있다.

## 5. 안전·비밀·데이터·라이선스

- 실제 개인정보·자금·은행 API를 쓰지 않는다. 가상 고객·합성 거래를 입력으로 사용하고 성능·복구 결과는 실제 실행으로 측정한다.
- 실제 공격 도구·악성코드·타인 시스템 대상 시험은 금지. S4를 추가하면 더미 시크릿·모의 로그로 재현한다.
- API 키·비밀번호·실제 tfvars·tfstate·kubeconfig·.env·인증 쿠키·키 파일의 실제 값을 AI 대화, 제출물, 보고서, 캡처, 공개 Git 이력에 노출하지 않는다.
- 비밀 값은 보호된 로컬 저장소로 주입한다. 마스킹된 예시만 문서화한다. 노출된 키는 폐기·재발급하되 제출물 잔존 여부도 제거한다.
- 오픈소스는 이름·버전·라이선스·출처를 `THIRD_PARTY.md`에 적고 사용 조건을 지킨다. 타인 과제/저장소 복제 제출이나 무단 코드·디자인·이미지·상표 복제는 하지 않는다.
- Solid Cloud 배포·자원 접속은 제공된 VPN 절차를 따른다. 추가 quota가 필요하면 #민원상담 요청 초안을 만들고 사용자가 전송하도록 한다. 승인·처리 시간을 보장하지 않는다.
- apply는 사람이 plan을 확인한 뒤 진행한다. 자동 실행·자동 승인을 기본으로 두지 않는다. destroy·장애 주입·덮어쓰기는 소유 대상·백업·복구 경로를 확인하고 변경을 보여준 뒤 진행한다.

## 6. 제출·감점·가산

- 현재 프로젝트 마감: **2026-12-13(일) 23:59, Asia/Seoul**. 2026-12-11 사용자 명시 확인에 따른다. 원문의 “14주차 수업일 12:00”은 아래 공지 인용에 보존하되 현재 일정은 이 최신 확인을 우선한다. 근거는 `docs/deadline.md` 참조.
- LMS에 `학번_이름_최종과제.zip` 하나 제출. 학번·이름은 사용자 확인 전 추정하지 않는다.
- 리포트 PDF와 `docs/REPORT.md`의 내용 일치. 본문 10~30쪽 권장(캡처·부록 제외).
- 리포트에는 서비스/요구, 전체 아키텍처·근거·SPOF, 요청·배포·대응 워크플로우 도식, Terraform/재현/검사, 정량 결과, S1/S2, AI 기록, 비용·성장·회고를 넣는다.
- 코드 전체·마스킹 캡처 포함. 시연 영상 권장, 큰 영상은 README 링크 가능.
- `.terraform/`, `*.tfstate*`, 실제 tfvars, `.env`, 키/인증 파일, plan/plan.json, dump, node_modules, 비마스킹 원본 로그는 제출 제외. 필요한 소스·lockfile·설정 예시는 포함.
- 최종 ZIP을 다시 풀어 내용·시크릿·마스킹·라이선스·문서 일치·재현 설명을 검사한다.
- Terraform 미사용: 구축·재현성 **12점 전체 0점**.
- 실제 시크릿 잔존: **10점 감점**, 폐기·재발급 여부와 무관.
- 라이선스 위반/출처 미표기: **5점 감점**.
- 지각: 마감일 당일23:59까지 가능, 계산된 총점의 **20% 감점**. 이후 제출 불가.
- 공개 GitHub는 선택. 동일 제출본의 공개 저장소 URL을 README에 적으면 **2점 가산**, 총점100점 상한. 공개 전 이력 포함 시크릿 검사.
- 증거·필요 백업 보존 후 프로젝트 자원을 정리하고 잔류 볼륨·IP·LB를 확인한다.

## 7. 새 채팅·후속 AI의 시작 절차

1. 이 파일과 `output/VirtualBank_AI_Execution_Plan.md`, 현재 존재하는 작업 상태 문서(`docs/task-status.md` 등), 실제 코드·최근 변경을 확인한다.
2. 과제 요건을 판단하거나 계획을 수정할 때 안내서 최신본의 해당 부분을 확인한다. 같은 세션에서 이미 읽은 변경 없는 원문을 불필요하게 반복 조회하지 않는다.
3. 가장 앞선 미완료 단계부터 이어간다. 이미 확정한 주제·Solid Cloud 한정·우선순위·기본 시나리오를 다시 질문하거나 임의 변경하지 않는다.
4. 목표·가정·실측·미확인을 구분한다. 미측정 값을 0 또는 성공으로 쓰거나 결과·타임라인·AI 오류를 꾸미지 않는다.
5. 계획서에 제안된 VM 수·사양·Provider·VIP는 확정 사실이 아니다. 실제 자원 확인 없이 배포 완료·HA 보장을 주장하지 않는다.
6. 완료는 실제 검증·증거가 있을 때만 표시한다. 작업ID·진행 상태·검사·증거·미해결·다음 행동을 남겨 다른 채팅에서 재개 가능하게 한다.
7. 과제에 불필요한 기능 확장보다 필수 조건과 정량 증거를 우선한다. 요구사항을 줄여야 하면 배점 영향과 남는 한계를 사용자에게 설명한다.

최종 확인일: 2026-12-11. 사용자가 과제 조건·주제·환경을 명시적으로 변경하면 관련 계획과 이 지침도 함께 갱신한다.

### 현재 작업 범위 확인 — 2026-12-11 / T02 최신 지시

사용자 최신 지시는 **3단계(T02) 설계 확정**이다. T00/T01은 사용자 완료 보고 기준 DONE으로 유지한다. 증설 보고값은 VM12/vCPU24/볼륨16/Primary360GiB, RAM64GiB는 기존 기록 가정이다. Provider0.5.0 init/validate/조회용plan 성공은 사용자 실행 보고 기준이다. 과거 DNS실패/UNKNOWN을 최신 상태로 재사용하지 않는다.

최신 실제 작업본은 `D:\College\Uni.3-2\[Infra]_Final_Task`이며 C:와 자동 동기화하지 않는다. 이번 D: 파일은 읽기만 했다. T02 산출물/완료·미확인은 docs/stage3-handoff.md 및 docs/stage3-inputs.md, 상태는 docs/task-status.md를 기준으로 이어간다. 기본은 Edge1/App2/DB2/Ops1이며 Edge SPOF를 남기고 LB/VIP는 검증 후 확장한다. G0 실제 진입 경로·offering/잔여량은 배포 전 미확인으로 유지한다.

이번 작업은 설계 문서·도식·산술/문서 검사·전달 패키지다. 앱/DB/Compose 구현·도구 재설치·인프라 변경·apply/destroy·장애주입·Git staging/commit/upload를 시작하지 않는다. 다음4단계는 T03전반이며 사용자의 후속 지시 때 수행한다. 이전 범위 밖 output/deferred-implementation 초안은 수용된 구현/증거가 아니고 이번 패키지에서도 제외한다.

## 8. 사용자가 제공한 과제 공지 전문

다음은 사용자가 제공한 공지의 전체 문장이다. 읽기 편하도록 줄바꿈과 Markdown 표기만 정리했다. 공지의 클라우드 선택 자유는 일반 과제 조건이며, 이 프로젝트는 사용자가 추가로 확정한 **Solid Cloud 한정**을 적용한다. 주제 예시는 일반적인 선택 안내이며 이미 확정한 가상 인터넷뱅킹을 다시 선정하라는 지시가 아니다.

인프라 설계 및 구축 **최종 과제**를 안내드립니다. 자세한 내용과 평가 기준은 첨부한 안내서를 확인해 주세요.

### [ 과제 내용 ]

- 서비스 하나를 정해 인프라를 설계하고 Terraform으로 배포하는 개인 과제입니다.
- 성능, 가용성, 보안, 비용을 측정하고, 장애나 보안 사고 같은 상황을 2개 이상 직접 재현해 대응합니다.
- 리포트에는 전체 아키텍처, 워크플로우, 정량 수치가 꼭 들어가야 합니다.
- 주제 예시는 참고용이니 관심 있는 분야로 자유롭게 정하셔도 됩니다.
- 기본 채점 기준을 충족하는 범위에서, 본인의 포트폴리오에 추가하면 좋을 아이디어나 기술 스택을 자유롭게 포함하셔도 무방합니다.

### [ 제출 ]

- 마감: **14주차 수업일 12:00** (기말고사 전)
- 방법: 학교 LMS에 압축 파일 1개
- 지각: 당일 23:59까지 가능, 20% 감점

### [ 주의 ]

- Terraform을 쓰지 않으면 구축 점수 12점이 0점 처리됩니다.
- API 키 같은 시크릿이 실제 값 그대로 제출물에 있으면 10점이 감점됩니다. 제출 전에 꼭 제거하거나 마스킹해 주세요.

### [ 자원 요청 ]

- Solid Cloud 자원이 더 필요하면 [#민원상담](https://dku-solid.slack.com/archives/C092KBT0US2) 채널에 요청해 주세요.
- AWS, GCP, NCP 등을 사용할 경우에는 별도의 지원이 되지 않으니 상황에 맞게 인프라 채택 및 활용해주세요.


### 현재 작업 범위 갱신 — 2026-12-11 / T03 전반

사용자 최신 지시는 4단계 핵심 API·DB·테스트 데이터·정합성 검증이다. T00/T01 DONE(사용자 보고), T02 DONE(설계)을 유지한다. 위 T02 구현 금지는 그 당시 범위이며 이번 명시 지시로 T03 전반 구현이 허용됐다.

이번 변경은 D: 쓰기 제한으로 별도 C: 작업본에서 수행했다. D:는 읽기만 했다. 변경 ZIP을 비교·병합한 후 docs/stage4-handoff.md와 docs/task-status.md부터 이어간다. 실제 로컬 검증은 Node22.21.0/PostgreSQL18.6, 29/29 PASS다. PostgreSQL17·full seed·브라우저/UI·복제/HA·성능·복구는 별도 미수행으로 유지한다. T03 전체/G2 완료로 확장하지 않는다.

이번 범위에는 웹·캐시·health/metrics·Compose·클라우드 변경·Git staging/commit/upload가 포함되지 않았다. 다음5단계는 후속 사용자 지시 때 수행한다. 실패 기록·실제 AI 오류는 ai-log.md, 검증 증거는 evidence/T03을 기준으로 한다.


### 최신 작업 범위 — 2026-12-11 / 5단계 T03 후반

사용자 최신 지시는 4단계 ZIP과 최신 D: 비교·병합 후 웹·공개cache·health/metrics·로컬 Compose·full seed 검증이다. 후속 지시로 별도17 설치 없음과18 사용을 확인했다. 안내서에17 필수 조건은 없으며 ADR-004에 근거를 기록했다. 로컬 실제18.6/금융29+신규8 PASS·Chrome13·full10000/20000/200000/400000 위반0이다. 17 호환성은 미검증으로 유지한다.

작업본 C:\workspace\virtualbank-stage5, 상태 docs/task-status.md, 인계 docs/stage5-handoff.md와 stage5-validation.md가 최신이다. D:\College\Uni.3-2\[Infra]_Final_Task는 읽기만 했고 실제 반영하지 않았다. Compose config PASS이나 Docker pipe 접근 거부로 build/up은 BLOCKED다. 사용자 일반 터미널에서 D: merge preview/적용·DockerServer 확인·Compose 잔여 검증을 이어간다. cloud/Git쓰기·권한변경·추가설치 자동 시작 금지. T00/T01 DONE 유지, T03전체/G2 IN_PROGRESS다. 과거 T02 한정/5단계 TODO/17강제 gate 서술보다 이 최신 지시와 ADR-004를 우선한다.


### 5단계 최종 인계

5단계/T03/G2 로컬통합완료. 다음은 후속지시에따른Solid Terraform·CI·배포준비. 초기병합기재실행·17추가설치·권한변경·apply/destroy·장애주입·Git쓰기를 자동시작하지않는다. 클라우드/HA/S1/S2/복구/성능은여전히미수행이다.


### 최신 작업 인계 — 2026-12-11 / 6~7단계 T04

사용자 최신 지시는 Terraform·배포 준비·정적검사·CI와 가능한 read-only plan이며 apply/destroy/cloud변경/장애/Git쓰기는 금지다. T03/5단계/G2는 사용자 Compose15·Chrome13·I01~I08위반0·exit0 근거로 DONE 유지한다. 현재 작성본 C:\workspace\virtualbank-stage67, D:\College\Uni.3-2\[Infra]_Final_Task는 읽기만 했으며 이번 변경 미반영이다.

최신 첨부ZIP은370325바이트/69cb736f61f06a576b0efdbd23877c34ae9b87af1ede1c62a3b1e5d882dc9869, stage5-final-manifest162파일이 기준이다. 초기 Merge-Stage5 재실행 금지. 현재 산출물 무결성은 stage67-manifest.json. 문서 docs/stage67-handoff.md·stage67-runbook.md·task-status.md·ADR-005 및 evidence/T04가 최신이다.

Provider0.5.0 schema로 Terraform·cloud-init·역할renderer·helper·CI 작성, fmt/validate/mock6·Checkov16/negative2·단위18·Composeconfig5·시크릿검사 통과. 실제 Solidplan은 입력/인증없음으로 BLOCKED, GitBash문법검사는 세션보안 BLOCKED, Linuxvalidator/원격CI는 미실행. T04전체/G3 IN_PROGRESS다. 사용자 후속 요구: 기존 인증PowerShell에서 Read-SolidInputs.ps1 -ProjectRoot D프로젝트를 실행하고 Solid-Inventory-For-Review.json만 반환. 키/원응답은 받지 않는다. 받은 실제입력으로 read-only plan을 계속하되 apply금지 유지.


### 2026-12-12 / 최신 T04 마감 인계

현재 인계 docs/stage67-handoff.md·task-status.md와 evidence/T04/final-review/consolidated-status.json이 우선이다. 작업본 C:\workspace\virtualbank-stage67-final-20261212, D최신소스를읽어작성했고이번변경D미반영이다. 후속pilot수정은 SharedNetwork/SG없음/hostnftables이며 초기SG코드를복구하지않는다. 실제pilotplan VM1/terraform_data3·정책4PASS·삭제없음을 사용자sanitized파일로확인했다. standalone/원본미보존/runtime미검증을 유지한다.

이번fmt/validate/mock8/단위31/Checkov4+위반4/Composeconfig5PASS. 최신Linux는Docker권한거절로BLOCKED; 과거PASS재사용금지. 일반PowerShell에서 새 scripts/Validate-Linux-Stage67.py 한명령을 실행해 결과확인후상태갱신한다. 현재T04전체는IN_PROGRESS_LINUX_VALIDATION_BLOCKED. 원격CI구성만/실행없음. full실제plan은pilot실측조건대기. apply/destroy/cloud/Git쓰기금지유지. 초기Merge-Stage5/오래된pilot설치기재실행금지.


### 2026-12-12 / T04 최종 완료

사용자실행latestLinuxPASS를JSON·로그와sourcehash7개(C/D일치)로확인했다. shell22/schema8/nft14/HAProxy2PASS, Windows줄바꿈오류수정·회귀추가로단위32/32다. T04(6~7단계)배포전범위DONE_PREDEPLOY이며이전BLOCKED/IN_PROGRESS인계보다우선한다. 최종docs/stage67-handoff.md·task-status.md·consolidated-status.json을따른다. 원격CI는구성만/미실행, 실제fullplan은T05pilotruntime/fullbootstrap입력조건대기, 실제배포/HA/성능은미완료다.

최종추가문서/회귀시험은C:\workspace\virtualbank-stage67-final-20261212이며이번D직접쓰기없음. 실제D핵심검증소스와해시는동일하다. D파일반영은새manifest/mergerpreview로별도수행한다. 이번apply/destroy/cloud/Git쓰기없음. 다음8단계는별도사용자지시후진행한다.


### 최신 인계 — T06/9단계 DONE

# VirtualBank 9단계 완료 및 10단계 인계

상태: **T06 / 9단계 DONE**, 사용자 PC 실제 결과 `STAGE9_COMPLETE` 확인.
완료 시각: 2026-12-12T22:31:52.698063+09:00 (KST).


최신 상태는 docs/stage9-handoff.md와 docs/task-status.md 및 evidence/T06를 따른다. 과거 T02/T04 범위 메모보다 최신 사용자 작업 지시를 우선한다. 다음10단계는 별도 지시 후 진행한다.


### 最新 T09 / 2026-12-13

12단계200RPS용량실측완료,서버개선/증설/변경후재시험미수행. scenarios/S2/postmortem.md와evidence/T09가기준. 이후13단계T10은사용자지시와구체적대상/백업/plan검토로이어간다. S2시험승인은destroy/apply승인이아니다. D:자동동기화/Git쓰기를하지않는다.


## 2026-12-13 T11 최종 상태
최신 사용자 지시는14단계 보고·제출본완성이다. docs/REPORT.md와 docs/task-status.md, evidence/T11을 우선한다. 이 제출본은 마스킹 사본이며 원본 source hash와 차이가 기록된다. 실제 운영은 기존 stage13 cycle manifest/known-hosts를 보호된 원본경로에서 사용한다. 과거 범위 제한과 TODO는 당시 기록이다. 이번 새 클라우드/Git/LMS쓰기 없음.
