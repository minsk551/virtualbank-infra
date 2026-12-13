# VirtualBank 3단계 설계 전달본

기준일2026-12-11 KST / T00 DONE·T01 DONE(사용자 보고) / T02 DONE(설계 문서) / 다음4단계T03전반.

먼저 [3단계 완료·인계](docs/stage3-handoff.md)를 읽는다. 요구·API·DB·구성·망·워크플로우·SLO/실험·비용·추적표를 정리했다. 앱/배포/실측 완료 보고서가 아니다.

## 핵심 결정

- 기본은 Edge1/App2/DB2/Ops1, S2에서 App3 비교. root20GiB 가정 기본240/S2 260GiB.
- Edge SPOF가 남는다. LB/VIP 미확인 기능에 의존하지 않으며 검증 후 HA 확장이 가능하다.
- 이체는 단일 transaction·멱등key·정수금액·원장2건·timeout 결과 확인.
- 정상20/S2 200업무/s, S1 단일App/이중App 비교, 별도DB restore의 RPO/RTO.

## 최신 D: 작업본에 반영할 때

대상은 `D:\College\Uni.3-2\[Infra]_Final_Task`다. 이 전달본이 D:를 자동 변경하지 않는다.

1. ZIP은 별도 임시 폴더에 푼다. LMS 최종 제출본으로 사용하지 않는다.
2. 기존 docs/environment.md, docs/task-status.md, ai-log.md는 보호된 로컬 백업으로 보존하고 병합용 문서와 비교한다. ZIP 생성 이후 사용자가 추가한 내용이 있다면 유지한다.
3. 새 설계 docs·diagrams·evidence/T02·README_STAGE3.md·scripts/Review-Stage3.py를 같은 상대 위치로 반영한다. 단, 이 파일이 이미 생겼다면 차이를 먼저 검토한다. 앱·terraform 예시·versions.lock·.gitignore는 바꾸지 않는다.
4. README.md의 기존 상태를 T00/T01 DONE(사용자보고), T02 DONE(설계)로 정리하고 docs/stage3-handoff.md 링크를 추가한다. 기존 소개/연결은 유지한다.
5. output/VirtualBank_AI_Execution_Plan.md가 없는 경우 기존 원문 링크와 이번 설계를 함께 참조한다. 과거 계획의 quota/대기 상태보다 이번 사용자 보고와 stage3-inputs.md를 우선한다.

선택적인 문서 재검사 명령은 프로젝트 root에서 `python scripts/Review-Stage3.py`다. 이 스크립트는 지정된 설계 문서/JSON만 읽고 evidence/T02/design-review.json을 갱신한다. 인증·cloud API·도구 설치·Git·app 실행을 하지 않는다. 결과는 문서/산술 검토이며 배포 검증이 아니다.

## 포함 범위

docs의T02 문서·환경/상태 병합본, ai-log.md, diagrams 원본5개, 비밀 없는 검토 증거, 문서 검토 스크립트, 이 README만 포함한다. 과거 계획/과제 원문은 링크로 참조한다. 원본로그·백업dump·실제tfvars/state/plan·키·.env·.venv·.git·node_modules·후속 구현 초안은 포함하지 않는다.
