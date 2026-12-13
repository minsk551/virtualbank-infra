param(
    [Parameter(Mandatory)][string]$VarFile,
    [ValidateSet('pilot','full')][string]$Mode = 'pilot',
    [ValidateSet('preserve','standalone')][string]$BootstrapStrategy = 'preserve',
    [string]$PilotRuntimeEvidence = '',
    [string]$Python = '',
    [string]$PublicKeyFile = (Join-Path $env:USERPROFILE '.ssh\finsh_bastion.pub')
)
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
if(-not $Python) {
    $Python=Join-Path $root 'local-private\T04\plan-python\Scripts\python.exe'
    if(-not (Test-Path -LiteralPath $Python)) { throw 'Specify -Python with the dedicated python-hcl2 environment.' }
}
$hclParserCheck = @(
    'import hcl2, yaml'
    'data = hcl2.loads("bootstrap_scope = " + chr(34) + "ACTUAL_SOLID_INPUTS" + chr(34))'
    'assert data["bootstrap_scope"] == "ACTUAL_SOLID_INPUTS", "Incompatible HCL parser"'
) -join "`n"
$hclParserCheck | & $Python -B -
if($LASTEXITCODE -ne 0) { throw 'Use python-hcl2 in a dedicated plan environment; keep the Checkov environment unchanged.' }
if($BootstrapStrategy -eq 'standalone' -and $Mode -eq 'full' -and -not $PilotRuntimeEvidence) { throw 'Full standalone requires the actual pilot runtime report.' }
$file=(Resolve-Path -LiteralPath $VarFile).Path
$private=[IO.Path]::GetFullPath((Join-Path $root 'local-private\T04'))
if (-not $file.StartsWith($private+[IO.Path]::DirectorySeparatorChar,[StringComparison]::OrdinalIgnoreCase)) { throw 'Use local-private/T04 inputs.' }
if ([IO.File]::ReadAllText($file) -match 'REPLACE|SYNTHETIC_OFFLINE_ONLY|fixture-') { throw 'Synthetic or placeholder inputs rejected.' }
foreach($name in @('CLOUDSTACK_API_URL','CLOUDSTACK_API_KEY','CLOUDSTACK_SECRET_KEY')) {
    if(-not [Environment]::GetEnvironmentVariable($name,'Process')) { throw "Missing process environment: $name. Use the existing credentialed PowerShell; do not paste values." }
}
if($env:TF_LOG -or $env:TF_LOG_PATH -or $env:TF_CLI_ARGS -or $env:TF_CLI_ARGS_plan -or $env:TF_CLI_ARGS_init) { throw 'Clear Terraform debug/CLI injection environment before planning.' }
$evidenceArgs=@()
if($PilotRuntimeEvidence){$evidenceArgs=@('--pilot-runtime-evidence',$PilotRuntimeEvidence)}
& $Python (Join-Path $root 'scripts\Prepare-SolidPilot.py') --project-root $root --var-file $file --mode $Mode --public-key-file $PublicKeyFile --bootstrap-strategy $BootstrapStrategy @evidenceArgs
if($LASTEXITCODE -ne 0) { throw 'Bootstrap preparation failed. No plan/apply. Use the safe FAILED_AT diagnostics above.' }
$bootstrapDir=if($BootstrapStrategy -eq 'standalone') { "$Mode-standalone" } else { $Mode }
$override=Join-Path $private "bootstrap\$bootstrapDir\bootstrap.auto.tfvars.json"
$run=Join-Path $private ('plan-'+$Mode+'-'+[DateTime]::UtcNow.ToString('yyyyMMddTHHmmssfffZ'))
[IO.Directory]::CreateDirectory($run) | Out-Null
$stateDir=Join-Path $private "state\$Mode"
[IO.Directory]::CreateDirectory($stateDir) | Out-Null
$state=Join-Path $stateDir 'terraform.tfstate'
$plan=Join-Path $run 'review.tfplan'
# Separate pilot and full backends; never turn pilot removal into an implicit replacement.
& {
    $ErrorActionPreference = 'Continue'
    & terraform "-chdir=$root\terraform" init -reconfigure -input=false -no-color "-backend-config=path=$state" 2>&1 | Out-File -LiteralPath (Join-Path $run 'init.log') -Encoding utf8 -ErrorAction Stop
}
if($LASTEXITCODE -ne 0) { throw 'Init failed; inspect private init.log.' }
& {
    $ErrorActionPreference = 'Continue'
    & terraform "-chdir=$root\terraform" plan -input=false -no-color -detailed-exitcode "-var-file=$file" "-var-file=$override" "-out=$plan" 2>&1 | Out-File -LiteralPath (Join-Path $run 'plan.log') -Encoding utf8 -ErrorAction Stop
}
if($LASTEXITCODE -notin @(0,2)) { throw 'Plan failed; inspect private plan.log. No apply.' }
& terraform "-chdir=$root\terraform" show -json $plan | Set-Content -LiteralPath (Join-Path $run 'review.json') -Encoding utf8
if($LASTEXITCODE -ne 0) { throw 'Private plan export failed.' }
& $Python (Join-Path $root 'security\check_plan.py') --input (Join-Path $run 'review.json') --output (Join-Path $run 'sanitized-summary.json')
if($LASTEXITCODE -ne 0) { throw 'Plan policy rejected. No apply.' }
Write-Output "Plan prepared for HUMAN REVIEW ONLY. Mode=$Mode. No apply/destroy. Return only sanitized-summary.json from $run"
