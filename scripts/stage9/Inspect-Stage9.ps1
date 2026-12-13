param(
    [string]$ProjectRoot = 'D:\College\Uni.3-2\[Infra]_Final_Task'
)
$ErrorActionPreference = 'Stop'
$env:PYTHONIOENCODING = 'utf-8'
$scriptFile = Join-Path $PSScriptRoot 'Inspect-Stage9.py'
if (-not (Test-Path -LiteralPath $scriptFile)) { throw 'Inspect-Stage9.py missing' }
& python $scriptFile --project-root $ProjectRoot --output-dir (Join-Path $PSScriptRoot 'results')
if ($LASTEXITCODE -ne 0) { throw 'Read-only inspection blocked. Return only results/Stage9-Preflight-Review.json.' }
