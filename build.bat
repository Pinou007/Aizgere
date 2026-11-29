@echo off
setlocal enabledelayedexpansion

REM ============================================================================
REM VoiceAgent - All-in-One Build Script (Windows .exe + Linux binary via WSL)
REM Usage:
REM   build.bat         -> Compiles Windows (.exe) AND Linux (via WSL)
REM   build.bat win     -> Compiles Windows (.exe) only
REM   build.bat linux   -> Compiles Linux only (via WSL)
REM ============================================================================

set "ROOT_DIR=%~dp0"
if "%ROOT_DIR:~-1%"=="\" set "ROOT_DIR=%ROOT_DIR:~0,-1%"
set "SRC_DIR=%ROOT_DIR%\.source"
set "VENV_WIN=%SRC_DIR%\.venv"
set "DIST_WIN=%ROOT_DIR%\dist\windows"
set "WORK_WIN=%ROOT_DIR%\build\windows"

set "TARGET=all"
set "NO_PAUSE=0"
for %%A in (%*) do (
    if /i "%%~A"=="win" set "TARGET=win"
    if /i "%%~A"=="linux" set "TARGET=linux"
    if /i "%%~A"=="--no-pause" set "NO_PAUSE=1"
)

echo.
echo ============================================================
echo   VoiceAgent - Build and Packaging (%TARGET%)
echo ============================================================
echo.

if /i "%TARGET%"=="linux" goto :build_linux

:build_windows
echo [WINDOWS] Checking Python environment...
if not exist "%VENV_WIN%\Scripts\python.exe" (
    echo [WINDOWS] Creating virtual environment .venv...
    python -m venv "%VENV_WIN%"
    if errorlevel 1 (
        echo [ERROR] Failed to create Python venv. Is Python 3.10+ in PATH?
        goto :error
    )
)

echo [WINDOWS] Installing / verifying dependencies and PyInstaller...
"%VENV_WIN%\Scripts\python.exe" -m pip install --upgrade pip --quiet
if errorlevel 1 (
    echo [ERROR] Failed to upgrade pip.
    goto :error
)
"%VENV_WIN%\Scripts\pip.exe" install -r "%SRC_DIR%\requirements.txt" --quiet
if errorlevel 1 (
    echo [ERROR] Failed to install requirements.
    goto :error
)
"%VENV_WIN%\Scripts\pip.exe" install pyinstaller --quiet
if errorlevel 1 (
    echo [ERROR] Failed to install PyInstaller.
    goto :error
)

echo [WINDOWS] Cleaning previous Windows build...
if exist "%DIST_WIN%\AiVoice" rmdir /s /q "%DIST_WIN%\AiVoice"
if exist "%WORK_WIN%" rmdir /s /q "%WORK_WIN%"

echo [WINDOWS] Compiling AiVoice.exe...
pushd "%SRC_DIR%"
"%VENV_WIN%\Scripts\python.exe" -m PyInstaller --clean --noconfirm --distpath "%DIST_WIN%" --workpath "%WORK_WIN%" build.spec
set "WIN_ERR=%errorlevel%"
popd

if not "%WIN_ERR%"=="0" (
    echo [ERROR] Windows PyInstaller build failed!
    goto :error
)
echo [OK] Windows executable ready: "%DIST_WIN%\AiVoice\AiVoice.exe"
echo.

if /i "%TARGET%"=="win" goto :done

:build_linux
echo [LINUX] Checking WSL availability for Linux compilation...
where wsl >nul 2>&1
if errorlevel 1 (
    echo [WARN] WSL is not installed on this system.
    echo        To compile for Linux, either install WSL ^(wsl --install^)
    echo        or run ./build_linux.sh directly on a Linux machine.
    goto :done
)

for /f "usebackq delims=" %%i in (`wsl wslpath -u "%ROOT_DIR%"`) do set "WSL_ROOT=%%i"
if "%WSL_ROOT%"=="" (
    echo [WARN] Could not resolve WSL path. Skipping Linux build.
    goto :done
)

echo [LINUX] Running build_linux.sh inside WSL ^(%WSL_ROOT%^)...
wsl bash -lc "sed -i 's/\r$//' '%WSL_ROOT%/build_linux.sh' && chmod +x '%WSL_ROOT%/build_linux.sh' && '%WSL_ROOT%/build_linux.sh'"
if errorlevel 1 (
    echo [WARN] Linux build inside WSL failed. Check that python3, python3-venv, and portaudio/build libs are installed in WSL.
    goto :done
)
echo [OK] Linux binary ready: "%ROOT_DIR%\dist\linux\AiVoice\AiVoice"
echo.

:done
echo ============================================================
echo   Build finished!
echo   Outputs:
if exist "%DIST_WIN%\AiVoice\AiVoice.exe" echo     - Windows : %DIST_WIN%\AiVoice\AiVoice.exe
if exist "%ROOT_DIR%\dist\linux\AiVoice\AiVoice" echo     - Linux   : %ROOT_DIR%\dist\linux\AiVoice\AiVoice
echo ============================================================
echo.
if "%NO_PAUSE%"=="0" pause
exit /b 0

:error
echo.
echo [FAILED] Build aborted due to errors.
if "%NO_PAUSE%"=="0" pause
exit /b 1
