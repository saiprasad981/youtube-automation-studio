Set WshShell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
rootDir = fso.GetParentFolderName(fso.GetParentFolderName(WScript.ScriptFullName))
backendDir = rootDir & "\backend"
pythonExe = backendDir & "\.venv\Scripts\python.exe"
cmd = "cmd /c cd /d """ & backendDir & """ && """ & pythonExe & """ -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
WshShell.Run cmd, 0, False
