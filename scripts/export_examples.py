"""輸出範例成品到 examples/輸出。用法：export_examples.py [編號…] [--render 資料夾]

不帶編號時處理 1～18 號。1～3 號輸出組裝狀態的 .blend/.3mf/.step；4 號以後輸出 P3C 的列印排版
（有安裝 Bambu Studio 時為 P3C 專案檔，否則為標準 3MF）。
"""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from easycad import bambu
from easycad.assembly import export_print
from easycad.engine import Evaluator
from easycad.exporter import export
a = sys.argv[1:]
rd = Path(a.pop(a.index("--render") + 1)) if "--render" in a else None
want = [q for q in a if q.isdigit()]
out = ROOT / "examples" / "輸出"; out.mkdir(exist_ok=True)
for f in (ROOT / "examples").glob("*.ecad"):
    k = f.stem.split("-")[0]
    if k not in want if want else int(k) > 18: continue
    d = json.loads(f.read_text(encoding="utf-8")); ev = Evaluator(d).run()
    if int(k) > 3:
        p = export_print(ev, "3mf", out / f"{f.stem}-列印.3mf", (256, 256), title=d["name"], studio={"nozzle": "0.2", "skin": bambu.SKIN, "support": True} if bambu.profiles() else None); print(p.name, p.stat().st_size); continue
    for fmt in ("3mf", "blend", "step"):
        p = export(ev, fmt, out / f"{f.stem}.{fmt}", title=d["name"], render=rd / f"r{k}.png" if rd and fmt == "blend" else None)
        print(p.name, p.stat().st_size)
