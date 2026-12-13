param([Parameter(Mandatory)][string]$Approval)
$ErrorActionPreference='Stop'
$env:PYTHONIOENCODING='utf-8'
& python (Join-Path $PSScriptRoot 'resume-restore-identities.py') --approval $Approval
if($LASTEXITCODE -ne 0){throw 'Restore resume stopped. Return results\Restore-Resume-Review.json. Do not rerun; preserve private diagnostics and partial resources.'}
