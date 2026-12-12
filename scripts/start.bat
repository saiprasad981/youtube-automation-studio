@echo off
setlocal
cd /d "%~dp0\.."

if not exist "backend\.venv\Scripts\python.exe" (
    echo Backend virtual environment not found. Running setup.bat first...
    call scripts\setup.bat
    if errorlevel 1 exit /b 1
)

if not exist ".env" (
    copy ".env.example" ".env" >nul
)

echo Starting YouTube Automation Studio Backend (http://127.0.0.1:8000)...
start "YouTube Automation Studio - Backend" cmd /k "cd /d "%CD%\backend" && .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000"

if not exist "frontend\dist\index.html" (
    echo Starting Vite Dev Server (http://127.0.0.1:5173)...
    start "YouTube Automation Studio - Frontend" cmd /k "cd /d "%CD%\frontend" && npm run dev"
    timeout /t 3 /nobreak >nul
    start "" "http://127.0.0.1:5173"
) else (
    timeout /t 3 /nobreak >nul
    start "" "http://127.0.0.1:8000"
)

echo Studio launched! Keep the terminal window(s) open while background jobs are running.
endlocal
