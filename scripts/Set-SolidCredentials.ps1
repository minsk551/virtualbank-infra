# Dot-source in a private PowerShell window with transcript OFF.
# . .\scripts\Set-SolidCredentials.ps1
$env:CLOUDSTACK_API_URL = 'https://dku.kloud.zone/client/api'
$apiKeySecure = Read-Host 'CloudStack API key (hidden; never paste into chat)' -AsSecureString
$secretKeySecure = Read-Host 'CloudStack secret key (hidden)' -AsSecureString
$env:CLOUDSTACK_API_KEY = [Net.NetworkCredential]::new('', $apiKeySecure).Password
$env:CLOUDSTACK_SECRET_KEY = [Net.NetworkCredential]::new('', $secretKeySecure).Password
$apiKeySecure.Dispose()
$secretKeySecure.Dispose()
Remove-Variable apiKeySecure,secretKeySecure
Write-Output 'Credentials set for this PowerShell process only. Close it when finished.'
