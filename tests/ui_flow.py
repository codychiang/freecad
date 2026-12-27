"""介面端對端測試（需要 Chrome 與 playwright）。用法：ui_flow.py [流程名...] [--shots 資料夾]"""
import json, math, re, sys, time, traceback
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from _browser import app, settle
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

args = sys.argv[1:]
shots = Path(args.pop(args.index("--shots") + 1)) if "--shots" in args else None
if "--shots" in args: args.remove("--shots")
near = lambda a, b, t=1e-3: abs(a - b) <= t * max(1, abs(b))


class U:
    def __init__(self, pg): self.pg = pg
    def shot(self, n):
        if shots: self.pg.screenshot(path=str(shots / f"{n}.png"))
    def tool(self, t):  # 視窗窄時工具收在右側小箭頭的選單裡
        q = f"#ribbon .tool:has-text('{t}')"; self.pg.wait_for_timeout(50)
        if self.pg.locator(q).first.is_visible() or self.pg.locator("#tool-more").is_hidden(): self.pg.click(q)
        else: self.pg.click("#tool-more"); self.pg.click(f".menu button:has-text('{t}')")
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
    pg.click("#var-tools button[aria-label='新增變數']"); pg.keyboard.type("寬"); pg.keyboard.press("Tab"); pg.locator("#vars .var input").nth(1).fill("20*2"); settle(pg)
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
    from easycad import library
    pg = u.pg; u.tool("方塊"); settle(pg); u.fit(); pg.keyboard.press("p"); pg.wait_for_selector(".dlg.lib .card"); pg.wait_for_timeout(800); assert pg.locator(".card").count() == len(library.PARTS); u.shot("library")
    pg.fill(".search input", "ISO 4762"); assert pg.locator(".card").count() == 1; pg.click(".card"); pg.select_option(".lib select >> nth=0", "M6"); pg.wait_for_timeout(900); assert "10" in pg.inner_text(".pv span"); pg.click(".lib footer button"); settle(pg)
    assert pg.locator(".row").count() == 2; pg.keyboard.press("Escape"); pg.evaluate("document.activeElement.blur()")
    pg.click(".row:has-text('內六角')"); u.tool("貼附"); settle(pg); u.world(12, 9, 20); settle(pg); pos = pg.evaluate("EasyCAD.S.doc.nodes[1].pos"); assert near(pos[2], 40) and near(pos[0], 0), pos  # 方塊沒有孔：M6×20 整支留在面外
    u.tool("陣列"); settle(pg); assert not u.errs(); pg.keyboard.press("Control+a"); settle(pg); u.shot("multi"); pg.click("#props button:has-text('群組')"); settle(pg); assert pg.evaluate("[EasyCAD.vp.items.length, EasyCAD.S.doc.nodes.at(-1).in.length]") == [2, 2]
    pg.click(".row:has-text('方塊')"); settle(pg); assert pg.evaluate("EasyCAD.vp.items.some(i=>i.ghost)"); u.shot("ghost")
    pg.evaluate("EasyCAD.load({name:'x',nodes:[]})"); settle(pg); u.tool("方塊"); settle(pg); pg.keyboard.press("Escape"); u.tool("圓柱"); settle(pg); assert pg.evaluate("EasyCAD.S.doc.nodes[1].pos[2]") == 0; pg.locator(".toast button:text-is('改放原位')").last.click(); settle(pg)
    pg.evaluate("document.activeElement.blur()"); pg.click(".row:has-text('方塊')"); pg.click(".row:has-text('圓柱')", modifiers=["Control"]); u.tool("差集"); assert near(u.vol(), 24000 - math.pi * 100 * 20), u.vol(); u.shot("cut")
    pg.evaluate("document.activeElement.blur()"); pg.keyboard.press("Control+d"); settle(pg); assert pg.evaluate("EasyCAD.S.doc.nodes.length") == 6 and not u.errs()

def flow_files(u):
    """儲存、重開、匯出全部格式、匯入、量測、剖面、主題"""
    pg = u.pg; pg.goto(pg.url.split("?")[0] + "?example=1-步進馬達支架"); pg.wait_for_function("window.EasyCAD?.vp.items.length>0"); v = u.vol(); pg.keyboard.press("Control+s"); pg.fill(".dlg input", "測試/專案"); pg.keyboard.press("Enter"); pg.wait_for_selector(".toast.ok"); assert not pg.evaluate("EasyCAD.S.dirty")
    pg.click("#btn-home"); pg.wait_for_selector(".rc"); u.shot("start"); pg.click(".rc:has-text('測試') button"); pg.wait_for_selector(".modal", state="detached"); assert near(u.vol(), v)
    sizes = {}
    for f, name in (("3mf", "3MF"), ("blend", "Blender .blend"), ("step", "STEP"), ("stl", "STL"), ("glb", "glTF .glb"), ("obj", "OBJ")):
        pg.click("#right-actions .pri"); pg.click(f".fmt:has(b:text-is('{name}'))")
        if f == "blend": u.shot("export")
        if f == "stl": pg.select_option(".dlg .fld:has(label:text-is('網格精度')) select", "draft")
        with pg.expect_download(timeout=40000) as d: pg.click(".dlg footer .pri")
        sizes[f] = Path(d.value.path()).stat().st_size; assert d.value.suggested_filename.endswith("." + f); pg.wait_for_selector(".modal", state="detached")
        if f in ("step", "stl"): d.value.save_as(DATA / f"i.{f}")
    assert all(s > 5000 for s in sizes.values()), sizes; print("   sizes", sizes)
    pg.evaluate("EasyCAD.load({name:'x',nodes:[]})"); pg.set_input_files("#file-import", str(DATA / "i.step")); pg.wait_for_selector(".row:has-text('i')", timeout=30000); assert near(u.vol(), v, .01), (u.vol(), v)
    u.fit(); pg.keyboard.press("m"); pg.wait_for_timeout(100); u.world(0, -5, 55); pg.wait_for_timeout(200); assert "面積" in pg.inner_text("#hint"), pg.inner_text("#hint"); u.world(29, 20, 5); pg.wait_for_timeout(500); t = pg.inner_text("#hint"); u.shot("measure"); assert "距離" in t, t; pg.keyboard.press("Escape")
    u.tool("剖面"); pg.wait_for_timeout(300); u.shot("section"); u.tool("剖面"); pg.click("button[aria-label='切換明暗主題']"); pg.wait_for_timeout(300); u.shot("light"); pg.click("button[aria-label='線框']"); pg.wait_for_timeout(200); u.shot("wire")

def flow_gizmo(u):
    """拖移操控軸、G 直接拖拉"""
    pg = u.pg; u.tool("方塊"); settle(pg); u.fit(); pg.evaluate("document.activeElement.blur()"); pg.click("#viewbar button[aria-label='移動（G）']"); settle(pg); u.shot("gizmo"); r = pg.evaluate("(()=>{const V=EasyCAD.vp.proxy.position.constructor,r=document.querySelector('#view canvas').getBoundingClientRect(),f=p=>{const v=new V(...p).project(EasyCAD.vp.cam);return [r.left+(v.x+1)/2*r.width,r.top+(1-v.y)/2*r.height]};const L=EasyCAD.vp.pxSize()*90;return [f([0,0,L]),f([0,0,L*2])]})()")
    a, b = r; pg.mouse.move(*a); pg.wait_for_timeout(100); pg.mouse.down(); pg.mouse.move((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, steps=4); pg.mouse.move(*b, steps=4); pg.mouse.up(); settle(pg); p = pg.evaluate("EasyCAD.S.doc.nodes[0].pos"); assert p[2] > 5 and p[0] == 0 and p[1] == 0, p
    pg.evaluate("document.activeElement.blur()"); pg.mouse.move(700, 400); pg.keyboard.press("g"); pg.keyboard.press("x"); pg.keyboard.type("12.5"); pg.keyboard.press("Enter"); settle(pg); q = pg.evaluate("EasyCAD.S.doc.nodes[0].pos"); assert near(q[0], 12.5) and q[1:] == p[1:], q
    pg.click("button[title^='右視圖']"); pg.wait_for_timeout(500); d = pg.evaluate("EasyCAD.vp.cam.position.toArray()"); assert d[0] > 50 and abs(d[1]) < 1, d; pg.click("button[aria-label='透視／正交']"); pg.wait_for_timeout(300); u.shot("ortho")


def flow_roll(u):
    """視角方塊：點面正對再轉 90°、箭頭、外圈、快捷鍵；拖曳方向與點選仍正確"""
    pg = u.pg; J = pg.evaluate; u.tool("方塊"); settle(pg); pg.keyboard.press("Escape"); u.fit(); D = 180 / math.pi
    deg = lambda: round(J("EasyCAD.vp.roll") * D, 3); wait = lambda: pg.wait_for_timeout(450); doc = J("JSON.stringify(EasyCAD.S.doc)"); can = J("EasyCAD.S.dirty")
    P = "p=>{const v=new EasyCAD.vp.proxy.position.constructor(...p).project(EasyCAD.vp.cam),r=document.querySelector('#view canvas').getBoundingClientRect();return [r.left+(v.x+1)/2*r.width,r.top+(1-v.y)/2*r.height]}"
    ups = {"前": (0, 0, 1), "後": (0, 0, 1), "右": (0, 0, 1), "左": (0, 0, 1), "上": (0, 1, 0), "下": (0, -1, 0)}
    def up(v): c = J("EasyCAD.vp.orbit.target.toArray()"); a = J(P, c); b = J(P, [c[i] + v[i] * 5 for i in range(3)]); return round(math.atan2(b[0] - a[0], a[1] - b[1]) * D) % 360
    face = lambda n: J("n=>[...document.querySelectorAll('#cube button')].find(b=>b.textContent===n).click()", n)
    for n, v in ups.items():
        face(n); wait(); assert up(v) == 0, (n, up(v))
        for k in (90, 180, 270, 0): face(n); wait(); assert up(v) == k, (n, k, up(v))
    face("下"); wait(); u.shot("roll-face"); pg.locator("#cube button:text-is('下')").click(); wait(); assert deg() == 180
    for _ in range(2): face("下")
    wait(); assert deg() == 0; face("上"); face("上"); wait(); assert deg() == 90 and up((0, 1, 0)) == 90  # 還在轉動時連點
    J("EasyCAD.vp.spin(.4,0)"); face("上"); wait(); assert up((0, 1, 0)) == 0
    pg.click("#cube-wrap .rr"); wait(); assert deg() == 90; pg.click("#cube-wrap .rl"); pg.click("#cube-wrap .rl"); wait(); assert deg() == -90 and pg.inner_text("#roll-deg") == "-90°"; pg.click("#roll-deg"); wait(); assert deg() == 0 and not pg.is_visible("#roll-deg")
    J("document.activeElement.blur()"); pg.keyboard.press("]"); wait(); assert deg() == 15; pg.keyboard.press("Shift+BracketLeft"); wait(); assert deg() == -75, deg()
    b = pg.locator("#cube-wrap").bounding_box(); cx, cy = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2; at = lambda a: (cx + 52 * math.sin(a / D), cy - 52 * math.cos(a / D))
    def ring(a, z, shift=False):
        J("EasyCAD.vp.setRoll(0,true)"); pg.mouse.move(*at(a)); pg.mouse.down()
        if shift: pg.keyboard.down("Shift")
        for i in range(1, 9): pg.mouse.move(*at(a + (z - a) * i / 8))
        pg.mouse.up(); pg.keyboard.up("Shift"); return deg()
    assert abs(ring(20, 57) - 37) < .5 and up((0, 1, 0)) == 37; u.shot("roll-ring"); assert ring(20, 108) == 90 and ring(20, 61, True) == 45 and abs(ring(200, 60) + 140) < .5
    pg.keyboard.press("0"); wait(); assert deg() == 0
    J("EasyCAD.vp.setOrtho(false)"); u.fit(); J("EasyCAD.vp.setRoll(37*Math.PI/180,true)"); J("EasyCAD.vp.fit()"); wait(); assert deg() == 37; u.world(0, 0, 20); s = J("EasyCAD.S.sel"); assert s and abs(s[0]["sub"]["info"]["c"][2] - 20) < .01, s
    assert J("JSON.stringify(EasyCAD.S.doc)") == doc and J("EasyCAD.S.dirty") == can
    J("document.activeElement.blur()"); pg.keyboard.press("Escape"); u.world(0, 0, 20); a = J(P, [0, 0, 20]); z = J(P, [15, 0, 20]); pg.mouse.move(*a); pg.keyboard.press("g"); pg.keyboard.press("x"); pg.mouse.move(*z, steps=5); pg.mouse.click(*z); settle(pg); p = J("EasyCAD.S.doc.nodes[0].pos"); assert abs(p[0] - 15) < 1.5 and p[1] == 0, p; u.shot("roll-move")
    J("EasyCAD.load({name:'x',nodes:[{id:'a',type:'box',name:'板',p:{l:40,w:30,h:20},in:[],pos:[0,0,0],rot:[0,0,0]}]})"); settle(pg); wait(); assert deg() == 0


def flow_rolldrag(u):
    """平面旋轉後，轉視角、平移、滾輪仍照滑鼠方向"""
    pg = u.pg; J = pg.evaluate; u.tool("方塊"); settle(pg); pg.keyboard.press("Escape"); u.fit(); D = 180 / math.pi; deg = lambda: round(J("EasyCAD.vp.roll") * D, 3); wait = lambda: pg.wait_for_timeout(450)
    b = pg.locator("#cube-wrap").bounding_box(); cx, cy = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
    P = "p=>{const v=new EasyCAD.vp.proxy.position.constructor(...p).project(EasyCAD.vp.cam),r=document.querySelector('#view canvas').getBoundingClientRect();return [r.left+(v.x+1)/2*r.width,r.top+(1-v.y)/2*r.height]}"
    for ortho in (False, True):
        for a in (0, 37, 90, 180):
            for act in ("cube", "left", "right"):  # 目標前方的點要跟著滑鼠走
                pg.keyboard.press("0"); wait(); J("a=>{EasyCAD.vp.setOrtho(a[1]);EasyCAD.vp.setRoll(a[0]*Math.PI/180,true)}", [a, ortho]); pg.wait_for_timeout(60)
                q = J("(()=>{const v=EasyCAD.vp,t=v.orbit.target;return t.clone().add(v.cam.position.clone().sub(t).setLength(10)).toArray()})()"); s = J(P, q); o = (cx, cy) if act == "cube" else (J("innerWidth") * .3, 650)
                pg.mouse.move(*o); pg.mouse.down(button="right" if act == "right" else "left"); pg.mouse.move(o[0] + 12, o[1] + 6, steps=4); pg.mouse.up(button="right" if act == "right" else "left"); pg.wait_for_timeout(60); e = J(P, q); d = (e[0] - s[0], e[1] - s[1]); w = math.atan2(d[1], d[0]) * D
                assert math.hypot(*d) > .5 and (abs(w - 26.6) < (3 if act == "right" else 25)), (ortho, a, act, d, w)
            z = J(P, [20, -15, 20]); pg.mouse.move(*z); pg.mouse.wheel(0, -200); pg.wait_for_timeout(100); y = J(P, [20, -15, 20]); assert math.dist(z, y) < 6 and abs(deg() - a) < .01, (ortho, a, z, y)


PLATES = {"name": "x", "nodes": [{"id": i, "type": "box", "name": n, "p": {"l": l, "w": w, "h": h}, "in": [], "pos": p, "rot": [0, 0, 0]} for i, n, l, w, h, p in (("a", "底板", 60, 50, 20, [0, 0, 0]), ("b", "小塊", 20, 20, 10, [70, 0, 0]))]}


def flow_autoface(u):
    """接合自動選面：點兩下、換貼合面、只選兩件、黏合後貼緊；都不動視角"""
    pg = u.pg; J = pg.evaluate; pos = lambda: J("EasyCAD.S.doc.nodes[1].pos"); cam = lambda: J("[...EasyCAD.vp.cam.matrixWorld.elements,...EasyCAD.vp.orbit.target.toArray()].map(v=>+v.toFixed(6))"); blur = lambda: J("document.activeElement.blur()")
    def fresh(): J("()=>localStorage.removeItem('autoFace')"); J("d=>EasyCAD.load(d)", PLATES); settle(pg); u.fit(); return cam()
    bar = lambda t: pg.locator(f"#hint .sides button:text-is('{t}')")
    c = fresh(); pg.keyboard.press("j"); u.world(70, 0, 10); assert "會移過去" in pg.inner_text("#hint"); u.shot("af-pick"); u.world(8, -10, 20); bar("自動").wait_for(); settle(pg); assert pos()[2] == 20 and cam() == c, pos(); u.shot("af-done")
    bar("右").hover(); pg.wait_for_timeout(80); assert J("!!EasyCAD.vp.hovered && !EasyCAD.vp.hovered.material.depthTest"); bar("右").click(); pg.wait_for_function("EasyCAD.S.doc.nodes[1].pos[2]===30"); settle(pg); u.shot("af-side")
    bar("點到的面").click(); pg.wait_for_function("Math.abs(EasyCAD.S.doc.nodes[1].rot[0])===180||Math.abs(EasyCAD.S.doc.nodes[1].rot[1])===180"); bar("自動").click(); pg.wait_for_function("EasyCAD.S.doc.nodes[1].pos[2]===20&&!EasyCAD.S.doc.nodes[1].rot.some(v=>v)"); settle(pg); assert len(J("EasyCAD.S.doc.joints")) == 1 and cam() == c
    pg.click("#hint button:text-is('完成')"); blur(); pg.keyboard.press("Control+z"); settle(pg); assert pos() == [70, 0, 0] and not J("EasyCAD.S.doc.joints?.length"), pos()
    c = fresh(); J("EasyCAD.select([{id:'b'},{id:'a'}])"); pg.keyboard.press("j"); pg.wait_for_function("EasyCAD.S.doc.nodes[1].pos[0]===40"); assert pos() == [40, 0, 0] and cam() == c
    c = fresh(); J("EasyCAD.select([{id:'b'},{id:'a'}])"); u.tool("黏合"); pg.click(".toast button:has-text('貼緊')"); pg.wait_for_function("EasyCAD.S.doc.nodes[1].pos[0]===40"); settle(pg); assert J("EasyCAD.S.doc.nodes[0].pos") == [0, 0, 0] and J("EasyCAD.S.doc.nodes[0].glue===EasyCAD.S.doc.nodes[1].glue")
    fresh(); J("EasyCAD.select([])"); pg.keyboard.press("j"); pg.uncheck("#hint label:has-text('自動選面') input"); u.world(70, 0, 10); u.world(0, -10, 20); bar("自動").wait_for(); settle(pg); assert 180 in [abs(v) for v in J("EasyCAD.S.doc.nodes[1].rot")], J("EasyCAD.S.doc.nodes[1].rot")
    pg.click("#hint button:text-is('再接一組')"); assert not pg.is_checked("#hint label:has-text('自動選面') input"); pg.check("#hint label:has-text('自動選面') input"); pg.keyboard.press("Escape")


def flow_hold(u):
    """按住按鈕拖曳移動／旋轉，接合點選途中也可以；窄視窗的提示列不擠成直條"""
    pg = u.pg; J = pg.evaluate; n = lambda: J("[EasyCAD.S.doc.nodes[1].pos,EasyCAD.S.doc.nodes[1].rot]")
    def drag(sel, pre="EasyCAD.select([{id:'b'}])"):
        J("d=>EasyCAD.load(d)", PLATES); settle(pg); u.fit(); J(pre); settle(pg); b = pg.locator(sel).first; b.scroll_into_view_if_needed(); b = b.bounding_box(); x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
        pg.mouse.move(x, y); pg.mouse.down(); pg.mouse.move(x + 25, y + 25, steps=4); assert "放開完成" in pg.inner_text("#hint"), sel; pg.mouse.move(x + 60, y + 90, steps=4); pg.mouse.up(); settle(pg); assert not J("EasyCAD.grab.on"); return n()
    for w, h in ((1500, 900), (900, 650)):
        pg.set_viewport_size({"width": w, "height": h}); J("d=>EasyCAD.load(d)", PLATES); settle(pg)
        for s in ("#viewbar button[aria-label='移動（G）']", "#props button:has-text('拖移')", *(["#sel-chip button:has-text('移動')"] if J("(EasyCAD.select([{id:'b'}]),!![...document.querySelectorAll('#sel-chip button')].find(b=>b.textContent.includes('移動')))") else [])): assert drag(s)[0] != [70, 0, 0], (w, s)
        assert drag("#viewbar button[aria-label='旋轉（R）']")[1] != [0, 0, 0]
        J("d=>EasyCAD.load(d)", {"name": "x", "nodes": [PLATES["nodes"][0], {"id": "b", "type": "part", "name": "內六角圓柱頭螺絲", "p": {"part": "shcs"}, "in": [], "pos": [70, 0, 0], "rot": [0, 0, 0]}]}); settle(pg); u.fit()
        for q in ("EasyCAD.select([{id:'b'}])", "EasyCAD.select([{id:'a'},{id:'b'}])", "(()=>{const x=EasyCAD.vp.items.find(x=>x.id==='b'),i=x.d.edges.findIndex(e=>e.t==='CIRCLE');EasyCAD.select([{id:'b',sub:{kind:'edge',i,h:x.h,m:x.m,info:x.d.edges[i]}}])})()"):
            J(q); pg.wait_for_timeout(150); r = J("(()=>{const c=document.querySelector('#sel-chip'),b=c.getBoundingClientRect(),s=document.querySelector('#stage').getBoundingClientRect(),v=document.querySelector('#viewbar').getBoundingClientRect(),k=[...c.children].map(e=>e.getBoundingClientRect());return [b.height,k.reduce((a,x)=>a+x.height+8,14),b.left>=s.left&&b.right<=s.right&&b.bottom<=v.top]})()"); assert 0 < r[0] <= r[1] and r[0] < 190 and r[2], (w, q[:40], r)  # 卡片不可撐開
        u.shot(f"chip{w}")
        J("d=>EasyCAD.load(d)", PLATES); settle(pg); u.fit(); J("EasyCAD.select([])"); J("document.activeElement.blur()"); pg.keyboard.press("j"); u.world(70, 0, 10); assert "2/2" in pg.inner_text("#hint"); u.shot(f"hint{w}")
        r = J("(()=>{const r=q=>document.querySelector(q).getBoundingClientRect(),h=r('#hint'),s=r('#stage'),t=r('#hint>span'),k=[...document.querySelectorAll('#hint>*')].every(e=>{const b=e.getBoundingClientRect();return b.left>=h.left&&b.right<=h.right&&b.bottom<=h.bottom});return [h.left>=s.left&&h.right<=s.right&&k,t.width,h.height]})()"); assert r[0] and r[1] > 150 and r[2] < 130, (w, r)
        b = pg.locator("#viewbar button[aria-label='移動（G）']").bounding_box(); x, y = b["x"] + 10, b["y"] + 10; pg.mouse.move(x, y); pg.mouse.down(); pg.mouse.move(x + 50, y - 60, steps=5); assert "放開完成" in pg.inner_text("#hint"); pg.mouse.up(); settle(pg); assert n()[0] != [70, 0, 0]
        J("d=>EasyCAD.load(d)", PLATES); settle(pg); J("EasyCAD.select([{id:'b'},{id:'a'}])"); J("document.activeElement.blur()"); pg.keyboard.press("j"); pg.locator("#hint .sides").wait_for(); settle(pg); u.shot(f"sides{w}")
        assert J("(()=>{const h=document.querySelector('#hint').getBoundingClientRect(),s=document.querySelector('#stage').getBoundingClientRect(),c=document.querySelector('#cube-wrap').getBoundingClientRect();return h.left>=s.left&&h.right<=s.right&&(h.right<=c.left||h.top>=c.bottom)})()"), w


THREE = {"name": "x", "nodes": [{"id": i, "type": "box", "name": n, "p": {"l": l, "w": w, "h": h}, "in": [], "pos": p, "rot": [0, 0, 0], **k} for i, n, l, w, h, p, k in (("a", "底板", 60, 50, 20, [0, 0, 0], {}), ("b", "小塊", 20, 20, 10, [70, 0, 0], {"glue": "g"}), ("c", "方塊", 20, 20, 10, [110, 0, 0], {"glue": "g"}))]}
AT = "p=>{const v=new EasyCAD.vp.proxy.position.constructor(...p).project(EasyCAD.vp.cam),r=document.querySelector('#view canvas').getBoundingClientRect();return [r.left+(v.x+1)/2*r.width,r.top+(1-v.y)/2*r.height]}"


def flow_boxsel(u):
    """圈選：碰到就選、被擋住的也選、沒碰到實體的不選；Shift＋拖曳與圈選模式；一起移動"""
    pg = u.pg; J = pg.evaluate; sel = lambda: sorted(J("[...new Set(EasyCAD.S.sel.map(s=>s.id))]")); cam = lambda: J("[...EasyCAD.vp.cam.matrixWorld.elements].map(v=>+v.toFixed(5))"); at = lambda *p: J(AT, list(p))
    def fresh(d=THREE): J("()=>localStorage.removeItem('soloMove')"); J("d=>EasyCAD.load(d)", d); settle(pg); u.fit(); J("EasyCAD.select([])")
    def drag(p, q, shift=True, ctrl=False, shot=None):
        ks = [k for k, v in (("Shift", shift), ("Control", ctrl)) if v]; [pg.keyboard.down(k) for k in ks]; pg.mouse.move(*p); pg.mouse.down(); pg.mouse.move((p[0] + q[0]) / 2, (p[1] + q[1]) / 2); pg.mouse.move(*q); pg.wait_for_timeout(80)
        if shot: u.shot(shot)
        pg.mouse.up(); [pg.keyboard.up(k) for k in ks]; pg.wait_for_timeout(60)
    fresh(); c = cam(); b, d = at(70, 0, 10), at(110, 0, 10); drag((b[0] - 5, b[1] - 5), (d[0] + 5, d[1] + 5), shot="boxsel"); assert sel() == ["b", "c"] and cam() == c, sel()  # 只框到中間一小塊
    drag((b[0] - 4, b[1] - 4), (b[0] + 4, b[1] + 4)); assert sel() == ["b"]; drag((d[0] - 4, d[1] - 4), (d[0] + 4, d[1] + 4), ctrl=True); assert sel() == ["b", "c"]
    p = at(140, -60, 0); drag(p, (p[0] + 40, p[1] + 30)); assert sel() == []  # 空白處
    fresh({"name": "x", "nodes": [{**THREE["nodes"][0], "pos": [0, 0, 0]}, {"id": "o", "type": "torus", "name": "環", "p": {"d": 60, "t": 6}, "in": [], "pos": [120, 0, 0], "rot": [0, 0, 0]}, {"id": "u", "type": "box", "name": "下", "p": {"l": 8, "w": 8, "h": 4}, "in": [], "pos": [0, 0, -30], "rot": [0, 0, 0]}]}); J("EasyCAD.vp.view([0,0,1])"); pg.wait_for_timeout(500)
    b = J("(()=>{const x=EasyCAD.vp.box(['o']);return [(x.min.x+x.max.x)/2,(x.min.y+x.max.y)/2]})()"); p = at(*b, 0); drag((p[0] - 6, p[1] - 6), (p[0] + 6, p[1] + 6)); assert sel() == [], "環的中空處"
    p = at(0, 0, -28); drag((p[0] - 6, p[1] - 6), (p[0] + 6, p[1] + 6)); assert sel() == ["a", "u"], sel()  # 被擋住的也選
    J("(()=>{const n=EasyCAD.S.doc.nodes[2];EasyCAD.commit(()=>{n.visible=false})})()"); settle(pg); p = at(0, 0, -28); drag((p[0] - 6, p[1] - 6), (p[0] + 6, p[1] + 6)); assert sel() == ["a"], sel()
    fresh(); pg.click("#viewbar button[aria-label^='圈選模式']"); c = cam(); b, d = at(70, 0, 10), at(110, 0, 10); drag((b[0] - 5, b[1] - 5), (d[0] + 5, d[1] + 5), shift=False); assert sel() == ["b", "c"] and cam() == c
    pg.mouse.click(*b); assert sel() == ["b"]; J("document.activeElement.blur()"); pg.keyboard.press("Escape"); assert not J("EasyCAD.vp.boxing"); drag((300, 700), (380, 640), shift=False); assert cam() != c
    # 圈選後一起移動，相對位置不變
    fresh(); b, d = at(70, 0, 10), at(110, 0, 10); drag((b[0] - 5, b[1] - 5), (d[0] + 5, d[1] + 5)); pg.mouse.move(700, 780); pg.keyboard.press("g"); pg.mouse.move(760, 800, steps=3); pg.keyboard.press("x"); [pg.keyboard.press(k) for k in "15"]; pg.keyboard.press("Enter"); settle(pg)
    assert J("EasyCAD.S.doc.nodes.map(n=>n.pos)") == [[0, 0, 0], [85, 0, 0], [125, 0, 0]], J("EasyCAD.S.doc.nodes.map(n=>n.pos)")
    J("document.activeElement.blur()"); pg.keyboard.press("r"); [pg.keyboard.press(k) for k in "90"]; pg.keyboard.press("Enter"); settle(pg); P = J("EasyCAD.S.doc.nodes.map(n=>n.pos)"); assert P[0] == [0, 0, 0] and near(P[1][0], 105) and near(P[2][0], 105) and near(abs(P[1][1]), 20) and near(P[1][1], -P[2][1]), P


def flow_axistips(u):
    """3D 座標軸：點箭頭走一格、按住連續、拖曳照舊；外側雙箭頭五格；一次復原、多選、轉視角跟著走"""
    pg = u.pg; J = pg.evaluate; pos = lambda i=1: J("i=>EasyCAD.S.doc.nodes[i].pos", i); tip = lambda t: pg.locator(f"#axis-tips button[aria-label='{t} 格']"); J("()=>['soloMove','nudge'].forEach(k=>localStorage.removeItem(k))"); J("EasyCAD.checks.adjust.setApart(false)"); blur = lambda: J("document.activeElement.blur()")
    away = lambda: (pg.mouse.move(700, 790), pg.wait_for_timeout(100)); mid = lambda t: (lambda b: (b["x"] + b["width"] / 2, b["y"] + b["height"] / 2))(tip(t).bounding_box())
    cone = lambda k, s=1: tuple(J("""([k,s])=>{const V=EasyCAD.vp,c=V.proxy.position,r=V.renderer.domElement.getBoundingClientRect(),q=c.clone().setComponent(k,c.getComponent(k)+s*V.pxSize(c)*86).project(V.cam);return [r.left+(q.x+1)/2*r.width,r.top+(1-q.y)/2*r.height]}""", [k, s]))
    J("d=>EasyCAD.load(d)", THREE); settle(pg); u.fit(); J("EasyCAD.select([{id:'b'}])"); assert not pg.is_visible("#axis-tips"); pg.click("#viewbar button[aria-label^='移動（G）']"); settle(pg); assert pg.locator("#axis-tips button:visible").count() == 6; away(); u.shot("axistips")
    o = J(AT, [70, 0, 0])
    for k, a in enumerate("XYZ"):  # 雙箭頭在該軸箭頭的外側
        p, q, m = cone(k), mid(f"{a} 軸加 5"), mid(f"{a} 軸減 5"); d = [p[0] - o[0], p[1] - o[1]]; f = lambda r: ((r[0] - o[0]) * d[0] + (r[1] - o[1]) * d[1]) / math.hypot(*d); assert f(q) > f(p) + 20 and f(m) < -f(p) - 15, (a, f(q), f(p), f(m))
    pg.mouse.move(*cone(0)); pg.wait_for_timeout(100); assert J("EasyCAD.vp.renderer.domElement.style.cursor") == "pointer"; u.shot("axiscone")
    for i in range(3): pg.mouse.down(); pg.mouse.up(); settle(pg)
    assert pos() == [73, 0, 0] and J("EasyCAD.S.sel[0].id") == "b", pos()  # 停在原處可連點，不會選到別的
    for k, s, w in ((2, 1, [73, 0, 1]), (1, -1, [73, -1, 1]), (2, -1, [73, -1, 0]), (1, 1, [73, 0, 0]), (0, -1, [72, 0, 0])): away(); pg.mouse.move(*cone(k, s)); pg.wait_for_timeout(60); pg.mouse.down(); pg.mouse.up(); settle(pg); assert pos() == w, (k, s, pos())
    away(); tip("Z 軸加 5").click(); settle(pg); tip("Y 軸減 5").click(); settle(pg); assert pos() == [72, -5, 5] and pos(2) == [110, 0, 0]
    for at, n in ((lambda: cone(0), 1), (lambda: mid("X 軸加 5"), 5)):  # 按住連續，一次復原
        pg.wait_for_timeout(1300); away(); pg.mouse.move(*at()); pg.mouse.down(); pg.wait_for_timeout(1500); pg.mouse.up(); x = pos()[0]; assert x >= 72 + 3 * n and (x - 72) % n == 0, x; pg.wait_for_timeout(400); assert pos()[0] == x; settle(pg); blur(); pg.keyboard.press("Control+z"); settle(pg); assert pos() == [72, -5, 5], pos()
    away(); p = cone(0); pg.mouse.move(*p); pg.mouse.down(); pg.mouse.move(p[0] + 60, p[1] + 20, steps=6); pg.wait_for_timeout(60); pg.mouse.up(); settle(pg); pg.wait_for_timeout(150); settle(pg); assert pos()[0] > 78 and pos()[1:] == [-5, 5], pos()  # 拖曳照舊
    blur(); pg.keyboard.press("Control+z"); settle(pg); assert pos() == [72, -5, 5]
    away(); p = mid("X 軸加 5"); J("EasyCAD.vp.spin(.4,0)"); pg.wait_for_timeout(100); assert mid("X 軸加 5") != p; J("EasyCAD.vp.view([0,0,1])"); pg.wait_for_timeout(600); assert not tip("Z 軸加 5").is_visible() and tip("X 軸加 5").is_visible()
    J("EasyCAD.select([{id:'b'},{id:'c'}])"); settle(pg); pg.wait_for_timeout(100); tip("Y 軸加 5").click(); settle(pg); away(); pg.mouse.move(*cone(1)); pg.mouse.down(); pg.mouse.up(); settle(pg); assert pos()[1] == 1 and pos(2)[1] == 6, (pos(), pos(2))
    pg.click("#viewbar button[aria-label^='旋轉（R）']"); pg.wait_for_selector("#axis-tips", state="hidden"); pg.click("#viewbar button[aria-label^='移動（G）']"); pg.wait_for_selector("#axis-tips button[aria-label='X 軸加 5 格']:visible"); blur(); pg.keyboard.press("Escape"); pg.wait_for_selector("#axis-tips", state="hidden")


def flow_nudge(u):
    """微調面板：單雙箭頭、按住連續、一次復原、只動選到的或整組、記住接合時改記新位置、窄視窗"""
    pg = u.pg; J = pg.evaluate; pos = lambda i: J("i=>EasyCAD.S.doc.nodes[i].pos", i); blur = lambda: J("document.activeElement.blur()"); btn = lambda a: pg.locator(f"#adjust-box button[aria-label='{a} 格']")
    def fresh(ids, d=THREE): J("()=>['soloMove','nudge','nudgeA'].forEach(k=>localStorage.removeItem(k))"); J("d=>EasyCAD.load(d)", d); settle(pg); u.fit(); J("l=>EasyCAD.select(l.map(id=>({id})))", ids); settle(pg); (pg.click("#viewbar button[aria-label^='移動（G）']") if not pg.is_visible("#adjust-box") else 0); pg.wait_for_selector("#adjust-box:visible")
    fresh(["b"]); u.shot("nudge"); btn("X 移動加 1").click(); assert pos(1) == [71, 0, 0]; btn("X 移動加 5").click(); assert pos(1) == [76, 0, 0]; btn("Z 移動減 5").click(); assert pos(1) == [76, 0, -5] and pos(2) == [110, 0, 0]; settle(pg)
    pg.wait_for_timeout(1300); b = btn("Y 移動加 5").bounding_box(); pg.mouse.move(b["x"] + 9, b["y"] + 9); pg.mouse.down(); pg.wait_for_timeout(1500); pg.mouse.up(); y = pos(1)[1]; assert y >= 15 and y % 5 == 0, y; pg.wait_for_timeout(500); assert pos(1)[1] == y; settle(pg)
    blur(); pg.keyboard.press("Control+z"); settle(pg); assert pos(1) == [76, 0, -5], pos(1)
    btn("Z 旋轉加 5").click(); settle(pg); assert near(J("EasyCAD.S.doc.nodes[1].rot[2]"), 75); blur(); pg.keyboard.press("Control+z"); settle(pg)
    pg.click("#adjust-box button:text-is('整組一起動')"); btn("X 移動加 1").click(); assert pos(1)[0] == 77 and pos(2)[0] == 111; settle(pg); pg.click("#adjust-box button:text-is('只動選到的')"); assert J("EasyCAD.S.doc.nodes[1].glue") == "g"
    fresh(["b", "c"]); assert "2 個零件" in pg.inner_text("#adjust-box"); btn("X 移動減 5").click(); assert [pos(i)[0] for i in range(3)] == [0, 65, 105]; settle(pg); btn("Z 旋轉加 1").click(); settle(pg); btn("Z 旋轉減 1").click(); settle(pg); assert all(near(a, b, .01) for i, x in ((1, 65), (2, 105)) for a, b in zip(pos(i), [x, 0, 0])), (pos(1), pos(2))
    fresh(["b"]); J("EasyCAD.vp.view([0,-1,0])"); pg.wait_for_timeout(500); blur(); pg.keyboard.press("Shift+ArrowRight"); assert pos(1)[0] == 75, pos(1); pg.keyboard.press("Alt+ArrowRight"); assert near(pos(1)[0], 75.1), pos(1); pg.keyboard.press("ArrowLeft"); assert near(pos(1)[0], 74.1), pos(1); settle(pg)
    # 記住接合：微調後對方不動，之後移動對方會維持新的相對位置
    J("()=>localStorage.removeItem('soloMove')"); J("d=>EasyCAD.load(d)", PLATES); settle(pg); u.fit(); J("EasyCAD.select([{id:'b'},{id:'a'}])"); blur(); pg.keyboard.press("j"); pg.wait_for_function("EasyCAD.S.doc.joints?.length===1"); settle(pg); pg.click("#hint button:text-is('完成')"); settle(pg)
    J("EasyCAD.select([{id:'b'}])"); (pg.click("#viewbar button[aria-label^='移動（G）']") if not pg.is_visible("#adjust-box") else 0); q = pos(1); btn("X 移動加 5").click(); settle(pg); pg.wait_for_timeout(700); settle(pg); assert pos(0) == [0, 0, 0] and pos(1)[0] == q[0] + 5, (pos(0), pos(1))
    J("EasyCAD.select([{id:'a'}])"); pg.click("#adjust-box button:text-is('整組一起動')"); btn("Y 移動加 5").click(); settle(pg); pg.wait_for_function("EasyCAD.S.doc.nodes[1].pos[1]===5"); assert pos(1)[0] == q[0] + 5 and pos(0) == [0, 5, 0]; pg.click("#adjust-box button:text-is('只動選到的')")
    pg.set_viewport_size({"width": 900, "height": 650}); pg.wait_for_timeout(200); u.shot("nudge900"); assert J("(()=>{const p=document.querySelector('#adjust-box').getBoundingClientRect(),s=document.querySelector('#stage').getBoundingClientRect(),v=document.querySelector('#viewbar').getBoundingClientRect();return p.left>=s.left&&p.right<=s.right&&p.bottom<=v.top&&v.left>=s.left&&v.right<=s.right&&[...document.querySelectorAll('#adjust-box .nr .btn')].every(b=>{const r=b.getBoundingClientRect();return r.right<=p.right})})()")


def flow_magnet(u):
    """磁鐵：拖曳途中就貼在面外並沿面滑動，放開後位置相同；Alt、關閉、鎖軸、多件、3D 箭頭"""
    pg = u.pg; J = pg.evaluate; pos = lambda i=1: J("i=>EasyCAD.S.doc.nodes[i].pos", i); at = lambda *p: J(AT, list(p)); blur = lambda: J("document.activeElement.blur()"); live = lambda i="b": J("i=>{const b=EasyCAD.vp.box([i]);return [...b.min.toArray(),...b.max.toArray()].map(v=>+v.toFixed(3))}", i)
    def fresh(ids=("b",), d=THREE, dy=0): J("()=>['soloMove','magnet'].forEach(k=>localStorage.removeItem(k))"); J("d=>EasyCAD.load(d)", d); settle(pg); u.fit(); J("l=>EasyCAD.select(l.map(id=>({id})))", list(ids)); blur(); pg.mouse.move(*at(70, 0, 10)); pg.keyboard.press("g")
    fresh(); pg.mouse.move(*at(12, -14, 20), steps=6); pg.wait_for_timeout(250); a = live(); assert a[2] == 20 and abs(a[0] - 2) < .1 and abs(a[1] + 24) < .1, a; assert "已吸附" in pg.inner_text("#hint"); u.shot("magnet")
    pg.mouse.move(*at(-14, 10, 20), steps=6); pg.wait_for_timeout(250); a = live(); assert a[2] == 20, a; pg.mouse.down(); pg.mouse.up(); settle(pg); assert all(near(x, y, .02) for x, y in zip(live(), a)) and pos()[2] == 20 and J("EasyCAD.S.doc.nodes[1].rot") == [0, 0, 0], (a, live()); blur(); pg.keyboard.press("Control+z"); settle(pg); assert pos() == [70, 0, 0]
    fresh(); pg.mouse.move(*at(0, -25, 9), steps=6); pg.wait_for_timeout(250); a = live(); assert a[4] == -25, a  # 側面：整件在外側
    pg.keyboard.down("Alt"); pg.mouse.move(*at(5, -25, 9)); pg.wait_for_timeout(120); assert live()[2] == 0 and "已吸附" not in pg.inner_text("#hint"); pg.keyboard.up("Alt"); pg.keyboard.press("Escape"); settle(pg); assert pos() == [70, 0, 0]
    fresh(); pg.keyboard.press("x"); pg.mouse.move(*at(45, 0, 10), steps=8); pg.wait_for_timeout(250); a = live(); assert a[1] == -10 and a[2] == 0, a; pg.keyboard.press("Escape")
    fresh(); pg.keyboard.press("Escape"); pg.keyboard.press("n"); assert not J("EasyCAD.vp.boxing"); pg.mouse.move(*at(70, 0, 10)); pg.keyboard.press("g"); pg.mouse.move(*at(12, -14, 20), steps=6); pg.wait_for_timeout(200); assert live()[2] == 0; pg.keyboard.press("Escape"); pg.keyboard.press("n")
    fresh(("b", "c")); pg.mouse.move(*at(0, 0, 20), steps=6); pg.wait_for_timeout(150); a, b = live("b"), live("c"); assert a[2] == b[2] == 20 and near(b[0] - a[0], 40, .01), (a, b); pg.mouse.down(); pg.mouse.up(); settle(pg); assert near(pos(2)[0] - pos(1)[0], 40, .01) and pos(1)[2] == 20 == pos(2)[2]
    H = {"name": "x", "nodes": [{"id": "p", "type": "box", "name": "板", "p": {"l": 60, "w": 60, "h": 10}, "in": [], "pos": [0, 0, 0], "rot": [0, 0, 0]}, {"id": "q", "type": "cylinder", "name": "孔", "p": {"d": 5.5, "h": 40}, "in": [], "pos": [12, 0, -10], "rot": [0, 0, 0]}, {"id": "a", "type": "cut", "name": "孔板", "p": {}, "in": ["p", "q"], "pos": [0, 0, 0], "rot": [0, 0, 0]}, {"id": "b", "type": "part", "name": "螺絲", "p": {"part": "shcs", "size": "M5", "L": 20}, "in": [], "pos": [70, 0, 10], "rot": [0, 0, 0]}]}
    fresh(d=H); pg.mouse.move(*at(13.5, 0, 10), steps=8); pg.wait_for_timeout(500); pg.mouse.down(); pg.mouse.up(); settle(pg); pg.wait_for_timeout(200); q = pos(3); u.shot("magnet-hole"); assert near(q[0], 12, .02) and near(q[1], 0, .02) and near(q[2], 10, .02), q  # 靠近孔就對準
    # 3D 箭頭：沿 X 拖，靠近側面會貼上
    J("d=>EasyCAD.load(d)", THREE); settle(pg); u.fit(); J("EasyCAD.select([{id:'b'}])"); (pg.click("#viewbar button[aria-label^='移動（G）']") if not pg.is_visible("#adjust-box") else 0); settle(pg); L = J("EasyCAD.vp.pxSize(EasyCAD.vp.proxy.position)*80"); p = at(70 + L, 0, 0); pg.mouse.move(*p); pg.wait_for_timeout(80); pg.mouse.down(); q = at(70 + L - 28.6, 0, 0); pg.mouse.move(*q, steps=8); pg.wait_for_timeout(300); pg.mouse.up(); settle(pg); assert near(pos()[0], 40, .02) and pos()[1:] == [0, 0], pos(); assert pos(2) == [110, 0, 0]


def flow_faces(u):
    """貼附與接合的選面縮圖：正對該面、橘色標示、滑過對應、不轉視角就能貼到任何一面與孔口"""
    pg = u.pg; J = pg.evaluate; cam = lambda: J("[...EasyCAD.vp.cam.matrixWorld.elements].map(v=>+v.toFixed(5))"); nd = lambda i: J("i=>{const n=EasyCAD.S.doc.nodes.find(n=>n.id===i);return [n.pos,n.rot]}", i); card = lambda g, t: pg.locator(f"#face-box .fcs[aria-label='{g}'] .fc:has(span:text-is('{t}'))").first
    P = {"name": "x", "nodes": [{"id": "p", "type": "box", "name": "板", "p": {"l": 60, "w": 40, "h": 12}, "in": [], "pos": [0, 0, 0], "rot": [0, 0, 0]}, {"id": "q", "type": "cylinder", "name": "孔", "p": {"d": 5.5, "h": 40}, "in": [], "pos": [18, 8, -10], "rot": [0, 0, 0]}, {"id": "a", "type": "cut", "name": "孔板", "p": {}, "in": ["p", "q"], "pos": [0, 0, 0], "rot": [0, 0, 0]}, {"id": "b", "type": "box", "name": "小塊", "p": {"l": 20, "w": 14, "h": 8}, "in": [], "pos": [70, 0, 0], "rot": [0, 0, 0]}, {"id": "s", "type": "part", "name": "螺絲", "p": {"part": "shcs", "size": "M5", "L": 20}, "in": [], "pos": [70, 40, 30], "rot": [0, 0, 0]}]}
    def start(i): J("d=>EasyCAD.load(d)", P); settle(pg); u.fit(); J("i=>EasyCAD.select([{id:i}])", i); u.tool("貼附"); pg.wait_for_selector("#face-box .fc canvas"); settle(pg); return cam()
    # 縮圖內容：中央是橘色的面，孔的位置與正對方向一致
    c = start("b"); u.shot("faces"); px = lambda t, x, y: J("([t,x,y])=>{const e=[...document.querySelectorAll('#face-box .fcs')][0].querySelectorAll('.fc');const c=[...e].find(b=>b.innerText===t).querySelector('canvas');return [...c.getContext('2d').getImageData(c.width*x,c.height*y,1,1).data]}", [t, x, y]); orange = lambda p: p[3] > 200 and p[0] > p[2] + 40
    assert orange(px("上面", .5, .5)) and orange(px("前面", .5, .5)); s = 40 / 2 * 1.1; s = max(20, 30 * .75) * 1.1; hx, hy = .5 + 18 / (2 * s * 4 / 3), .5 - 8 / (2 * s); assert not orange(px("上面", hx, hy)) and orange(px("上面", 1 - hx, hy)) and not orange(px("下面", 1 - hx, hy)) and orange(px("下面", hx, hy)), (hx, hy)
    card("貼到哪一面", "下面").hover(); pg.wait_for_timeout(80); assert J("!!EasyCAD.vp.hovered && !EasyCAD.vp.hovered.material.depthTest"); u.world(-10, -5, 12, "none") if False else pg.mouse.move(*J(AT, [-10, -5, 12])); pg.wait_for_timeout(120); assert "上面" in pg.inner_text("#face-box .fc.on3d")
    card("貼到哪一面", "下面").click(); pg.wait_for_function("EasyCAD.S.doc.nodes[3].pos[2]!==0"); settle(pg); assert nd("b") [1] == [0, 0, 0] and nd("b")[0][2] == -8 and max(map(abs, nd("b")[0][:2])) < .3 and cam() == c and not pg.is_visible("#face-box"), nd("b"); J("document.activeElement.blur()"); pg.keyboard.press("Control+z"); settle(pg); assert nd("b")[0] == [70, 0, 0]
    c = start("b"); card("用哪一面貼", "右面").click(); assert card("用哪一面貼", "右面").get_attribute("aria-pressed") == "true"; card("貼到哪一面", "上面").click(); pg.wait_for_function("EasyCAD.S.doc.nodes[3].pos[2]!==0"); settle(pg); b = J("(()=>{const b=EasyCAD.vp.box(['b']);return [b.min.z,b.max.z,(b.min.x+b.max.x)/2,(b.min.y+b.max.y)/2].map(v=>+v.toFixed(3))})()"); assert b[:2] == [12, 32] and max(map(abs, b[2:])) < .3 and cam() == c, b
    c = start("s"); card("貼到哪一面", "孔口 Ø5.5").click(); pg.wait_for_function("EasyCAD.S.doc.nodes[4].pos[0]!==70"); settle(pg); q = nd("s")[0]; assert near(q[0], 18) and near(q[1], 8) and q[2] in (0, 12) and cam() == c, q
    start("b"); assert pg.locator("#face-box select option").count() == 2; pg.select_option("#face-box select", label="螺絲"); assert "螺絲" in pg.inner_text("#face-box b >> nth=0"); u.shot("faces-screw"); pg.click("#hint button:text-is('取消')"); assert not pg.is_visible("#face-box")
    # 接合：第二步也能從縮圖挑，提示列的方向按鈕有縮圖
    J("EasyCAD.select([])"); J("document.activeElement.blur()"); pg.keyboard.press("j"); u.world(70, 0, 8); pg.wait_for_selector("#face-box .fc canvas"); assert pg.locator("#face-box .fcs").count() == 1; pg.select_option("#face-box select", label="孔板"); c = cam(); card("貼到哪一面", "上面").click(); pg.locator("#hint .sides .btn:has(canvas)").first.wait_for(); settle(pg); assert nd("b")[0][2] == 12 and cam() == c; u.shot("faces-join"); assert pg.locator("#hint .sides .btn:has(canvas)").count() == 6
    pg.click("#hint button:text-is('完成')"); pg.set_viewport_size({"width": 900, "height": 650}); start("b"); u.shot("faces900"); assert J("(()=>{const r=q=>document.querySelector(q).getBoundingClientRect(),p=r('#face-box'),s=r('#stage'),v=r('#viewbar');return p.left>=s.left&&p.right<=s.right&&p.bottom<=v.top&&p.bottom<=r('#hint').top&&p.height>150})()")


def flow_attach(u):
    """貼附：保留轉好的方向、不插進對方、有孔時坐進孔口、一次復原；加入到選取面時也不穿入"""
    pg = u.pg; J = pg.evaluate; nd = lambda i: J("i=>{const n=EasyCAD.S.doc.nodes.find(n=>n.id===i);return [n.pos,n.rot]}", i); blur = lambda: J("document.activeElement.blur()")
    N = lambda i, t, p, pos, rot=(0, 0, 0), ins=(): {"id": i, "type": t, "name": i, "p": p, "in": list(ins), "pos": list(pos), "rot": list(rot)}
    def hits(): return J("EasyCAD.S.doc.nodes.length") and J("async()=>{const d=EasyCAD.S.doc;let q;do{q=await (await fetch('/api/joints/check',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({doc:{params:[],nodes:d.nodes},bed:[256,256]})})).json()}while(!q.done);return q.items.filter(q=>q.st==='hit').map(q=>q.text)}")
    def go(nodes, sid, at):
        J("d=>EasyCAD.load(d)", {"name": "x", "nodes": nodes}); settle(pg); u.fit(); J("i=>EasyCAD.select([{id:i}])", sid); was = nd(sid); u.tool("貼附"); u.world(*at); pg.wait_for_function("([i,p])=>JSON.stringify(EasyCAD.S.doc.nodes.find(n=>n.id===i).pos)!==p", arg=[sid, J("p=>JSON.stringify(p)", was[0])]); settle(pg); now = nd(sid); assert not hits(), hits(); return was, now
    plate, small = PLATES["nodes"]
    for rot in ([0, 0, 0], [180, 0, 0], [0, 90, 0], [0, 0, 30]):
        was, now = go([plate, {**small, "rot": rot}], "b", (8, -10, 20)); assert now[1] == rot, (rot, now)
    blur(); pg.keyboard.press("Control+z"); settle(pg); assert nd("b") == was
    S8 = N("a", "part", {"part": "shcs", "size": "M8", "L": 30}, (0, 0, 0)); S5 = N("b", "part", {"part": "shcs", "size": "M5", "L": 20}, (50, 0, 0), (180, 0, 0))
    was, now = go([S8, S5], "b", (5.5, 0, 8)); assert abs(abs(now[1][0]) - 180) < 1e-6, now; u.shot("attach-screw")  # 使用者回報：螺絲插進另一支螺絲
    J("d=>EasyCAD.load(d)", {"name": "x", "nodes": [plate]}); settle(pg); u.fit()
    J("EasyCAD.select([])"); u.world(0, 0, 20); J("EasyCAD.cmd.sphere()"); settle(pg); pg.wait_for_function("EasyCAD.S.doc.nodes[1].pos[2]>25"); settle(pg); assert not hits(); blur(); pg.keyboard.press("Control+z"); settle(pg); assert J("EasyCAD.S.doc.nodes.length") == 1
    u.fit(); J("EasyCAD.select([])"); u.world(0, 0, 20); blur(); pg.keyboard.press("p"); pg.wait_for_selector(".dlg.lib .card"); pg.fill(".dlg.lib input", "內六角"); pg.wait_for_timeout(300); pg.locator(".dlg.lib .card").first.dblclick(); pg.wait_for_selector(".dlg.lib", state="detached"); settle(pg); pg.wait_for_timeout(900); settle(pg); assert J("EasyCAD.S.doc.nodes[1].pos[2]") >= 20 and not hits(), (J("EasyCAD.S.doc.nodes[1]"), hits()); u.shot("attach-lib")
    blur(); pg.keyboard.press("Control+z"); settle(pg); assert J("EasyCAD.S.doc.nodes.length") == 1


def flow_magnear(u):
    """磁鐵：只是拖近（游標不在對方面上）也會貼上去；單件、多件、鎖軸、座標軸拖曳、圓柱、原本貼著的可以拉開"""
    pg = u.pg; J = pg.evaluate; at = lambda *p: J(AT, list(p)); live = lambda i="b": J("i=>{const b=EasyCAD.vp.box([i]);return [...b.min.toArray(),...b.max.toArray()].map(v=>+v.toFixed(3))}", i)
    def go(ids, frm, to, key="", d=THREE):
        pg.keyboard.press("Escape"); J("()=>['soloMove','magnet'].forEach(k=>localStorage.removeItem(k))"); J("d=>EasyCAD.load(d)", d); settle(pg); u.fit(); J("l=>EasyCAD.select(l.map(id=>({id})))", ids); J("document.activeElement.blur()"); pg.mouse.move(*at(*frm)); pg.keyboard.press("g"); (pg.keyboard.press(key) if key else 0); pg.mouse.move(*at(*to), steps=6); pg.wait_for_timeout(350)
    def drop(): pg.mouse.down(); pg.mouse.up(); settle(pg); pg.wait_for_timeout(150)
    for gap in (6, 3, -3, -6):  # 還差一點或已經插進去一點，都貼在外側
        go(["b"], (70, 0, 0), (40 + gap, 3, 0)); a = live(); assert a[0] == 30 and a[2] == 0 and abs(a[1] + 7) < 4 and "右面" in pg.inner_text("#hint .say"), (gap, a)
    u.shot("magnear"); drop(); assert live() == a, (live(), a); J("document.activeElement.blur()"); pg.keyboard.press("Control+z"); settle(pg); assert live()[0] == 60
    go(["b"], (70, 0, 0), (56, 0, 0)); assert live()[0] > 40; pg.keyboard.press("Escape")  # 還很遠就不吸
    go(["b"], (70, 0, 0), (45, 0, 0), "x"); assert live()[:3] == [30, -10, 0], live(); pg.keyboard.press("Escape")
    go(["b", "c"], (70, 0, 0), (45, 0, 0)); assert live()[0] == 30 and live("c")[0] == 70, (live(), live("c")); drop(); assert live()[0] == 30 and live("c")[0] == 70
    go(["b"], (70, 0, 0), (37, 0, 0), "x"); drop(); assert live()[0] == 30; J("document.activeElement.blur()"); pg.mouse.move(*at(40, 0, 0)); pg.keyboard.press("g"); pg.mouse.move(*at(43, 0, 0), steps=4); pg.wait_for_timeout(300); assert live()[0] > 32, live(); pg.keyboard.press("Escape"); settle(pg)  # 貼著的可以直接拉開
    C = {"name": "x", "nodes": [{"id": "a", "type": "cylinder", "name": "圓柱", "p": {"d": 40, "h": 20}, "in": [], "pos": [0, 0, 0], "rot": [0, 0, 0]}, THREE["nodes"][1] | {"glue": None}]}
    go(["b"], (70, 0, 0), (31, 0, 0), d=C); assert live()[0] == 20, live(); pg.keyboard.press("Escape")
    # 3D 座標軸拖曳：游標在箭頭上，不在對方面上
    J("d=>EasyCAD.load(d)", THREE); settle(pg); u.fit(); J("EasyCAD.select([{id:'b'}])"); pg.click("#viewbar button[aria-label^='移動（G）']"); settle(pg); k = J("EasyCAD.vp.pxSize(EasyCAD.vp.proxy.position)"); p, q = at(70 + 55 * k, 0, 0), at(70 + 55 * k - 26, 0, 0)
    pg.mouse.move(*p); pg.wait_for_timeout(100); pg.mouse.down(); pg.mouse.move(*q, steps=8); pg.wait_for_timeout(350); a = live(); u.shot("magnear-axis"); pg.mouse.up(); settle(pg); pg.wait_for_timeout(150); assert a[0] == 30 == live()[0] and a[1:3] == [-10, 0], (a, live())


def flow_solid(u):
    """移動時不能和其他零件重疊：拖曳、鎖軸、箭頭、方向鍵都停在表面；孔裡可以進去；Alt 與取消勾選可穿過；原本重疊的可拉開"""
    pg = u.pg; J = pg.evaluate; at = lambda *p: J(AT, list(p)); live = lambda i="b": J("i=>{const b=EasyCAD.vp.box([i]);return [...b.min.toArray(),...b.max.toArray()].map(v=>+v.toFixed(3))}", i); blur = lambda: J("document.activeElement.blur()"); say = lambda: pg.inner_text("#hint .say")
    box = lambda i, l, w, h, p: {"id": i, "type": "box", "name": i, "p": {"l": l, "w": w, "h": h}, "in": [], "pos": p, "rot": [0, 0, 0]}; cyl = lambda i, d, h, p: {"id": i, "type": "cylinder", "name": i, "p": {"d": d, "h": h}, "in": [], "pos": p, "rot": [0, 0, 0]}
    def fresh(ids, ns, mag=False): pg.keyboard.press("Escape"); J("m=>{localStorage.removeItem('soloMove');const A=EasyCAD.checks.adjust;A.magnet=m;A.apart=true}", mag); J("d=>EasyCAD.load(d)", {"name": "x", "nodes": ns}); settle(pg); u.fit(); J("l=>EasyCAD.select(l.map(id=>({id})))", ids); blur()
    def drag(frm, to, key=""): pg.mouse.move(*at(*frm)); pg.keyboard.press("g"); (pg.keyboard.press(key) if key else 0); pg.mouse.move(*at(*to), steps=10); pg.wait_for_timeout(250)
    def drop(): pg.mouse.down(); pg.mouse.up(); settle(pg); pg.wait_for_timeout(150)
    AB = [box("a", 60, 50, 20, [0, 0, 0]), box("b", 20, 20, 10, [70, 0, 0]), box("c", 20, 20, 10, [100, 0, 0])]
    for m in (False, True):  # 磁鐵開或關都不能插進去
        fresh(["b"], AB, m); drag((70, 0, 0), (15, 0, 0), "x"); a = live(); assert a[0] == 30 and a[1:3] == [-10, 0], a; assert m or "擋住" in say(), say(); drop(); assert live() == a, live()
    fresh(["b"], AB); drag((70, 0, 5), (20, 18, 5)); a = live(); assert a[0] == 30 and a[1] > 2, a; u.shot("solid"); pg.keyboard.press("Escape")  # 沿著表面滑
    fresh(["b"], AB); drag((70, 0, 5), (-70, 0, 5)); a = live(); assert abs(a[0] - 30) < .06, a; pg.keyboard.press("Escape")  # 不能越過對方跳到另一邊
    fresh(["b"], AB); drag((70, 0, 5), (20, 0, 5)); pg.keyboard.down("Alt"); pg.mouse.move(*at(19, 0, 5)); pg.wait_for_timeout(100); assert live()[0] < 20, live(); drop(); pg.keyboard.up("Alt"); a = live(); assert a[0] < 20; blur(); drag((19, 0, 5), (24, 0, 5)); assert live()[0] > a[0] + 3, live(); pg.keyboard.press("Escape")  # 原本就重疊的可以移動
    fresh(["b", "c"], [*AB, box("e", 20, 60, 10, [140, 0, 0])]); drag((70, 0, 0), (110, 0, 0), "x"); assert live("c")[3] == 130 and live()[0] == 80, (live(), live("c")); pg.keyboard.press("Escape")  # 圈選多件一起停
    fresh(["b"], AB); pg.click("#viewbar button[aria-label^='移動（G）']"); settle(pg)
    for _ in range(8): pg.click("#adjust-box button[aria-label='X 移動減 5 格']")
    settle(pg); assert live()[0] == 30 and J("EasyCAD.S.doc.nodes[1].pos") == [40, 0, 0] and "碰到" in pg.inner_text("#adjust-box .say"), live(); blur(); J("EasyCAD.vp.view([0,-1,0])"); pg.wait_for_timeout(500); pg.keyboard.press("ArrowLeft"); settle(pg); assert live()[0] == 30; pg.keyboard.press("ArrowRight"); settle(pg); assert live()[0] == 31
    pg.uncheck("#adjust-box label:has-text('不可重疊') input"); blur(); pg.keyboard.press("Shift+ArrowLeft"); settle(pg); assert live()[0] == 26; pg.check("#adjust-box label:has-text('不可重疊') input")
    S = "#viewbar button[aria-label^='不可重疊']"; on = lambda: [J("EasyCAD.checks.adjust.apart"), pg.get_attribute(S, "aria-pressed"), J("localStorage.getItem('apart')")]  # 工具列開關與面板同步
    J("localStorage.removeItem('apart')"); pg.click(S); assert on() == [False, "false", "false"] and not pg.is_checked("#adjust-box label:has-text('不可重疊') input"); blur(); pg.keyboard.press("o"); assert on() == [True, "true", "true"] and pg.is_checked("#adjust-box label:has-text('不可重疊') input"); u.shot("solid-toggle")
    H = [box("p", 60, 60, 10, [0, 0, 0]), cyl("q", 8, 40, [0, 0, -10]), {"id": "a", "type": "cut", "name": "孔板", "p": {}, "in": ["p", "q"], "pos": [0, 0, 0], "rot": [0, 0, 0]}, cyl("b", 8, 30, [0, 0, 15]), cyl("t", 9, 30, [0, 0, 60])]
    for i, z in (("b", 0), ("t", 10)):  # 同直徑的軸可以插進孔，太粗的停在孔口
        fresh([i], H); pg.click("#viewbar button[aria-label^='移動（G）']") if not pg.is_visible("#adjust-box") else 0; settle(pg); (J("EasyCAD.S.doc.nodes[3].visible=false") if i == "t" else 0)
        if i == "t": J("(()=>{const d=JSON.parse(JSON.stringify(EasyCAD.S.doc));d.nodes=d.nodes.filter(n=>n.id!=='b');EasyCAD.load(d)})()"); settle(pg); J("EasyCAD.select([{id:'t'}])"); settle(pg)
        for _ in range(3 if i == "b" else 11): pg.click("#adjust-box button[aria-label='Z 移動減 5 格']")
        settle(pg); assert near(live(i)[2], z, .02), (i, live(i))


def flow_tips(u):
    """通知與「下一步」建議放在畫面上方中間，排在選取卡片下面，互不蓋住；操作進行中讓到右下角"""
    pg = u.pg; J = pg.evaluate
    R = "q=>{const e=[...document.querySelectorAll(q)].filter(x=>x.getBoundingClientRect().width)[0];if(!e)return null;const r=e.getBoundingClientRect(),s=document.querySelector('#stage').getBoundingClientRect();return {t:r.top-s.top,b:r.bottom-s.top,x:(r.left+r.right)/2-(s.left+s.right)/2}}"
    say = lambda t: J("t=>import('/js/ui.js').then(m=>m.toast(t,'ok'))", t); clear = lambda: pg.wait_for_function("!document.querySelector('.toast')")
    J("d=>EasyCAD.load(d)", THREE); settle(pg); clear(); pg.wait_for_timeout(200); say("測試通知"); pg.wait_for_timeout(300); c = J(R, ".coach"); t = J(R, "#toasts"); u.shot("tips"); assert t["b"] < 170 and abs(t["x"] - 70) < 3 and (not c or c["t"] < 20 and t["t"] >= c["b"]), (c, t)
    clear(); J("EasyCAD.select([{id:'b'}])"); settle(pg); say("第一則"); say("第二則"); pg.wait_for_timeout(500); s, c, t = J(R, "#sel-chip"), J(R, ".coach"), J(R, "#toasts"); u.shot("tips-sel"); assert J("document.querySelector('#sel-chip').getBoundingClientRect().right<=document.querySelector('#cube-wrap').getBoundingClientRect().left&&document.querySelector('#sel-chip').getBoundingClientRect().left>=document.querySelector('#dock').getBoundingClientRect().right"); assert s["t"] < 20 and (not c or c["t"] >= s["b"] and t["t"] >= c["b"]) and t["t"] >= s["b"] and t["b"] < 300, (s, c, t)
    clear(); J("document.activeElement.blur()"); pg.keyboard.press("j"); say("操作中"); pg.wait_for_timeout(500); s, t = J(R, "#hint"), J(R, "#toasts"); assert s["t"] < 20 and t["t"] > 500 and not J(R, ".coach"), (s, t); u.shot("tips-hint"); pg.keyboard.press("Escape")  # 操作中讓開中間的零件
    clear(); J("EasyCAD.select([])"); settle(pg); say("這則通知蓋在零件上時，點擊要穿過去選到零件"); pg.wait_for_timeout(300)  # 通知不攔截點擊，按鈕除外
    b = pg.locator(".toast").bounding_box(); assert J("p=>document.elementFromPoint(...p).tagName", [b["x"] + 20, b["y"] + b["height"] / 2]) == "CANVAS"; clear()
    J("import('/js/ui.js').then(m=>m.toast('x','ok',{label:'試按',run:()=>{window.hit=1}}))"); pg.click(".toast button:text-is('試按')"); assert J("window.hit") == 1


def flow_tour(u):
    """導覽再按一次就關閉；明亮主題不刺眼、文字看得清楚"""
    pg = u.pg; J = pg.evaluate; b = "#right-actions button[aria-label='8 步互動式介面導覽']"; up = lambda: pg.locator("#ecad-tour").count(); lit = lambda: J("q=>document.querySelector(q).classList.contains('on')", b)
    for _ in range(2): pg.click(b); assert up() == 1 and lit(); pg.click(b); assert up() == 0 and not lit()
    pg.click(b); pg.click(".tour-card button:has-text('下一步')"); assert "2/8" in pg.inner_text(".tour-card"); pg.click(b); assert not up()  # 中途也能關
    pg.click(b); assert "1/8" in pg.inner_text(".tour-card"); pg.keyboard.press("Escape"); assert not up() and not lit(); pg.click(b); pg.click("button[aria-label='停止教學']"); assert not up() and not lit()
    J("document.documentElement.dataset.theme='light'"); J("d=>EasyCAD.load(d)", THREE); settle(pg); J("EasyCAD.vp.style()"); J("EasyCAD.select([{id:'b'}])"); settle(pg); u.shot("light-soft")
    v = J("""()=>{const s=getComputedStyle(document.documentElement),L=n=>{const h=s.getPropertyValue('--'+n).trim().slice(1),f=h.length===3?[...h].map(c=>c+c).join(''):h;return [0,2,4].map(i=>parseInt(f.slice(i,i+2),16)/255).map(x=>x<=.04045?x/12.92:((x+.055)/1.055)**2.4).reduce((a,x,i)=>a+x*[.2126,.7152,.0722][i],0)};
      return Object.fromEntries(['bg','panel','panel2','input','view1','view2','text','mute','faint','accent','ok','err'].map(n=>[n,L(n)]))}""")
    assert all(v[k] < .82 for k in ("bg", "panel", "panel2", "input", "view1", "view2")), v  # 沒有接近純白的大面積
    r = {k: round((v["panel"] + .05) / (v[k] + .05), 2) for k in ("text", "mute", "faint", "accent", "ok", "err")}; print("   對比", r); assert min(r.values()) >= 4.5, r
    J("document.documentElement.dataset.theme='dark'")


def flow_partdrag(u):
    """按住零件拖曳＝移動，不必先選；空白處、鎖定時＝轉視角；單擊仍是選取"""
    pg = u.pg; J = pg.evaluate; at = lambda *p: J(AT, list(p)); cam = lambda: J("[...EasyCAD.vp.cam.matrixWorld.elements].map(v=>+v.toFixed(4))"); pos = lambda: J("EasyCAD.S.doc.nodes.map(n=>n.pos)"); sel = lambda: J("EasyCAD.S.sel.map(s=>s.id)"); P0 = [[0, 0, 0], [70, 0, 0], [110, 0, 0]]
    def fresh(*ids): J("()=>{for(const k of ['soloMove','magnet','solid'])localStorage.removeItem(k)}"); J("d=>EasyCAD.load(d)", THREE); settle(pg); u.fit(); J("l=>EasyCAD.select(l.map(id=>({id})))", list(ids)); settle(pg)
    def drag(p, q, btn="left", stop=None):
        pg.mouse.move(*p); pg.wait_for_timeout(60); pg.mouse.down(button=btn); [pg.mouse.move(p[0] + (q[0] - p[0]) * i / 6, p[1] + (q[1] - p[1]) * i / 6) for i in range(1, 7)]; pg.wait_for_timeout(60)
        if stop: stop()
        pg.mouse.up(button=btn); settle(pg); pg.wait_for_timeout(60)
    fresh("b"); c = cam(); a, b = at(70, 0, 10), at(70, -45, 10); drag(a, b, stop=lambda: (u.shot("partdrag"), J("EasyCAD.grab.on.held") == "mouse" or 1 / 0)); q = pos()
    assert cam() == c and abs(q[1][0] - 70) < 1.5 and abs(q[1][1] + 45) < 1.5 and q[1][2] == 0 and q[0] == P0[0] and q[2] == P0[2], q  # 抓住的點跟著滑鼠、高度不變、只動選到的
    assert sel() == ["b"] and not J("!!EasyCAD.grab.on"); pg.keyboard.press("Control+z"); settle(pg); assert pos() == P0  # 一步復原
    fresh("b", "c"); a = at(110, 0, 10); drag(a, at(110, -40, 10)); q = pos(); assert abs(q[1][1] - q[2][1]) < .01 and q[1][1] < -35 and q[2][0] - q[1][0] == 40, q  # 多件一起
    for pre in ((), ("b",), ("a", "b")):  # 還沒選的零件：一按住就選起來一起拖走，其他零件不動
        fresh(*pre); c = cam(); drag(at(110, 0, 10), at(110, -40, 10)); q = pos(); assert sel() == ["c"] and cam() == c and q[:2] == P0[:2] and abs(q[2][1] + 40) < 1.5, (pre, q, sel()); pg.keyboard.press("Control+z"); settle(pg); assert pos() == P0
    fresh(); drag(at(110, 0, 10), at(110, -40, 10), stop=lambda: pg.keyboard.press("Escape")); assert pos() == P0
    fresh("b"); c = cam(); a = at(30, -60, 0); drag(a, (a[0] + 60, a[1] - 30)); assert pos() == P0 and cam() != c  # 空白處
    fresh("b"); c = cam(); a = at(70, 0, 10); drag(a, (a[0] + 60, a[1] + 20), "middle"); assert pos() == P0 and cam() != c  # 中鍵
    fresh("b"); a = at(70, 0, 10); drag(a, at(70, -45, 10), stop=lambda: pg.keyboard.press("Escape")); assert pos() == P0 and not J("!!EasyCAD.grab.on")  # 取消
    fresh("b"); c = cam(); a = at(70, 0, 10); pg.mouse.click(*a); settle(pg); assert sel() == ["b"] and pos() == P0 and cam() == c and J("EasyCAD.S.sel[0].sub.kind") == "face"  # 單擊仍能選面
    drag(a, at(70, -45, 10)); assert pos()[1][1] < -40  # 點選後（選到面）直接拖
    fresh("b"); a = at(70, 0, 10); pg.mouse.move(*a); pg.wait_for_timeout(120); assert J("document.querySelector('#view canvas').style.cursor") == "move"; a = at(110, 0, 10); pg.mouse.move(*a); pg.wait_for_timeout(120); assert J("document.querySelector('#view canvas').style.cursor") == "move"; pg.mouse.move(*at(30, -60, 0)); pg.wait_for_timeout(120); assert J("document.querySelector('#view canvas').style.cursor") == ""
    fresh(); J("()=>{const x=EasyCAD.vp.items.find(x=>x.id==='b');EasyCAD.select([{id:'b',sub:{kind:'edge',i:0,h:x.h,m:x.m,info:x.d.edges[0]}}])}"); settle(pg); c = cam(); drag(at(70, 0, 10), at(70, -45, 10)); assert pos()[1][1] < -40 and cam() == c  # 選到邊也一樣是移動
    fresh("b"); J("()=>EasyCAD.commit(d=>{d.layers=[{id:'L',name:'x',visible:true,locked:true}];d.nodes[1].layer='L'})"); settle(pg); J("EasyCAD.select([{id:'b'}])"); a = at(70, 0, 10); drag(a, (a[0] + 60, a[1] + 20)); assert pos() == P0; J("EasyCAD.select([])"); drag(a, (a[0] + 60, a[1] + 20)); assert pos() == P0  # 鎖定
    fresh("b"); J("EasyCAD.vp.view([0,-1,0])"); pg.wait_for_timeout(600); a = at(70, -10, 5); drag(a, (a[0] + 40, a[1] - 60)); q = pos(); assert q[1][0] > 71 and q[1][2] > 5 and q[1][1] == 0, q  # 側視：可以往上拖
    fresh("b"); a = at(70, 0, 10); drag(a, (a[0], a[1] - 60), stop=lambda: (pg.keyboard.press("z"), pg.wait_for_timeout(60))); q = pos(); assert q[1][:2] == [70, 0] and q[1][2] > 5, q  # 斜視：拖到一半按 Z 只上下
    fresh("b"); a = at(70, 0, 10); drag(a, at(30, 0, 10)); q = pos(); assert not (q[1][0] < 39.9 and q[1][2] < 19.9), q  # 不會插進底板


def flow_startup(u):
    """開機預選「我的專案」，新的排前面；沒有專案就從選類別開始"""
    pg = u.pg; J = pg.evaluate; base = pg.url.split("?")[0]; on = lambda: pg.inner_text(".start .cats button.on"); put = lambda n: J("([n,d])=>fetch('api/projects/'+encodeURIComponent(n),{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({...d,name:n})}).then(r=>r.ok)", [n, THREE])
    for q in J("fetch('api/projects').then(r=>r.json()).then(d=>d.projects.map(p=>p.name))"): J("n=>fetch('api/projects/'+encodeURIComponent(n),{method:'DELETE'})", q)  # 測試用的暫存資料夾
    pg.goto(base); pg.wait_for_selector(".start .tile"); assert "選擇類別" in on()
    assert put("甲") ; pg.wait_for_timeout(1100); assert put("乙"); pg.goto(base); pg.wait_for_selector(".start .rc"); u.shot("startup"); assert "我的專案" in on() and not pg.locator(".tile").count(), on()
    names = pg.locator(".start .rc b").all_inner_texts(); assert names == ["乙", "甲"], names; assert "我的專案" in pg.locator(".start .cats button").first.inner_text()
    pg.click(".start .cats button:has-text('選擇類別')"); pg.wait_for_selector(".tile"); pg.click(".start .cats button:has-text('我的專案')"); pg.click(".rc:has-text('甲') button"); pg.wait_for_selector(".modal", state="detached"); settle(pg); assert J("EasyCAD.S.doc.name") == "甲"
    pg.click("#btn-home"); pg.wait_for_selector(".tile"); assert "選擇類別" in on()


def flow_guides(u):
    """移動時和其他零件的邊緣、中心對齊會吸住並畫出對齊線；放開或取消後消失；Alt 不吸"""
    pg = u.pg; J = pg.evaluate; at = lambda *p: J(AT, list(p)); pos = lambda i=1: J("i=>EasyCAD.S.doc.nodes[i].pos", i); n = lambda: J("EasyCAD.vp.gl?EasyCAD.vp.gl.geometry.instanceCount:0"); say = lambda: pg.inner_text("#hint .say")
    B = lambda i, l, w, h, p, **k: {"id": i, "type": "box", "name": {"a": "底板", "b": "小塊", "c": "方塊"}[i], "p": {"l": l, "w": w, "h": h}, "in": [], "pos": p, "rot": [0, 0, 0], **k}
    def fresh(nodes): J("()=>{for(const k of ['soloMove','magnet','apart'])localStorage.removeItem(k)}"); J("d=>EasyCAD.load(d)", {"name": "x", "nodes": nodes}); settle(pg); u.fit(); J("EasyCAD.select([])")
    def drag(p, q, stop, keys=()): pg.mouse.move(*p); [pg.keyboard.down(k) for k in keys]; pg.mouse.down(); [pg.mouse.move(p[0] + (q[0] - p[0]) * i / 8, p[1] + (q[1] - p[1]) * i / 8) for i in range(1, 9)]; pg.wait_for_timeout(150); r = stop(); pg.mouse.up(); [pg.keyboard.up(k) for k in keys]; settle(pg); assert n() == 0; return r
    two = [B("a", 60, 50, 20, [0, 0, 0]), B("b", 20, 20, 10, [90, 60, 0])]
    fresh(two); k, t = drag(at(90, 60, 10), at(90, .8, 10), lambda: (u.shot("guides"), n(), say())[1:]); assert k == 1 and "中心" in t and "底板" in t, (k, t); assert abs(pos()[1]) < .011 and pos()[2] == 0, pos()  # 中心對中心
    fresh(two); k, t = drag(at(90, 60, 10), at(90, 15.7, 10), lambda: (n(), say())); assert k == 1 and "後緣" in t, (k, t); assert abs(pos()[1] - 15) < .011, pos()  # 後緣切齊
    fresh(two); k = drag(at(90, 60, 10), at(90, 34, 10), n); assert k == 1 and abs(pos()[1] - 35) < .011, pos()  # 前緣對後緣
    fresh(two); k = drag(at(90, 60, 10), at(90, 7.5, 10), n); assert k == 0 and abs(pos()[1] - 7.5) < .6, (k, pos())  # 沒對齊：沒有線
    fresh(two); k, t = drag(at(90, 60, 10), at(90, .8, 10), lambda: (n(), say()), ["Alt"]); assert k >= 1 and "差" in t and .3 < pos()[1] < 1.4, (k, t, pos())  # Alt：顯示線，不吸
    fresh(two); pg.click("#viewbar button[aria-label^='磁鐵']"); assert not J("EasyCAD.checks.adjust.magnet"); k, t = drag(at(90, 60, 10), at(90, .8, 10), lambda: (u.shot("guides-off"), n(), say())[1:]); assert k >= 1 and "差" in t and .3 < pos()[1] < 1.4, (k, t, pos())  # 磁鐵關閉：一樣顯示線，不吸
    J("EasyCAD.checks.adjust.setMagnet(true)")
    fresh(two); drag(at(90, 60, 10), at(90, .8, 10), lambda: pg.keyboard.press("Escape")); assert pos() == [90, 60, 0]
    fresh(two + [B("c", 20, 20, 10, [90, -70, 0])]); k = drag(at(90, 60, 10), at(90.5, .8, 10), n); assert k == 4 and abs(pos()[0] - 90) < .011 and abs(pos()[1]) < .011, (k, pos())  # 兩個方向同時對齊
    fresh(two); J("EasyCAD.vp.view([0,-1,0])"); pg.wait_for_timeout(600); a, b = at(90, 50, 5), at(90, 50, 15.3); k, t = drag(a, b, lambda: (n(), say())); assert k >= 1 and "上緣" in t and abs(pos()[2] - 10) < .011, (k, t, pos())  # 側視：高度也能對齊
    pg.keyboard.press("Control+z"); settle(pg); assert pos() == [90, 60, 0]


def flow_threaded(u):
    """套在孔裡的零件：往旁邊拉不出來，沿孔的方向可以；拉出來後能自由移動；Alt 可穿過"""
    pg = u.pg; J = pg.evaluate; at = lambda *p: J(AT, list(p)); pos = lambda: J("EasyCAD.S.doc.nodes.find(n=>n.id==='s').pos"); C = lambda i, n, d, h, z: {"id": i, "type": "cylinder", "name": n, "p": {"d": d, "h": h}, "in": [], "pos": [0, 0, z], "rot": [0, 0, 0]}
    doc = {"name": "x", "nodes": [C("w1", "外", 24, 3, 0), C("w2", "孔", 12, 10, -2), {"id": "w", "type": "cut", "name": "墊圈", "p": {}, "in": ["w1", "w2"], "pos": [0, 0, 0], "rot": [0, 0, 0]}, {"id": "s", "type": "part", "name": "螺絲", "p": {"part": "shcs"}, "in": [], "pos": [0, 0, 12], "rot": [0, 0, 0]}]}
    def drag(mag, dx=0, up=0, key=None, alt=False, keep=False):
        if not keep: J("d=>EasyCAD.load(d)", doc); settle(pg)
        u.fit(); J("m=>EasyCAD.checks.adjust.setMagnet(m)", mag); J("EasyCAD.select([])"); z = pos(); a = at(z[0] + 3, z[1] - 3, z[2] + 5); b = at(z[0] + 3 + dx, z[1] - 3, z[2] + 5); b[1] -= up; pg.mouse.move(*a); pg.wait_for_timeout(50)
        if alt: pg.keyboard.down("Alt")
        pg.mouse.down(); pg.mouse.move(a[0] + 6, a[1] - 6 if up else a[1] + 2)
        if key: pg.keyboard.press(key)
        for i in range(1, 9): pg.mouse.move(a[0] + (b[0] - a[0]) * i / 8, a[1] + (b[1] - a[1]) * i / 8)
        pg.wait_for_timeout(60); t = pg.inner_text("#hint .say"); u.shot(f"threaded{int(mag)}") if dx > 40 and not alt else None; pg.mouse.up()
        if alt: pg.keyboard.up("Alt")
        settle(pg); return t, pos()
    for mag in (False, True):
        for dx in (9, 25, 45, -45): t, p = drag(mag, dx); assert "套在" in t and "按 Z" in t and abs(p[0]) < 3.7 and p[2] == 12, (mag, dx, t, p)  # 慢慢拉、一口氣拉遠都出不來
        t, p = drag(mag, up=250, key="z"); assert p[:2] == [0, 0] and p[2] > 24, (mag, t, p)  # 往上拉出來
        t, p = drag(mag, 45, keep=True); assert p[0] > 40, (mag, t, p)  # 拉出來後可以自由移動
    t, p = drag(False, 45, alt=True); assert p[0] > 40 and p[2] == 12, (t, p)  # Alt 直接穿過
    for mag in (False, True):  # 按住 Alt 分開後先放開 Alt、再放開滑鼠：留在新位置，不彈回
        J("d=>EasyCAD.load(d)", doc); settle(pg); u.fit(); J("m=>EasyCAD.checks.adjust.setMagnet(m)", mag); a, b = at(3, -3, 17), at(48, -3, 17); pg.mouse.move(*a); pg.keyboard.down("Alt"); pg.mouse.down(); pg.mouse.move(a[0] + 8, a[1]); pg.mouse.move(*b, steps=5); pg.keyboard.up("Alt"); pg.wait_for_timeout(60); pg.mouse.move(b[0] + 1, b[1]); pg.mouse.move(b[0] + 3, b[1] + 1); pg.wait_for_timeout(60); pg.mouse.up(); settle(pg); assert pos()[0] > 40, (mag, pos())
    out = json.loads(json.dumps(doc)); out["nodes"][3]["pos"] = [45, 0, 12]  # 從旁邊快速拖向孔：不論快慢都停在墊圈外面
    for steps in (1, 2, 30):
        J("d=>EasyCAD.load(d)", out); settle(pg); u.fit(); J("EasyCAD.checks.adjust.setMagnet(false)"); a = at(48, -3, 17); pg.mouse.move(*a); pg.mouse.down(); pg.mouse.move(a[0] - 6, a[1]); pg.mouse.move(*at(3, -3, 17), steps=steps); pg.wait_for_timeout(60); pg.mouse.up(); settle(pg); assert pos()[0] > 12, (steps, pos())
        a = at(pos()[0] + 3, pos()[1] - 3, 17); pg.mouse.move(*a); pg.mouse.down(); pg.mouse.move(a[0] - 6, a[1]); pg.mouse.move(*at(-42, -3, 17), steps=steps); pg.wait_for_timeout(60); pg.mouse.up(); settle(pg); assert pos()[0] > 12, (steps, pos())  # 也不能越到對面


def flow_lastpick(u):
    """沒選零件就按移動或旋轉：用上一次選的；沒有上一次就用最後一個顯示的；按鈕、按住拖曳、G／R 都一樣"""
    pg = u.pg; J = pg.evaluate; sel = lambda: J("EasyCAD.S.sel.map(s=>s.id)"); blur = lambda: J("document.activeElement.blur()"); T3 = [dict(n, id=n["id"] + "9", glue=None) for n in THREE["nodes"]]
    btn = lambda t: f"#viewbar button[aria-label^='{t}（']"; on = lambda: J("EasyCAD.vp.gz&&EasyCAD.vp.gizmo.mode"); k = [0]
    def load(hide=()): k[0] += 1; J("d=>EasyCAD.load(d)", {"name": "x", "nodes": [dict(n, id=n["id"] + str(k[0]), visible=n["id"] not in hide) for n in T3]}); settle(pg); u.fit()
    pick = lambda *l: (J("l=>EasyCAD.select(l.map(id=>({id})))", [i + str(k[0]) for i in l]), settle(pg)); base = lambda: [i[0] for i in sel()]
    for t, m in (("移動", "translate"), ("旋轉", "rotate")):
        load(); assert not sel(); pg.click(btn(t)); settle(pg); assert base() == ["c"] and on() == m, (sel(), on()); pg.click(btn(t)); assert not on()  # 最後一個；再按關閉
        load(("c9",)); pg.click(btn(t)); settle(pg); assert base() == ["b"], sel(); pg.click(btn(t))  # 隱藏的不算
        load(); pick("a9"); pick(); pg.click(btn(t)); settle(pg); assert base() == ["a"] and on() == m; pick(); pg.click(btn(t)); settle(pg); assert base() == ["a"] and on() == m; pg.click(btn(t)); assert not on()  # 上一次；工具開著但沒選時，再按是選取而不是關閉
        load(); pick("a9", "b9"); pick(); pg.click(btn(t)); settle(pg); assert sorted(base()) == ["a", "b"]; pg.click(btn(t))  # 上一次選多件
        load(); pick("a9"); pick("c9"); pg.click(btn(t)); settle(pg); assert base() == ["c"]; pg.click(btn(t))  # 有選就用選的
        load(); pick("a9"); J("i=>{EasyCAD.S.doc.nodes.find(n=>n.id===i).visible=false}", "a9" + str(k[0])); pick(); pg.click(btn(t)); settle(pg); assert base() == ["c"], sel(); pg.click(btn(t))  # 上一次的已隱藏
    for key in "gr":
        load(); pick("b9"); pick(); blur(); pg.mouse.move(700, 790); pg.keyboard.press(key); pg.wait_for_timeout(100); assert base() == ["b"] and pg.is_visible("#hint"), sel(); pg.keyboard.press("Escape"); settle(pg)
        pick(); blur(); pg.mouse.move(*J(AT, [0, 0, 20])); pg.keyboard.press(key); pg.wait_for_timeout(100); assert base() == ["a"], sel(); pg.keyboard.press("Escape"); settle(pg)  # 滑鼠指著零件時以指到的為準
    load(); b = pg.locator(btn("移動")).bounding_box(); x, y = b["x"] + 12, b["y"] + 12; pg.mouse.move(x, y); pg.mouse.down(); pg.mouse.move(x + 80, y - 30, steps=6); pg.mouse.up(); settle(pg); assert base() == ["c"] and J("EasyCAD.S.doc.nodes[2].pos") != [110, 0, 0]
    J("EasyCAD.load({name:'x',nodes:[]})"); settle(pg); pg.click(btn("移動")); assert not sel() and not u.errs()


def flow_overlap(u):
    """點到重疊的地方會列出元件讓人選；沒重疊、只是前後擋住、軸在孔裡都不跳出"""
    pg = u.pg; J = pg.evaluate; sel = lambda: J("EasyCAD.S.sel.map(s=>s.id)"); at = lambda *p: J(AT, list(p)); tap = lambda *p: (pg.mouse.click(*at(*p)), pg.wait_for_timeout(150)); shown = lambda: pg.locator(".menu").count() == 1; names = lambda: pg.locator(".menu button").evaluate_all("l=>l.map(e=>[...e.childNodes].find(n=>n.nodeType===3).data)")
    box = lambda i, l, w, h, p: {"id": i, "type": "box", "name": i, "p": {"l": l, "w": w, "h": h}, "in": [], "pos": p, "rot": [0, 0, 0]}; cyl = lambda i, d, h, p: {"id": i, "type": "cylinder", "name": i, "p": {"d": d, "h": h}, "in": [], "pos": p, "rot": [0, 0, 0]}
    def load(ns): J("d=>EasyCAD.load(d)", {"name": "x", "nodes": ns}); settle(pg); u.fit(); J("EasyCAD.vp.view([0,0,1])"); pg.wait_for_timeout(500)
    load([box("甲", 60, 50, 20, [0, 0, 0]), box("乙", 40, 30, 15, [40, 0, 0]), box("丙", 20, 20, 10, [90, 0, 0])])
    tap(24, 5, 20); assert shown() and names() == ["甲", "乙"] and sel() == ["甲"], (names(), sel()); pg.hover(".menu button:has-text('乙')"); pg.wait_for_timeout(100); assert J("EasyCAD.vp.sels.map(s=>s.id)") == ["乙"]; u.shot("overlap"); pg.click(".menu button:has-text('乙')"); pg.wait_for_timeout(100); assert sel() == ["乙"] and not shown()
    tap(24, 5, 20); assert shown(); pg.keyboard.press("Escape"); pg.wait_for_timeout(100); assert sel() == ["甲"] and not shown() and J("EasyCAD.vp.sels.map(s=>s.id)") == ["甲"]  # 不選就維持最上面那件
    for x, w in ((-20, "甲"), (50, "乙"), (90, "丙")): tap(x, 5, 20 if w == "甲" else 15); assert not shown() and sel() == [w], (x, sel())
    pg.keyboard.down("Control"); tap(24, 5, 20); assert shown() and sel() == ["丙"]; pg.locator(".menu button:has-text('乙')").click(); pg.keyboard.up("Control"); pg.wait_for_timeout(100); assert sel() == ["丙", "乙"], sel()  # Ctrl 加選
    load([box("甲", 60, 50, 20, [0, 0, 0]), box("乙", 40, 30, 15, [0, 0, 30]), box("丙", 30, 20, 10, [0, 0, 45])]); tap(3, 4, 55); assert not shown() and sel() == ["丙"]  # 前後擋住或貼著
    load([box("p", 60, 60, 10, [0, 0, 0]), cyl("q", 8, 40, [0, 0, -10]), {"id": "a", "type": "cut", "name": "孔板", "p": {}, "in": ["p", "q"], "pos": [0, 0, 0], "rot": [0, 0, 0]}, cyl("軸", 8, 30, [0, 0, -10])]); tap(1, 1, 20); assert not shown() and sel() == ["軸"]
    load([box("甲", 60, 50, 20, [0, 0, 0]), box("乙", 60, 50, 20, [0, 0, 0]), box("丙", 20, 20, 60, [0, 0, -20])]); tap(3, 4, 40); assert shown() and sorted(names()) == sorted(["丙", "甲", "乙"]), names(); pg.keyboard.press("Escape")  # 完全重合、三件


def flow_align(u):
    """對齊後不能疊在一起：對齊的軸保持對齊，另一個水平方向移開；可改成重疊、一次復原、多件、黏合、孔軸"""
    pg = u.pg; J = pg.evaluate; live = lambda i: J("i=>{const b=EasyCAD.vp.box([i]);return [...b.min.toArray(),...b.max.toArray()].map(v=>+v.toFixed(3))}", i)
    box = lambda i, l, w, h, p, **k: {"id": i, "type": "box", "name": i, "p": {"l": l, "w": w, "h": h}, "in": [], "pos": p, "rot": [0, 0, 0], **k}
    def load(ids, ns): J("EasyCAD.checks.adjust.setApart(true)"); J("d=>EasyCAD.load(d)", {"name": "x", "nodes": ns}); settle(pg); u.fit(); J("l=>EasyCAD.select(l.map(id=>({id})))", ids); settle(pg)
    def al(k, t): pg.locator("#props .al").nth(k).locator(f"button:has-text('{t}')").click(); settle(pg)
    def apart(l): v = [live(i) for i in l]; return all(any(min(a[k + 3], b[k + 3]) - max(a[k], b[k]) < .01 for k in range(3)) for n, a in enumerate(v) for b in v[:n])
    AB = [box("a", 60, 50, 20, [0, 0, 0]), box("b", 20, 20, 10, [10, 70, 0])]
    for t, e in (("最大", 25), ("最小", -25), ("中心", 0)):  # Y 對齊後左右移開，剛好貼著
        load(["a", "b"], AB); al(1, t); b = live("b"); y = {"最大": b[4], "最小": b[1], "中心": (b[1] + b[4]) / 2}[t]; assert y == e and b[0] == 30 and live("a")[0] == -30, (t, b)
    u.shot("align"); J("document.activeElement.blur()"); pg.keyboard.press("Control+z"); settle(pg); assert live("b")[:3] == [0, 60, 0]
    al(1, "最大"); pg.click(".toast button:text-is('仍要重疊')"); settle(pg); assert live("b")[0] == 0 and live("b")[4] == 25  # 要挖洞時可以疊
    load(["a", "b"], AB); J("EasyCAD.checks.adjust.setApart(false)"); al(1, "最大"); assert live("b")[0] == 0  # 關閉不可重疊時照舊
    load(["a", "b"], [AB[0], box("b", 20, 20, 10, [100, 0, 0])]); al(1, "最大"); assert live("b")[0] == 90 and live("b")[4] == 25  # 本來就不會疊的不動
    load(["a", "b", "c", "d"], [*AB, box("c", 20, 20, 10, [12, -70, 0]), box("d", 30, 30, 10, [0, 120, 0])]); al(1, "最大"); assert apart("abcd") and all(live(i)[4] == 25 for i in "abcd"), [live(i) for i in "abcd"]
    load(["a", "b", "c"], [*AB, box("c", 20, 20, 10, [5, 150, 0])]); al(0, "中心"); al(1, "等距"); assert apart("abc"), [live(i) for i in "abc"]
    load(["a", "b"], [AB[0], AB[1] | {"glue": "g"}, box("c", 10, 10, 10, [10, 85, 0], glue="g")]); al(1, "中心"); b, c = live("b"), live("c"); assert apart("abc") and near(c[1] - b[1], 20), (b, c)  # 黏著的一起移
    load(["b"], [AB[0], box("b", 20, 20, 10, [10, 0, 60])]); pg.click("#props button:has-text('放到地面')"); settle(pg); assert live("b")[2] == 0 and apart("ab"), live("b")
    cyl = lambda i, d, h, p: {"id": i, "type": "cylinder", "name": i, "p": {"d": d, "h": h}, "in": [], "pos": p, "rot": [0, 0, 0]}
    load(["a", "s"], [box("p", 60, 60, 10, [0, 0, 0]), cyl("q", 8, 40, [0, 0, -10]), {"id": "a", "type": "cut", "name": "孔板", "p": {}, "in": ["p", "q"], "pos": [0, 0, 0], "rot": [0, 0, 0]}, cyl("s", 8, 30, [0, 70, -10])]); al(1, "中心"); assert live("s")[1] == -4 and live("s")[0] == -4, live("s")  # 放得進孔裡就不移開


def flow_ribbon(u):
    """工具列放不下的工具收進右側小箭頭；任何寬度都沒有被切掉的工具，選單點了有作用"""
    pg = u.pg; J = pg.evaluate; J("d=>EasyCAD.load(d)", THREE); settle(pg); names = J("[...document.querySelectorAll('#ribbon .grp .tool')].map(e=>e.textContent)")
    for w in (1920, 1500, 1346, 1280, 1100, 1024, 900):
        pg.set_viewport_size({"width": w, "height": 800}); pg.wait_for_timeout(250)
        r = J("""(()=>{const on=[...document.querySelectorAll('#ribbon .tool')].filter(e=>e.offsetWidth);return {bad:on.filter(e=>{const r=e.getBoundingClientRect(),t=document.elementFromPoint((r.left+r.right)/2,(r.top+r.bottom)/2);return r.left<0||r.right>innerWidth||!e.contains(t)}).map(e=>e.textContent),on:on.filter(e=>e.id!=='tool-more').map(e=>e.textContent),more:!!document.querySelector('#tool-more').offsetWidth,h:document.querySelector('#ribbon').offsetHeight}})()"""); assert not r["bad"] and r["h"] < 75 and r["more"] == (r["on"] != names), (w, r)
        if r["more"]:
            pg.click("#tool-more"); m = pg.locator(".menu button").evaluate_all("l=>l.map(e=>e.childNodes[e.querySelector('kbd')?e.childNodes.length-2:e.childNodes.length-1].textContent)"); assert r["on"] + m == names, (w, m); b = pg.locator(".menu").bounding_box(); assert b["x"] + b["width"] <= w and b["y"] > 60; u.shot(f"ribbon{w}"); pg.keyboard.press("Escape")
        else: assert w >= 1500
    pg.set_viewport_size({"width": 1100, "height": 800}); pg.mouse.move(400, 500); pg.wait_for_timeout(250); assert not pg.locator(".menu").count()
    pg.hover("#tool-more"); pg.wait_for_selector(".menu"); pg.wait_for_timeout(400); assert pg.locator(".menu").count() == 1; pg.hover(".menu button:has-text('量測')"); pg.wait_for_timeout(500); assert pg.is_visible(".menu"); pg.mouse.move(400, 500, steps=5); pg.wait_for_selector(".menu", state="detached")  # 移過去展開，移開收起
    on, off = (lambda: pg.is_visible(".menu") and J("document.querySelector('#tool-more').getAttribute('aria-expanded')") == "true"), (lambda: not pg.locator(".menu").count() and J("document.querySelector('#tool-more').getAttribute('aria-expanded')") == "false")
    away = lambda: (pg.mouse.move(400, 500), pg.wait_for_timeout(400)); tap = lambda: (pg.mouse.down(), pg.mouse.up(), pg.wait_for_timeout(400)); b = pg.locator("#tool-more").bounding_box(); go = lambda: pg.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
    go(); pg.wait_for_timeout(600); assert on(); tap(); assert off()  # 滑過展開後點一下：隱藏，不會又跳出來
    pg.mouse.move(b["x"] + 8, b["y"] + 20); pg.wait_for_timeout(300); assert off(); tap(); assert on(); tap(); assert off(); tap(); away(); assert on()  # 再點切換；點開的移開也留著
    go(); tap(); assert off(); away(); go(); pg.wait_for_timeout(100); assert on(); away(); assert off()  # 移開再移回來，恢復滑過展開
    go(); tap(); away(); assert on(); pg.keyboard.press("Escape"); pg.wait_for_timeout(100); assert off()  # 一滑過去就點：固定；Esc 收起
    go(); tap(); pg.mouse.click(400, 500); pg.wait_for_timeout(100); assert off()  # 點別處收起
    go(); tap(); pg.click(".menu button:has-text('剖面')"); assert pg.is_visible("#section-box") and off(); away(); go(); pg.wait_for_timeout(100); assert "使用中" in pg.inner_text(".menu button:has-text('剖面')"); pg.click(".menu button:has-text('剖面')"); assert not pg.is_visible("#section-box") and off(); away()
    pg.set_viewport_size({"width": 1500, "height": 900}); pg.wait_for_timeout(250); assert not pg.is_visible("#tool-more") and pg.is_visible("#ribbon .tool:has-text('剖面')")


def flow_place(u):
    """新零件不和現有零件疊在一起；可改放原位、一次復原、精靈整組移開"""
    pg = u.pg; J = pg.evaluate; S = """(()=>{const V=EasyCAD.vp,r=EasyCAD.S.doc.nodes,u=new Set(r.flatMap(n=>n.in||[])),b=r.filter(n=>!u.has(n.id)&&n.type!=='sketch').map(n=>V.box([n.id]));let k=0;b.forEach((p,i)=>b.slice(0,i).forEach(q=>{if(p.min.x<q.max.x-.05&&p.max.x>q.min.x+.05&&p.min.y<q.max.y-.05&&p.max.y>q.min.y+.05)k++}));return [b.length,k]})()"""
    for i, t in enumerate(("方塊", "圓柱", "方塊", "方塊", "圓柱")): u.tool(t); settle(pg); pg.wait_for_timeout(120); assert J(S) == [i + 1, 0], (t, J(S))
    assert J("EasyCAD.S.doc.nodes[0].pos") == [0, 0, 0]; u.shot("place"); J("document.activeElement.blur()"); pg.keyboard.press("Control+z"); settle(pg); assert J(S) == [4, 0]; pg.keyboard.press("Control+y"); settle(pg); assert J(S) == [5, 0]
    J("EasyCAD.load({name:'x',nodes:[]})"); settle(pg); u.tool("方塊"); settle(pg); J("EasyCAD.select([])")
    for i in range(3):
        J("document.activeElement.blur()"); pg.keyboard.press("p"); pg.wait_for_selector(".dlg.lib .card"); pg.fill(".dlg.lib input", "內六角"); pg.wait_for_timeout(300); pg.locator(".dlg.lib .card").first.dblclick(); pg.wait_for_selector(".dlg.lib", state="detached"); settle(pg); pg.wait_for_timeout(200); assert J(S) == [i + 2, 0], J(S)
    # 複製、貼上：不疊在一起、多件維持相對位置、連按也各自分開、一次復原
    def key(k): J("document.activeElement.blur()"); pg.keyboard.press(k)
    def calm(): settle(pg); pg.wait_for_timeout(300); settle(pg)
    P = "EasyCAD.S.doc.nodes.map(n=>n.pos)"
    J("d=>EasyCAD.load(d)", PLATES); settle(pg); n = J(S)[0]; J("EasyCAD.select([{id:'b'}])"); key("Control+d"); calm(); assert J(S) == [n + 1, 0], J(S); key("Control+d"); calm(); assert J(S) == [n + 2, 0]; key("Control+z"); calm(); assert J(S) == [n + 1, 0]
    J("EasyCAD.select([{id:'a'},{id:'b'}])"); key("Control+c"); key("Control+v"); calm(); assert J(S) == [n + 3, 0], J(S); p = J(P); assert all(near(p[-1][k] - p[-2][k], p[1][k] - p[0][k], .01) for k in range(3)), p; u.shot("paste")
    for _ in range(3): pg.keyboard.press("Control+v")
    calm(); assert J(S) == [n + 9, 0] and not u.errs(), J(S)
    J("EasyCAD.load({name:'乙',nodes:[]})"); settle(pg); key("Control+v"); calm(); assert J(P) == p[:2], J(P)  # 空專案保留原位
    J("EasyCAD.load({name:'x',nodes:[]})"); settle(pg); u.tool("方塊"); settle(pg); u.tool("圓柱"); settle(pg); assert J("EasyCAD.S.doc.nodes[1].pos[0]") != 0 or J("EasyCAD.S.doc.nodes[1].pos[1]") != 0; pg.locator(".toast button:text-is('改放原位')").last.click(); settle(pg); assert J("EasyCAD.S.doc.nodes[1].pos") == [0, 0, 0]
    J("EasyCAD.load({name:'x',nodes:[]})"); settle(pg); u.tool("方塊"); settle(pg); J("EasyCAD.select([])"); u.world(0, 0, 20); u.tool("圓柱"); settle(pg); assert J("EasyCAD.S.doc.nodes[1].pos") == [0, 0, 20]  # 點了面就貼在面上
    for w, ok in (("calibCubeTool", None), ("gearWizard", ".dlg footer .pri"), ("scotchYokeWizard", ".dlg footer .pri")):  # 整組一起移，彼此位置與運動軸心不變
        G = "(()=>{const u=new Set(EasyCAD.S.doc.nodes.flatMap(n=>n.in||[]));return EasyCAD.S.doc.nodes.filter(n=>!u.has(n.id)&&n.type!=='sketch'&&n.id!=='z').map(n=>{const b=EasyCAD.vp.box([n.id]),m=n.motion;return [b.min.x,b.min.y,b.max.x,b.max.y,m&&m.kind!=='slide'&&typeof m.cx==='number'?m.cx:null]})})()"
        def go(ok):
            for _ in range(8 if ok else 0):
                b = pg.locator(".modal .pri:visible")
                if not b.count(): return
                b.last.click(); pg.wait_for_timeout(150)
        def make(ns): J("d=>EasyCAD.load(d)", {"name": "x", "nodes": ns}); settle(pg); J("w=>import('/js/wizards.js').then(m=>{m[w]({vp:EasyCAD.vp,mo:EasyCAD.mo})})", w); go(ok); pg.wait_for_function("k=>EasyCAD.S.doc.nodes.length>k", arg=len(ns)); settle(pg); pg.wait_for_timeout(300); settle(pg); J("EasyCAD.mo.close()"); return J(G)
        p = make([]); q = make([{"id": "z", "type": "box", "name": "原有", "p": {"l": 60, "w": 60, "h": 10}, "in": [], "pos": [0, 0, 0], "rot": [0, 0, 0]}]); dx, dy = q[0][0] - p[0][0], q[0][1] - p[0][1]; assert len(p) == len(q) and abs(dx) + abs(dy) > 1, (w, p, q)
        for a, b in zip(p, q): assert all(abs(b[k] - a[k] - (dx, dy)[k % 2]) < .02 for k in range(4)) and (a[4] is None or b[4] is None or abs(b[4] - a[4] - dx) < .02) and (b[0] >= 30 or b[2] <= -30 or b[1] >= 30 or b[3] <= -30), (w, a, b, dx, dy)
        u.shot("place-" + w)
        if w == "gearWizard": x = J("EasyCAD.S.doc.nodes.find(n=>n.name==='從動齒輪').pos[0]"); assert "齒輪模數" in str(x), x  # 保留算式
    C = """(()=>{const t=document.querySelector('#toasts').getBoundingClientRect(),o=[...document.querySelectorAll('button,input,select,textarea,#viewbar,#cube-wrap,#sel-chip,#hint,.coach')].filter(e=>!e.closest('#toasts')).map(e=>[e,e.getBoundingClientRect()]).filter(([e,r])=>r.width&&r.height&&r.left<t.right&&r.right>t.left&&r.top<t.bottom&&r.bottom>t.top).map(([e])=>e.id||e.className||e.textContent);return [t.width,o,t.left>=0&&t.right<=innerWidth&&t.top>=0&&t.bottom<=innerHeight]})()"""
    for w, h in ((1500, 900), (1100, 700), (900, 650)):  # 通知不可蓋住按鈕
        pg.set_viewport_size({"width": w, "height": h}); J("EasyCAD.load({name:'x',nodes:[]})"); settle(pg); u.tool("方塊"); settle(pg); u.tool("圓柱"); settle(pg); pg.wait_for_timeout(500); r = J(C); assert r[0] and not r[1] and r[2], (w, r); u.shot(f"toast{w}")
        J("document.activeElement.blur()"); pg.keyboard.press("j"); pg.wait_for_timeout(400); r = J(C); assert not r[1] and r[2], (w, r); pg.keyboard.press("Escape")


def flow_through(u):
    """Tab 與右鍵選被擋住的面；移開重設、剖面切掉的選不到"""
    pg = u.pg; J = pg.evaluate; J("d=>EasyCAD.load(d)", PLATES); settle(pg); u.fit(); st = lambda: pg.inner_text("#st-main")
    N = "(()=>{const d=EasyCAD.vp.deep;if(!d)return null;const q=d.list[d.n];return [q.item.id,...q.item.d.faces[q.i].d.map(v=>Math.round(v)+0)]})()"
    P = "p=>{const v=new EasyCAD.vp.proxy.position.constructor(...p).project(EasyCAD.vp.cam),r=document.querySelector('#view canvas').getBoundingClientRect();return [r.left+(v.x+1)/2*r.width,r.top+(1-v.y)/2*r.height]}"
    at = J(P, [0, 0, 0])  # 底面中心，從等角看不到
    pg.mouse.move(700, 850); pg.keyboard.press("j"); pg.mouse.move(*at); pg.wait_for_timeout(100); assert J(N) is None
    pg.keyboard.press("Tab"); assert J(N) == ["a", 0, 0, -1], J(N); assert "第 2 / 2" in st(); pg.wait_for_timeout(100); u.shot("through"); pg.keyboard.press("Tab"); f = J(N); assert f[1:] != [0, 0, -1]
    pg.keyboard.press("Shift+Tab"); assert J(N) == ["a", 0, 0, -1]; pg.mouse.move(at[0] + 2, at[1]); pg.wait_for_timeout(60); assert J(N) == ["a", 0, 0, -1]; pg.mouse.move(at[0] + 12, at[1]); pg.wait_for_timeout(60); assert J(N) is None
    J("EasyCAD.select([])"); pg.keyboard.press("Escape"); J("EasyCAD.select([{id:'b'}])"); u.tool("貼附"); pg.mouse.move(*at); pg.keyboard.press("Tab"); J("EasyCAD.vp.setItems(EasyCAD.vp.items.map(({d,g,mesh,line,cap,...x})=>x))"); assert J(N) == ["a", 0, 0, -1]; pg.mouse.click(*at); settle(pg); pg.wait_for_function("EasyCAD.S.doc.nodes[1].pos[2]!==0"); n = J("EasyCAD.S.doc.nodes[1]"); assert n["pos"][2] == -10 and n["rot"] == [0, 0, 0], n  # 貼到底面：方向不變，整件在外側
    J("d=>EasyCAD.load(d)", PLATES); settle(pg); u.fit(); pg.keyboard.press("j"); u.world(70, 0, 10); at = J(P, [0, 0, 0]); pg.mouse.click(*at, button="right"); pg.locator(".menu button:has-text('底板：下面')").hover(); pg.wait_for_timeout(80); assert J("!!EasyCAD.vp.hovered"); u.shot("through-menu")
    pg.locator(".menu button:has-text('底板：下面')").click(); pg.locator("#hint .sides").wait_for(); settle(pg); assert J("EasyCAD.S.doc.nodes[1].pos[2]") == -10, J("EasyCAD.S.doc.nodes[1].pos")
    pg.click("#hint button:text-is('完成')"); J("d=>EasyCAD.load(d)", PLATES); settle(pg); u.fit(); pg.keyboard.press("j"); at = J(P, [0, 0, 0])
    n = J("a=>{const v=EasyCAD.vp,e={clientX:a[0],clientY:a[1]},V=v.proxy.position.constructor,q=v.through(e);const all=q.length;v.clip={distanceToPoint:p=>p.z-10};const cut=v.through(e).length;v.clip=null;return [all,cut]}", at); assert n[0] == 2 and n[1] == 1, n
    pg.keyboard.press("Escape"); pg.keyboard.press("m"); pg.mouse.move(*at); pg.keyboard.press("Tab"); assert J(N) == ["a", 0, 0, -1]; pg.mouse.click(*at); assert "面積 3,000" in pg.inner_text("#hint") or "面積 3000" in pg.inner_text("#hint"), pg.inner_text("#hint")


def flow_motion(u):
    """範例播放、暫停、拖曳角度、關閉歸位；自行設定旋轉"""
    pg = u.pg; pg.goto(pg.url.split("?")[0] + "?example=2-行星齒輪減速機"); pg.wait_for_function("window.EasyCAD?.vp.items.length>7"); settle(pg)
    M = "(()=>EasyCAD.vp.items.map(x=>[...x.g.matrix.elements]))()"; rest = pg.evaluate(M); pg.wait_for_selector("#motion-box:visible"); assert not pg.evaluate("EasyCAD.S.dirty")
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


def flow_assembly(u):
    """分解、組裝、列印排版與輸出"""
    pg = u.pg; M = "EasyCAD.vp.items.map(x=>[...x.g.matrix.elements])"
    B = "(()=>{const m=new Map();for(const x of EasyCAD.vp.items){const V=x.g.position.constructor,b=x.d.bbox;for(let i=0;i<8;i++){const p=new V(b[i&1][0],b[i>>1&1][1],b[i>>2][2]).applyMatrix4(x.g.matrix).toArray(),q=m.get(x.u)||[[1e9,1e9,1e9],[-1e9,-1e9,-1e9]];m.set(x.u,[q[0].map((v,k)=>Math.min(v,p[k])),q[1].map((v,k)=>Math.max(v,p[k]))])}}return [...m.values()]})()"
    for k, name in ((1, "1-步進馬達支架"), (2, "2-行星齒輪減速機")):
        pg.goto(u.pg.url.split("?")[0] + "?example=" + name); pg.wait_for_function("window.EasyCAD?.vp.items.length>4"); settle(pg); rest = pg.evaluate(M)
        pg.click("#mode-tabs button:has-text('分解')"); pg.wait_for_timeout(1100); u.shot(f"explode{k}"); b = pg.evaluate(B)
        for i, p in enumerate(b):
            for q in b[:i]: assert any(p[1][a] < q[0][a] + .01 or q[1][a] < p[0][a] + .01 for a in range(3)), (name, p, q)
        if k == 1:  # 馬達在支架板後方，須往後退而不是穿過板子
            o = pg.evaluate("Object.fromEntries([...EasyCAD.asm.off].map(([u,v])=>[EasyCAD.S.doc.nodes.find(n=>n.id===u).name,v.y]))"); y = {n: v for n, v in o.items()}; assert y["步進馬達"] > 0 > y["同步帶輪"] > min(v for n, v in y.items() if "螺絲" in n), o
        pg.click("#mode-tabs button:has-text('組裝')"); pg.wait_for_timeout(1100); assert pg.evaluate(M) == rest, name
        pg.click("#mode-tabs button:has-text('列印')"); settle(pg); pg.wait_for_timeout(600); pg.wait_for_function("document.querySelector('#mode-box').innerText.includes('勾選要列印')"); u.shot(f"print{k}"); assert "勾選要列印" in pg.inner_text("#mode-box")
    assert "列印 6 件" in pg.inner_text("#mode-box") and pg.evaluate("EasyCAD.vp.items.length") == 6 and not pg.evaluate("EasyCAD.S.dirty")
    pg.select_option("#mode-box select", "180"); settle(pg); pg.wait_for_timeout(500); assert "分 2 盤" in pg.inner_text("#mode-box"), pg.inner_text("#mode-box"); u.shot("plates")
    for ext in ("zip", "3mf"):
        if ext == "3mf": pg.select_option("#mode-box select", "256"); settle(pg)
        pg.click("#mode-box button:has-text('輸出列印檔')"); assert pg.input_value("#ex-w") == "print"
        if ext == "zip" and pg.locator("#ex-p").count(): pg.select_option("#ex-p", "std")
        with pg.expect_download() as d: pg.click(".dlg footer .pri")
        assert d.value.suggested_filename.endswith("." + ext), d.value.suggested_filename; pg.wait_for_selector(".modal", state="detached")
    pg.click(".row:has-text('行星架')"); settle(pg); pg.select_option("#mk-make", "buy"); settle(pg); pg.wait_for_timeout(400); assert "列印 5 件" in pg.inner_text("#mode-box"); pg.click("button[aria-label^='復原']"); settle(pg); pg.wait_for_timeout(400); assert "列印 6 件" in pg.inner_text("#mode-box")
    pg.evaluate("document.activeElement.blur()"); pg.keyboard.press("Space"); pg.wait_for_timeout(900); assert pg.evaluate("EasyCAD.asm.mode==='asm' && EasyCAD.mo.playing && EasyCAD.vp.items.length>7")
    pg.click("#mode-tabs button:has-text('分解')"); pg.wait_for_timeout(900); assert not pg.evaluate("EasyCAD.mo.playing"); pg.keyboard.press("m"); pg.wait_for_timeout(300); assert pg.evaluate("EasyCAD.asm.mode") == "asm" and pg.evaluate(M) == rest
    pg.keyboard.press("Escape"); pg.click("#mode-tabs button:has-text('列印')"); settle(pg); u.tool("剖面"); pg.wait_for_timeout(200); u.shot("dock"); pg.evaluate("EasyCAD.load({name:'x',nodes:[]})"); settle(pg); assert not pg.is_visible("#mode-tabs") and not pg.is_visible("#mode-box")


def flow_examples(u):
    """範例圖庫分類、全部可開啟、畫面姿態與核心一致、外購件改印"""
    from easycad import motion
    from easycad.engine import Evaluator
    pg = u.pg; root = Path(__file__).resolve().parent.parent / "examples"; base = pg.url.split("?")[0]
    files = sorted(root.glob("*.ecad"), key=lambda p: int(p.name.split("-")[0]))
    pg.goto(base); pg.wait_for_selector(".tile"); pg.wait_for_timeout(400); u.shot("gallery"); cats = pg.locator(".start .cats button").all_inner_texts()
    pg.click(".start .cats button:has-text('全部')"); pg.wait_for_function("n=>document.querySelectorAll('.ex').length===n", arg=len(files)); assert len(files) > 100 and len(cats) >= 12, (len(files), cats)
    pg.click(".start .cats button:has-text('齒輪機構')"); pg.wait_for_timeout(300); n = pg.locator(".ex").count(); assert 0 < n < 100, n
    pg.fill(".start .search input", "行星齒輪減速機"); pg.wait_for_timeout(400); pg.locator(".ex").first.click(); pg.wait_for_selector(".modal", state="detached"); settle(pg); pg.click("#btn-home"); pg.wait_for_selector(".recent.last"); assert "行星齒輪減速機" in pg.inner_text(".recent.last"); pg.keyboard.press("Escape")
    files = [f for f in files if int(f.name.split("-")[0]) <= 18] + files[18::25]  # 新目錄抽樣；全部內容由 check_examples.py 檢查
    for f in files:
        pg.evaluate("n=>fetch('api/projects/'+encodeURIComponent(n)+'?example=true').then(r=>r.json()).then(d=>EasyCAD.load(d))", f.stem); settle(pg); assert not u.errs(), f.stem
        ev = Evaluator(json.loads(f.read_text(encoding="utf-8"))).run(); mo = motion.collect(ev)[0]; assert pg.evaluate("Object.keys(EasyCAD.mo.map).length") == len(mo), f.stem
        if not mo: continue
        got = pg.evaluate("(()=>{EasyCAD.mo.t=.3;EasyCAD.mo.apply();return EasyCAD.vp.items.map(x=>[x.id,x.k,[...x.g.matrix.elements],[...x.m.elements]])})()")
        for i, k, a, m in got:
            T = lambda q: [[q[c * 4 + r] for c in range(4)] for r in range(4)]
            want = (motion.pose(mo[i], k, .3) if i in mo else [[float(r == c) for c in range(4)] for r in range(4)]); w = [[sum(want[r][j] * T(m)[j][c] for j in range(4)) for c in range(4)] for r in range(4)]
            assert max(abs(w[r][c] - T(a)[r][c]) for r in range(3) for c in range(4)) < 1e-4, (f.stem, i, k)
    pg.evaluate("n=>fetch('api/projects/'+encodeURIComponent(n)+'?example=true').then(r=>r.json()).then(d=>EasyCAD.load(d))", "2-行星齒輪減速機"); settle(pg)
    pg.click("#mode-tabs button:has-text('列印')"); pg.wait_for_function("document.querySelector('#mode-box').innerText.includes('列印 6 件')"); assert pg.locator("#mode-box .pk em:text-is('外購件')").count() == 2; pg.check("#mode-box .pk label:has-text('M5 螺絲') input"); settle(pg); pg.wait_for_function("document.querySelector('#mode-box').innerText.includes('列印 12 件')", timeout=60000)
    assert pg.evaluate("EasyCAD.S.doc.nodes.find(n=>n.name==='M5 螺絲').p.thread") is True; pg.wait_for_timeout(500); u.shot("printscrew"); pg.uncheck("#mode-box .pk label:has-text('M5 螺絲') input"); settle(pg); pg.wait_for_timeout(400); assert "列印 6 件" in pg.inner_text("#mode-box") and pg.evaluate("EasyCAD.S.doc.nodes.find(n=>n.name==='M5 螺絲').p.thread") is False
    pg.uncheck("#mode-box .pk label:has-text('行星輪') input"); settle(pg); pg.wait_for_function("document.querySelector('#mode-box').innerText.includes('列印 3 件')")


def flow_p3c(u):
    """P3C 專案輸出：支撐、膚色、噴嘴選擇與設定記憶"""
    import zipfile
    pg = u.pg; pg.goto(pg.url.split("?")[0] + "?example=2-行星齒輪減速機"); pg.wait_for_function("window.EasyCAD?.vp.items.length>0"); settle(pg)
    if not pg.evaluate("fetch('api/info').then(r=>r.json()).then(i=>i.studio)"): print("   （未安裝 Bambu Studio，略過）"); return
    def go(prep=lambda: None):
        pg.click("#right-actions .pri"); pg.wait_for_selector("#ex-p"); prep()
        with pg.expect_download(timeout=40000) as d: pg.click(".dlg footer .pri")
        pg.wait_for_selector(".modal", state="detached"); return json.loads(zipfile.ZipFile(d.value.path()).read("Metadata/project_settings.config"))
    j = go(lambda: u.shot("p3c")); assert j["enable_support"] == "1" and "enable_support" in j["different_settings_to_system"][0] and j["nozzle_diameter"] == ["0.2"] and j["prime_volume_mode"] == "Saving"
    def alt(): pg.uncheck("#ex-s"); pg.select_option("#ex-p", "0.4"); pg.evaluate("(()=>{const i=document.querySelector('.spools input');i.value='#e0b090';i.dispatchEvent(new Event('change'))})()")
    go(alt); pg.reload(); pg.wait_for_function("window.EasyCAD?.vp.items.length>0"); settle(pg); j = go(); assert j["enable_support"] == "0" and j["nozzle_diameter"] == ["0.4"] and j["filament_colour"][5] == "#E0B090", j["filament_colour"]


def flow_advanced(u):
    """指令搜尋、剪貼、對齊、批次尺寸、停用特徵、拖曳調值、方案、檢查、版本紀錄"""
    pg = u.pg; J = pg.evaluate; ids = lambda q: J("q=>EasyCAD.select(EasyCAD.S.doc.nodes.filter(n=>n.type===q).map(n=>({id:n.id})))", q); blur = lambda: J("document.activeElement.blur()")
    for _ in range(3): u.tool("方塊"); settle(pg); pg.keyboard.press("Escape")
    ids("box"); settle(pg); f = pg.locator("#props .sec:text-is('共同尺寸') ~ .fld input").first; f.fill("+=5"); f.press("Enter"); assert near(u.vol(), 3 * 45 * 30 * 20), u.vol()
    J("(()=>{const d=JSON.parse(JSON.stringify(EasyCAD.S.doc));d.nodes.forEach((n,i)=>n.pos=[[0,0,7],[90,3,2],[50,8,1]][i]);EasyCAD.load(d)})()"); settle(pg); ids("box"); settle(pg); pg.click("button:has-text('放到地面')"); settle(pg); assert J("EasyCAD.S.doc.nodes.map(n=>n.pos[2])") == [0, 0, 0]
    pg.locator("#props .al button:has-text('等距')").nth(1).click(); settle(pg); y = sorted(J("EasyCAD.S.doc.nodes.map(n=>n.pos[1])")); assert near(y[1], 4), y
    pg.locator("#props .al").nth(1).locator("button:has-text('中心')").click(); settle(pg); y = J("EasyCAD.S.doc.nodes.map(n=>n.pos[1])"); assert max(y) - min(y) < 1e-6, y
    blur(); pg.keyboard.press("Control+c"); pg.keyboard.press("Control+v"); settle(pg); assert J("EasyCAD.S.doc.nodes.length") == 6 and J("new Set(EasyCAD.S.doc.nodes.map(n=>n.id)).size") == 6
    pg.wait_for_timeout(300); settle(pg); pg.locator(".toast button:text-is('改放原位')").last.click(); settle(pg); u.tool("檢查"); pg.wait_for_function("EasyCAD.checks.res&&!EasyCAD.checks.busy&&document.querySelectorAll('#check-box .ck.hit').length===3"); u.shot("clash"); u.tool("檢查"); assert not pg.is_visible("#check-box")
    J("EasyCAD.load({name:'甲',params:[{name:'寬',expr:40}],nodes:[{id:'a',type:'box',name:'板',p:{l:'寬',w:30,h:20},in:[],pos:[0,0,0],rot:[0,0,0]}]})"); settle(pg); J("EasyCAD.select([{id:'a'}])"); settle(pg); u.fit(); u.world(20, -15, 10); u.tool("圓角"); settle(pg); v = u.vol(); assert v < 24000
    pg.uncheck("#props label.chk:has-text('啟用此特徵') input"); assert near(u.vol(), 24000), u.vol(); pg.check("#props label.chk:has-text('啟用此特徵') input"); assert near(u.vol(), v)
    b = pg.locator("#props .fld:has(label:text-is('半徑')) label").bounding_box(); x, y = b["x"] + 6, b["y"] + 6; pg.mouse.move(x, y); pg.mouse.down(); pg.mouse.move(x + 10, y, steps=3); pg.mouse.up(); assert u.vol() < v
    sch = lambda t: (pg.locator("#var-tools button").first.click(), pg.click(f".menu button:has-text('{t}')"))
    sch("存成方案"); pg.fill(".dlg input", "窄版"); pg.keyboard.press("Enter"); pg.wait_for_selector(".modal", state="detached"); g = pg.locator("#vars .var input").nth(1); g.fill("60"); g.press("Tab"); settle(pg); assert u.vol() > 30000; sch("窄版"); assert u.vol() < 24000
    blur(); pg.keyboard.press("Control+c"); J("EasyCAD.S.dirty=false"); J("EasyCAD.load({name:'乙',nodes:[]})"); settle(pg); pg.keyboard.press("Control+v"); settle(pg); assert J("EasyCAD.S.doc.params.map(p=>p.name)") == ["寬"] and not u.errs()  # 跨專案帶入變數
    pg.keyboard.press("Control+s"); pg.fill(".dlg input", "版本測試"); pg.keyboard.press("Enter"); pg.wait_for_selector(".modal", state="detached"); g = pg.locator("#vars .var input").nth(1); g.fill("50"); g.press("Tab"); settle(pg); blur(); pg.keyboard.press("Control+s"); pg.wait_for_function("!EasyCAD.S.dirty")
    pg.keyboard.press("Control+k"); pg.fill(".palette input", "版本紀錄"); pg.wait_for_timeout(300); pg.keyboard.press("Enter"); pg.wait_for_selector(".modal:has-text('版本紀錄：')"); u.shot("history"); pg.locator(".modal .pickrow button").first.click(); pg.wait_for_function("String(EasyCAD.S.doc.params[0]?.expr)==='40'")


if miss := [a for a in args if f"flow_{a}" not in globals()]: sys.exit(f"沒有這個流程：{miss}")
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
