$ErrorActionPreference='Stop'
$env:PYTHONIOENCODING='utf-8'
& python (Join-Path $PSScriptRoot 'diagnose-new-ssh.py')
if($LASTEXITCODE -ne 0){throw 'Read-only SSH diagnostic failed. No VM or host-key changes were made.'}
