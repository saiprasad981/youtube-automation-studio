@echo off
echo Stopping YouTube Automation Studio processes...
taskkill /FI "WINDOWTITLE eq YouTube Automation Studio - Backend*" /T /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq YouTube Automation Studio - Frontend*" /T /F >nul 2>&1
echo Done.
