# 최종 제출본의 소프트웨어·출처 (2026-12-13)

아래 최신 표를 우선하며 뒤의 단계별 표는 당시의 실제/계획 기록이다. PostgreSQL17·Redis·Prometheus·Grafana는 현재 실배포 구성으로 주장하지 않는다. 앱·웹·대시보드·캐시·정책·실험 코드는 본 과제에서 AI와 작성했다. 외부 이미지/상표/타인 과제 코드를 복제하지 않았다.

| 구성 | 확인된 버전/범위 | 라이선스·공식 출처 | 제출 방식 |
|---|---|---|---|
| HAProxy | 3.2-trixie image 계열, exact patch 미수집 | GPL-2.0-or-later, headers LGPL-2.1, https://github.com/haproxy/haproxy/blob/master/LICENSE | 설정만, 바이너리/이미지 미포함 |
| PostgreSQL | cloud18.7 / local18.6, PG17미검증 | PostgreSQL License, https://www.postgresql.org/about/licence/ | SQL·설정만 |
| Node.js | 22.21.0 개발 / image ID 보존 | MIT 및 bundled notices, https://github.com/nodejs/node/blob/v22.21.0/LICENSE | source/lockfile, 바이너리 제외 |
| Terraform / Provider | 1.16.2 / CloudStack0.5.0 | BSL-1.1 / Apache-2.0, 아래 공식 링크 참조 | .tf·lockfile만 |
| Checkov / PyYAML | 3.4.14 / 6.0.2 | Apache-2.0 / MIT | 정책·pin만 |
| ReportLab | 4.4.9 | BSD, https://docs.reportlab.com/developerfaqs/ | PDF 생성 도구, 바이너리 제외 |
| pypdf | 6.21.4 | BSD-3-Clause, https://github.com/py-pdf/pypdf | 텍스트 일치검사 도구 |
| Matplotlib | 3.10.6 | PSF 기반 Matplotlib License, https://matplotlib.org/stable/project/license.html | 설명용 도식 PNG |
| Pillow | 11.3.0 | HPND, https://github.com/python-pillow/Pillow/blob/11.3.0/LICENSE | 검토용 이미지 처리 |
| 맑은 고딕 | 기존 Windows 설치, fsType8 editable embedding 확인 | Microsoft Windows font license, https://learn.microsoft.com/typography/fonts/font-faq | PDF 문서에 subset embed, 폰트 파일 제외 |
| Python | 로컬3.12.7, PDF는 제공된Python3.12 | PSF, https://docs.python.org/3/license.html | 자체 스크립트만 |

package-lock.json의 이름·버전·license를 아래 npm 표와 전수 대조한다. 설치 후 원본 LICENSE/NOTICE를 유지해야 한다. npm의 간접/플랫폼 옵션 패키지도 표에 포함했다. PDF 도구/폰트 바이너리·node_modules·컨테이너/OS 이미지를 ZIP으로 재배포하지 않는다. Ubuntu/Debian 이미지 구성물의 전체 SBOM·CVE·NOTICE 검증은 미완료로 남긴다. GPL 프로그램을 수정/재배포하는 조건까지 완료했다고 주장하지 않는다.

## 단계별 고지 원문

# 사용 소프트웨어·라이선스

코드 의존성은 설치된 package metadata와 package-lock.json으로 확인했다. node_modules·바이너리는 전달본에 포함하지 않는다. npm 설치 시 각 원본 라이선스를 유지한다. 라이선스 표는 취약점 검사를 뜻하지 않는다.

| 이름 | 버전 | 라이선스 | 출처 |
|---|---|---|---|
| @esbuild/aix-ppc64 | 0.28.2 | MIT | https://www.npmjs.com/package/@esbuild/aix-ppc64/v/0.28.2 |
| @esbuild/android-arm | 0.28.2 | MIT | https://www.npmjs.com/package/@esbuild/android-arm/v/0.28.2 |
| @esbuild/android-arm64 | 0.28.2 | MIT | https://www.npmjs.com/package/@esbuild/android-arm64/v/0.28.2 |
| @esbuild/android-x64 | 0.28.2 | MIT | https://www.npmjs.com/package/@esbuild/android-x64/v/0.28.2 |
| @esbuild/darwin-arm64 | 0.28.2 | MIT | https://www.npmjs.com/package/@esbuild/darwin-arm64/v/0.28.2 |
| @esbuild/darwin-x64 | 0.28.2 | MIT | https://www.npmjs.com/package/@esbuild/darwin-x64/v/0.28.2 |
| @esbuild/freebsd-arm64 | 0.28.2 | MIT | https://www.npmjs.com/package/@esbuild/freebsd-arm64/v/0.28.2 |
| @esbuild/freebsd-x64 | 0.28.2 | MIT | https://www.npmjs.com/package/@esbuild/freebsd-x64/v/0.28.2 |
| @esbuild/linux-arm | 0.28.2 | MIT | https://www.npmjs.com/package/@esbuild/linux-arm/v/0.28.2 |
| @esbuild/linux-arm64 | 0.28.2 | MIT | https://www.npmjs.com/package/@esbuild/linux-arm64/v/0.28.2 |
| @esbuild/linux-ia32 | 0.28.2 | MIT | https://www.npmjs.com/package/@esbuild/linux-ia32/v/0.28.2 |
| @esbuild/linux-loong64 | 0.28.2 | MIT | https://www.npmjs.com/package/@esbuild/linux-loong64/v/0.28.2 |
| @esbuild/linux-mips64el | 0.28.2 | MIT | https://www.npmjs.com/package/@esbuild/linux-mips64el/v/0.28.2 |
| @esbuild/linux-ppc64 | 0.28.2 | MIT | https://www.npmjs.com/package/@esbuild/linux-ppc64/v/0.28.2 |
| @esbuild/linux-riscv64 | 0.28.2 | MIT | https://www.npmjs.com/package/@esbuild/linux-riscv64/v/0.28.2 |
| @esbuild/linux-s390x | 0.28.2 | MIT | https://www.npmjs.com/package/@esbuild/linux-s390x/v/0.28.2 |
| @esbuild/linux-x64 | 0.28.2 | MIT | https://www.npmjs.com/package/@esbuild/linux-x64/v/0.28.2 |
| @esbuild/netbsd-arm64 | 0.28.2 | MIT | https://www.npmjs.com/package/@esbuild/netbsd-arm64/v/0.28.2 |
| @esbuild/netbsd-x64 | 0.28.2 | MIT | https://www.npmjs.com/package/@esbuild/netbsd-x64/v/0.28.2 |
| @esbuild/openbsd-arm64 | 0.28.2 | MIT | https://www.npmjs.com/package/@esbuild/openbsd-arm64/v/0.28.2 |
| @esbuild/openbsd-x64 | 0.28.2 | MIT | https://www.npmjs.com/package/@esbuild/openbsd-x64/v/0.28.2 |
| @esbuild/openharmony-arm64 | 0.28.2 | MIT | https://www.npmjs.com/package/@esbuild/openharmony-arm64/v/0.28.2 |
| @esbuild/sunos-x64 | 0.28.2 | MIT | https://www.npmjs.com/package/@esbuild/sunos-x64/v/0.28.2 |
| @esbuild/win32-arm64 | 0.28.2 | MIT | https://www.npmjs.com/package/@esbuild/win32-arm64/v/0.28.2 |
| @esbuild/win32-ia32 | 0.28.2 | MIT | https://www.npmjs.com/package/@esbuild/win32-ia32/v/0.28.2 |
| @esbuild/win32-x64 | 0.28.2 | MIT | https://www.npmjs.com/package/@esbuild/win32-x64/v/0.28.2 |
| @noble/hashes | 2.4.0 | MIT | https://www.npmjs.com/package/@noble/hashes/v/2.4.0 |
| @types/node | 24.19.2 | MIT | https://www.npmjs.com/package/@types/node/v/24.19.2 |
| @types/pg | 8.23.1 | MIT | https://www.npmjs.com/package/@types/pg/v/8.23.1 |
| esbuild | 0.28.2 | MIT | https://www.npmjs.com/package/esbuild/v/0.28.2 |
| fsevents | 2.3.3 | MIT | https://www.npmjs.com/package/fsevents/v/2.3.3 |
| jose | 6.2.17 | MIT | https://www.npmjs.com/package/jose/v/6.2.17 |
| pg | 8.23.1 | MIT | https://www.npmjs.com/package/pg/v/8.23.1 |
| pg-cloudflare | 1.4.1 | MIT | https://www.npmjs.com/package/pg-cloudflare/v/1.4.1 |
| pg-connection-string | 2.14.1 | MIT | https://www.npmjs.com/package/pg-connection-string/v/2.14.1 |
| pg-int8 | 1.0.1 | ISC | https://www.npmjs.com/package/pg-int8/v/1.0.1 |
| pg-pool | 3.14.0 | MIT | https://www.npmjs.com/package/pg-pool/v/3.14.0 |
| pg-protocol | 1.16.1 | MIT | https://www.npmjs.com/package/pg-protocol/v/1.16.1 |
| pg-types | 2.2.0 | MIT | https://www.npmjs.com/package/pg-types/v/2.2.0 |
| pgpass | 1.0.5 | MIT | https://www.npmjs.com/package/pgpass/v/1.0.5 |
| postgres-array | 2.0.0 | MIT | https://www.npmjs.com/package/postgres-array/v/2.0.0 |
| postgres-bytea | 1.0.1 | MIT | https://www.npmjs.com/package/postgres-bytea/v/1.0.1 |
| postgres-date | 1.0.7 | MIT | https://www.npmjs.com/package/postgres-date/v/1.0.7 |
| postgres-interval | 1.2.0 | MIT | https://www.npmjs.com/package/postgres-interval/v/1.2.0 |
| split2 | 4.2.0 | ISC | https://www.npmjs.com/package/split2/v/4.2.0 |
| tsx | 4.23.15 | MIT | https://www.npmjs.com/package/tsx/v/4.23.15 |
| typescript | 5.9.3 | Apache-2.0 | https://www.npmjs.com/package/typescript/v/5.9.3 |
| undici-types | 7.24.6 | MIT | https://www.npmjs.com/package/undici-types/v/7.24.6 |
| xtend | 4.0.2 | MIT | https://www.npmjs.com/package/xtend/v/4.0.2 |

| 기존 실행 도구 | 실제/설계 버전 | 라이선스·공식 출처 |
|---|---|---|
| Node.js | 22.21.0 | MIT 및 bundled notices, https://github.com/nodejs/node/blob/v22.21.0/LICENSE |
| PostgreSQL | 시험18.6 / 목표17계열 | PostgreSQL License, https://www.postgresql.org/about/licence/ |
| Python | 3.12.7 | PSF, https://docs.python.org/3/license.html |
| cryptography | 46.0.3 (시험 인증서 생성) | Apache-2.0 OR BSD-3-Clause, https://github.com/pyca/cryptography/blob/46.0.3/LICENSE |
| Terraform CLI / CloudStack Provider | T01 1.16.2 / 0.5.0 | BSL1.1 / Apache2.0, https://github.com/hashicorp/terraform/blob/v1.16.2/LICENSE , https://github.com/apache/cloudstack-terraform-provider/blob/v0.5.0/LICENSE |

시험용 cryptography의 Python 의존성은 cffi2.0.0(MIT, https://cffi.readthedocs.io/ )·pycparser2.23(BSD-3-Clause, https://github.com/eliben/pycparser/ )이며 requirements-test.lock.txt에 고정했다. cryptography wheel의 bundled notices는 원본 배포물에 유지한다.

Checkov 등 T01의 기존 도구는 versions.lock.md와 requirements-dev.lock.txt의 이전 설치 기록이며 이번에 재설치/배포하지 않았다. Container OS·DB image digest와 그 구성 라이선스 전체는 T04에서 실제 채택본을 확정할 때 추가한다.


## 5단계 추가 시험 도구와 실제 사용 범위

API/웹/cache 런타임은 추가 npm 패키지를 설치하지 않고 같은 package-lock.json을 유지한다. 자체 HTML/CSS/JS와 cache 코드는 본 과제에서 작성했다. 외부 이미지/폰트/CDN은 사용하지 않는다.

| 이름 | 실제 버전 | 라이선스·출처 | 사용 |
|---|---|---|---|
| argon2-cffi | 25.1.0 | MIT, https://github.com/hynek/argon2-cffi | seed용 native PHC 생성 |
| argon2-cffi-bindings | 25.1.0 | MIT; bundled libargon2 Apache-2.0 또는 CC0, https://github.com/hynek/argon2-cffi-bindings | 설치된 native 바인딩, 바이너리 재배포 없음 |
| Playwright Python | 1.60.0 | Apache-2.0, https://github.com/microsoft/playwright-python | 새 임시 browser context 시험 |
| pyee | 13.0.1 | MIT, https://github.com/jfhbrook/pyee | Playwright 의존성 |
| greenlet | 3.5.1 | MIT/PSF-2.0, https://greenlet.readthedocs.io/ | Playwright 의존성 |
| typing_extensions | 4.15.0 | PSF-2.0, https://github.com/python/typing_extensions | Python 시험 의존성 |
| Google Chrome | 설치된 버전은 browser.json | Google Chrome 이용약관, https://www.google.com/chrome/terms/ | 기존 실행 파일로 시험, 브라우저 바이너리 미포함 |
| PostgreSQL | 실제18.6, 17미검증 | PostgreSQL License, https://www.postgresql.org/about/licence/ | 새 격리 local cluster |

Node22.21.0-bookworm-slim과 postgres18.6-bookworm 태그를 사용하는 Compose의 사용자 Linux runtime 통합시험은 통과했다. 이미지 digest·컨테이너 내부 정확patch·OS component notices 전체를 이번 자료에서 검토한 것은 아니다. 실제 배포 전 이미지 출처·digest·구성물 고지를 확인한다. 기존 설치 도구의 원본 LICENSE/NOTICE를 제거하거나 바이너리를 이 ZIP으로 재배포하지 않았다.


## 6~7단계 추가·재사용

| 구성 | 버전·상태 | 라이선스·공식출처 |
|---|---|---|
| Checkov | 기존3.4.14 재사용 / CI직접의존성고정 | Apache-2.0, https://github.com/bridgecrewio/checkov |
| PyYAML | 실행6.0.2 / CI고정 | MIT, https://github.com/yaml/pyyaml/blob/6.0.2/LICENSE |
| Git Bash | 기존설치, 이번 실행은 보안거절 | Git for Windows 원본고지 유지, 바이너리미포함 |
| HAProxy | 설정템플릿만 작성 / 실제버전·digest 미확정 | 실제채택시 GPL-2.0 등 배포물 LICENSE/구성고지 확인, https://www.haproxy.org/ |
| cloud-init/nftables/docker.io/Compose | 명령·설정만 작성 / Ubuntu실제패키지버전 후속확정 | Ubuntu패키지 copyright와 upstream LICENSE 유지, 바이너리미포함 |

Checkov 간접의존성 전체를 새 lock으로 확정한 것은 아니며 requirements-infra.txt는 직접의존성 pin이다. 기존 도구 lock기록은 보존한다. CI는 checkout action commit고정·Terraform1.16.2 checksum확인 후 다운로드하도록 구성했다. 실제 Linux실행/이미지선정·digest/UID/CVE/OS notices 검토는 남아 있다. 외부코드를 과제 구현으로 복제하지 않았고 새 정책·renderer·helper는 본작업에서 작성했다.


## 2026-12-12 검증 도구 범위

config/validation/Dockerfile은Ubuntu24.04기반로컬정적검사전용이다. bash/Python/PyYAML/cloud-init/nftables/HAProxy/OpenSSL의배포판패키지를사용하며실제설치버전은실행로그에기록한다. 이세션은이미지pull/build/설치를하지않았다. 사용자기존검증이미지를재사용하도록했으나Docker권한으로실행은BLOCKED다. 검사이미지/의존성바이너리는ZIP에재배포하지않으며새fixture/validator는본과제코드다. 이전도구라이선스/출처고지를보존한다.


## 9단계 실환경 확인

| 구성 | 실제 확인 버전 | 라이선스/출처 |
|---|---|---|
| PostgreSQL | 18.7 / 고정 Docker image ID | PostgreSQL License, https://www.postgresql.org/about/licence/ |
| docker.io (ops1) | 29.1.3-0ubuntu3~24.04.2 | Apache-2.0 등 배포판 구성별 고지, https://github.com/moby/moby |
| docker-compose-v2 (ops1) | 2.40.3+ds1-0ubuntu1~24.04.1 | Apache-2.0, https://github.com/docker/compose |
| python3-cryptography (ops1) | 41.0.7-4ubuntu0.1 | Apache-2.0 OR BSD-3-Clause, https://github.com/pyca/cryptography |
| Python 표준 라이브러리 | Ubuntu 제공 Python3, 정확 patch 미수집 | PSF License, https://docs.python.org/3/license.html |

패키지 버전은 ops1 install 실제 JSON에 근거한다. 파생 앱은 기존 Node 앱 image에 단일 SQL probe 수정만 반영했고 의존성을 새로 설치하지 않았다. VM/도구/이미지 바이너리는 이 ZIP에 포함하지 않는다. 자체 대시보드 HTML/JS 및 운영 코드를 작성했다. 전체 OS 구성물 CVE/NOTICE 감사 완료를 주장하지 않는다.

## 최종 보완 도구
브라우저 캡처는 기존 설치 Playwright1.62.1/Chromium headless148.0.7778.96를 사용했다. Playwright는 Apache-2.0 (https://github.com/microsoft/playwright/blob/main/LICENSE), Chromium은 BSD 및 third-party notices (https://chromium.googlesource.com/chromium/src/+/main/LICENSE)다. 실제 출력/원자료 파일의 viewport 캡처 PNG만 제출하고 브라우저/Playwright 바이너리는 재배포하지 않는다. 브라우저 글꼴/줄바꿈 조정 외 수치·내용은 보존했다.
