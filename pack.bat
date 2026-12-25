@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\easycad.ok" powershell -NoProfile -ExecutionPolicy Bypass -File setup.ps1 || (pause & exit /b 1)
echo 準備打包工具...
set UV_CACHE_DIR=%~dp0.tools\cache
.tools\uv.exe pip install -q --python .venv\Scripts\python.exe pyinstaller || (pause & exit /b 1)
.venv\Scripts\python.exe -X utf8 scripts\pack.py || (echo 打包失敗 & pause & exit /b 1)
if /i "%~1"=="--no-run" exit /b 0
echo 啟動 dist\EasyCAD\EasyCAD.exe
start "" "dist\EasyCAD\EasyCAD.exe"
