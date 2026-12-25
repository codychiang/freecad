# 建立桌面捷徑並讓 .ecad 以 EasyCAD 開啟（只寫入目前使用者，不需系統管理員）
param([string]$Folder = [Environment]::GetFolderPath('Desktop'), [switch]$NoAssociate, [switch]$Remove)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$exe = Join-Path $root 'dist\EasyCAD\EasyCAD.exe'
$icons = Join-Path $root 'static\icons'
$lnk = Join-Path $Folder 'EasyCAD.lnk'
$cls = 'HKCU:\Software\Classes'
if ($Remove) {
    Remove-Item $lnk -ErrorAction SilentlyContinue
    Remove-Item "$cls\EasyCAD.Project" -Recurse -ErrorAction SilentlyContinue
    if ((Get-ItemProperty "$cls\.ecad" -ErrorAction SilentlyContinue).'(default)' -eq 'EasyCAD.Project') { Remove-Item "$cls\.ecad" -Recurse }
    Write-Host '已移除捷徑與檔案關聯。'; return
}
if (Test-Path $exe) { $target = $exe; $arg = '' } else { $target = Join-Path $root '.venv\Scripts\pythonw.exe'; $arg = '-X utf8 -m easycad' }
$s = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
$s.TargetPath = $target; $s.Arguments = $arg; $s.WorkingDirectory = $root
$s.IconLocation = (Join-Path $icons 'app.ico') + ',0'; $s.Description = '參數化 3D 零件設計工具'; $s.Save()
Write-Host "已建立捷徑：$lnk"
if (-not $NoAssociate) {
    # 開啟檔案時工作目錄不固定，原始碼版需以 cmd 先切換目錄
    $open = if ($arg) { "cmd /d /c cd /d `"$root`" && start `"`" `"$target`" $arg `"%1`"" } else { "`"$target`" `"%1`"" }
    New-Item "$cls\.ecad" -Force -Value 'EasyCAD.Project' | Out-Null
    New-Item "$cls\EasyCAD.Project" -Force -Value 'EasyCAD 專案' | Out-Null
    New-Item "$cls\EasyCAD.Project\DefaultIcon" -Force -Value ((Join-Path $icons 'document.ico') + ',0') | Out-Null
    New-Item "$cls\EasyCAD.Project\shell\open\command" -Force -Value $open | Out-Null
    & ie4uinit.exe -show
    Write-Host '.ecad 檔案已關聯到 EasyCAD。'
}
