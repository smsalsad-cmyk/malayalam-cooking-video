@echo off
REM Starts the video server on this Windows PC so the phone app can use it over Wi-Fi.
cd /d %~dp0
if exist .venv\Scripts\activate.bat call .venv\Scripts\activate.bat
echo.
echo Your PC address on Wi-Fi (type this in the phone app, with :8000 at the end):
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /c:"IPv4"') do for /f "tokens=*" %%b in ("%%a") do echo    http://%%b:8000
echo.
python -m uvicorn server:app --host 0.0.0.0 --port 8000
