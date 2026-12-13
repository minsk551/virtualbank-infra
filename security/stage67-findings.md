> 이 문서는 T04 당시 검사·조치 기록이다. 과거 PASS/BLOCKED/미검증은 그대로 보존한다. 이번 정적 검사는 evidence/submission-review, 앞선 캡처는 evidence/final-review, 실제 runtime·재생성은 evidence/T10, 최신 결론은 docs/REPORT.md를 따른다.

# T04 정적 보안 검사·처리와 남는 범위

Checkov3.4.14 설치본을 재사용했다. cloudstack SG rule 대상 사용자 정책 CKV_VB_1(SSH narrow CIDR), CKV_VB_2(DB role SG source) 16 PASS, failed/skipped/parsing0. 기본 CloudStack built-in coverage가 충분하다는 주장을 하지 않는다. 의도적 public SSH/DB fixture는 각각 정책 실패·CLI exit1로 검증했다. fixture를 배포하지 않는다.

초기 0 checks/초기15판정은 최종 통과 증거가 아니다. __init__.py 누락과 set/동적 포트 해석을 수정한 최종16판정만 사용했다. 예외 코드 #checkov:skip·skip-check/soft-fail는 사용하지 않는다. 미확인 정책 입력은 Terraform validation·plan checker에서 거절한다. 실제 plan의 user-data/state/JSON은 민감할 수 있어 저장소/ZIP 밖에서만 검사한다.

현재 텍스트 트리 regex 검사: private PEM·AWS/GitHub/Slack/Google token·JWT·자격증명 URL·literal CloudStack key. 결과는 위치/규칙명만 출력한다. 비밀 값은 출력하지 않는다. 생성 synthetic key/PEM 탐지 시험과 placeholder 허용 시험을 통과했다. 기존 scripts/prepare-compose.py의16/18행 런타임 비밀번호 보간, integration.test.ts240행과 stage5.test.ts46행의 unused/invalid 시험 암호에 대해서만 정확한 경로·행·패턴 예외를 적용했다. 임의 real secret을 일반 allowlist로 숨기지 않는다.

이 검사는 엔트로피/바이너리/PDF 내부/화면/Git 전체 이력을 검사하지 않는다. gitleaks·Git history 검사 NOT_RUN이며 공개 전 별도 필요하다. package 출력에는 private dirs·tfvars/state/plan·키·원본 API 응답/로그를 이름 기준으로도 제외한다. 정규식 PASS를 모든 비밀 부재의 보장으로 쓰지 않는다. 조회 도구는 공유 파일을 API 응답의 허용 필드로만 만들며 실제 process key/secret 값이 섞여도 제거한다. mock 조회/허용목록 시험은 실제 VPN/API 성공과 다르다.

미조치/후속: SG default egress, 이미지 digest/패치/CVE/OS notices, privateCA·TLS SAN, Linux firewall/sshd, DB 복제/암호화 backup, exporter/metrics 실제 접근 차단, CI 원격 실행, Docker host network 격리 저하, Edge SPOF, quota/계정 범위·디스크 단위. 근거/대안은 ADR-005 및 stage67-runbook.md. Provider 미지원이라는 근거 없이 콘솔/스크립트 클라우드 자원 생성으로 대체하지 않는다.


## 2026-12-12 최신 판정

현재host정책CKV_VB_3/4의4PASS·실패/제외/파싱0과legacy/host의도위반각2거절을확인했다. 과거SG기반16PASS를현버전에이식하지않는다. 실제pilot정책4PASS는sanitized사용자결과확인수준이다. actualfull과runtime/firewall실효성은미검증이다. egress허용·EdgeSPOF·standalone미러대체·방화벽활성화전부팅경로·복구콘솔·VM원본주소·재부팅은T05검증항목이다. 최신Linux는Docker권한으로BLOCKED다.


## T04 최종 완료 검증

최신Linux사용자실행PASS및sourcehash7개를대조했다. shell22/cloud-init8/nft14/HAProxy2PASS, CRLF회귀추가단위32PASS다. 정적검증미완료BLOCKED는해소됐다. 실제방화벽적용/차단/재부팅·부팅미러·복구콘솔·VM원본주소·원격CI는아직검증하지않았고후속범위로유지한다.
