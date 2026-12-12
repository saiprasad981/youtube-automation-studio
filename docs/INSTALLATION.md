# Installation Guide (Windows 11)

## Prerequisites
- **Python 3.11+** (3.12+ recommended) on PATH
- **Node.js 20+** and npm on PATH
- **FFmpeg & FFprobe** on PATH (`winget install Gyan.FFmpeg`)

## One-Click Setup
1. Open PowerShell or Command Prompt in `youtube-automation-studio`.
2. Run:
   ```bat
   scripts\setup.bat
   ```
3. Launch the application:
   ```bat
   scripts\start.bat
   ```
4. To stop background server windows:
   ```bat
   scripts\stop.bat
   ```

> **Note:** Background workers run continuously while Windows is awake and the Studio backend process is running. They cannot execute while Windows is asleep or shut down.
