# 캡처 증거 인덱스

실제 로컬 정적검사 출력 또는 보존된 원자료를 headless Chromium148.0.7778.96에서 연 viewport 캡처다. 브라우저의 글꼴/줄바꿈만 가독성에 맞추었고 숫자·내용을 그린 결과 카드가 아니다. 터미널 창이나 과거 서비스 UI/장애 순간을 촬영했다고 주장하지 않는다.
.txt 열람 사본은 원자료와 바이트 동일하며 source/view SHA가 capture-records.json에 기록된다. 새 Checkov 출력의 후보 루트만 [SUBMISSION_ROOT]로 마스킹했다.

| 파일 | 실제 열람 시각(KST) | 원자료 | 구분 |
|---|---|---|---|
| static-analysis.png | 2026-12-13T03:51:28.045000+09:00 | evidence/final-review/checkov-current.txt | 이번 로컬 검사 출력 |
| static-analysis-negative.png | 2026-12-13T03:51:28.179000+09:00 | evidence/final-review/checkov-host-negative.txt | 이번 로컬 검사 출력 |
| s1-source-view.png | 2026-12-13T03:51:28.305000+09:00 | results/T08/summary.csv | 보존된 과거 시험 자료의 현재 열람 |
| s2-source-view.png | 2026-12-13T03:51:28.430000+09:00 | results/T09/minute-timeline.md | 보존된 과거 시험 자료의 현재 열람 |

Checkov 정상4통과는0실패/0skip이며 의도위반은 legacy2+host2가 각각 예상exit1로 차단됐다. negative 캡처는 host fixture2건을 보여주며 전체 의도위반4건은 두 로그로 대조한다. 원서비스 기능·운영 콘솔의 새 캡처는 수행하지 않았다.
