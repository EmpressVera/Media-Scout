@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0update.ps1"
if errorlevel 1 (
    pause
    exit /b 1
)
call "%~dp0Launch.cmd"
