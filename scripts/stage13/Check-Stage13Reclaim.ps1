param([string]$ProjectRoot='D:\College\Uni.3-2\[Infra]_Final_Task')
$ErrorActionPreference='Stop'
$env:PYTHONIOENCODING='utf-8'
& python (Join-Path $PSScriptRoot 'check-reclaim.py') --project-root $ProjectRoot
if($LASTEXITCODE -ne 0){throw 'Read-only capability/artifact check stopped. Return only results\Reclaim-Capability-Review.json. No deletion was executed.'}
Write-Output 'Read-only capability and current image check finished. Return results\Reclaim-Capability-Review.json only.'
