"""介面端對端測試（需要 Chrome 與 playwright）。用法：ui_flow.py [流程名...] [--shots 資料夾]"""
import json, math, re, sys, time, traceback
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from _browser import app, settle

args = sys.argv[1:]
shots = Path(args.pop(args.index("--shots") + 1)) if "--shots" in args else None
if "--shots" in args: args.remove("--shots")
near = lambda a, b, t=1e-3: abs(a - b) <= t * max(1, abs(b))


class U:
    def __init__(self, pg): self.pg = pg
    def shot(self, n):
        if shots: self.pg.screenshot(path=str(shots / f"{n}.png"))
    def tool(self, t): self.pg.click(f"#ribbon .tool:has-text('{t}')")
    def vol(self): settle(self.pg); return self.pg.evaluate("EasyCAD.vp.items.reduce((a,x)=>a+x.d.volume,0)")
    def errs(self): return self.pg.evaluate("Object.values(EasyCAD.S.res.nodes).map(r=>r.error).filter(Boolean)")
    def world(self, x, y, z, btn="left", mod=None):
        p = self.pg.evaluate("""p=>{const v=new EasyCAD.vp.proxy.position.constructor(...p).project(EasyCAD.vp.cam),r=document.querySelector('#view canvas').getBoundingClientRect();return [r.left+(v.x+1)/2*r.width,r.top+(1-v.y)/2*r.height]}""", [x, y, z])
        if mod: self.pg.keyboard.down(mod)
        self.pg.mouse.move(*p); self.pg.wait_for_timeout(60); self.pg.mouse.click(*p, button=btn)
        if mod: self.pg.keyboard.up(mod)
        self.pg.wait_for_timeout(80)
    def field(self, label, v):
        f = self.pg.locator(f"#props .fld:has(label:text-is('{label}')) input"); f.fill(str(v))
    def choose(self, label, v): self.pg.select_option(f"#props .fld:has(label:text-is('{label}')) select", v)
    def sk(self, x, y, dbl=False):
        p = self.pg.evaluate("""p=>{const k=EasyCAD.sk,s=k.s(p),r=k.cv.getBoundingClientRect();return [r.left+s[0],r.top+s[1]]}""", [x, y])
        self.pg.mouse.move(*p); self.pg.wait_for_timeout(50); (self.pg.mouse.dblclick if dbl else self.pg.mouse.click)(*p); self.pg.wait_for_timeout(120)
    def fit(self): self.pg.evaluate("document.activeElement.blur()"); self.pg.keyboard.press("0"); self.pg.wait_for_timeout(500)


def flow_modify(u):
    """方塊→點選邊圓角→薄殼→鑽孔→復原"""
    pg = u.pg; u.tool("方塊"); assert near(u.vol(), 24000)
    u.field("長 X", "60"); assert near(u.vol(), 36000)
    pg.click("#var-tools button"); pg.keyboard.type("寬"); pg.keyboard.press("Tab"); pg.locator("#vars .var input").nth(1).fill("20*2"); settle(pg)
    pg.click(".row:has-text('方塊')"); u.field("寬 Y", "寬 + 0"); assert near(u.vol(), 48000), u.vol(); u.fit()
    u.world(30, -20, 10); assert pg.evaluate("EasyCAD.S.sel[0].sub.kind") == "edge", "edge pick"
    u.tool("圓角"); u.field("半徑", 5); v = u.vol(); assert near(v, 48000 - (25 - math.pi * 25 / 4) * 20), v
    pg.click("#props button:has-text('已選 1')"); settle(pg); u.world(-30, -20, 10); settle(pg); assert "已選 2" in pg.inner_text("#hint"), pg.inner_text("#hint"); pg.click("#hint button"); v = u.vol(); assert near(v, 48000 - 2 * (25 - math.pi * 25 / 4) * 20), v
    u.world(0, 0, 20); u.tool("薄殼"); v2 = u.vol(); assert v2 < v * .5 and not u.errs(), (v2, u.errs()); u.shot("shell")
    pg.keyboard.press("Escape"); u.world(0, 14, 2); u.tool("鑽孔"); settle(pg); pg.click("#props button:has-text('新增孔位')"); settle(pg)
    pg.locator("#props input[aria-label='孔 2 X']").fill("寬/4"); v3 = u.vol(); assert near(v2 - v3, 2 * math.pi * 2.75 ** 2 * 2), (v2, v3, u.errs()); u.shot("hole")
    for _ in range(4): pg.keyboard.press("Escape"); pg.evaluate("document.activeElement.blur()")
    pg.click("button[aria-label^='復原']"); pg.click("button[aria-label^='復原']"); assert near(u.vol(), v2 , .05); pg.click("button[aria-label^='重做']"); settle(pg)
    # 變數改名後算式同步
    n = pg.locator("#vars .var input").first; n.fill("W"); n.press("Tab"); settle(pg); assert not u.errs() and pg.evaluate("EasyCAD.S.doc.nodes[0].p.w") == "W + 0", (u.errs(), pg.evaluate("[EasyCAD.S.doc.params, EasyCAD.S.doc.nodes.map(n=>n.p)]"))
    # 刪除中間特徵，下游接回來源
    pg.evaluate("EasyCAD.select([{id:EasyCAD.S.doc.nodes[1].id}])"); settle(pg); pg.evaluate("document.activeElement.blur()"); pg.keyboard.press("Delete"); settle(pg); assert not u.errs(), u.errs()

def flow_sketch(u):
    """草圖矩形＋圓＋尺寸→擠出→面上草圖切除"""
    pg = u.pg; u.tool("草圖"); pg.click("#hint button:has-text('上視')"); pg.wait_for_selector("#sk-bar"); pg.wait_for_timeout(300)
    pg.click("#sk-bar .t:has-text('矩形')"); u.sk(-20, -10); u.sk(20, 10); pg.wait_for_timeout(200)
    assert "輪廓封閉" in pg.inner_text("#sk-info"), pg.inner_text("#sk-info")
    pg.click("#sk-bar .t:has-text('尺寸')"); u.sk(5, -10); pg.wait_for_selector("#sk-edit"); pg.keyboard.type("50"); pg.keyboard.press("Enter"); pg.wait_for_timeout(300)
    P = pg.evaluate("EasyCAD.sk.sk"); L = next(c for c in P["constraints"] if c["type"] == "length"); e = next(x for x in P["entities"] if x["id"] == L["refs"][0]); a, b = (P["points"][q] for q in e["p"]); assert near(math.dist(a, b), 50), P
    pg.click("#sk-bar .t:has-text('圓')"); x, y = ((P["points"][e["p"][0]][i] + P["points"][e["p"][1]][i]) / 2 for i in (0, 1)); u.sk(0, 0); u.sk(4, 0); pg.wait_for_timeout(200); u.shot("sketch")
    pg.click("#sk-bar button:has-text('完成草圖')"); settle(pg); pg.click(".toast button:has-text('擠出')"); v = u.vol(); assert near(v, (50 * 20 - math.pi * 16) * 10), v; u.fit()
    u.world(15, 5, 10); u.tool("草圖"); pg.wait_for_selector("#sk-bar"); pg.wait_for_timeout(300); assert pg.evaluate("EasyCAD.sk.refs.length") >= 5
    pg.click("#sk-bar .t:has-text('圓')"); u.sk(12, 0); u.sk(15, 0); pg.wait_for_timeout(200); pg.keyboard.press("Enter"); settle(pg); pg.keyboard.press("e"); settle(pg)
    u.choose("運算", "cut"); v2 = u.vol(); assert near(v - v2, math.pi * 9 * 10), (v, v2, u.errs()); u.choose("範圍", "through"); assert near(u.vol(), v2); u.shot("sketchcut")
    pg.dblclick(".row .nm:text-is('擠出 2')"); pg.keyboard.type("切孔"); pg.keyboard.press("Enter"); assert pg.locator(".row:has-text('切孔')").count() == 1

def flow_sketch_tools(u):
    """各草圖工具與約束"""
    pg = u.pg; u.tool("草圖"); pg.click("#hint button:has-text('前視')"); pg.wait_for_selector("#sk-bar"); pg.wait_for_timeout(300)
    pg.keyboard.press("l"); [u.sk(*p) for p in ((-20, -10), (10, -10), (18, 6), (-20, 12), (-20, -10))]; pg.wait_for_timeout(250); K = "EasyCAD.sk"
    assert pg.evaluate(K + ".sk.entities.length") == 4 and pg.evaluate(K + ".open_().length") == 0
    pg.keyboard.press("v"); u.sk(-5, -10); u.sk(0, 9.05); pg.click("#sk-bar button[aria-label='平行']"); pg.wait_for_timeout(300); assert pg.evaluate(K + ".info.ok"), pg.evaluate(K + ".info")
    pg.click("#sk-bar button[title^='草圖圓角']"); p = pg.evaluate("(()=>{const s=EasyCAD.sk.sk;return s.points[s.entities[0].p[1]]})()"); u.sk(*p); pg.wait_for_timeout(300); assert pg.evaluate(K + ".sk.entities.some(e=>e.type==='arc')")
    assert pg.evaluate(K + ".info.ok") and pg.evaluate(K + ".open_().length") == 0
    pg.click("#sk-bar button[title^='長圓孔']"); u.sk(-12, 0); u.sk(-4, 0); u.sk(-4, 2); pg.wait_for_timeout(300); assert pg.evaluate(K + ".info.ok"), pg.evaluate(K + ".info"); n = pg.evaluate(K + ".sk.entities.length")
    pg.click("#sk-bar button[title='正多邊形']"); u.sk(5, 0); u.sk(8, 0); pg.wait_for_timeout(300); i = pg.evaluate(K + ".info"); assert i["ok"] and pg.evaluate(K + ".sk.entities.length") == n + 7; u.shot("sktools")
    pg.keyboard.press("v"); p = pg.evaluate("(()=>{const s=EasyCAD.sk;const e=s.sk.entities.at(-1);return s.sk.points[e.p[0]]})()"); q = pg.evaluate("p=>{const k=EasyCAD.sk,s=k.s(p),r=k.cv.getBoundingClientRect();return [r.left+s[0],r.top+s[1]]}", p)
    pg.mouse.move(*q); pg.mouse.down(); pg.mouse.move(q[0] + 20, q[1] + 15, steps=6); pg.mouse.up(); pg.wait_for_timeout(300); assert pg.evaluate(K + ".info.ok")
    pg.keyboard.press("Control+z"); pg.wait_for_timeout(200); pg.keyboard.press("Enter"); settle(pg); pg.keyboard.press("e"); v = u.vol(); assert not u.errs() and v > 3000, (v, u.errs())
    # 旋轉：另一個草圖自動接續
    pg.evaluate("EasyCAD.load({name:'x',nodes:[]})"); settle(pg); u.tool("旋轉"); pg.click("#hint button:has-text('前視')"); pg.wait_for_selector("#sk-bar"); pg.wait_for_timeout(200); pg.keyboard.press("r"); u.sk(10, 0); u.sk(15, 8); pg.wait_for_timeout(200); pg.keyboard.press("Enter"); assert near(u.vol(), math.pi * (225 - 100) * 8), (u.vol(), u.errs())

def flow_library(u):
    """搜尋零件、改規格、加入、貼附、陣列、群組、布林"""
    pg = u.pg; u.tool("方塊"); settle(pg); u.fit(); pg.keyboard.press("p"); pg.wait_for_selector(".dlg.lib .card"); pg.wait_for_timeout(800); assert pg.locator(".card").count() == 103; u.shot("library")
    pg.fill(".search input", "ISO 4762"); assert pg.locator(".card").count() == 1; pg.click(".card"); pg.select_option(".lib select >> nth=0", "M6"); pg.wait_for_timeout(900); assert "10" in pg.inner_text(".pv span"); pg.click(".lib footer button"); settle(pg)
    assert pg.locator(".row").count() == 2; pg.keyboard.press("Escape"); pg.evaluate("document.activeElement.blur()")
    pg.click(".row:has-text('內六角')"); u.tool("貼附"); settle(pg); u.world(12, 9, 20); settle(pg); pos = pg.evaluate("EasyCAD.S.doc.nodes[1].pos"); assert near(pos[2], 20) and near(pos[0], 0), pos
    u.tool("陣列"); settle(pg); assert not u.errs(); pg.keyboard.press("Control+a"); settle(pg); u.shot("multi"); pg.click("#props button:has-text('群組')"); settle(pg); assert pg.evaluate("[EasyCAD.vp.items.length, EasyCAD.S.doc.nodes.at(-1).in.length]") == [2, 2]
    pg.click(".row:has-text('方塊')"); settle(pg); assert pg.evaluate("EasyCAD.vp.items.some(i=>i.ghost)"); u.shot("ghost")
    pg.evaluate("EasyCAD.load({name:'x',nodes:[]})"); settle(pg); u.tool("方塊"); settle(pg); pg.keyboard.press("Escape"); u.tool("圓柱"); settle(pg); assert pg.evaluate("EasyCAD.S.doc.nodes[1].pos[2]") == 0
    pg.evaluate("document.activeElement.blur()"); pg.click(".row:has-text('方塊')"); pg.click(".row:has-text('圓柱')", modifiers=["Control"]); u.tool("差集"); assert near(u.vol(), 24000 - math.pi * 100 * 20), u.vol(); u.shot("cut")
    pg.evaluate("document.activeElement.blur()"); pg.keyboard.press("Control+d"); settle(pg); assert pg.evaluate("EasyCAD.S.doc.nodes.length") == 6 and not u.errs()

def flow_files(u):
    """儲存、重開、匯出全部格式、匯入、量測、剖面、主題"""
    pg = u.pg; pg.goto(pg.url.split("?")[0] + "?example=1-步進馬達支架"); pg.wait_for_function("window.EasyCAD?.vp.items.length>0"); v = u.vol(); pg.keyboard.press("Control+s"); pg.fill(".dlg input", "測試/專案"); pg.keyboard.press("Enter"); pg.wait_for_selector(".toast.ok"); assert not pg.evaluate("EasyCAD.S.dirty")
    pg.click("#btn-home"); pg.wait_for_selector(".rc"); u.shot("start"); pg.click(".rc button"); pg.wait_for_selector(".modal", state="detached"); assert near(u.vol(), v)
    sizes = {}
    for f, name in (("3mf", "3MF"), ("blend", "Blender .blend"), ("step", "STEP"), ("stl", "STL"), ("glb", "glTF .glb"), ("obj", "OBJ")):
        pg.click("#right-actions .pri"); pg.click(f".fmt:has(b:text-is('{name}'))")
        if f == "blend": u.shot("export")
        if f == "stl": pg.select_option(".dlg select", "draft")
        with pg.expect_download(timeout=40000) as d: pg.click(".dlg footer .pri")
        sizes[f] = Path(d.value.path()).stat().st_size; assert d.value.suggested_filename.endswith("." + f); pg.wait_for_selector(".modal", state="detached")
        if f in ("step", "stl"): d.value.save_as(DATA / f"i.{f}")
    assert all(s > 5000 for s in sizes.values()), sizes; print("   sizes", sizes)
    pg.evaluate("EasyCAD.load({name:'x',nodes:[]})"); pg.set_input_files("#file-import", str(DATA / "i.step")); pg.wait_for_selector(".row:has-text('i')", timeout=30000); assert near(u.vol(), v, .01), (u.vol(), v)
    u.fit(); pg.keyboard.press("m"); pg.wait_for_timeout(100); u.world(0, -5, 55); pg.wait_for_timeout(200); assert "面積" in pg.inner_text("#hint"), pg.inner_text("#hint"); u.world(29, 20, 5); pg.wait_for_timeout(500); t = pg.inner_text("#hint"); u.shot("measure"); assert "距離" in t, t; pg.keyboard.press("Escape")
    u.tool("剖面"); pg.wait_for_timeout(300); u.shot("section"); u.tool("剖面"); pg.click("button[aria-label='切換明暗主題']"); pg.wait_for_timeout(300); u.shot("light"); pg.click("button[aria-label='線框']"); pg.wait_for_timeout(200); u.shot("wire")

def flow_gizmo(u):
    """拖移操控軸"""
    pg = u.pg; u.tool("方塊"); settle(pg); u.fit(); pg.evaluate("document.activeElement.blur()"); pg.keyboard.press("g"); settle(pg); u.shot("gizmo"); r = pg.evaluate("(()=>{const V=EasyCAD.vp.proxy.position.constructor,r=document.querySelector('#view canvas').getBoundingClientRect(),f=p=>{const v=new V(...p).project(EasyCAD.vp.cam);return [r.left+(v.x+1)/2*r.width,r.top+(1-v.y)/2*r.height]};const L=EasyCAD.vp.pxSize()*90;return [f([0,0,L]),f([0,0,L*2])]})()")
    a, b = r; pg.mouse.move(*a); pg.wait_for_timeout(100); pg.mouse.down(); pg.mouse.move((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, steps=4); pg.mouse.move(*b, steps=4); pg.mouse.up(); settle(pg); p = pg.evaluate("EasyCAD.S.doc.nodes[0].pos"); assert p[2] > 5 and p[0] == 0 and p[1] == 0, p
    pg.click("button[title='右視圖']"); pg.wait_for_timeout(500); d = pg.evaluate("EasyCAD.vp.cam.position.toArray()"); assert d[0] > 50 and abs(d[1]) < 1, d; pg.click("button[aria-label='透視／正交']"); pg.wait_for_timeout(300); u.shot("ortho")


def flow_motion(u):
    """範例播放、暫停、拖曳角度、關閉歸位；自行設定旋轉"""
    pg = u.pg; pg.goto(pg.url.split("?")[0] + "?example=2-行星齒輪減速機"); pg.wait_for_function("window.EasyCAD?.vp.items.length>7"); settle(pg)
    M = "(()=>EasyCAD.vp.items.map(x=>[...x.g.matrix.elements]))()"; rest = pg.evaluate(M); assert pg.is_visible("#motion-box") and not pg.evaluate("EasyCAD.S.dirty")
    pg.click("#motion-box button:has-text('播放')"); pg.wait_for_timeout(900); a = pg.evaluate(M); pg.click("#motion-box button:has-text('暫停')"); t = pg.evaluate("EasyCAD.mo.t"); assert .05 < t < 1.5, t
    ids = pg.evaluate("EasyCAD.vp.items.map(x=>x.id)"); mov = pg.evaluate("Object.keys(EasyCAD.mo.map)"); assert len(mov) == 3
    for i, r, q in zip(ids, rest, a): assert (r != q) == (i in mov), i
    pg.click(".row:has-text('行星架')"); settle(pg); pg.wait_for_timeout(200); assert pg.evaluate("(()=>{const h=EasyCAD.vp.hi.children[0].matrixWorld.elements,x=EasyCAD.vp.items.find(x=>x.id===EasyCAD.S.sel[0].id).g.matrixWorld.elements;return x.every((v,i)=>Math.abs(v-h[i])<1e-6)})()"), "highlight"
    assert pg.input_value("#mo-ratio") == "1/減速比"; u.shot("motion"); pg.evaluate("document.activeElement.blur()"); pg.keyboard.press("Space"); pg.wait_for_timeout(300); assert pg.evaluate("EasyCAD.mo.playing && EasyCAD.mo.t") > t
    pg.click("#motion-box button[aria-label^='關閉']"); assert pg.evaluate(M) == rest and not pg.is_visible("#motion-box")
    pg.evaluate("EasyCAD.load({name:'x',nodes:[]})"); settle(pg); u.tool("方塊"); settle(pg); pg.click("button[aria-label^='播放運動']"); assert "還沒有" in pg.inner_text("#toasts")
    pg.select_option("#mo-kind", "rotate"); settle(pg); pg.fill("#mo-ratio", "-2"); settle(pg); pg.click("#props button:has-text('播放')"); pg.wait_for_timeout(500); assert pg.evaluate("EasyCAD.mo.playing && EasyCAD.vp.items[0].g.matrix.elements[1]") < -.05
    pg.fill("#mo-ratio", "沒有"); settle(pg); assert "運動設定" in pg.inner_text("#props"); pg.fill("#mo-ratio", "1"); settle(pg)
    u.tool("圓角"); settle(pg); assert pg.evaluate("[!!EasyCAD.S.doc.nodes[0].motion, !!EasyCAD.S.doc.nodes[1].motion]") == [False, True]
    pg.keyboard.press("Escape"); pg.evaluate("EasyCAD.select([{id:EasyCAD.S.doc.nodes[1].id}])"); settle(pg); pg.evaluate("document.activeElement.blur()"); pg.keyboard.press("Delete"); settle(pg); assert pg.evaluate("EasyCAD.S.doc.nodes[0].motion.kind") == "rotate"


bad = 0
for name, fn in list(globals().items()):
    if not name.startswith("flow_") or (args and not any(a == name[5:] for a in args)): continue
    t = time.time()
    with app() as (pg, url, DATA):
        try:
            pg.set_default_timeout(12000); pg.goto(url + "?blank"); pg.wait_for_function("window.EasyCAD"); pg.wait_for_timeout(400); fn(U(pg)); assert not pg.errors, pg.errors; print("ok  ", name, round(time.time() - t, 1))
        except Exception:
            bad += 1; print("FAIL", name); traceback.print_exc(limit=-3)
            if shots: pg.screenshot(path=str(shots / f"FAIL-{name}.png"))
            print("   page errors:", pg.errors[:4], "toasts:", pg.locator(".toast").all_inner_texts(), "node errors:", U(pg).errs())
sys.exit(bad)
