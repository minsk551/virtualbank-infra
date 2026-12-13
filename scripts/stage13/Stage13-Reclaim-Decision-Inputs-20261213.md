# 13단계 실제 재생성 제약 확인

2026-12-13 01:19:08 KST 사용자 PC 생성 자료 `results/Rebuild-Preparation-Review.json`을 실제로 읽었다.

| 자원 | 계정 한도 | 사용 | 현재 잔여 | 이 배포 소유 |
|---|---:|---:|---:|---:|
| VM | 16 | 8 | 8 | 6 |
| vCPU | 16 | 15 | 1 | 11 |
| RAM MiB | 32768 | 30720 | 2048 | 22528 |
| 볼륨 | 16 | 11 | 5 | 9 |
| Primary GiB | 240 | 220 | 20 | 180 |

과거 사용자 증설 보고와 구분해 이번 API 실측 한도를 기록한다. 전체 배포를 원본 옆에 동시에 새로 만들 수 없다. 빈 state 생성 plan의 6VM/3data disks/3gates 검증은 성공했지만, 소유 자원이 전부 반환된다는 **가정 quota**를 사용한 리허설이다. 실제 재생성 성공·실제 반환 자원량으로 표시하지 않는다.

현재 Terraform 소스는 expunge=false다. 따라서 즉시 완전 삭제를 명시적으로 요청하는 설정이 아니며, 재생성에 필요한 자원의 반환 시점을 실측하지 않았다. 삭제 후 계정 quota를 넘겨 실패할 수 있는 실행을 준비 완료로 표시하지 않는다. CloudStack 공식 listCapabilities API의 allowuserexpungerecovervm은 사용자 recover/expunge 허용 여부를 나타낸다. 해당 필드가 없으면 unknown이다. true여도 실제 동작 성공/권한의 모든 조건을 입증하지 않는다.

공식 문서: https://cloudstack.apache.org/api/apidocs-4.21/apis/listCapabilities.html
Provider 문서: https://registry.terraform.io/providers/cloudstack/cloudstack/latest/docs/resources/instance
이 문서들은 일반 동작/필드 의미를 확인하기 위한 참고이며 Solid Cloud의 실제 API 버전·관리자 설정을 대신하지 않는다.

## 새로 확인한 복구 이미지 차이

T05 image-identities.json의 기본 앱 이미지는 `sha256:fa79c25e9b860d2be66790bb7278b2dbde23edba65d944b38b99ca907b86e734`다. T06 repair-manifest.json에는 수정 앱 `sha256:f1c8bc9e3d2c5c0cba15d3bf113e2824b540ad710c908c68b5184d15309ba4d5`와 별도 patched-app.tar.gz가 있다. 앞선 준비 검사는 기본 이미지 archive 보존을 검증했으나, 현재 앱의 복구 준비 완료를 입증하려면 **수정 이미지** archive 해시와 실제 양앱 image ID도 대조해야 한다. 이 누락을 이번 조회 검사에 보완했다. 이전 검사를 수정 이미지까지 검증한 것으로 서술하지 않는다.

동기복제 준비 상태의 boolean SECURITY DEFINER helper는 003_sync_ready.sql을 기준으로 복구 후 소유자·PUBLIC EXECUTE revoke·runtime execute 허용을 다시 검증해야 한다. --no-acl 복원은 권한 복구를 대신하지 않는다. seed 재생성이 복구 데이터/기존 합성 fixture를 덮어쓰지 않아야 한다.

## 다음 명령(조회 전용)

```powershell
& 'C:\workspace\virtualbank-stage13-20261213\Check-Stage13Reclaim.ps1'
```

반환: `results/Reclaim-Capability-Review.json`. CloudStack listCapabilities와 기존 SSH의 앱 조회만 사용한다. 삭제·재기동·새 자원 생성·파일시스템 포맷을 하지 않는다. 현재 계정의 expunge 허용/미허용/미확인을 바탕으로 즉시 회수 방식 검토 또는 관리자 반환 시점 확인을 선택한다. 어떤 경우에도 이 결과 자체는 삭제 승인이 아니다.

이미 성공한 격리 DB 복원 19.062초/누락 이체0/정합성 위반0/운영 HTTPS PASS는 유지한다. 전체 Terraform 삭제→동일 코드 재생성→서비스 검증은 아직 미수행이다. 실행 스크립트·최종 변경 plan·최신 백업·복구 경로가 모두 구체화되기 전 삭제 승인을 요청하지 않는다.
