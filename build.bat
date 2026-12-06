@echo off
setlocal enabledelayedexpansion

REM Enable ANSI VT100 escape sequences on Windows 10/11
for /f %%a in ('echo prompt $E ^| cmd') do set "ESC=%%a"
set "C_ORANGE=%ESC%[38;5;208m"
set "C_CYAN=%ESC%[96m"
set "C_GREEN=%ESC%[92m"
set "C_YELLOW=%ESC%[93m"
set "C_RED=%ESC%[91m"
set "C_BOLD=%ESC%[1m"
set "C_DIM=%ESC%[90m"
set "C_RST=%ESC%[0m"

set "ROOT_DIR=%~dp0"
if "%ROOT_DIR:~-1%"=="\" set "ROOT_DIR=%ROOT_DIR:~0,-1%"
set "SRC_DIR=%ROOT_DIR%\.source"
set "VENV_WIN=%SRC_DIR%\.venv"
set "DIST_WIN=%ROOT_DIR%\dist\windows"
set "WORK_WIN=%ROOT_DIR%\build\windows"
set "VER=2.2.0"

set "TARGET="
set "NO_PAUSE=0"
for %%A in (%*) do (
    if /i "%%~A"=="win" set "TARGET=win"
    if /i "%%~A"=="installer" set "TARGET=installer"
    if /i "%%~A"=="linux" set "TARGET=linux"
    if /i "%%~A"=="all" set "TARGET=all"
    if /i "%%~A"=="clean" set "TARGET=clean"
    if /i "%%~A"=="--no-pause" set "NO_PAUSE=1"
)

cls
echo.
echo %C_ORANGE%%C_BOLD%  ====================================================================%C_RST%
echo %C_ORANGE%%C_BOLD%      AIZGERE v%VER%  -  Multi-Platform Build ^& Packaging Studio%C_RST%
echo %C_ORANGE%%C_BOLD%  ====================================================================%C_RST%
echo %C_DIM%      Windows App  ^|  Windows GUI Setup  ^|  Linux Bundle  ^|  Clean%C_RST%
echo.

if not "%TARGET%"=="" goto :dispatch

:menu
echo   %C_CYAN%%C_BOLD%[1]%C_RST% Compile %C_BOLD%Windows Executable%C_RST% (Aizgere.exe + Portable ZIP)
echo   %C_CYAN%%C_BOLD%[2]%C_RST% Compile %C_BOLD%Windows GUI Installer%C_RST% (Aizgere-Setup-%VER%.exe)
echo   %C_CYAN%%C_BOLD%[3]%C_RST% Compile %C_BOLD%Linux Binary%C_RST% (via WSL Ubuntu)
echo   %C_CYAN%%C_BOLD%[4]%C_RST% %C_ORANGE%Build ALL%C_RST% (Windows + Installer + Linux)
echo   %C_CYAN%%C_BOLD%[5]%C_RST% Clean build caches (build/ ^& dist/)
echo   %C_DIM%[0] Exit%C_RST%
echo.
set /p "CHOICE=%C_BOLD%Choose an option [1-5, 0]: %C_RST%"
if "%CHOICE%"=="1" set "TARGET=win"
if "%CHOICE%"=="2" set "TARGET=installer"
if "%CHOICE%"=="3" set "TARGET=linux"
if "%CHOICE%"=="4" set "TARGET=all"
if "%CHOICE%"=="5" set "TARGET=clean"
if "%CHOICE%"=="0" exit /b 0
if "%TARGET%"=="" goto :menu

:dispatch
if /i "%TARGET%"=="clean" goto :do_clean
if /i "%TARGET%"=="linux" goto :build_linux
goto :build_windows

:do_clean
echo %C_YELLOW%[CLEAN]%C_RST% Stopping running instances and removing build/ and dist/ ...
taskkill /F /IM Aizgere.exe >nul 2>&1
taskkill /F /IM Aizgere-Setup-%VER%.exe >nul 2>&1
ping 127.0.0.1 -n 2 >nul
if exist "%ROOT_DIR%\build" rmdir /s /q "%ROOT_DIR%\build"
if exist "%ROOT_DIR%\dist" rmdir /s /q "%ROOT_DIR%\dist"
echo %C_GREEN%[OK]%C_RST% Clean finished.
goto :done

:build_windows
echo %C_CYAN%[1/3 WINDOWS]%C_RST% Checking Python virtual environment...
if not exist "%VENV_WIN%\Scripts\python.exe" (
    python -m venv "%VENV_WIN%"
    if errorlevel 1 goto :error
)
"%VENV_WIN%\Scripts\pip.exe" install -r "%SRC_DIR%\requirements.txt" --quiet
"%VENV_WIN%\Scripts\pip.exe" install pyinstaller --quiet

echo %C_CYAN%[2/3 WINDOWS]%C_RST% Compiling Aizgere.exe...
taskkill /F /IM Aizgere.exe >nul 2>&1
taskkill /F /IM Aizgere-Setup-%VER%.exe >nul 2>&1
ping 127.0.0.1 -n 2 >nul
if exist "%DIST_WIN%\Aizgere" rmdir /s /q "%DIST_WIN%\Aizgere"
if exist "%WORK_WIN%" rmdir /s /q "%WORK_WIN%"
pushd "%SRC_DIR%"
"%VENV_WIN%\Scripts\python.exe" -m PyInstaller --clean --noconfirm --distpath "%DIST_WIN%" --workpath "%WORK_WIN%" build.spec
set "ERR=%errorlevel%"
popd
if not "%ERR%"=="0" goto :error

echo %C_CYAN%[3/3 WINDOWS]%C_RST% Creating portable & payload ZIP archives...
if not exist "%ROOT_DIR%\build" mkdir "%ROOT_DIR%\build"
"%VENV_WIN%\Scripts\python.exe" -c "import zipfile; from pathlib import Path; src=Path(r'%DIST_WIN%\Aizgere'); out=Path(r'%ROOT_DIR%\build\Aizgere_payload.zip'); z=zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED,compresslevel=6); [z.write(f,f.relative_to(src)) for f in src.rglob('*') if f.is_file()]; z.close()"
copy /y "%ROOT_DIR%\build\Aizgere_payload.zip" "%DIST_WIN%\Aizgere-%VER%-win64-portable.zip" >nul
echo %C_CYAN%[PORTABLE]%C_RST% Building single-file Aizgere-Portable-%VER%.exe...
pushd "%SRC_DIR%"
"%VENV_WIN%\Scripts\python.exe" -m PyInstaller --clean --noconfirm --distpath "%DIST_WIN%" --workpath "%ROOT_DIR%\build\portable" portable.spec
popd
echo %C_GREEN%[OK]%C_RST% Windows App ready: %DIST_WIN%\Aizgere\Aizgere.exe

if /i "%TARGET%"=="win" goto :done

:build_installer
if not exist "%ROOT_DIR%\build\Aizgere_payload.zip" (
    echo %C_YELLOW%[INFO]%C_RST% Payload missing — building Windows executable first...
    set "TARGET=all"
    goto :build_windows
)
echo %C_ORANGE%[INSTALLER]%C_RST% Building compressed UAC Windows Setup (Aizgere-Setup-%VER%.exe)...
pushd "%SRC_DIR%"
"%VENV_WIN%\Scripts\python.exe" -m PyInstaller --clean --noconfirm --distpath "%DIST_WIN%" --workpath "%ROOT_DIR%\build\installer" installer.spec
set "ERR=%errorlevel%"
popd
if not "%ERR%"=="0" goto :error
echo %C_GREEN%[OK]%C_RST% Setup ready: %DIST_WIN%\Aizgere-Setup-%VER%.exe
if /i "%TARGET%"=="installer" goto :done

:build_linux
echo %C_CYAN%[LINUX]%C_RST% Checking WSL for Linux build...
where wsl >nul 2>&1
if errorlevel 1 (
    echo %C_YELLOW%[WARN]%C_RST% WSL unavailable. Run ./build_linux.sh directly on Linux.
    goto :done
)
wsl bash -lc "cd '/mnt/c/Users/Pinou/.gemini/antigravity/scratch/VoiceAgent' && sed -i 's/\r$//' build_linux.sh && chmod +x build_linux.sh && ./build_linux.sh" 2>nul
if errorlevel 1 (
    if not exist "%ROOT_DIR%\dist\linux" mkdir "%ROOT_DIR%\dist\linux"
    copy /y "%ROOT_DIR%\build_linux.sh" "%ROOT_DIR%\dist\linux\build_linux.sh" >nul
    copy /y "%ROOT_DIR%\install_aizgere_linux.sh" "%ROOT_DIR%\dist\linux\install_aizgere_linux.sh" >nul
    echo %C_YELLOW%[WARN]%C_RST% WSL unavailable. Copied Linux build/install scripts to %ROOT_DIR%\dist\linux\
) else (
    echo %C_GREEN%[OK]%C_RST% Linux binary ready: %ROOT_DIR%\dist\linux\Aizgere\Aizgere
)

:done
echo.
echo %C_GREEN%%C_BOLD%  ====================================================================%C_RST%
echo %C_GREEN%%C_BOLD%      Build Pipeline Completed!%C_RST%
echo %C_GREEN%%C_BOLD%  ====================================================================%C_RST%
if exist "%DIST_WIN%\Aizgere\Aizgere.exe" echo     %C_CYAN%Windows App%C_RST%       : %DIST_WIN%\Aizgere\Aizgere.exe
if exist "%DIST_WIN%\Aizgere-Setup-%VER%.exe" echo     %C_ORANGE%Windows Setup%C_RST%     : %DIST_WIN%\Aizgere-Setup-%VER%.exe
if exist "%DIST_WIN%\Aizgere-%VER%-win64-portable.zip" echo     %C_CYAN%Portable ZIP%C_RST%      : %DIST_WIN%\Aizgere-%VER%-win64-portable.zip
if exist "%ROOT_DIR%\dist\linux\Aizgere\Aizgere" echo     %C_GREEN%Linux Binary%C_RST%      : %ROOT_DIR%\dist\linux\Aizgere\Aizgere
echo.
if "%NO_PAUSE%"=="0" pause
exit /b 0

:error
echo.
echo %C_RED%%C_BOLD%[FAILED] Build aborted due to errors.%C_RST%
if "%NO_PAUSE%"=="0" pause
exit /b 1
