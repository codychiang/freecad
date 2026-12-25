"""把範例輸出成 .blend/.3mf/.step 到 examples/輸出。用法：export_examples.py [序號] [--render 資料夾]"""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from easycad.engine import Evaluator
from easycad.exporter import export
a = sys.argv[1:]
rd = Path(a[a.index("--render") + 1]) if "--render" in a else None
out = ROOT / "examples" / "輸出"; out.mkdir(exist_ok=True)
for f in sorted((ROOT / "examples").glob(f"{a[0] if a and a[0].isdigit() else ''}*.ecad")):
    d = json.loads(f.read_text(encoding="utf-8")); ev = Evaluator(d).run()
    for fmt in ("3mf", "blend", "step"):
        p = export(ev, fmt, out / f"{f.stem}.{fmt}", title=d["name"], render=rd / f"r{f.stem[0]}.png" if rd and fmt == "blend" else None)
        print(p.name, p.stat().st_size)
