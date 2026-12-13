# VirtualBank 환경 기록 — T02 최신 반영

갱신: 2026-12-11 KST. T00/T01 DONE은 사용자 실행 보고 기준이다. 이번 AI가 도구·인증 원본을 독립 재실행했다는 뜻이 아니다.

## 작업본·완료 상태

- 최신 실제 작업본: `D:\College\Uni.3-2\[Infra]_Final_Task`.
- 이번 설계 산출물은 별도 C: 작업본/전달 패키지에 작성했다. D:를 자동 변경하지 않았다.
- T00 자원·VPN/API·Provider init/validate/조회 plan PASS: 사용자 최신 완료 보고서로 수용.
- T01 도구·Docker Server/hello-world·k6·Checkov 준비·Git 제외 검증 DONE: 사용자 보고. 설치/버전 실행을 반복하지 않았다.
- T02 요구/API/DB/망/구성/SLO/실험 설계 완료. 앱·cloud 배포·성능/HA·복구·정적 보안 검사 미수행.

## 자원·Provider 입력

| 항목 | 최신 입력 | 근거·한계 |
|---|---|---|
| VM/vCPU/볼륨/Primary | 12 / 24 / 16 / 360GiB | 증설 사용자 보고 한도, 현재 사용량/잔여량 미확인 |
| RAM | 64GiB 기존 기록 유지 가정 | 이번 최신 인증 조회값 아님 |
| Provider | cloudstack/cloudstack 0.5.0 | 사용자 접속 성공 보고. 실제 생성/지원 LB·VIP까지 입증하지 않음 |
| 이미지 | Ubuntu_24.04 조회 성공 | 사용자 보고. 실제 최소 root/offering은 미확인 |
| 최종 기본 설계 | Edge1/App2/DB2/Ops1 | 논리 경로·자원 가정은 architecture.md. 실배포 미검증 |
| G0 최종 경로 | 검증 미완료 | T04/T05 gate. T00 완료를 취소하지 않음 |

D:의 도구 버전 기록은 versions.lock.md가 기준이다. 이번 직접 읽기에서 Node22.21.0·Terraform1.16.2·Docker28.5.1·k6 2.4.0·Checkov3.4.14 등의 기록을 확인했다. 설치 패치 최신성/보안 통과는 별도다. PowerShell5.1 기록은 해당 당시 세션 기준이며 IDE7 사용을 추정하지 않는다.

## 기존 Checkov 성공 실행 형식

```powershell
& '.\.venv\Scripts\python.exe' '.\.venv\Scripts\checkov' --version
```

기존 환경에서는 checkov.exe가 없고 checkov.cmd가 전역 Python을 골라 실패했으므로 위 가상환경 Python 형식을 유지한다. 이번에 보안 분석을 실행한 것은 아니다.

## 기존 T01 검증과 제외 규칙

실제 비밀 파일의 존재를 의미하지 않는 시험 경로6개(local-private/check.txt, .env, terraform/terraform.tfvars, terraform/terraform.tfstate, .venv/check.txt, node_modules/check.txt)의 Git 제외와 예시2개(.env.example, terraform/terraform.tfvars.example)의 포함 가능 여부를 사용자 보고 기준 PASS로 유지한다. 실제 설정 값은 대화·패키지에 넣지 않는다. Git staging/commit/upload는 수행하지 않는다.

D: 현재 파일에는 과거 T00 UNKNOWN/T01 IN_PROGRESS·script 부재 문구가 남아 있었으나 사용자 최신 완료 결정으로 갱신한다. source와 미확인은 stage3-inputs.md/stage3-sources.md, 설계는 stage3-handoff.md를 따른다.


## T04 최신 실행 관찰 — 이전 미수행 표기보다 우선

2026-12-11. Terraform1.16.2/Provider0.5.0·Checkov3.4.14 설치본으로 실제 fmt/validate/mock/정적분석 실행. 원본ZIP/최종manifest와 D구현 동일성 확인. T03Compose완료유지. 실제 zone/network/offering·잔여quota·SG권한은 아직 이 세션에서 조회하지 못했다. 현재 프로세스에는 CLOUDSTACK 인증변수 없음. D소스미변경. 상세 docs/stage67-handoff.md. 기존 Set-SolidCredentials.ps1과 Initialize-Stage1.ps1을 확인했고 사용자 인증PowerShell에서 읽기조회할 helper를 작성했다. Git Bash 보안거절은 별도이며 Docker 과거BLOCKED로 T03을 되돌리지 않는다.


## 2026-12-12 최신 확인

최신Dpilot코드및사용자sanitizedplan을확인했다. SG없는SharedNetwork와hostnftables를사용한다. 최신pilot문서보고quota는VM16/vCPU16/RAM32768MiB/볼륨16/Primary240GiB이며초기계획수치를현재조회값으로재사용하지않는다. listResourceCounts실패기록은유지한다. 실제사용량은배포전재조회한다. 사용자pilotplan은standalone·VM1create·정책4PASS·runtimefalse다. 최신검사31+mock8PASS, Docker서버는현재AI세션권한거절이라Linux미완료. 상세최신handoff참조.
