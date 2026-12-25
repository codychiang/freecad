"""打包成 Windows 桌面程式：dist/EasyCAD/EasyCAD.exe

主程式以 PyInstaller 凍結；Blender 模組需要完整的 Python 環境，
因此獨立放在 dist/EasyCAD/blender，由主程式以子行程呼叫。
"""
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST, BUILD = ROOT / "dist", ROOT / "build"
APP = DIST / "EasyCAD"
SITE = ROOT / ".venv" / "Lib" / "site-packages"
BPY_DEPS = ["bpy", "numpy", "numpy.libs", "requests", "urllib3", "certifi", "idna", "charset_normalizer", "zstandard", "cattr", "cattrs", "attr", "attrs", "typing_extensions.py"]


def main():
    print("[1/3] 凍結主程式...", flush=True)
    entry = BUILD / "easycad_app.py"
    BUILD.mkdir(exist_ok=True)
    entry.write_text("from easycad.__main__ import main\nmain()\n", encoding="utf-8")
    cmd = [sys.executable, "-m", "PyInstaller", str(entry), "--name", "EasyCAD", "--noconfirm", "--windowed", "--log-level", "WARN",
           "--icon", str(ROOT / "static" / "icons" / "app.ico"), "--paths", str(ROOT), "--distpath", str(DIST), "--workpath", str(BUILD), "--specpath", str(BUILD),
           "--add-data", f"{ROOT / 'static'};static", "--add-data", f"{ROOT / 'examples'};examples", "--collect-submodules", "easycad", "--collect-submodules", "uvicorn"]
    for m in ("nanocct", "build123d", "ocpsvg", "ocp_gordon", "bd_materials", "webview", "clr_loader", "pythonnet", "lib3mf"):
        cmd += ["--collect-all", m]
    for m in ("bpy", "playwright", "PyInstaller", "matplotlib", "tkinter", "pytest"):
        cmd += ["--exclude-module", m]
    subprocess.run(cmd, check=True, cwd=ROOT)

    print("[2/3] 加入 Blender 輸出模組...", flush=True)
    dst = APP / "blender"
    base = Path(sys.base_prefix)
    skip = shutil.ignore_patterns("__pycache__", "test", "tests", "idlelib", "tkinter", "turtledemo", "ensurepip", "site-packages", "*.pdb", "tcl*", "tk*")
    shutil.copytree(base / "Lib", dst / "Lib", ignore=skip)
    shutil.copytree(base / "DLLs", dst / "DLLs", ignore=skip)
    for f in [*base.glob("*.dll"), base / "python.exe"]:
        shutil.copy2(f, dst)
    for lic in base.glob("LICENSE*"):
        shutil.copy2(lic, dst)
    sp = dst / "Lib" / "site-packages"
    sp.mkdir()
    for n in BPY_DEPS:
        s = SITE / n
        if s.is_dir():
            shutil.copytree(s, sp / n, ignore=shutil.ignore_patterns("__pycache__"))
        elif s.exists():
            shutil.copy2(s, sp / n)
    shutil.copy2(ROOT / "easycad" / "blender_worker.py", dst)

    print("[3/3] 檢查輸出...", flush=True)
    r = subprocess.run([str(dst / "python.exe"), "-I", "-c", "import bpy;print(bpy.app.version_string)"], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit("Blender 模組檢查失敗：" + r.stderr)
    size = sum(f.stat().st_size for f in APP.rglob("*") if f.is_file()) / 1e6
    print(f"完成：{APP / 'EasyCAD.exe'}（{size:,.0f} MB，Blender {r.stdout.strip()}）")


if __name__ == "__main__":
    main()
