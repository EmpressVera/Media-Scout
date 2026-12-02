@echo off
if /i "%~1"=="--from-app" goto from_app
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0update.ps1"
if errorlevel 1 pause
exit /b %errorlevel%

:from_app
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0update.ps1" -FromApp
exit /b %errorlevel%
