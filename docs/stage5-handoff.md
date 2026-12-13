# 5단계 최종 완료 보고·인계 — T03 로컬 통합 / G2

2026-12-11 KST 최종 갱신. **5단계 및 T03/G2 로컬 기능·통합 범위는 완료**다. 사용자가 D: 프로젝트에서 실행한 Compose 통합 15개, 실제 Chrome 13개, I01~I08 위반 0과 종료 코드 0을 확인했다. 이번 문서 갱신에서도 D: 결과 파일을 읽어 채팅 출력과 일치함을 확인했다. 클라우드 배포·HA·성능·S1/S2 완료를 뜻하지 않는다.

## 1. 최종 구현

- 합성 고객 로그인/로그아웃, 본인 계좌·잔액, 가상 내부 이체, 거래 내역 웹/API.
- 미확정 이체의 동일 key 보존, 새로고침 후 결과 조회, 제한된 명시적 동일 key 재전송. 응답 유실을 새 이체로 처리하지 않는다.
- 공개 상품/공지 공유 TTL 캐시와 DB fallback, cache=off 대조 경로. 인증·잔액·거래 정보는 캐시하지 않는다.
- live/ready/write-ready 분리와 token으로 보호한 metrics.
- 단일 PC Compose: DB1/App2/cache1/init. App A/B는 backend와 frontend에 연결하고, DB/cache는 internal backend에만 둔다. App 포트는 127.0.0.1:8443/8444에만 바인딩한다.

## 2. 실제 검증 결과

| 검증 | 결과 | 근거·실행 범위 |
|---|---|---|
| 금융 회귀 | 29/29 PASS | 기존 Windows PostgreSQL18.6 격리 run, test-summary.json |
| 신규 기능 | 8/8 PASS | 기존 기능·브라우저 통합 run |
| 기존 Chrome 상세 | 13개 PASS | browser.json, 기존 Windows run |
| typecheck/build/Compose config | PASS | 기존 static-checks.json; 이번 문서 갱신에서 재실행하지 않음 |
| 전체 규모 seed | 10,000고객/20,000계좌/200,000이체/400,000원장, 위반0 | 별도 Windows PostgreSQL18.6 run, full-seed.json |
| Compose 실제 통합 | 15개 PASS, 종료 코드0 | 사용자 D: 실행, compose-runtime.json |
| Compose 실제 Chrome | 13개 PASS, Chrome158.0.8127.108 | 같은 Compose run의 browser 결과 |
| Compose DB 정합성 | I01~I08 모두0 | 같은 Compose run의 invariants 결과 |
| D: 반영 | 원본 manifest 대상141파일 모두 존재 | 139개 원본과 동일, compose 설정과 runtime 결과 2개 갱신; 백업 journal131항목 확인 |

Compose 실행 시각은 **2026-12-11 22:15:12.790 KST**(13:15:12.790 UTC)다. 최종 검증 데이터는 **20고객/40계좌/208이체/416원장**, 잔액 합계 **40,000,000,000원**이다. 기존 Windows 소규모 run의 271이체/542원장과 별개 run이므로 덮어쓰거나 합산하지 않는다. full seed는 이번 Compose에서 다시 생성한 결과가 아니다.

Compose 통합 15개는 두 App live/ready(4), 공개 캐시 공유·우회(2), 로그인·본인 계좌·동일key 단일 이체·key 조회·내역·보호metrics·logout(7), 실제 브라우저(1), DB 불변식(1)이다. 브라우저 13개에는 쿠키 속성·비밀번호 입력 제거·응답 유실·reload key 유지·결과 조회·동일key 수동 재전송·logout·모바일 표시가 포함된다.

`acknowledged_count=0`은 별도 성공 응답 ID 집합을 이 불변식 검사기에 전달하지 않았다는 의미다. 이체 성공0건이라는 뜻이 아니다. 이전 금융 회귀의 성공ID68개 대조는 별도 evidence/T03 결과다.

## 3. D: 반영과 최종 코드의 출처

초기 AI 작업은 D: 쓰기 제한 때문에 C: 별도 작업본에서 진행했다. 이후 사용자가 직접 D:에 반영하고 Compose 검증을 실행했다. 이번 갱신에서는 D:를 읽기만 했으며, 원본 manifest의141파일이 모두 존재함을 확인했다. 원본과 다른 것은 compose.local.yaml과 compose-runtime.json 두 개뿐이다. 백업 폴더 stage5-merge-backup-20261211-213908-950의 journal131항목도 확인했다. 실제 preview/No changes 콘솔 전문을 추가로 확보한 것은 아니므로 이를 새 관찰로 꾸미지 않는다.

최종 ZIP은 원본 ZIP을 보존한 정확한 바이트에서 출발해, D:의 두 변경을 포함하고 현재 상태·인계·증거를 갱신한 스냅샷이다. compose 변경은 두 App에 frontend 네트워크를 추가한 것이다. 이 설정에서 통합 PASS가 확인됐지만, 변경 전 네트워크 오류를 독립 재현한 로그는 없으므로 근본 원인을 단정하지 않는다.

**현재 요청으로 D: 원본 문서를 수정하거나 Docker를 재실행하지 않았다.** D:의 예전 task-status에는 BLOCKED가 남아 있을 수 있다. 이 최종 전달본의 docs/task-status.md를 최신 인계 기준으로 사용한다. 이미 검증한 D:에 전체 ZIP을 다시 덮어쓰거나 초기 병합기를 재실행할 필요는 없다.

## 4. 과거 차단·오류의 처리

초기 Docker named pipe Access is denied는 당시 AI 실행 환경의 실패 기록으로 보존한다. 이후 사용자 Compose PASS가 최신 상태다. 상대경로 Get-Content 실패도 검증 실패가 아니다. 이번에 D: 절대경로에서 결과 파일 존재·내용을 직접 확인했으므로 결과 파일 위치 미확인은 해소됐다.

초기 ZIP의 시험 소스3개 누락, TypeScript 중복 status, 브라우저 CSP unsafe-eval 문제와 실제 수정·재검증은 ai-log.md와 이전 검증 기록에 유지한다. 이번 frontend 설정 차이를 추가 AI 오류로 임의 집계하지 않는다.

## 5. 버전·보안·범위

PostgreSQL17은 과제 필수가 아니며 사용자 지시대로18 기준 로컬 검증을 유지한다. 기존 Windows 실제 시험은18.6이고 Compose 설정 태그는 postgres:18.6-bookworm이다. 컨테이너 내부 정확한 patch·이미지 digest·pull/build/ps 원본 로그는 이번 수집 자료에 없다. 설정 태그만으로 불변 이미지의 출처 검증을 완료했다고 쓰지 않는다. 17 호환성은 미검증이다.

Chrome 시험은 새 임시 context의 자체 서명 시험 인증서에만 ignore_https_errors를 사용한다. Node HTTPS 검증은 CA를 지정해 인증서를 검사한다. 운영 TLS·Edge 도메인·VPN 접속·동기 복제의 검증을 대체하지 않는다. Compose는 DB가 하나인 로컬 프로파일이다.

테스트 fixture·비밀번호·token·키·실제 tfvars/tfstate·.env·DB dump·원본 비공개 로그·node_modules는 ZIP에 넣지 않는다. 원래 OSS 고지와 lockfile을 보존한다. 이번 최종화에서 cloud/Git 쓰기·설치·권한 설정·apply/destroy·장애 주입을 하지 않았다.

## 6. 다음 단계

| 작업 | 최종 상태 |
|---|---|
| T00/T01 | DONE, 사용자 기존 완료 보고 유지 |
| T02 | DONE, 설계 |
| T03/5단계/G2 | DONE_LOCAL_PG18_COMPOSE, 로컬 기능·통합 기준 |
| PostgreSQL17 호환성 | NOT_VERIFIED, 이번 완료의 강제 조건 아님 |
| T04~T11 | 후속 범위: Solid Terraform/CI·배포·복제·관측·부하·S1/S2·복구·재생성·최종 리포트 |

다음 작업에서는 Solid Cloud의 실제 진입 경로·offering/잔여 quota를 확인하고 Terraform·CI·배포 준비를 이어간다. Edge1/App2/DB2/Ops1은 설계 기본안이며 Edge SPOF를 유지한다. RPS/TPS/p95/SLO, 동기 복제/HA, 백업/RPO/RTO, 비용, S1/S2, Terraform 삭제·재생성은 아직 완료로 기록하지 않는다. 이번 완료를 근거로 자동 apply/destroy를 시작하지 않는다.

## 7. 패키지와 증거 확인

- 현재 스냅샷 전체 파일 목록/해시는 stage5-final-manifest.json이다. 자기 자신은 순환 해시를 피하려고 목록에서 제외한다.
- 초기 stage5-manifest.json과 Merge-Stage5.ps1은 원본 전달·병합 기록으로 보존했다. 문서와 증거가 갱신된 최종 스냅샷에 초기 병합기를 실행하지 않는다. 초기 manifest의 d_apply_executed=false는 생성 당시 사실이며 현재 상태는 d-application-review.json과 본 최종 보고를 따른다.
- 과거 문서 전체 스냅샷은 원본 ZIP에 별도 보존한다. 실제 BLOCKED→PASS 검증 경위와 원자료는 evidence/T03-stage5/test-summary.json, verification-history.json, compose-runtime.json에 유지한다. 이전 run의 JSON 시각·수치·실패를 새 실행처럼 고치지 않는다.
- 최종 ZIP의 바이트 수·SHA256·CRC·새 폴더 압축 해제·전 파일 해시·제한된 비밀 검사 결과는 ZIP 옆 delivery-manifest.json에 기록한다.
- 이 문서와 ZIP 안 docs/stage5-handoff.md는 같은 내용이다. ZIP은 5단계 개발·인계 최종본이며 전체 과제 LMS 최종 제출본은 아니다.
