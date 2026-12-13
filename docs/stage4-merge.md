# D: 반영 안내

현재 기준 작업본은 D:\College\Uni.3-2\[Infra]_Final_Task다. 이번 실행 환경은 D: 쓰기를 허용하지 않아 원본은 읽기만 했다. 전달본은 현재 D: 파일 목록·버전·제외 규칙과 3단계 문서를 비교해 만든 변경 패키지다. D: 코드가 이미 병합됐다고 가정하지 않는다.

3단계 ZIP의 보존된 원본(61,035바이트)과 이전 저장 영수증의 ID를 확인해 사용했다. 이번 외부 다운로드는 DNS 오류로 실패했으며 동일 항목을 재요청하지 않았다. 원본 통합 MD/API/DB 계약과 로컬 문서도 비교했다. 입력 비교 결과는 evidence/T03/input-comparison.json, 3단계 원본 검토 증거는 evidence/T02에 남는다.

D: versions.lock.md·제외 규칙·환경 예시는 기준으로 유지하고 새 내용만 추가했다. D:의 오래된 README·environment·task-status·ai-log 스냅샷은 원본 ZIP에 별도 보존하며 최종 제출 ZIP에서는 제외했다. 과거 UNKNOWN/T01 IN_PROGRESS는 현재 완료 판정으로 재사용하지 않는다. D:에 있는 T00 provider-probe와 스크립트·가상환경·비공개 파일은 패키지로 교체하거나 지우지 않는다.

ZIP은 새 폴더에 풀고 그 폴더에서 아래 preview를 실행한다. ZIP을 D: 위에 바로 풀지 않는다.

```powershell
.\scripts\Merge-Stage4.ps1 -Target 'D:\College\Uni.3-2\[Infra]_Final_Task'
```

파일별 ADD/UPDATE를 검토한 뒤 사용자가 자신의 PowerShell에서 적용한다.

```powershell
.\scripts\Merge-Stage4.ps1 -Target 'D:\College\Uni.3-2\[Infra]_Final_Task' -Apply
```

스크립트 기본값은 preview다. manifest SHA256과 대상 원본 hash를 확인하며, 비교 후 대상 파일이 달라졌으면 중단한다. 경로 이탈·junction·symlink를 거절한다. 덮어쓰는 기존 파일은 대상의 새 local-private 백업 폴더와 journal에 보존한다. 중간 실패 시 journal과 백업으로 해당 파일을 확인해 수동 복구하며 전체 원자적 병합을 보장하지 않는다. 새로 추가한 파일 목록도 journal에 남는다. 파일 삭제·Git·클라우드·설치·DB 작업은 실행하지 않는다.

이 AI는 실제 D:에 -Apply를 실행하지 않았다. 전달 ZIP을 푼 별도 검증 폴더에서 preview/반영·충돌 거절·파일 hash를 확인한 결과만 package-review.json에 기록한다. 버전·의존성·기능 재현은 병합 후 README의 명령을 따른다.
