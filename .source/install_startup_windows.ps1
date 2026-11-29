# VoiceAgent — Windows Startup Registration
# Run as: powershell -ExecutionPolicy Bypass -File install_startup_windows.ps1

param(
    [string]$Action = "install"
)

$AppName = "VoiceAgent"
$StartupKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"

# Detect exe location
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ExePath = Join-Path $ScriptDir "VoiceAgent.exe"

if ($Action -eq "uninstall") {
    if (Get-ItemProperty -Path $StartupKey -Name $AppName -ErrorAction SilentlyContinue) {
        Remove-ItemProperty -Path $StartupKey -Name $AppName
        Write-Host "VoiceAgent removed from startup."
    } else {
        Write-Host "VoiceAgent was not in startup."
    }
    exit 0
}

# Install
if (-not (Test-Path $ExePath)) {
    # Try running from Python directly
    $PythonScript = Join-Path $ScriptDir "main.py"
    if (Test-Path $PythonScript) {
        $Command = "pythonw.exe `"$PythonScript`""
    } else {
        Write-Error "VoiceAgent.exe not found at $ExePath"
        exit 1
    }
} else {
    $Command = "`"$ExePath`""
}

Set-ItemProperty -Path $StartupKey -Name $AppName -Value $Command
Write-Host "VoiceAgent added to startup: $Command"
