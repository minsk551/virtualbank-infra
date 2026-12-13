# 5단계 검사와 증거

최종 갱신: 2026-12-11 KST. 기존 Windows Node22.21.0/PostgreSQL18.6 격리run과 사용자 Compose run을 구분한다. PostgreSQL17 결과가 아니다.

| 검사 | 결과 | 증거 |
|---|---|---|
| 고정 의존성 typecheck/build | PASS | static-checks.json, package-lock.json |
| 기존 금융 회귀 | 29/29 PASS | test-summary.json, tests/core.test.ts, tests/integration.test.ts |
| 신규 서버·브라우저 통합 | 8/8 PASS | test-summary.json, tests/stage5.test.ts |
| 실제 Chrome 브라우저 세부 확인 | 13개 PASS | browser.json, scripts/browser-stage5.py |
| 작은 seed + 기능/브라우저 시험 후 I01~I08 | 위반 0 | final-invariants.json; 271이체/542원장/합계40,000,000,000원 |
| full seed | 10,000고객/20,000계좌/200,000이체/400,000원장, 위반0 | full-seed.json |
| Compose 설정 | PASS | environment-gates.json, static-checks.json |
| Compose 실제 runtime | PASS, 통합15개·Chrome13개·종료0 | 사용자 D: 실행, compose-runtime.json; build/up/ps 원본로그는 별도 미수집 |
| PostgreSQL17 호환성 | NOT_VERIFIED | ADR-004, environment-gates.json |
| D: 반영 대조 | 완료 확인 | 141파일 존재·139동일/2갱신, d-application-review.json |

표의 JSON은 `evidence/T03-stage5/` 아래에 있다. 최종 `test-summary.json`의 full_seed=NOT_RUN은 그 회귀 run에서 full을 재실행하지 않았다는 뜻이다. full은 별도 run `stage5-1796975240268-5de97493`에서 실행하여 full-seed.json에 보존했다. full 생성 이후 seed 금융 생성 로직은 바뀌지 않았다. 17에서 검증된 것으로 해석하지 않는다.

## 새 기능 시험의 의미

- V5-01: App A의 MISS 후 B의 HIT, 같은 공개 데이터, cache=off 우회, 잘못된 query 거절.
- V5-02: 실제 HTTP cache 서비스의 TTL 만료, 금융 payload 거절, 고정 key.
- V5-03: live/Primary ready/local write-ready, 단독 DB의 sync-required 거절, DB 접속 불가의 제한시간.
- V5-04: metrics token 필요, 임의 경로가 label이 되지 않음, 비밀 미포함, 금융 API no-store.
- V5-05: 정적 파일 allowlist/CSP/경로 이탈 거절.
- V5-06: 실제 Chrome에서 로그인·쿠키 속성·비밀번호 입력 제거·이체·내역·logout·모바일. 서버가 이체를 commit한 뒤 시험 클라이언트가 응답만 버려 미확정 UI를 확인하고, reload 후 같은 key의 결과를 회수했다. 또 서버로 보내지 않은 요청을 404 조회해도 key를 유지하고 동일 key로 명시적 재전송했다. VM/서비스 장애 주입이나 S1 시험이 아니다.
- V5-08: local HTTP cache와 Solid HTTPS 필수 설정을 구분·검증.
- V5-07: 격리된 로컬 시험 cache 프로세스를 종료한 뒤 공개 정보 DB fallback·금융 인증·readiness 유지 확인.

브라우저는 새 임시 프로파일과 자체 서명 시험 인증서에 한해 ignore_https_errors를 사용했다. Node HTTPS 시험은 CA를 명시하고 인증서 검증을 켰다. 사용자의 브라우저·OS 신뢰 설정을 바꾸지 않았다. 실제 Edge 도메인/TLS 신뢰·VPN 경로는 미검증이다.

## 전체 규모 seed 실측

native Argon2 준비 65,047ms, DB seed+자체 불변식 57,094ms, native/JS 샘플3개 교차 확인+seed+추가 불변식 60,025ms. 두 단계 합계는 약125초이며 JS 원래 순차 생성과의 성능 비교 시험은 아니다. 고객별 비밀번호·16바이트 salt는 서로 독립 무작위다. PHC 파라미터 m=19456/t=2/p=1, 출력32바이트를 유지한다.

DB 전체 크기는 257,873,599바이트(약245.93MiB, 카탈로그·인덱스 포함, 별도 WAL 디렉터리/운영 피크 제외)다. 잔액 총합 20,000,000,000,000원, 금융 workload SHA256 `8f7238d9cb3f8fe2621710ffb031e08dd713fac30853e9a70db77d6ec06d4b12`. 전체 데이터의 I01~I08을 검사했다. full에서 HTTP 부하·전체 고객 로그인·HA·복제를 검사한 것은 아니다.

최종 작은 DB 불변식의 acknowledged_count=0은 브라우저의 별도 ack 집합을 검사기에 전달하지 않았다는 뜻이다. 기존 회귀는 `evidence/T03/invariants.json`의 68개 고유 성공 ID를 대조했다. 두 집계의 의미를 혼동하지 않는다.

## 실패와 수정 기록

최초 전달 ZIP에는 보고서가 참조하는 tests/core.test.ts·integration.test.ts·crash-worker.ts가 없었다. Node가 파일 없음으로 종료해 재현 실패가 드러났다. 정확한 ZIP 해시를 보존하고, 같은 보존 작업본의 세 시험 소스를 복구해 이번 ZIP의 필수 항목으로 검사한다.

초기 full-validation의 중복 status 속성은 tsc TS2783으로 발견해 수정했다. 초기 브라우저 문자열 wait_for_function은 CSP unsafe-eval 거절로 실패했다. CSP를 완화하지 않고 Playwright DOM expect로 바꾼 후 통과했다. Playwright 기본 브라우저 경로 부재는 기존 Chrome의 새 임시 프로파일로 해결했으며 브라우저를 설치하지 않았다. 원본 TAP·fixture·인증 자료·DB 로그는 local-private에만 있다.

RPS/TPS/p95/SLO, 동기 복제·write-ready와 COMMIT 사이 race, HAProxy·Edge SPOF, S1/S2, 백업/RPO/RTO, 비용, 클라우드 재생성은 이번 결과의 범위 밖이다.


## 최종 Compose 결과 — 사용자 실행

2026-12-11T13:15:12.790Z(22:15:12.790KST), 통합15개·실제Chrome13개 PASS, 종료코드0. 원본결과파일을 D:에서 직접읽어 채팅출력과 일치함을 확인하고 바이트그대로복사했다. Chrome158.0.8127.108,20고객/40계좌/208이체/416원장/합계40,000,000,000원, I01~I08 모두0이다. 위 Windows 소규모271/542·full10000/20000/200000/400000과 다른run이다. acknowledged_count=0은 별도ack집합미전달을 뜻한다.

최종compose는 App의 frontend연결을 포함한다. 변경전후네트워크실패를 이번에독립재현하지는않았다. 채팅의 상대Get-Content실패후에도 실제절대경로결과파일을확인했으므로 증거누락으로보지않는다. 원본build/up/ps로그·이미지digest·컨테이너정확patch는 미수집이다. 이번문서갱신에서 테스트·Docker명령은재실행하지않았다. 자세한출처는 compose-runtime-provenance.json과 compose-network-change.json이다.
