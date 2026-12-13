[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$privateRoot = Join-Path $projectRoot 'local-private'
New-Item -ItemType Directory -Path $privateRoot -Force | Out-Null
if ($env:OS -eq 'Windows_NT') {
  $identity = [Security.Principal.WindowsIdentity]::GetCurrent().Name
  & icacls.exe $privateRoot /inheritance:r /grant:r "${identity}:(OI)(CI)F" 'SYSTEM:(OI)(CI)F' | Out-Null
  if ($LASTEXITCODE -ne 0) { throw 'Failed to protect private directory. Stop before saving API responses.' }
}
New-Item -ItemType Directory -Path (Join-Path $privateRoot 'stage1') -Force | Out-Null
Write-Output 'Stage1 private directory prepared. No credentials created or printed.'
