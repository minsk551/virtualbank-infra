[CmdletBinding()]
param(
    [string]$Target = 'D:\College\Uni.3-2\[Infra]_Final_Task',
    [switch]$Apply
)
$ErrorActionPreference = 'Stop'
$sourceRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..')).TrimEnd('\')
$targetRoot = (Resolve-Path -LiteralPath $Target).Path.TrimEnd('\')
if ($targetRoot -eq $sourceRoot) { throw 'Source and target must be different.' }
if (-not (Test-Path -LiteralPath (Join-Path $targetRoot 'versions.lock.md'))) { throw 'Target is not the expected project: versions.lock.md is missing.' }
$manifestPath = Join-Path $sourceRoot 'stage5-manifest.json'
$targetManifestPath = Join-Path $targetRoot 'stage5-manifest.json'
if (Test-Path -LiteralPath $targetManifestPath) {
    if (((Get-Item -LiteralPath $targetManifestPath).Attributes -band [System.IO.FileAttributes]::ReparsePoint) -ne 0 -or (Get-Item -LiteralPath $targetManifestPath).PSIsContainer) { throw 'Invalid existing target manifest.' }
    if ((Get-FileHash -LiteralPath $targetManifestPath -Algorithm SHA256).Hash -ne (Get-FileHash -LiteralPath $manifestPath -Algorithm SHA256).Hash) { throw 'Target manifest differs; merge manually without overwriting it.' }
}
$manifest = Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
$baseline = @{}
foreach ($item in $manifest.baseline) { $baseline[$item.path] = $item.sha256 }
$changes = @()
foreach ($item in $manifest.files) {
    if ($item.path -match '(^|[/\\])\.\.([/\\]|$)' -or [System.IO.Path]::IsPathRooted($item.path)) { throw 'Invalid relative path in manifest.' }
    $source = [System.IO.Path]::GetFullPath((Join-Path $sourceRoot $item.path))
    $destination = [System.IO.Path]::GetFullPath((Join-Path $targetRoot $item.path))
    if (-not $source.StartsWith($sourceRoot+'\',[System.StringComparison]::OrdinalIgnoreCase) -or -not $destination.StartsWith($targetRoot+'\',[System.StringComparison]::OrdinalIgnoreCase)) { throw 'Path escapes project.' }
    if ((Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash.ToLowerInvariant() -ne $item.sha256) { throw "Source hash mismatch: $($item.path)" }
    # Reject junctions/symlinks in the destination chain before any write.
    $parent = [System.IO.DirectoryInfo](Split-Path -Parent $destination)
    while ($null -ne $parent -and $parent.FullName.Length -ge $targetRoot.Length) {
        if ($parent.Exists -and (($parent.Attributes -band [System.IO.FileAttributes]::ReparsePoint) -ne 0)) { throw "Reparse point in target: $($item.path)" }
        $parent = $parent.Parent
    }
    $current = $null
    if (Test-Path -LiteralPath $destination) {
        if ((Get-Item -LiteralPath $destination).PSIsContainer -or ((Get-Item -LiteralPath $destination).Attributes -band [System.IO.FileAttributes]::ReparsePoint)) { throw "Unsupported destination: $($item.path)" }
        $current = (Get-FileHash -LiteralPath $destination -Algorithm SHA256).Hash.ToLowerInvariant()
    }
    if ($current -eq $item.sha256) { continue }
    if ($null -ne $current -and (-not $baseline.ContainsKey($item.path) -or $current -ne $baseline[$item.path])) { throw "Target changed since comparison; merge manually: $($item.path)" }
    $changes += [PSCustomObject]@{Path=$item.path;Action=$(if($null -eq $current){'ADD'}else{'UPDATE'});Before=$current;After=$item.sha256;Source=$source;Destination=$destination}
}
$changes | Select-Object Path,Action | Format-Table -AutoSize
if (-not $Apply) { Write-Output 'Preview only. Read docs/stage5-merge.md; use -Apply only after reviewing this list.'; return }
$backupRoot = Join-Path $targetRoot ('local-private\stage5-merge-backup-'+(Get-Date -Format 'yyyyMMdd-HHmmss-fff'))
if ((Test-Path -LiteralPath (Join-Path $targetRoot 'local-private')) -and (((Get-Item -LiteralPath (Join-Path $targetRoot 'local-private')).Attributes -band [System.IO.FileAttributes]::ReparsePoint) -ne 0)) { throw 'Backup parent is a reparse point.' }
if (Test-Path -LiteralPath $backupRoot) { throw 'Backup path already exists.' }
if ($changes.Count -eq 0) { Write-Output 'No changes.'; return }
[System.IO.Directory]::CreateDirectory($backupRoot) | Out-Null
$journal = @()
foreach ($change in $changes) {
    # Recheck immediately before overwriting, including edits since preview.
    if (Test-Path -LiteralPath $change.Destination) {
        if ((Get-FileHash -LiteralPath $change.Destination -Algorithm SHA256).Hash.ToLowerInvariant() -ne $change.Before) { throw "Concurrent target change: $($change.Path)" }
        $backup = Join-Path $backupRoot $change.Path
        [System.IO.Directory]::CreateDirectory((Split-Path -Parent $backup)) | Out-Null
        Copy-Item -LiteralPath $change.Destination -Destination $backup
    } elseif ($null -ne $change.Before) { throw "Concurrent target deletion: $($change.Path)" }
    [System.IO.Directory]::CreateDirectory((Split-Path -Parent $change.Destination)) | Out-Null
    Copy-Item -LiteralPath $change.Source -Destination $change.Destination
    if ((Get-FileHash -LiteralPath $change.Destination -Algorithm SHA256).Hash.ToLowerInvariant() -ne $change.After) { throw "Destination verification failed: $($change.Path)" }
    $journal += [PSCustomObject]@{Path=$change.Path;Action=$change.Action;Before=$change.Before;After=$change.After}
    $journal | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $backupRoot 'journal.json') -Encoding UTF8
}
if (-not (Test-Path -LiteralPath $targetManifestPath)) { Copy-Item -LiteralPath $manifestPath -Destination $targetManifestPath }
Write-Output 'Merge completed. Existing overwritten files and a journal were preserved in local-private.'
