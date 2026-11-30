<#
.SYNOPSIS
    Launches Google Chrome with a temporary profile and a fake microphone
    using the synthetic test WAV file for SMART-OPD voice intake testing.
#>

$ErrorActionPreference = "Stop"

$RepoRoot = $PSScriptRoot
$WavPath = Join-Path $RepoRoot "backend\tests\fixtures\test-speech.wav"
$FrontendUrl = "http://localhost:5173"

# 1. Verify the synthetic test WAV file exists
if (-not (Test-Path -LiteralPath $WavPath -PathType Leaf)) {
    Write-Error "Test WAV file not found at: $WavPath"
    exit 1
}

$ResolvedWavPath = (Resolve-Path -LiteralPath $WavPath).Path

# 2. Locate installed Google Chrome executable
$CandidatePaths = @(
    (Join-Path $env:ProgramFiles "Google\Chrome\Application\chrome.exe"),
    (Join-Path ${env:ProgramFiles(x86)} "Google\Chrome\Application\chrome.exe"),
    (Join-Path $env:LocalAppData "Google\Chrome\Application\chrome.exe")
) | Where-Object { $_ -and $_.Trim() -ne "" }

$ChromeExe = $CandidatePaths | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1

if (-not $ChromeExe) {
    $Cmd = Get-Command "chrome.exe" -ErrorAction SilentlyContinue
    if ($Cmd) {
        $ChromeExe = $Cmd.Source
    }
}

if (-not $ChromeExe) {
    Write-Error "Google Chrome (chrome.exe) was not found in standard installation paths."
    exit 1
}

# 3. Create a separate temporary Chrome profile directory (never touches your normal profile)
$TempProfileDir = Join-Path $env:TEMP ("smart-opd-chrome-fake-mic-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $TempProfileDir -Force | Out-Null

# 4. Build Chrome arguments with proper quoting for paths containing spaces
$ChromeArgs = @(
    "--user-data-dir=`"$TempProfileDir`"",
    "--no-first-run",
    "--no-default-browser-check",
    "--use-fake-ui-for-media-stream",
    "--use-fake-device-for-media-stream",
    "--use-file-for-fake-audio-capture=`"$ResolvedWavPath`"",
    "`"$FrontendUrl`""
)

Write-Host "Chrome executable : $ChromeExe"
Write-Host "Temp profile dir  : $TempProfileDir"
Write-Host "Fake mic WAV file : $ResolvedWavPath"
Write-Host "Opening URL       : $FrontendUrl"
Write-Host ""
Write-Host "Launching Chrome with simulated microphone input..."

Start-Process -FilePath $ChromeExe -ArgumentList $ChromeArgs
