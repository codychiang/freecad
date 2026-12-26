"""開發用：以瀏覽器產生零件庫與範例縮圖。用法：make_thumbs.py [分片 總片數] | examples [--shard k n] [編號或範圍 101~199 …]"""
import base64, io, json, sys
from pathlib import Path
from _browser import ROOT, app, settle
sys.path.insert(0, str(ROOT))
from easycad import library
from easycad.meshio import read_mesh  # noqa: F401  確認模組可載入

if sys.argv[1:2] == ["examples"]:
    a = sys.argv[2:]; k, n = 0, 1
    if a[:1] == ["--shard"]: k, n = int(a[1]), int(a[2]); a = a[3:]
    no = lambda f: int(f.name.split("-")[0])
    todo = [f for f in sorted((ROOT / "examples").glob("*.ecad"), key=no) if not a or any(int(q.split("~")[0]) <= no(f) <= int(q.split("~")[-1]) for q in a)][k::n]
    with app(1000, 700) as (pg, url, _):
        for f in todo:
            pg.goto(f"{url}?example={f.stem}")
            pg.wait_for_function("window.EasyCAD?.vp.items.length>0", timeout=40000); settle(pg)
            d = json.loads(f.read_text(encoding="utf-8")); 
            if f.stem.startswith("17-"): pg.evaluate("EasyCAD.mo.t=.36;EasyCAD.mo.apply()")  # 張嘴
            from PIL import Image
            im = Image.open(io.BytesIO(base64.b64decode(pg.evaluate("EasyCAD.vp.shot(640,400)").split(",")[1]))); b = im.getchannel("A").getbbox()  # 依實際佔比拉近
            z = max(abs(b[0] - 320), abs(b[2] - 320)) / 320, max(abs(b[1] - 200), abs(b[3] - 200)) / 200
            d["thumb"] = pg.evaluate("z=>EasyCAD.vp.shot(640,400,z)", max(z) * 1.14)
            f.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8"); n == 1 and print(f.stem)
else:
    k, n = (int(a) for a in sys.argv[1:3]) if len(sys.argv) > 2 else (0, 1)
    out = ROOT / "static" / "thumbs"; out.mkdir(exist_ok=True)
    with app() as (pg, url, _):
        pg.goto(url + "?blank"); pg.wait_for_function("window.EasyCAD")
        for pid in list(library.PARTS)[k::n]:
            data = pg.evaluate("""async id => { const E = EasyCAD; E.load({name:'t', nodes:[{id:'x',type:'part',name:'x',visible:true,pos:[0,0,0],rot:[0,0,0],in:[],p:{part:id}}]});
              for (let i=0;i<400;i++){ await new Promise(r=>setTimeout(r,50)); if (E.S.res.nodes.x && E.vp.items.length && E.last!==E.vp.items[0]) break; }
              E.last = E.vp.items[0]; return E.vp.shot(260,216); }""", pid)
            (out / f"{pid}.webp").write_bytes(base64.b64decode(data.split(",")[1]))
        print("shard", k, "done", pg.errors)
