"""產生 examples/ 1、2 號參數化範例。用法：make_examples.py [編號]；預設只補缺少的"""
import sys

from _doc import Doc, Sk, Z, wanted


def e1():
    """步進馬達支架"""
    d = Doc("步進馬達支架", "NEMA 17 馬達 L 型支架，含加強肋與可調長孔。\n修改左側變數即可更換板厚、寬度或孔距。", "電子創客",
            板厚=5, 寬度=64, 底座長=60, 立板高=58, 孔距=31, 軸心高="板厚 + 28", 底孔=5.5)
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


def e2():
    """行星齒輪減速機"""
    d = Doc("行星齒輪減速機", "太陽輪 18 齒、行星輪 18 齒、內齒環 54 齒，減速比 4:1。\n改變「模數」會同步縮放整組齒輪與行星架，按播放可看運轉。", "齒輪機構",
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


if __name__ == "__main__":
    a = sys.argv[1:]
    for k in (1, 2):
        if wanted(k, a) and (not a or str(k) in a):
            globals()[f"e{k}"]()
