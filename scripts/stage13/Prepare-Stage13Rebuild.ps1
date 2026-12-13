param([string]$ProjectRoot='D:\College\Uni.3-2\[Infra]_Final_Task')
$ErrorActionPreference='Stop'
$env:PYTHONIOENCODING='utf-8'
& python (Join-Path $PSScriptRoot 'prepare-rebuild.py') --project-root $ProjectRoot
if($LASTEXITCODE -ne 0){throw 'Rebuild preparation stopped. Return only results\Rebuild-Preparation-Review.json. No resource deletion or apply was executed.'}
Write-Output 'Quota, recovery assets and creation rehearsal checked. No apply/destroy. Return results\Rebuild-Preparation-Review.json only.'
