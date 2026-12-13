# T08 AI 작업 기록 (준비 단계)

요청: 10단계 완료본을 이어받아11단계 S1 수행. 사전 명세: Solid Cloud 기존 소유 서비스, 단일/이중 앱 비교,20RPS,거래 정합성 유지,구체적 장애 범위 사전 검토.

수행: 기존 소스/실제 인계/안내서 확인, 컨테이너 종료 시험 도구·읽기 검사·독립 복구timer·원자료/타임라인·분석 작성. 로컬 시험과 실측을 구분. SSH 조회 차단으로 실제 장애는 미실행.

실제 관찰 오류: 읽기 전용 preflight를 기존10단계 controller로 호출하면 기존 results의 요약/보고서 경로를 재사용하여 이전 결과를 덮어쓰는 것을 확인했다. 새11단계 진단을 별도 경로에 보존하고 완료 ZIP 기반 원래 JSON/MD를 복구했다. 기존 완료ZIP의SHA256 876f27f7d67c561ed93c10b75765654dc478012b1566f2bec5e4bb80d5427992는 유지했다. 새로운11단계 도구는 실행token별 폴더를 만들고 충돌 시 거부한다. 오류를 장애 시험 결과나 새 성공 증거로 사용하지 않는다.

검증: Python/Node 문법, 승인 없는 실행 차단, timer 실패 시 중단 명령 차단, 잘못된 대상 거절, 복제/성공ID 누락 거절, probe 연속성과 간격 시험. 시험 결과는 Stage11-Preparation-Checks.json에 기록한다. 실환경 timer/복구/Node 부하는 실행 전 미검증이다.

## User execution blocked before mutation — 2026-12-12 23:33 KST

Actual preflight: db1/db2/app1/app2/edge1 PASS; ops1 guest exit1. Root cause in AI code: used receipt field file_name instead of filename, and omitted backups subdirectory. Corrected to the existing T06 writer contract. Added valid-receipt, corruption, and path-escape tests. All12 local tests PASS. No interruption or load occurred. AI session read-only retry remains SSH exit255; corrected runtime preflight still needs user PowerShell.
