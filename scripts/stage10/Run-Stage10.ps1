param(
    [string]$ProjectRoot = 'D:\College\Uni.3-2\[Infra]_Final_Task',
    [ValidateSet(10,20)][int]$Minutes = 10
)
$ErrorActionPreference = 'Stop'
$env:PYTHONIOENCODING = 'utf-8'
& python (Join-Path $PSScriptRoot 'run-stage10.py') --project-root $ProjectRoot --minutes $Minutes
if ($LASTEXITCODE -ne 0) { throw 'Stopped. Return only results/Stage10-Execution-Review.json; no private logs or keys.' }
