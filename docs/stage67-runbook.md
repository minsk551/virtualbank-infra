# T04 완료 후 인계 명령

6~7단계배포전범위완료. 동일Linux검사재실행은필수아니다. 현재보고docs/stage67-handoff.md, 상태docs/task-status.md를확인한다.

## 최종문서·회귀시험의D반영

사용자일반PowerShell에서실행한다. 파일병합이며Terraform적용이아니다.

```powershell
$work = 'C:\workspace\virtualbank-stage67-final-20261212'
$project = 'D:\College\Uni.3-2\[Infra]_Final_Task'
python "$work\scripts\Merge-Stage67.py" --source $work --target $project
# preview파일목록·충돌없음을검토한후:
python "$work\scripts\Merge-Stage67.py" --source $work --target $project --apply
```

기존Merge-Stage5·오래된pilot설치기는재실행하지않는다. 기대해시와다른수정이있으면중단한다. 기존파일은먼저백업되며재적용은변경없음으로끝나야한다. manifest자체는병합목록에서제외되므로원본ZIP/manifest를별도보존한다.

## 다음T05

사용자의별도배포지시후console복구경로·현재quota·원본대체영향을확인하고새pilotplan을사람이검토한다. 실제apply는이번완료승인에포함되지않는다. pilot실부팅·미러·root·키·주소·방화벽·재부팅을관찰한뒤full입력을확정한다. 실제관찰없이runtimeflag를true로바꾸지않는다.
