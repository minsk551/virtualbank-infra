$ErrorActionPreference = 'Stop'
$env:PYTHONIOENCODING = 'utf-8'
& python (Join-Path $PSScriptRoot 'Diagnose-Stage9Ops.py')
if ($LASTEXITCODE -ne 0) { throw 'Read-only diagnosis blocked. No configuration changed.' }
