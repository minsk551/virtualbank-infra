param(
    [string]$ProjectRoot='D:\College\Uni.3-2\[Infra]_Final_Task',
    [switch]$Execute,
    [ValidateSet('before','after')][string]$Label='before',
    [string]$ChangeNote=''
)
$ErrorActionPreference='Stop'
$env:PYTHONIOENCODING='utf-8'
$arguments=@((Join-Path $PSScriptRoot 'run-stage12.py'),'--project-root',$ProjectRoot,'--label',$Label)
if ($Execute) {$arguments+='--execute'}
if ($ChangeNote) {$arguments+=@('--change-note',$ChangeNote)}
& python @arguments
if ($LASTEXITCODE -ne 0) {throw 'Stage12 stopped. Read results/latest.json and the safe execution review. Preserve private request journals; do not share credentials.'}
