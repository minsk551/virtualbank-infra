param(
    [string]$ProjectRoot='D:\College\Uni.3-2\[Infra]_Final_Task',
    [switch]$Execute,
    [switch]$RecoverOnly,
    [string]$Approval='',
    [string]$Token=''
)
$ErrorActionPreference='Stop'
$env:PYTHONIOENCODING='utf-8'
$arguments=@((Join-Path $PSScriptRoot 'run-stage11.py'),'--project-root',$ProjectRoot)
if ($Execute) {$arguments+=@('--execute','--approval',$Approval)}
if ($RecoverOnly) {$arguments+=@('--recover-only','--token',$Token)}
& python @arguments
if ($LASTEXITCODE -ne 0) {throw 'Stopped. Check results/latest.json and the safe execution review. If recovery is required, use README-Stage11.md. Do not share private logs or keys.'}
