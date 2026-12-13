param(
    [ValidateSet('prepare','begin','destroy','reclaim-plan','create','inspect','restore','abort')][string]$Action='prepare',
    [string]$ProjectRoot='D:\College\Uni.3-2\[Infra]_Final_Task',
    [string]$Approval='',
    [string]$Run=''
)
$ErrorActionPreference='Stop'
$env:PYTHONIOENCODING='utf-8'
$arguments=@((Join-Path $PSScriptRoot 'cycle.py'),$Action,'--project-root',$ProjectRoot)
if($Approval){$arguments+=@('--approval',$Approval)}
if($Run){$arguments+=@('--run',$Run)}
& python @arguments
if($LASTEXITCODE -ne 0){throw 'Stage13 cycle stopped. Return results\Cycle-Last-Action.json only. Preserve private logs, backup, state and partial resources. Do not blindly rerun mutation phases.'}
