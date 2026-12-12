@echo off
setlocal
cd /d "%~dp0\.."
for /f "tokens=1-4 delims=/ " %%a in ('date /t') do set d=%%d%%b%%c
for /f "tokens=1-2 delims=: " %%a in ('time /t') do set t=%%a%%b
if not exist "storage\backups" mkdir "storage\backups"
if exist "storage\studio.db" (
    copy "storage\studio.db" "storage\backups\studio_backup_%d%_%t%.db" >nul
    echo Backup saved to storage\backups\
) else (
    echo No storage\studio.db found to back up.
)
endlocal
