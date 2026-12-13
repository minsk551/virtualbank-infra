# T10 복원 실측 감사 / 재생성 인계

상태: **격리 DB 복원 완료 / Terraform 삭제·재생성 미수행**. T10 전체 완료가 아니다.

## 실제 결과

2026-12-13 01:05:06~01:05:49 KST 사용자 VPN PowerShell 실행 자료를 실제 파일로 확인했다. 측정 시작 01:05:10.423006 → 복원 검증 완료 이벤트 01:05:31.755615. 소요 시간은 코드의 검증 직후 단조시계 종료값으로 **19.062초**이며, 이후 운영 참조 재조회/대조·이벤트 기록 시간이 추가되므로 이벤트 시각 차이와 동일하지 않다.

| 항목 | 실측 |
|---|---:|
| 격리 DB 복원 소요 | 19.062초 |
| 백업 스냅샷 노후도(DB 참조 시각 기준) | 204.918437초 |
| 참조/복원 이체 | 40,840 / 40,840건 |
| 누락 / 추가 이체 ID | 0 / 0건 |
| 복원 원장 | 81,680건 |
| 고객 / 계좌 | 20 / 40 |
| 총 잔액 / 초기 총액 | 40,000,000,000 / 40,000,000,000 가상원 |
| 금융 불변식 위반 | 6개 검사 모두 0 |
| users/accounts/transfers/ledger_entries/transfer_requests 행 fingerprint | 모두 일치 |
| 복원 중 운영 참조 데이터 변화 | 없음 |
| 운영 HTTPS/양쪽 앱 | PASS |

복원 소요는 백업 선택·PC 다운로드·인증 복호화·격리 DB 초기화·pg_restore·스냅샷 행 수/금융 검증까지다. 운영 서비스 장애 복구 RTO는 미측정이며 19.062초를 그 값으로 쓰지 않는다. 암호화 백업의 PC 보존·해시 확인, state PC 보존, 복호화 키 미업로드, 평문 파일 미생성, network=none·포트 미공개, 복원 후 컨테이너 정지·데이터 보존을 확인했다.

이번 참조 데이터는 복원 중 변하지 않았다. 누락 0건은 이 실행에서 관찰된 데이터 손실 0건이며, 지속 쓰기 중 RPO 0초의 증거가 아니다. 스냅샷 노후도 204.918437초를 유실 commit 시간으로 표현하지 않는다. 원자료의 service_rto_seconds 및 rpo_time_of_missing_commits_seconds는 null을 유지한다.

## AI 오류 / 수정 검증

초기 코드가 pg_isready만으로 ready를 판정한 결함을 확인했다. 첫 실행의 controller ready는 00:56:29.475646 KST인데 컨테이너의 초기화 완료는 00:56:30.185196 KST였다. 임시 서버 ready(00:56:29.373020) 뒤 종료·최종 서버 재기동이 이어졌다. 따라서 초기화 완료 전에 복원을 시작할 수 있는 경쟁 조건은 실측 로그로 확인됐다. 원래 pg_restore stderr는 보존되지 않았으므로 첫 실패의 모든 원인·정확한 DB 오류 메시지까지 확정하지 않는다.

PID1 postgres + pg_isready + 예상 DB/사용자의 SQL 응답으로 검사하고, 오류 단계/exit code/보호된 상세 로그를 추가한 후 재실행에서 pg_restore·검증·운영 HTTPS가 성공했다. 이 사례를 실제 관찰된 AI 구현 오류 기록으로 보존한다. 로컬 단위 시험 성공이 실제 이미지의 초기화 과정 검증을 대체하지 못했다는 점이 재발 방지 항목이다.

## 다음 실행: 조회 전용 Terraform plan

기존 CloudStack 인증 환경변수가 있는 사용자 PowerShell에서 실행한다. 키 값을 대화에 보내지 않는다.

```powershell
& 'C:\workspace\virtualbank-stage13-20261213\Prepare-Stage13Recreation.ps1'
```

반환할 파일: `C:\workspace\virtualbank-stage13-20261213\results\Recreation-Plan-Review.json`.

이 명령은 별도 보호 경로의 코드/state 복사본에서 정상 plan과 전체 destroy plan을 만들며 apply/destroy를 실행하지 않는다. 원본 state/코드는 유지한다. 서비스 VM 6대 + DB1/DB2/Ops1 볼륨 3개의 기존 state ID·소유 태그를 로컬에서 확인했다. pilot 자원은 별도 state로 이 범위 밖이다. 실제 API refresh/plan은 인증된 사용자 실행 전 미수행이다.

삭제 plan 검토와 별도로 재생성 creation plan, expunge=false 자원 회수/quota 확인, 새 주소·호스트키·인증서 SAN·역할별 방화벽·복제 재설정, 새 데이터 볼륨 초기화·복원 절차를 완성해야 한다. 최종 쓰기 중지와 최신 PC 백업/키 보존도 필요하다. 삭제 실행 승인 요청은 구체적인 대상·복구 절차가 준비된 뒤에 한다. 현재 삭제나 재생성을 승인받았다고 간주하지 않는다.

## 증거

- `results/t10-20261212t160506522570z/Stage13-Execution-Review.json`
- 동일 폴더 `timeline.jsonl`, `Prior-Restore-Diagnostic.json`, `preflight.json`, `final-https.json`
- 기존 실패 증거 `results/t10-20261212t155617688933z/Stage13-Execution-Review.json`
- private 백업·키·state·원문 참조 자료는 전달/제출 패키지에서 제외한다.

13단계 전체 완료 ZIP/완료 보고로 표시하지 않는다. 전체 완료 판단은 실제 삭제→동일 코드 재생성→서비스/정합성 증거 확인 이후다. 14단계 최종 제출본에서는 실측 범위와 미측정 범위를 유지한다.
