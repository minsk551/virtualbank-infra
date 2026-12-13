param(
    [string]$ProjectRoot='D:\College\Uni.3-2\[Infra]_Final_Task',
    [string]$RestoreReview='C:\workspace\virtualbank-stage13-20261213\results\t10-20261212t160506522570z\Stage13-Execution-Review.json'
)
$ErrorActionPreference='Stop'
$env:PYTHONIOENCODING='utf-8'
& python (Join-Path $PSScriptRoot 'prepare-recreation.py') --project-root $ProjectRoot --restore-review $RestoreReview
if($LASTEXITCODE -ne 0){throw 'Recreation plan preparation stopped. Return only results\Recreation-Plan-Review.json; do not share private Terraform logs or credentials.'}
Write-Output 'Read-only planning finished. No resources deleted or applied. Return results\Recreation-Plan-Review.json only.'
