# 개발 도구 버전

확인일: 2026-12-11

| 도구 | 실제 버전 | 실행 확인 |
|---|---|---|
| Git | 2.55.0.windows.3 | `git --version` 성공 |
| PowerShell | 5.1.26100.10248 | 이번 검증 세션의 `$PSVersionTable.PSVersion` 출력 |
| VS Code | 1.150.0 (x64) | `code.cmd --version` 성공 |
| Node.js | 22.21.0 | `node --version` 성공 |
| npm | 11.7.0 | `npm.cmd --version` 성공 |
| Python | 3.12.7 | 전역 및 가상환경 Python 실행 성공 |
| Terraform | 1.16.2 (windows_amd64) | `terraform version` 성공 |
| Docker Client | 28.5.1 | `docker version` 성공 |
| Docker Server | 28.5.1 (linux/amd64) | Server 연결 및 `hello-world` 성공 |
| Docker Compose | 2.40.3-desktop.1 | `docker compose version` 성공 |
| k6 | 2.4.0 | `k6 version` 성공 |
| Checkov | 3.4.14 | 가상환경 Python으로 Checkov 스크립트 실행 성공 |

PowerShell은 이번 AI 검증 세션에서 확인한 버전이다. 첨부 절차의 7.6.9는 이 세션에서 확인되지 않았으며, 사용자 IDE 터미널의 버전과 다를 수 있다.

Checkov 실행 명령 및 검증 범위는 [환경 확인](docs/environment.md)을 참고한다.


## T03 전반 추가 — 2026-12-11

위 T01 기록은 D: 최신 원문을 유지했다. 이번 Node22.21.0/npm11.7.0 실행 확인. 런타임 교체/도구 재설치 없음.

| 항목 | 고정/실제 | 확인 |
|---|---|---|
| Node/npm | 22.21.0 / 11.7.0 | 실행 출력·test-summary.json |
| TypeScript | 5.9.3 | package-lock, typecheck/build |
| pg | 8.23.1 | package-lock, 실제 DB 통합 |
| jose | 6.2.17 | package-lock, JWT/CSRF 테스트 |
| @noble/hashes | 2.4.0 | package-lock, Argon2id 테스트 |
| tsx | 4.23.15 | package-lock, 시험 실행 |
| @types/node / @types/pg | 24.19.2 / 8.23.1 | package-lock, TS5.9.3 검사 |
| PostgreSQL 실제 시험 | 18.6 windows x64 | 기존 설치 initdb/별도 클러스터. 17 검증 아님 |
| PostgreSQL 배포 목표 | 17 계열, 정확한 patch/digest 미확정 | T05 이전 확정·재시험 gate |
| Python 시험 인증서 생성 | 3.12.7 + cryptography46.0.3 | 실행/metadata, requirements-test.lock.txt |

의존성은 새 Node 계열/프레임워크 설치 대신 보유 npm 캐시에서 exact version·integrity로 고정했다. Fastify 제안→Node 내장 HTTPS 선택과 JS Argon2 한계는 ADR-003에 기록했다. 외부 DNS 오류로 온라인 npm audit/최신 CVE 검사는 NOT_RUN이며, package pin이나 기능 시험으로 그 검사를 대신했다고 주장하지 않는다.
