param([switch]$Lite)
$manifest = if ($Lite) { 'dist/latest-lite.json' } else { 'dist/latest-build.json' }
$expected = if ($Lite) { 'ClipDLStudioLite.exe' } else { 'ClipDLStudio.exe' }
$brand = if ($Lite) { 'ClipDL Studio Lite' } else { 'ClipDL Studio' }
$ErrorActionPreference = 'Stop'
$repositoryRoot = Split-Path $PSScriptRoot -Parent
$latestBuild = Get-Content -LiteralPath (Join-Path $repositoryRoot $manifest) -Raw | ConvertFrom-Json
$executablePath = (Resolve-Path -LiteralPath $latestBuild.executable).ProviderPath
$distributionRoot = [IO.Path]::GetFullPath((Join-Path $repositoryRoot 'dist')) + [IO.Path]::DirectorySeparatorChar
if (-not $executablePath.StartsWith($distributionRoot, [StringComparison]::OrdinalIgnoreCase) -or
    [IO.Path]::GetFileName($executablePath) -ne $expected) {
    throw 'The latest executable must be a ClipDLStudio build inside this repository.'
}
$desktopDirectory = [Environment]::GetFolderPath('Desktop')
if (-not $desktopDirectory -or -not (Test-Path -LiteralPath $desktopDirectory -PathType Container)) {
    throw 'The Windows desktop directory is unavailable.'
}
$shortcutPath = Join-Path $desktopDirectory "$brand.lnk"
$shortcutShell = New-Object -ComObject WScript.Shell
try {
    $shortcut = $shortcutShell.CreateShortcut($shortcutPath)
    if ((Test-Path -LiteralPath $shortcutPath) -and $shortcut.TargetPath -and
        -not $shortcut.TargetPath.StartsWith($distributionRoot, [StringComparison]::OrdinalIgnoreCase)) {
        throw 'An unrelated shortcut already uses the name ClipDL Studio. It was not changed.'
    }
    $shortcut.TargetPath = $executablePath
    $shortcut.Arguments = ''
    $shortcut.WorkingDirectory = Split-Path $executablePath -Parent
    $shortcut.IconLocation = $executablePath + ',0'
    $shortcut.Description = "$brand - latest local build"
    $shortcut.Save()
    Write-Host "Updated shortcut: $shortcutPath"
} finally {
    if ($shortcut) { [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($shortcut) }
    [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($shortcutShell)
}
