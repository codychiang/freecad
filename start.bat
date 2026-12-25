@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\easycad.ok" powershell -NoProfile -ExecutionPolicy Bypass -File setup.ps1 || (pause & exit /b 1)
.venv\Scripts\python.exe -X utf8 -m easycad %*
if errorlevel 1 pause
