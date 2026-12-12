@echo off
setlocal
cd /d "%~dp0\.."
set "STARTUP_DIR=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
set "VBS_PATH=%CD%\scripts\start_background.vbs"
set "LNK_PATH=%STARTUP_DIR%\YouTubeAutomationStudio.lnk"

powershell -NoProfile -Command "$ws = New-Object -ComObject WScript.Shell; $s = $ws.CreateShortcut('%LNK_PATH%'); $s.TargetPath = 'wscript.exe'; $s.Arguments = '\"%VBS_PATH%\"'; $s.WorkingDirectory = '%CD%'; $s.Description = 'YouTube Automation Studio Background Server'; $s.Save()"
echo Auto-start enabled! YouTube Automation Studio will start automatically on Windows login at http://127.0.0.1:8000 (and http://localhost:8000).
endlocal
