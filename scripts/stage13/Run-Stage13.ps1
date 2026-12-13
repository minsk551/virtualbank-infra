param(
    [string]$ProjectRoot='D:\College\Uni.3-2\[Infra]_Final_Task',
    [switch]$ExecuteRestore
)
$ErrorActionPreference='Stop'
$env:PYTHONIOENCODING='utf-8'
$arguments=@((Join-Path $PSScriptRoot 'run-stage13.py'),'--project-root',$ProjectRoot)
if($ExecuteRestore){$arguments+='--execute-restore'}
& python @arguments
if($LASTEXITCODE -ne 0){throw 'Stage13 stopped. Return only the Stage13-Execution-Review.json path shown above; preserve private backup/state/key files.'}
