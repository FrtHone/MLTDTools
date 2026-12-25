@echo off
setlocal
powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "%~dp0Export-Blender.ps1" %*
exit /b %ERRORLEVEL%
