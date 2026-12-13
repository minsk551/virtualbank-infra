# T02 출처·열람 범위

열람일: 2026-12-11 KST. 과제 원문과 기술 자료를 구분한다. 외부 문서의 기능 설명은 Solid Cloud 테넌트의 지원 증거가 아니다.

## 과제·상태 근거

| ID | 자료·실제 열람 | 설계에 반영한 범위 |
|---|---|---|
| A01 | [AI 실행 계획서](https://chatgpt.com/library?file_id=libfile_9f7f9580b2b88191b426544149e53bc7&account_id=personal), 원문 및 C: v1.1 | 기능·규모·20/200목표·이체 계약·실험·T02/G1. 현재 단계는 최신 사용자 지시 우선 |
| A02 | [기말과제 안내서](https://chatgpt.com/library?file_id=libfile_1f114aa9fc7481919755b0755bf5d4f5&account_id=personal), 텍스트 열람·p2~4 재확인 | 우선순위·6가지 설계요소·Terraform/검사·2시나리오, 제출·AI·증거 기준 |
| A03 | [공지문](https://chatgpt.com/library?file_id=libfile_85aa876c002c819189ea86a94c3e4163&account_id=personal), 1쪽 | 과제 개요·제출·시크릿/라이선스 |
| A04 | 이번 메시지의 T00·T01 완료 보고서 | 최신 완료·quota·접속 결과, 사용자 보고 기준 |
| A05 | D: 최신 versions.lock.md와 문서·파일 목록 | 설치 계열·Checkov 명령·상태 불일치, 독립 실행 재검증 아님 |
| A06 | C: AGENTS/계획/T00 기록/ai-log | 과거 오류·이력 보존. 최신 사실로 덮어쓰지 않고 갱신 근거 명시 |

현재 마감2026-12-13 23:59 KST는 기존 사용자 확인값이다. 원문 정오 기준과 다르므로 LMS 화면을 이번 AI가 확인한 것처럼 쓰지 않는다. 권장 CI/정책을 필수로 만들거나 새로운 채점 조건을 추가하지 않았다.

## 공식 기술 자료

| ID | 자료 | 이번 활용 |
|---|---|---|
| P01 | [PostgreSQL17 synchronous standby](https://www.postgresql.org/docs/17/warm-standby.html) | 동기/비동기 차이와 Standby 설계 근거 |
| P02 | [PostgreSQL17 WAL 설정](https://www.postgresql.org/docs/17/runtime-config-wal.html) | synchronous_commit의 내구성·대기 구분 |
| P03 | [PostgreSQL17 explicit locking](https://www.postgresql.org/docs/17/explicit-locking.html) | row lock·일관된 잠금 순서 설계 |
| P04 | [PostgreSQL17 constraints](https://www.postgresql.org/docs/17/ddl-constraints.html) | CHECK/UNIQUE/FK와 교차 행 검증의 구분 |
| P05 | [PostgreSQL17 SQL dump](https://www.postgresql.org/docs/17/backup-dump.html) | 일관 snapshot 기반 논리 백업/복원 개념 |
| P06 | [k6 constant arrival rate](https://grafana.com/docs/k6/latest/using-k6/scenarios/executors/constant-arrival-rate/) | iteration 도착률·VU sizing·open model |
| P07 | [k6 dropped iterations](https://grafana.com/docs/k6/latest/using-k6/scenarios/concepts/dropped-iterations/) | 미발생 요청과 서버 오류의 구분 |
| P08 | [Docker packet filtering/firewalls](https://docs.docker.com/engine/network/packet-filtering-firewalls/) | published port/forwarding 통제·실제 접속 검증 필요 |
| P09 | [Node.js releases](https://nodejs.org/en/about/previous-releases) | 설치된22계열 유지 가능 여부 참고. 현 patch 보안검사 수용 근거는 아님 |

설정값·목표·기능 범위는 위 자료를 바탕으로 한 프로젝트의 설계 결정이며 자료가 그대로 권장한 수치라고 주장하지 않는다.

## Provider 자료의 접근 한계

이번 Registry0.5.0 instance 및 GitHub v0.5.0 instance/disk/SG 페이지 열람은 도구 접근 오류로 본문을 확보하지 못했다. 해당 본문을 이번에 새로 확인했다고 쓰지 않는다. 기존 docs/stage1-provider-findings.md의 고정 태그 조사 기록과 최신 사용자 Provider0.5.0 성공 보고를 입력으로 사용했다. 이번 T02에서는 신규 Provider 필드·지원 자원을 확정하지 않았다. 실제 자원 스키마와 offering은 T04에서 확인한다.

기존 조사 기록의 공식 링크:

- [Provider v0.5.0](https://github.com/apache/cloudstack-terraform-provider/tree/v0.5.0)
- [VM resource](https://github.com/apache/cloudstack-terraform-provider/blob/v0.5.0/website/docs/r/instance.html.markdown)
- [Disk resource](https://github.com/apache/cloudstack-terraform-provider/blob/v0.5.0/website/docs/r/disk.html.markdown)
- [Security group rule](https://github.com/apache/cloudstack-terraform-provider/blob/v0.5.0/website/docs/r/security_group_rule.html.markdown)

오픈소스 실행/번들 추가는 이번 T02에서 하지 않았다. T03/T04에서 실제 사용할 버전·라이선스·출처를 THIRD_PARTY.md에 확정하며 이번 출처 표로 그 작업을 완료 처리하지 않는다.
