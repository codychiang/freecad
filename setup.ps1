# EasyCAD 安裝程式：Python、venv、套件全部放在本專案資料夾內，不影響系統
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
Set-Location $PSScriptRoot
$tools = Join-Path $PSScriptRoot '.tools'
$uv = Join-Path $tools 'uv.exe'
$env:UV_PYTHON_INSTALL_DIR = Join-Path $tools 'python'
$env:UV_CACHE_DIR = Join-Path $tools 'cache'
$env:UV_PYTHON_PREFERENCE = 'only-managed'
$env:UV_LINK_MODE = 'hardlink'

if (-not (Test-Path $uv)) {
    Write-Host '[1/4] 下載 uv 套件管理器...'
    New-Item -ItemType Directory -Force $tools | Out-Null
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $zip = Join-Path $tools 'uv.zip'
    Invoke-WebRequest 'https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-pc-windows-msvc.zip' -OutFile $zip -UseBasicParsing
    Expand-Archive $zip $tools -Force
    Remove-Item $zip
}
if (-not (Test-Path '.venv\Scripts\python.exe')) {
    Write-Host '[2/4] 建立 Python 3.13 虛擬環境 (.venv)...'
    & $uv venv --python 3.13 .venv
    if ($LASTEXITCODE) { throw '建立 venv 失敗' }
}
Write-Host '[3/4] 安裝套件（OpenCascade 核心、Blender 模組等，首次約需下載 1 GB）...'
$req = if (Test-Path 'requirements.lock.txt') { 'requirements.lock.txt' } else { 'requirements.txt' }
& $uv pip install --python .venv\Scripts\python.exe -r $req
if ($LASTEXITCODE) { throw '安裝套件失敗' }

Write-Host '[4/4] 檢查前端函式庫 three.js...'
& .venv\Scripts\python.exe scripts\fetch_vendor.py
if ($LASTEXITCODE) { throw '下載 three.js 失敗' }
Set-Content -Path '.venv\easycad.ok' -Value (Get-FileHash $req).Hash -Encoding ascii
Write-Host '安裝完成。' -ForegroundColor Green
