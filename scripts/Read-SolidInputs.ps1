param([Parameter(Mandatory)][string]$ProjectRoot)
$ErrorActionPreference='Stop'
$root=(Resolve-Path -LiteralPath $ProjectRoot).Path
if (-not (Test-Path -LiteralPath (Join-Path $root 'AGENTS.md'))) {throw 'Existing VirtualBank project root required.'}
if (-not (Test-Path -LiteralPath (Join-Path $root 'local-private') -PathType Container)) {throw 'First run the existing scripts/Initialize-Stage1.ps1 locally to prepare the protected output directory.'}
$missing=@('CLOUDSTACK_API_URL','CLOUDSTACK_API_KEY','CLOUDSTACK_SECRET_KEY') | Where-Object {-not [Environment]::GetEnvironmentVariable($_,'Process')}
if($missing.Count) {throw ('Missing process variables: '+($missing -join ', ')+'. Use the already authenticated PowerShell process. Do not send values.')}
if($env:TF_LOG -or $env:TF_LOG_PATH) {throw 'Disable TF_LOG / TF_LOG_PATH before credentialed queries.'}
# Python standard library only. No Terraform plan/apply/destroy, SSH, Docker or Git operation.
& python -X utf8 (Join-Path $PSScriptRoot 'Get-SolidInventory.py') --project-root $root
if($LASTEXITCODE -ne 0) {throw 'Read-only query was incomplete. If a review file was produced, return only that allowlisted file, not raw API responses.'}
