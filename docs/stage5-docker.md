# 로컬 Compose 최종 결과와 재현 절차

현재 상태는 **PASS**다. 2026-12-11 22:15:12.790KST 사용자가 D:에서 verify-compose.mjs를 실행했고15개 통합·13개 Chrome·I01~I08 위반0·종료0을 확인했다. 이번 최종화에서 실제 D: 결과파일을 읽어 채팅과 일치함을 확인했다. 초기 AI 세션의 named pipe Access is denied는 history의 과거 실패다. 지금 검증을 다시 돌릴 필요는 없다.

## 구동 구성

db/cache는 internal backend에만 연결한다. app_a/app_b는 backend+frontend에 연결하고127.0.0.1:8443/8444에만 바인딩한다. 이 D: 최종 compose 설정을 ZIP에 포함했다. init은 성공종료하는1회성 작업이다. image tag는 Node22.21.0-bookworm-slim과 postgres18.6-bookworm이며 digest·컨테이너 정확patch·원본build/up/ps 로그를 별도 수집하지는 않았다.

## 재현이 필요할 때만

일반 PowerShell에서 프로젝트 절대경로로 이동하고 docker version의 Server 연결을 확인한다. 기존 local-private/compose와 compose-results·프로젝트볼륨이 있다면 삭제하거나 prepare를 다시 실행하지 않는다. 시험인증서는1일 유효하므로 만료여부를 확인한다. 암호와DB볼륨을 분리해 임의초기화하지 않는다.

새 빈 작업본/새 전용 데이터로 재현하고 동명 virtualbank-stage5 프로젝트나볼륨이 없는 경우에만 Python·기존Chrome 시험의존성을 확인한 뒤 prepare를 수행한다. C:와D:에서 같은 프로젝트이름으로 동시에 실행하지 않는다.

```powershell
Set-Location -LiteralPath 'D:\College\Uni.3-2\[Infra]_Final_Task'
docker context show
docker version
docker compose version
$env:VB_PYTHON = (Get-Command python -CommandType Application).Source
$env:VB_BROWSER_EXECUTABLE = 'C:\Program Files\Google\Chrome\Application\chrome.exe'
```

기존 프로파일이 없는 새 전용환경에서만:

```powershell
& $env:VB_PYTHON .\scripts\prepare-compose.py
```

서비스 실행이 필요한 경우 단계별 성공을 확인한다:

```powershell
docker compose -f compose.local.yaml config --quiet
docker compose -f compose.local.yaml build
docker compose -f compose.local.yaml up -d
docker compose -f compose.local.yaml ps --all
node .\scripts\verify-compose.mjs
$LASTEXITCODE
```

db/cache/app_a/app_b 실행정상과 init Exited(0)을 확인한다. 검증기 status PASS, browser.status PASS/count13, invariants.status PASS/각위반0, 종료0이 정상기준이다. 검증기는 합성시험이체를 추가한다. 재실행결과는208이체/416원장과 달라도 무방하며 각실행증거를 구분한다. 원본fixture/비밀번호/앱설정/token/key를 공유하지 않는다.

결과파일 읽기는 대괄호경로의 상대경로오류를 피하려고 절대 LiteralPath를 쓴다:

```powershell
Get-Content -LiteralPath 'D:\College\Uni.3-2\[Infra]_Final_Task\evidence\T03-stage5\compose-runtime.json' -Raw
```

App A https://localhost:8443, App B https://localhost:8444. 자체서명 인증서는 시험용이며 OS전체 신뢰설정을 바꾸지 않는다. 종료는 해당프로젝트의 compose stop을 사용하고 down -v/볼륨삭제를 자동수행하지 않는다. cloud/S1/S2/복제/백업검증과는 별도다.
