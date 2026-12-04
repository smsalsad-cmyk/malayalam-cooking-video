@echo off
REM Run inside "cmd /k" so this window never closes by itself, even after an error.
if /i not "%~1"=="inside" (
    cmd /k ""%~f0" inside"
    exit /b
)
setlocal
title UltraVideo server
REM Double-click this file. It checks everything, installs what it can, then starts the server.
cd /d "%~dp0"

echo ==================================================
echo   UltraVideo server
echo ==================================================
echo.

REM ---- 1. Python ----
where python >nul 2>nul
if errorlevel 1 goto nopython
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul
if errorlevel 1 goto nopython
echo [OK] Python found.

REM ---- 2. ffmpeg ----
where ffmpeg >nul 2>nul
if errorlevel 1 goto noffmpeg
echo [OK] ffmpeg found.

REM ---- 3. Python packages ----
if not exist ".venv\Scripts\python.exe" (
    echo [..] First time setup: installing packages. This takes 1 to 3 minutes...
    python -m venv .venv || goto fail
    ".venv\Scripts\python.exe" -m pip install --quiet --upgrade pip
)
REM Every start: add any new package an update needs. Quick when nothing is new.
echo [..] Checking packages...
".venv\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check -r requirements.txt || goto fail
echo [OK] Packages ready.

REM ---- 4. Settings file (.env) ----
if not exist ".env" (
    copy ".env.example" ".env" >nul
    echo.
    echo [!!] A settings file ".env" was created and opens now in Notepad.
    echo      Paste your free GEMINI_API_KEY. Optional: GROQ_API_KEY, PIXABAY_API_KEY, POLLINATIONS_KEY.
    echo      Also choose APP_PASSWORD, then SAVE and CLOSE Notepad.
    echo      Tip: to test for free first, also remove the # in front of MOCK_MODE=1
    echo.
    notepad ".env"
)
findstr /r /c:"^APP_PASSWORD=..*" ".env" >nul
if errorlevel 1 (
    echo.
    echo [!!] APP_PASSWORD is empty in the .env file. Opening it in Notepad...
    echo      Type a password after APP_PASSWORD= then SAVE and CLOSE Notepad.
    notepad ".env"
    findstr /r /c:"^APP_PASSWORD=..*" ".env" >nul || (echo [X] Still no password. Please run this file again. & goto end)
)
echo [OK] Settings found.

REM ---- 5. Start ----
echo.
echo ==================================================
echo   On THIS PC, open:   http://localhost:8000
echo   In the PHONE app, type one of these addresses:
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /c:"IPv4"') do for /f "tokens=*" %%b in ("%%a") do echo        http://%%b:8000
echo   (phone and PC must be on the same Wi-Fi)
echo   If Windows asks about the firewall, allow "Private networks".
echo   Keep this window open. Close it to stop the server.
echo ==================================================
echo.
".venv\Scripts\python.exe" -m uvicorn server:app --host 0.0.0.0 --port 8000
echo.
echo [X] The server stopped. If you did not close it yourself, send a screenshot of this window.
goto end

:nopython
echo [X] Python 3.11 or newer is not installed.
echo     Install it: open PowerShell and run
echo         winget install Python.Python.3.12
echo     or download from https://www.python.org/downloads/ (tick "Add python.exe to PATH").
echo     Then CLOSE this window and double-click start-server.bat again.
goto end

:noffmpeg
echo [X] ffmpeg is not installed.
echo     Install it: open PowerShell and run
echo         winget install Gyan.FFmpeg
echo     Then CLOSE this window and double-click start-server.bat again.
goto end

:fail
echo [X] Setup failed. Please send a screenshot of this window.

:end
echo.
pause
