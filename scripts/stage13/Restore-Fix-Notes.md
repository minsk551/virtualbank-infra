# T10 복원 중단 수정 — 2026-12-13 KST

사용자 실행: 00:56:21 사전 검사/측정 시작 → 00:56:25 PC 백업 인증 → 00:56:29 격리 DB ready → 00:56:30 실패 종료. cleanup.stopped=true, data_preserved=true. 백업은 6,402,262 bytes이며 보호된 PC 경로에 보존됐다. 운영 DB 덮어쓰기·클라우드 자원 변경·destroy/apply는 수행하지 않았다.

확인된 구현 결함:

1. 기존 코드는 SSH/명령의 stderr를 버리고 공통 오류만 남겼다. 따라서 이번 원래 실패의 상세 원인은 확정하지 못한다. 수정본은 보호된 PC 디렉터리에 실패 stdout/stderr를 보존하고 공개 결과에는 단계·exit code·분류만 남긴다. guest 내부 실패도 root 전용 진단 파일로 보존한다. stdin 백업 평문은 로그에 저장하지 않는다.
2. 기존 ready 검사는 pg_isready 성공만 확인했다. 최초 초기화 중 임시 서버가 소켓 접속을 허용하는 구간을 배제하지 못한다. 이번 원인 후보이며 실제 원인 확정은 별도 로그가 필요하다. 수정본은 컨테이너 PID1이 최종 postgres인 것과 pg_isready, 예상 DB/사용자의 SQL 응답을 모두 확인한다. 이전 중단 컨테이너를 재시작하거나 덮어쓰지 않는다.

동일 명령으로 다시 실행한다.

```powershell
& 'C:\workspace\virtualbank-stage13-20261213\Run-Stage13.ps1' -ExecuteRestore
```

수정본은 이전 정지 컨테이너의 생명주기 로그를 조회해 ready 판정 뒤 초기화가 끝났는지 확인한다. 원문 로그·SQL·비밀은 반환하지 않는다. 이후 새 고유 대상에 복원한다. `PG_RESTORE_COMMAND_PASS` 이벤트로 복원 명령 성공과 검증 단계를 구분한다. 실패 시 `failed_phase`와 안전한 오류 분류가 결과 JSON에 남는다. 마지막 결과 JSON만 전달한다.

로컬 회귀 검사 11개 및 Python compile/PowerShell parse를 검증했다. 실제 Solid Cloud에서 수정 효과는 재실행 전 미검증이며 RPO/RTO와 재생성 완료를 주장하지 않는다. AI 세션의 재조회는 SSH_AUTHENTICATION_DENIED라서 사용자의 기존 VPN PowerShell 실행이 필요하다. 누적 기반은 기존 12단계 ZIP이고, 이번 파일은 13단계 수정 코드다.
