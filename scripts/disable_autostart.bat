@echo off
setlocal
set "LNK_PATH=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\YouTubeAutomationStudio.lnk"
if exist "%LNK_PATH%" (
    del "%LNK_PATH%"
    echo Auto-start shortcut removed.
) else (
    echo Auto-start shortcut was not installed.
)
endlocal
