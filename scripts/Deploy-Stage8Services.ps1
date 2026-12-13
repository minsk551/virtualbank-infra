param(
    [ValidateSet('Inspect','Deploy')][string]$Action='Inspect',
    [string]$ProjectRoot=(Split-Path $PSScriptRoot -Parent),
    [string]$Python='',
    [string]$InfrastructureRun=''
)
$ErrorActionPreference='Stop'
$root=(Resolve-Path -LiteralPath $ProjectRoot).Path
if(-not $Python){
    $candidate=Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'
    $Python=if(Test-Path -LiteralPath $candidate -PathType Leaf){$candidate}else{(Get-Command python -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source}
}
& $Python -B -c 'import cryptography, yaml, playwright.sync_api; import sys; assert sys.version_info >= (3, 10)'
if($LASTEXITCODE -ne 0){throw 'Use the existing Stage5 Python environment with cryptography, PyYAML and Playwright.'}
if($Action -eq 'Inspect'){
    [ordered]@{stage='T05';scope='Edge1, App2, primary PostgreSQL, public cache, HTTPS/browser/invariant/port checks';new_vms=0;new_cloud_disks=0;disk_to_initialize='Only the UUID-matched blank primary data volume';durability='Primary WAL on';replication='T06_PENDING';cloud_or_guest_changes=$false}|ConvertTo-Json
    return
}
$extra=@()
if($InfrastructureRun){$extra=@('--infrastructure-run',$InfrastructureRun)}
& $Python -B (Join-Path $root 'scripts\solid\Deploy-Stage8Services.py') --project-root $root @extra
if($LASTEXITCODE -ne 0){throw 'Service deployment stopped. Return the safe failure JSON; private logs stay local. Do not destroy or clear data.'}
