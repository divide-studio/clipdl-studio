param([switch]$Lite)
$appName = if ($Lite) { 'ClipDLStudioLite' } else { 'ClipDLStudio' }
$entry = if ($Lite) { 'src/clip_downloader/lite.py' } else { 'src/clip_downloader/app.py' }
$manifest = if ($Lite) { 'dist/latest-lite.json' } else { 'dist/latest-build.json' }
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
# Always build side by side: WebView2 or Explorer may keep the old folder open.
$outputRoot = Join-Path (Join-Path (Get-Location) 'dist') ('build-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff'))
$appVersion = uv run --locked python -c "import tomllib; print(tomllib.load(open('pyproject.toml', 'rb'))['project']['version'])"
if ($LASTEXITCODE -ne 0) { throw 'Version read failed' }
$builtAt = Get-Date -Format 'yyyy-MM-dd HH:mm:ss zzz'
New-Item -ItemType Directory -Force 'build' | Out-Null
@{ version = $appVersion.Trim(); built_at = $builtAt } | ConvertTo-Json | Set-Content -Encoding UTF8 'build/build-info.json'
$editionOptions = @()
if ($Lite) {
    foreach ($module in 'research','search','stream_calendar','operation_history','youtube_tab','youtube_publish','note_manual','release','release_ui') {
        $editionOptions += @('--exclude-module', "clip_downloader.$module")
    }
}
uv run --locked pyinstaller @editionOptions --noconfirm --clean --onedir --windowed --name $appName --distpath $outputRoot --paths src --add-data "src/clip_downloader/speaker-icons.json;clip_downloader" --add-data "src/clip_downloader/official-channels.json;clip_downloader" --add-data "build/build-info.json;clip_downloader" --add-binary ".venv/Scripts/deno.exe;." --collect-all deno --collect-all yt_dlp_ejs --collect-all imageio_ffmpeg --collect-all yt_dlp --copy-metadata yt-dlp --collect-all faster_whisper --collect-all ctranslate2 --collect-all onnxruntime --collect-all tokenizers --collect-all huggingface_hub --collect-all nvidia.cuda_runtime --collect-all nvidia.cuda_nvrtc --collect-all nvidia.cublas --collect-all nvidia.cudnn $entry
if ($LASTEXITCODE -ne 0) { throw 'Build failed' }
$exe = Join-Path $outputRoot "$appName\$appName.exe"
@{ executable = $exe; built_at = (Get-Date -Format o) } | ConvertTo-Json | Set-Content -Encoding UTF8 $manifest
Write-Host "Output: $exe (distribute the entire folder)"

try {
    & (Join-Path $PSScriptRoot 'update-shortcut.ps1') -Lite:$Lite
} catch {
    Write-Warning "Build succeeded, but the desktop shortcut could not be updated: $_"
}
