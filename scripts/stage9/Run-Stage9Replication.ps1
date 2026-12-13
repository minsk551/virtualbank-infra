param(
    [string]$ProjectRoot = 'D:\College\Uni.3-2\[Infra]_Final_Task',
    [string]$ReviewedSha256
)
$ErrorActionPreference = 'Stop'
$env:PYTHONIOENCODING = 'utf-8'
$controller = Join-Path $PSScriptRoot 'Prepare-Stage9Replication.py'
if ($ReviewedSha256) {
    if ($ReviewedSha256 -notmatch '^[0-9a-f]{64}$') { throw 'Exact reviewed SHA256 required' }
    & python $controller --project-root $ProjectRoot --apply-reviewed-sha256 $ReviewedSha256
} else {
    & python $controller --project-root $ProjectRoot
}
if ($LASTEXITCODE -ne 0) { throw 'Stopped. Preserve current state and return the safe JSON review.' }
