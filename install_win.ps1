# Aizgere v2.1.0 — Windows One-Line Installer (PowerShell)
$ErrorActionPreference = "Stop"
$url = "https://github.com/Pinou007/Aizgere/releases/latest/download/Aizgere-Setup-2.1.0.exe"
$tmp = Join-Path $env:TEMP "Aizgere-Setup-2.1.0.exe"
Write-Host "Downloading Aizgere Setup from GitHub..." -ForegroundColor DarkYellow
curl.exe -L --progress-bar "$url" -o "$tmp"
Write-Host "Launching Aizgere Setup (UAC Administrator)..." -ForegroundColor Green
Start-Process -FilePath "$tmp" -Verb RunAs
