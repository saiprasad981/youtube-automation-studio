@echo off
setlocal
cd /d "%~dp0\.."

echo ============================================
echo  YouTube Automation Studio - One-Time Setup
echo ============================================

if not exist ".env" (
    copy ".env.example" ".env" >nul
    echo Created .env from .env.example
)

echo [1/4] Checking Python...
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python 3.11+ not found on PATH.
    exit /b 1
)

echo [2/4] Setting up backend virtual environment...
cd backend
if not exist ".venv" (
    python -m venv .venv
)
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 (
    echo ERROR: Backend dependency installation failed.
    exit /b 1
)

echo [3/4] Checking FFmpeg and FFprobe...
where ffmpeg >nul 2>&1
if errorlevel 1 echo WARNING: ffmpeg not found on PATH. Install FFmpeg for video probing and thumbnails.
where ffprobe >nul 2>&1
if errorlevel 1 echo WARNING: ffprobe not found on PATH.

echo [4/4] Installing and building frontend...
cd ..\frontend
call npm install
call npm run build
if errorlevel 1 (
    echo ERROR: Frontend build failed.
    exit /b 1
)

echo.
echo Setup complete! Run scripts\start.bat to launch YouTube Automation Studio.
endlocal
