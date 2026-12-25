"""產生 examples/ 內的三個參數化範例。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from easycad.engine import Evaluator, describe_edge, describe_face  # noqa: E402
from easycad.meshio import bounds  # noqa: E402


class Doc:
    def __init__(self, name, desc, **params):
        self.d = {"name": name, "desc": desc, "params": [{"name": k, "expr": v} for k, v in params.items()], "nodes": []}
        self.i = 0

    def add(self, type, name, p=None, ins=(), **k):
        self.i += 1
        n = {"id": f"n{self.i}", "type": type, "name": name, "visible": True, "p": p or {}, "in": list(ins), **k}
        if type != "sketch":
            n.setdefault("pos", [0, 0, 0])
            n.setdefault("rot", [0, 0, 0])
        self.d["nodes"].append(n)
        return n["id"]

    def refs(self, nid, kind, pred):
        ev = Evaluator(self.d).run()
        if ev.errors:
            raise SystemExit(f"{self.d['name']}: {ev.errors}")
        s = ev.vals[nid].shape
        fn = describe_face if kind == "face" else describe_edge
        out = [{"node": nid, **fn(x), "bb": bounds(s)} for x in (s.faces() if kind == "face" else s.edges()) if pred(x)]
        assert out, f"no {kind} matched on {nid}"
        return out

    def save(self, file):
        ev = Evaluator(self.d).run()
        assert not ev.errors, ev.errors
        assert not ev.param_errors, ev.param_errors
        path = ROOT / "examples" / f"{file}.ecad"
        if path.exists():  # 保留既有縮圖
            self.d["thumb"] = json.loads(path.read_text(encoding="utf-8")).get("thumb")
        path.write_text(json.dumps(self.d, ensure_ascii=False), encoding="utf-8")
        print("ok", file, len(self.d["nodes"]), "features")


class Sk:
    """以程式建立含約束的草圖。"""

    def __init__(self):
        self.s = {"points": {}, "entities": [], "constraints": []}

    def con(self, t, *refs, value=None, **k):
        c = {"id": f"c{len(self.s['constraints'])}", "type": t, "refs": list(refs), **k}
        if value is not None:
            c["value"] = value
        self.s["constraints"].append(c)

    def pt(self, x, y, fix=False):
        i = f"p{len(self.s['points'])}"
        self.s["points"][i] = [x, y]
        if fix:
            self.con("fix", i, at=[x, y])
        return i

    def ent(self, t, *p, **k):
        i = f"e{len(self.s['entities'])}"
        self.s["entities"].append({"id": i, "type": t, "p": list(p), **k})
        return i

    def crect(self, w, h, wv, hv, x=0, y=0, center=None):
        """中心矩形，寬高由算式 wv/hv 決定。"""
        o = center or self.pt(x, y, True)
        a, b, c, d = (self.pt(x + sx * w / 2, y + sy * h / 2) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)))
        e = [self.ent("line", *q) for q in ((a, b), (b, c), (c, d), (d, a))]
        for i, q in enumerate(e):
            self.con("vertical" if i % 2 else "horizontal", q)
        self.con("midpoint", o, self.ent("line", a, c, aux=True))
        if center is None:
            self.ent("circle", o, r=1, aux=True)
            self.con("radius", self.s["entities"][-1]["id"], value=1)
        self.con("length", e[0], value=wv)
        self.con("length", e[1], value=hv)
        return o

    def circle(self, p, r, dia):
        e = self.ent("circle", p, r=r)
        self.con("diameter", e, value=dia)
        return e


Z = lambda s: lambda f: f.geom_type.name == "PLANE" and f.normal_at().Z * s > .99

# ================= 1. 步進馬達支架 =================
d = Doc("步進馬達支架", "NEMA 17 馬達 L 型支架，含加強肋與可調長孔。\n修改左側變數即可更換板厚、寬度或孔距。",
        板厚=5, 寬度=64, 底座長=60, 立板高=58, 孔距=31, 軸心高="板厚 + 26", 底孔=5.5)
s = Sk(); s.crect(64, 60, "寬度", "底座長")
a = d.add("sketch", "底座輪廓", {"plane": "XY", "offset": 0}, sk=s.s)
base = d.add("extrude", "底座", {"op": "new", "height": "板厚"}, [a], pos=[0, "底座長/2 - 板厚", 0])
wall = d.add("box", "立板", {"l": "寬度", "w": "板厚", "h": "立板高"}, pos=[0, "-板厚/2", 0])
ribs = [d.add("wedge", n, {"l": "底座長 - 板厚 - 8", "t": 5, "w": 4, "h": "立板高 - 板厚 - 10"}, pos=[f"{q}*(寬度/2 - 2)", "(底座長 - 板厚 - 8)/2", "板厚"], rot=[0, 0, 90])
        for n, q in (("左加強肋", -1), ("右加強肋", 1))]
b = d.add("fuse", "支架本體", {}, [base, wall, *ribs])
top = d.refs(b, "edge", lambda e: e.geom_type.name == "LINE" and abs(abs((e % .5).Y) - 1) < 1e-3 and abs(abs((e @ .5).X) - 32) < .1 and (e @ .5).Z > 57 and e.length < 6)
f1 = d.add("fillet", "立板圓角", {"r": 8, "edges": "pick", "refs": top}, [b])
bot = d.refs(f1, "edge", lambda e: e.geom_type.name == "LINE" and abs((e % .5).Z) > .99 and (e @ .5).Y > 54.9)
f2 = d.add("fillet", "底座圓角", {"r": 6, "edges": "pick", "refs": bot}, [f1])
face = d.refs(f2, "face", lambda f: f.geom_type.name == "PLANE" and f.normal_at().Y < -.99)[0]
s = Sk()
o = s.pt(0, 31, True); s.s["constraints"].clear()
g = s.pt(0, 0, True)
s.con("dx", g, o, value=0); s.con("dy", g, o, value="軸心高")
s.ent("circle", g, r=1, aux=True); s.con("radius", "e0", value=1)
s.circle(o, 11.5, 23)
hs = []
for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
    q = s.pt(sx * 15.5, 31 + sy * 15.5)
    s.con("dx", *((o, q) if sx > 0 else (q, o)), value="孔距/2"); s.con("dy", *((o, q) if sy > 0 else (q, o)), value="孔距/2")
    s.circle(q, 1.7, 3.4)
c = d.add("sketch", "馬達孔位", {"plane": "XZ", "offset": "板厚"}, sk=s.s)
cut = d.add("extrude", "馬達孔", {"op": "cut", "extent": "blind", "height": "板厚 * 2", "reverse": True}, [c, f2])
s = Sk(); og = s.pt(0, 0, True); s.ent("circle", og, r=1, aux=True); s.con("radius", "e0", value=1)
for sx in (-1, 1):
    p1, p2 = s.pt(sx * 16, 18), s.pt(sx * 16, 38)
    A = [s.pt(sx * 16 + q * 2.75, y) for q, y in ((1, 38), (-1, 38), (-1, 18), (1, 18))]
    e1 = s.ent("arc", p2, A[0], A[1]); l1 = s.ent("line", A[1], A[2]); e2 = s.ent("arc", p1, A[2], A[3]); l2 = s.ent("line", A[3], A[0])
    for l in (l1, l2):
        for e in (e1, e2):
            s.con("tangent", l, e)
    s.con("radius", e1, value="底孔/2")
    s.con("dx", *((og, p1) if sx > 0 else (p1, og)), value="寬度/4"); s.con("dy", og, p1, value="底座長*0.3"); s.con("dx", p1, p2, value=0); s.con("dy", p1, p2, value="底座長*0.33")
c = d.add("sketch", "調整長孔輪廓", {"plane": "XY", "offset": 0}, sk=s.s)
body = d.add("extrude", "支架", {"op": "cut", "extent": "blind", "height": "板厚 * 2", "both": True}, [c, cut], color="#ee7b30", material="petg")
d.add("part", "步進馬達", {"part": "nema", "size": "NEMA 17", "L": 40, "sl": 24}, pos=[0, 0, "軸心高"], rot=[90, 0, 0])
d.add("part", "同步帶輪", {"part": "gt2", "z": 20, "w": 6, "bore": 5, "flange": True}, pos=[0, "-板厚 - 3", "軸心高"], rot=[90, 0, 0])
sc = d.add("part", "M3 螺絲", {"part": "shcs", "size": "M3", "L": 8, "thread": False}, pos=["-孔距/2", "-板厚", "軸心高 - 孔距/2"], rot=[90, 0, 0])
d.add("linear", "馬達固定螺絲", {"nx": 2, "dx": "孔距", "ny": 1, "dy": 0, "nz": 2, "dz": "孔距", "merge": False}, [sc], color="#2b3038", material="steel")
d.save("1-步進馬達支架")

# ================= 2. 行星齒輪減速機 =================
d = Doc("行星齒輪減速機", "太陽輪 18 齒、行星輪 18 齒、內齒環 54 齒，減速比 4:1。\n改變「模數」會同步縮放整組齒輪與行星架，按播放可看運轉。",
        模數=1.5, 太陽齒=18, 行星齒=18, 齒寬=12, 內環齒="太陽齒 + 2*行星齒", 中心距="模數*(太陽齒 + 行星齒)/2", 外徑="模數*內環齒 + 2.5*模數 + 14", 減速比="1 + 內環齒/太陽齒")
ring = d.add("part", "內齒環", {"part": "ringgear", "m": "模數", "z": "內環齒", "h": "齒寬", "wall": 7, "back": .1}, rot=[0, 0, "180/內環齒"])
ears = d.add("cylinder", "固定耳", {"d": 14, "h": "齒寬", "angle": 360}, pos=["外徑/2 + 1", 0, 0])
ear4 = d.add("polar", "固定耳 ×6", {"count": 6, "angle": 360, "axis": "z", "cx": 0, "cy": 0, "cz": 0, "merge": True}, [ears])
bore = d.add("cylinder", "內部淨空", {"d": "模數*內環齒 + 2.5*模數 + 3", "h": "齒寬 + 2", "angle": 360}, pos=[0, 0, -1])
ear5 = d.add("cut", "固定耳修整", {}, [ear4, bore])
h0 = d.add("fuse", "齒環外殼", {}, [ring, ear5])
hh = d.add("cylinder", "固定孔", {"d": 5.5, "h": "齒寬 + 2", "angle": 360}, pos=["外徑/2 + 2", 0, -1])
hp = d.add("polar", "固定孔 ×6", {"count": 6, "angle": 360, "axis": "z", "cx": 0, "cy": 0, "cz": 0, "merge": False}, [hh])
d.add("cut", "齒環", {}, [h0, hp], color="#3f5f8f", material="aluminum")
d.add("part", "太陽輪", {"part": "spur", "m": "模數", "z": "太陽齒", "h": "齒寬", "bore": 8, "hub_d": 16, "hub_h": 8, "key": True, "back": .1, "pa": "20"}, color="#cfa64a", material="brass", motion={"kind": "rotate", "axis": "z", "cx": 0, "cy": 0, "cz": 0, "ratio": 1})
pl = d.add("part", "行星輪", {"part": "spur", "m": "模數", "z": "行星齒", "h": "齒寬 - 0.6", "bore": 10, "hub_d": 0, "hub_h": 0, "key": False, "back": .1, "pa": "20"}, pos=["中心距", 0, .3], rot=[0, 0, "180/行星齒"])
d.add("polar", "行星輪 ×3", {"count": 3, "angle": 360, "axis": "z", "cx": 0, "cy": 0, "cz": 0, "merge": False}, [pl], color="#d3d8de", material="steel",
      motion={"kind": "planet", "axis": "z", "cx": 0, "cy": 0, "cz": 0, "ratio": "1/減速比", "spin": "1/減速比 - (1 - 1/減速比)*太陽齒/行星齒"})
disc = d.add("cylinder", "行星架圓盤", {"d": "中心距*2 + 24", "h": 6, "angle": 360}, pos=[0, 0, -7])
pin = d.add("cylinder", "行星軸", {"d": 9.9, "h": "齒寬 + 3", "angle": 360}, pos=["中心距", 0, -2])
pin3 = d.add("polar", "行星軸 ×3", {"count": 3, "angle": 360, "axis": "z", "cx": 0, "cy": 0, "cz": 0, "merge": False}, [pin])
out = d.add("cylinder", "輸出軸", {"d": 15, "h": 26, "angle": 360}, pos=[0, 0, -32])
cc = d.add("fuse", "行星架毛坯", {}, [disc, pin3, out])
sl = d.add("cylinder", "減重孔", {"d": 13, "h": 10, "angle": 360}, pos=["中心距*cos(60)", "中心距*sin(60)", -9])
sl3 = d.add("polar", "減重孔 ×3", {"count": 3, "angle": 360, "axis": "z", "cx": 0, "cy": 0, "cz": 0, "merge": False}, [sl])
car = d.add("cut", "行星架切削", {}, [cc, sl3])
d.add("chamfer", "行星架", {"dist": .6, "edges": "ends"}, [car], color="#d2453c", material="aluminum", motion={"kind": "rotate", "axis": "z", "cx": 0, "cy": 0, "cz": 0, "ratio": "1/減速比"})
d.add("part", "輸出軸承 6002", {"part": "bearing", "size": "6002", "seal": "橡膠 2RS"}, pos=[0, 0, -17])
bo = d.add("part", "M5 螺絲", {"part": "shcs", "size": "M5", "L": 20, "thread": False}, pos=["外徑/2 + 2", 0, "齒寬"])
d.add("polar", "M5 螺絲 ×6", {"count": 6, "angle": 360, "axis": "z", "cx": 0, "cy": 0, "cz": 0, "merge": False}, [bo], color="#2b3038", material="steel")
d.save("2-行星齒輪減速機")

# ================= 3. 樹莓派外殼 =================
d = Doc("樹莓派 4B 外殼", "含連接埠開口、散熱風扇與可拆上蓋。\n將「上蓋抬升」設為 0 可檢視組合狀態。",
        壁厚=2, 間隙=1.6, 內高=24, 柱高=4, 上蓋抬升=30, 外長="85 + 2*(間隙 + 壁厚)", 外寬="56 + 2*(間隙 + 壁厚)", 板面="壁厚 + 柱高 + 1.4")
s = Sk(); s.crect(92, 63, "外長", "外寬")
a = d.add("sketch", "外殼輪廓", {"plane": "XY", "offset": 0}, sk=s.s)
b = d.add("extrude", "外殼毛坯", {"op": "new", "height": "內高 + 壁厚"}, [a])
b = d.add("fillet", "外圓角", {"r": 5, "edges": "vertical"}, [b])
b = d.add("shell", "薄殼", {"thickness": "壁厚", "refs": d.refs(b, "face", Z(1))}, [b])
b = d.add("chamfer", "底部倒角", {"dist": .8, "edges": "bottom"}, [b])
t = d.add("tube", "電路板柱", {"do": 6, "di": 2.5, "h": "柱高 + 0.5"}, pos=[-39, -24.5, "壁厚 - 0.5"])
t = d.add("linear", "電路板柱 ×4", {"nx": 2, "dx": 58, "ny": 2, "dy": 49, "nz": 1, "dz": 0, "merge": False}, [t])
b = d.add("fuse", "外殼與柱", {}, [b, t])
cuts = [d.add("box", n, {"l": 12, "w": w, "h": h}, pos=["外長/2", y, "板面 - 0.3"]) for n, w, h, y in (("網路孔開口", 17, 14.2, 17.75), ("USB3 開口", 14.4, 16.7, -1), ("USB2 開口", 14.4, 16.7, -19))]
cuts += [d.add("box", n, {"l": w, "w": 10, "h": h}, pos=[x, "-外寬/2", "板面 - 1"]) for n, w, h, x in (("電源開口", 12, 7, -31.3), ("HDMI 0 開口", 10, 6, -16.5), ("HDMI 1 開口", 10, 6, -3))]
v = d.add("box", "側面通風孔", {"l": 2, "w": 10, "h": 12}, pos=[-18, "外寬/2", "壁厚 + 8"])
cuts.append(d.add("linear", "側面通風孔 ×9", {"nx": 9, "dx": 5, "ny": 1, "dy": 0, "nz": 1, "dz": 0, "merge": False}, [v]))
b = d.add("cut", "下殼", {}, [b, *cuts], color="#3b424d", material="petg")
s = Sk(); s.crect(92, 63, "外長", "外寬")
a = d.add("sketch", "上蓋輪廓", {"plane": "XY", "offset": "內高 + 壁厚 + 上蓋抬升"}, sk=s.s)
l = d.add("extrude", "上蓋板", {"op": "new", "height": "壁厚"}, [a])
l = d.add("fillet", "上蓋圓角", {"r": 5, "edges": "vertical"}, [l])
s = Sk(); o = s.crect(88, 59, "外長 - 2*壁厚 - 0.4", "外寬 - 2*壁厚 - 0.4"); s.crect(84, 55, "外長 - 2*壁厚 - 3.4", "外寬 - 2*壁厚 - 3.4", center=o)
a = d.add("sketch", "上蓋止口", {"plane": "XY", "offset": "內高 + 壁厚 + 上蓋抬升"}, sk=s.s)
l = d.add("extrude", "上蓋與止口", {"op": "join", "height": 2.5, "reverse": True}, [a, l])
s = Sk(); og = s.pt(0, 0, True); s.ent("circle", og, r=1, aux=True); s.con("radius", "e0", value=1)
o = s.pt(-14, 0); s.con("dx", o, og, value=14); s.con("dy", og, o, value=0); s.circle(o, 18.5, 37)
for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
    q = s.pt(-14 + sx * 16, sy * 16)
    s.con("dx", *((o, q) if sx > 0 else (q, o)), value=16); s.con("dy", *((o, q) if sy > 0 else (q, o)), value=16)
    s.circle(q, 1.7, 3.4)
a = d.add("sketch", "風扇開孔", {"plane": "face", "offset": 0, "ref": d.refs(l, "face", Z(1))[0]}, sk=s.s)
l = d.add("extrude", "風扇孔", {"op": "cut", "extent": "through", "reverse": True}, [a, l])
l = d.add("chamfer", "上蓋倒角", {"dist": .7, "edges": "pick", "refs": d.refs(l, "edge", lambda e: abs(e.bounding_box().min.Z - 58) < 1e-3 and e.length > 7 and max(abs((e @ .5).X), abs((e @ .5).Y) + 14.5) > 40)}, [l])
tx = d.add("text", "字樣", {"text": "Pi 4", "size": 13, "h": 1.2, "font": "Arial"}, pos=[25, 0, "內高 + 2*壁厚 + 上蓋抬升 - 0.2"], rot=[0, 0, 90])
d.add("fuse", "上蓋", {}, [l, tx], color="#2a9d9a", material="petg")
d.add("part", "Raspberry Pi 4B", {"part": "rpi"}, pos=[0, 0, "壁厚 + 柱高"])
d.add("part", "40 mm 風扇", {"part": "fan", "size": "40"}, pos=[-14, 0, "內高 + 2*壁厚 + 上蓋抬升 + 10"])
d.save("3-樹莓派外殼")
