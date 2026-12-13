# T02 입력·근거·미확인 구분

기준일: 2026-12-11 KST. 아래 최신 입력을 채택한 설계 기록이다.

## 최신 입력 우선순위

1. 이번 사용자 명시 지시: 3단계(T02) 진행, 첨부 T00/T01 보고서 참고.
2. 이번 T00 완료 보고서: T00 DONE, T01 DONE 수용, 증설값·접속 성공·D: 최신 경로. 과거 T01 보고서의 T00 미확인과 과거 quota를 갱신한다.
3. T01 완료 보고서와 D: 현재 비밀 없는 파일: 도구·환경·작업 구조의 근거.
4. 안내서·공지 원문, 기존 AI 실행 계획: 과제 조건과 전체 단계 기준. 사용자 최신 완료 판정/범위/마감이 과거 상태보다 우선한다.

## 직접 확인과 사용자 보고

| 입력 ID | 확인한 내용 | 근거 수준·제한 |
|---|---|---|
| E01 | T00/T01 완료, 증설 반영, 접속1~10 정상 | 사용자가 이번 메시지에 제공한 완료 보고서·명시 수용. 실행 원본 독립 재검증 아님 |
| E02 | VM12/vCPU24/볼륨16/Primary360GiB | 사용자 보고 한도. 현재 Used/Available 아님 |
| E03 | RAM64GiB | 기존 기록 유지 가정, 이번 최신 인증 조회 아님 |
| E04 | D: README/versions.lock/environment/task-status/ai-log/제외 규칙 | 이번 AI가 비밀 없는 파일 본문 직접 확인. 현재 도구 명령 재실행 아님 |
| E05 | D: app/config/tests/diagrams에 구현 파일 없음, terraform에 예시 tfvars만 확인 | 파일명 목록 직접 확인. .venv/local-private/.git 내부·키·실제 tfvars/state/plan/원본 로그 미열람 |
| E06 | C:의 계획·T00 문서는 증설 전 상태 | 이번 직접 읽기. D:와 자동 동기화하지 않음 |
| E07 | 안내서7쪽·공지1쪽·실행 계획 원문 | 지정 ID로 읽음. 안내서p2~4는 범위 지정으로 재확인 |
| E08 | Provider0.5.0, init/validate/이미지조회 plan 성공 | 최신 T00 사용자 보고 기준. cloud resource 생성 권한·HA 증거 아님 |

최신 실제 작업 경로는 `D:\College\Uni.3-2\[Infra]_Final_Task`다. 채팅 인계의 역슬래시 표시가 깨진 문자열 대신 실제 존재 확인한 경로를 사용한다. C:는 이번 편집·검토 산출물 경로이며 D:와 별도다. D: 파일은 이번 작업에서 변경하지 않았다.

## 도구 정보 반영

D: versions.lock.md에는 Node22.21.0, npm11.7.0, Python3.12.7, Terraform1.16.2, Docker Client/Server28.5.1, Compose2.40.3-desktop.1, k6 2.4.0, Checkov3.4.14 등이 기록돼 있다. 해당 파일의 기록을 읽은 것이며 이번에 각 버전을 실행 검증한 것은 아니다. PowerShell5.1 기록은 기록 당시 세션 기준이다. 사용자 IDE7 계열을 별도 확정하지 않는다. T01 도구 설치·hello-world·k6/Checkov 준비를 반복하지 않는다.

Checkov의 기존 성공 형식:

```powershell
& '.\.venv\Scripts\python.exe' '.\.venv\Scripts\checkov' --version
```

이는 기존 실행 기록의 명령이며 이번 재실행 요구가 아니다. 이후 실제 보안 분석은 T04에서 같은 실행 형식으로 -d terraform 등 필요한 인수를 지정한다.

## 배포 전에 닫을 항목

| ID | 미확인 | 담당 단계·판정 |
|---|---|---|
| U-NET | VPN→Edge 주소/CA 이름의 실제443 도달, Shared망 통제 방식 | T04/T05. 실패 시 해당 배포 경로 수정, T00 재완료 요구 없음 |
| U-DISK | actual root/data offering·GB/GiB·시스템VM/snapshot 산입·잔여 quota | T04 plan 전 산정. capacity-plan 재계산 |
| U-HA | LB/VIP·고정 진입 경로 HA | 조건부 확장. 기본안은 의존하지 않음 |
| U-DOMAIN | anti-affinity·물리 장애도메인·native 암호화 | T04/T05 가능한 근거만 기록, 미확인 한계 유지 |
| U-ARTIFACT | 컨테이너/패키지 패치·digest·라이선스·egress | T03/T04 실제 확정·검사, latest 금지 |
| U-COST | 단가·실제 청구 근거 | T07~T11 비용 표. 모르면 미확인 |
| U-ID | 제출 학번·이름 | T11 사용자 확인. 메모리/경로에서 추정 금지 |

T02는 기본 프로파일·논리 경로와 위 검증 위치를 정한다. 기존 G0의 실제 최종 진입 경로 검증은 열린 상태이며 서비스 배포 성공으로 표시하지 않는다. 사용자 보고로 완료한 T00/T01은 유지한다.
