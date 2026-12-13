$ErrorActionPreference='Stop'
$env:PYTHONIOENCODING='utf-8'
& python (Join-Path $PSScriptRoot 'inspect-native-keys.py')
if($LASTEXITCODE -ne 0){throw 'Public host-key collection stopped. Return results\Native-SSH-Capture-Review.json. Server settings and frozen cycle files were not modified.'}
