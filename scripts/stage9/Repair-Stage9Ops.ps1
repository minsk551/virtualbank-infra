param([string]$ReviewedSha256)
$ErrorActionPreference='Stop'
$env:PYTHONIOENCODING='utf-8'
$scriptFile=Join-Path $PSScriptRoot 'Repair-Stage9Ops.py'
if ($ReviewedSha256) { & python $scriptFile --reviewed-sha256 $ReviewedSha256 }
else { & python $scriptFile }
if ($LASTEXITCODE -ne 0) { throw 'Stopped. Preserve current state; return the safe review JSON.' }
