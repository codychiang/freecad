"""檔案位置：原始碼執行與 PyInstaller 打包後都適用。"""
import os
import sys
from pathlib import Path

FROZEN = getattr(sys, "frozen", False)
# 唯讀資源（static、examples）
RES = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))


def _data_dir() -> Path:
    if os.environ.get("EASYCAD_DATA"):
        return Path(os.environ["EASYCAD_DATA"])
    if FROZEN:
        return Path.home() / "Documents" / "EasyCAD"
    return RES


DATA = _data_dir()
STATIC = RES / "static"
EXAMPLES = RES / "examples"
PROJECTS = DATA / "projects"
GENERATED = PROJECTS / "AI生成"  # AI 生成後尚未列入範例的模型
EXPORTS = DATA / "exports"
CACHE = DATA / ".cache"
for _p in (PROJECTS, GENERATED, EXPORTS, CACHE):
    _p.mkdir(parents=True, exist_ok=True)
