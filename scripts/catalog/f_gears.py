from . import *

C = "齒輪機構"


def spur(d, n, m, z, h, pos, a, bore="軸徑 + 0.4", **k):
    return d.lib(n, "spur", pos, [0, 0, a], m=m, z=z, h=h, bore=bore, hub_d=0, hub_h=0, key=False, back="背隙", pa="20", **k)


def mesh(zm, a, zn):
    """從動輪角度：主動輪（角度 a）位於 -x 側。"""
    return round(180 - 360 / zn * (.5 + a * zm / 360), 5)


def pair(d, kind, a, b):
    cc = "中心距"
    base = d.fuse("底板毛坯", d.cyl("底座 A", f"模數*{a}*0.7 + 10", 5), d.cyl("底座 B", f"模數*{b}*0.7 + 10", 5, [cc, 0, 0]), d.box("連接板", cc, 18, 5, [f"{cc}/2", 0, 0]),
                  *[d.fuse(f"軸 {n}", d.cyl(f"軸柱 {n}", "軸徑", "齒寬 + 8", [x, 0, 0]), d.cyl(f"墊高 {n}", "軸徑 + 5", 5.8, [x, 0, 0])) for n, x in (("A", 0), ("B", cc))])
    d.d["nodes"][-1].update(P(DARK)); d.d["nodes"][-1]["name"] = "底板"
    r2 = 180 - 180 / b
    m2 = turn("z", f"-{a}/{b}", (cc, 0, 0))
    if kind == "spur":
        g = spur(d, "主動輪毛坯", "模數", a, "齒寬", [0, 0, 6], 0); spur(d, "從動輪", "模數", b, "齒寬", [cc, 0, 6], r2, motion=m2, **P(TEAL))
    else:
        g = d.lib("主動輪毛坯", kind, [0, 0, 6], m="模數", z=a, h="齒寬", bore="軸徑 + 0.4", beta="螺旋角", back="背隙")
        if kind == "helical": d.lib("從動輪", kind, [cc, 0, 6], [0, 0, r2], m="模數", z=b, h="齒寬", bore="軸徑 + 0.4", beta="-螺旋角", back="背隙", motion=m2, **P(TEAL))
        else:
            q = d.lib("從動輪毛坯", kind, m="模數", z=b, h="齒寬", bore="軸徑 + 0.4", beta="螺旋角", back="背隙")
            d.add("mirror", "從動輪", {"plane": "XZ", "offset": 0, "copy": False}, [q], pos=[cc, 0, 6], rot=[0, 0, r2], motion=m2, **P(TEAL))
    if a >= 16: d.fuse("主動輪", g, d.cyl("搖柄", 8, 18, [f"模數*{a}/2 - 7.5", 0, "齒寬 + 5"]), **P(ORANGE), motion=turn("z", 1))
    else: d.d["nodes"][int(g[1:]) - 1].update({"name": "主動輪", "motion": turn("z", 1), **P(ORANGE)})


def cd(m, a, b): return dict(模數=m, 齒寬=9, 軸徑=8 if a >= 14 else 6, 背隙=.2, 中心距=f"模數*{a + b}/2")


for a, b in ((20, 20), (18, 27), (16, 32), (16, 40), (12, 36), (12, 48), (24, 16), (30, 15)):
    R(C, f"正齒輪對 {a}:{b}", f"減速比 {b / a:.3g}，按播放看轉速差異。\n改「模數」同步放大整組；太緊就加大「背隙」。", pair, cd(2, a, b), kind="spur", a=a, b=b)
for a, b, h in ((20, 20, 15), (16, 32, 20), (18, 36, 25)):
    R(C, f"螺旋齒輪對 {a}:{b}", f"螺旋角 {h}°，咬合比正齒輪平順安靜。\n一左旋一右旋才能平行軸配對。", pair, {**cd(2, a, b), "齒寬": 12, "螺旋角": h}, kind="helical", a=a, b=b)
for a, b, h in ((20, 20, 25), (16, 32, 25), (18, 45, 30)):
    R(C, f"人字齒輪對 {a}:{b}", f"V 形齒互相抵消軸向力，還會自動對中，很適合 3D 列印。\n螺旋角 {h}°，免支撐。", pair, {**cd(2, a, b), "齒寬": 14, "螺旋角": h}, kind="herring", a=a, b=b)


def planet(d, s, p, n):
    r = s + 2 * p
    w = f"{s}/{s + r}"
    d.d["params"] += [{"name": "公轉半徑", "expr": f"模數*{s + p}/2"}, {"name": "減速比", "expr": f"{s + r}/{s}"}]
    d.fuse("外殼", d.lib("內齒環", "ringgear", [0, 0, 6], [0, 0, 180 / r], m="模數", z=r, h="齒寬", wall=5, back="背隙"), d.tube("外殼下環", f"模數*{r} + 2.5*模數 + 10", f"模數*{r} + 2.5*模數", 6.1), **P(BLUE))
    g = spur(d, "太陽輪毛坯", "模數", s, "齒寬", [0, 0, 6], 0, bore=5)
    d.fuse("太陽輪", g, d.cyl("手轉鈕", f"模數*{s} - 3*模數", 16, [0, 0, "齒寬 + 5"]), **P(YELLOW), motion=turn("z", 1))
    q = spur(d, "行星輪", "模數", p, "齒寬 - 0.4", ["公轉半徑", 0, 6.2], 180 / p, bore="軸徑 + 0.5")
    d.polar(f"行星輪 ×{n}", q, n, **P(WHITE), motion={"kind": "planet", "axis": "z", "cx": 0, "cy": 0, "cz": 0, "ratio": w, "spin": f"{w} - (1 - {w})*{s}/{p}"})
    d.fuse("行星架", d.cyl("架盤", "公轉半徑*2 + 軸徑 + 6", 5), d.polar("行星軸", d.fuse("行星軸單", d.cyl("軸柱", "軸徑", "齒寬 + 7", ["公轉半徑", 0, 0]), d.cyl("軸墊", "軸徑 + 3", 6, ["公轉半徑", 0, 0])), n), **P(RED), motion=turn("z", w))


for s, p, n in ((12, 12, 3), (18, 12, 3), (12, 18, 3), (24, 12, 3), (12, 24, 3), (30, 12, 3)):
    r = s + 2 * p
    R(C, f"行星齒輪組 {(s + r) / s:.3g}:1", f"太陽輪 {s} 齒、行星輪 {p} 齒、內齒環 {r} 齒。\n固定外殼、轉太陽輪，由紅色行星架輸出。", planet, dict(模數=2, 齒寬=9, 軸徑=5 if p < 16 else 8, 背隙=.2), s=s, p=p, n=n)


def rack(d, z, k, zr):
    st = f"{k}*pi*模數"
    x0 = f"-{k // 2}*pi*模數"
    y = "8 + 1.25*模數"
    cy = f"{y} + 模數*{z}/2"
    L = f"pi*模數*{zr + k} + 12"
    base = d.fuse("底座毛坯", d.box("底板", L, f"{cy} + 22", 4, [0, f"({cy} + 22)/2 - 8", 0]), d.box("導軌", L, 6, 12, [0, -3.4, 0]), d.cyl("軸柱", 8, "齒寬 + 7", [0, cy, 0]), d.cyl("軸墊", 13, 4.5, [0, cy, 0]))
    d.d["nodes"][-1].update({"name": "底座", **P(DARK)})
    d.lib("齒條", "rack", [x0, 0, "4.4 + 齒寬/2"], XN90, m="模數", z=zr, h="齒寬", base=8, motion=slide("x", st), **P(ORANGE))
    a = -90 - 180 * k / z
    g = spur(d, "小齒輪毛坯", "模數", z, "齒寬", [0, cy, 4.6], a, bore=8.4)
    d.fuse("小齒輪", g, d.cyl("搖柄", 8, 16, [f"(模數*{z}/2 - 8)*cos({a})", f"{cy} + (模數*{z}/2 - 8)*sin({a})", "齒寬 + 4"]), **P(TEAL), motion=swing("z", 360 * k / z, (0, cy, 0)))


for z, k, zr in ((16, 8, 14), (20, 10, 16), (24, 12, 20)):
    R(C, f"齒條齒輪組 {z} 齒", f"小齒輪來回轉動 {360 * k / z:.0f}°，齒條直線移動 {k} 齒。\n改「模數」可調整行程與大小。", rack, dict(模數=2 if z > 16 else 2.5, 齒寬=9, 背隙=.25), z=z, k=k, zr=zr)


def inner(d, a, b):
    cx = f"模數*{b - a}/2"
    od = f"模數*{b} + 2.5*模數 + 12"
    d.fuse("底座", d.cyl("底盤", f"{od} + 7", 4), d.tube("定位環", f"{od} + 7", f"{od} + 0.8", 9), d.cyl("軸柱", 7, "齒寬 + 7", [cx, 0, 0]), d.cyl("軸墊", 11, 4.5, [cx, 0, 0]), **P(DARK))
    d.lib("內齒輪", "ringgear", [0, 0, 4.4], m="模數", z=b, h="齒寬", wall=6, back="背隙", motion=turn("z", f"{a}/{b}"), **P(BLUE))
    g = spur(d, "小齒輪毛坯", "模數", a, "齒寬", [cx, 0, 4.6], 0, bore=7.4)
    d.fuse("小齒輪", g, d.cyl("搖柄", 6, 16, [f"{cx} + 模數*{a}/2 - 6.5", 0, "齒寬 + 4"]), **P(ORANGE), motion=turn("z", 1, (cx, 0, 0)))


for a, b in ((14, 42), (16, 48), (15, 60)):
    R(C, f"內齒輪組 {a}:{b}", f"小齒輪在內側帶動大齒環，減速比 {b / a:.3g}，兩者同方向旋轉。\n比外嚙合省空間。", inner, dict(模數=2.5 if b < 60 else 2, 齒寬=10, 背隙=.25), a=a, b=b)


def twostage(d, a, b, c, e):
    x1, x2 = f"模數*{a + b}/2", f"模數*{a + b}/2 + 模數*{c + e}/2"
    h = "齒寬"
    pins = [d.cyl(f"軸 {i + 1}", 5, q, [x, 0, 0]) for i, (x, q) in enumerate(((0, "齒寬 + 7"), (x1, "2*齒寬 + 8"), (x2, "2*齒寬 + 8")))]
    pads = [d.cyl("墊 1", 9, 4.6), d.cyl("墊 2", 9, 4.6, [x1, 0, 0]), d.cyl("墊 3", 12, "齒寬 + 4.8", [x2, 0, 0])]
    d.fuse("底板", d.rbox("底板板", f"{x2} + 40", 34, 4, 8, [f"({x2})/2", 0, 0]), *pins, *pads, **P(DARK))
    g = spur(d, "輸入輪毛坯", "模數", a, h, [0, 0, 5], 0, bore=5.4)
    d.fuse("輸入輪", g, d.cut("輸入鈕", d.cyl("輸入鈕體", f"模數*{a} - 3*模數", 14, [0, 0, "齒寬 + 4.9"]), d.cyl("輸入鈕孔", 5.4, 8, [0, 0, "齒寬"])), **P(ORANGE), motion=turn("z", 1))
    r1 = mesh(a, 0, b)
    d.fuse("中間雙層齒輪", spur(d, "中間大輪", "模數", b, h, [x1, 0, 5], r1, bore=5.4), spur(d, "中間小輪", "模數", c, "齒寬 + 0.2", [x1, 0, "齒寬 + 4.9"], r1, bore=5.4), **P(YELLOW), motion=turn("z", f"-{a}/{b}", (x1, 0, 0)))
    spur(d, "輸出輪", "模數", e, "齒寬 - 0.4", [x2, 0, "齒寬 + 5.3"], mesh(c, r1, e), bore=5.4, motion=turn("z", f"{a}/{b}*{c}/{e}", (x2, 0, 0)), **P(TEAL))


for a, b, c, e in ((12, 24, 12, 24), (12, 36, 12, 36), (14, 28, 12, 36)):
    R(C, f"兩段減速齒輪 {b * e / a / c:.3g}:1", f"{a}:{b} 與 {c}:{e} 兩段串聯，中間齒輪上下雙層。\n同樣空間能得到比單段更大的減速比。", twostage, dict(模數=2, 齒寬=8, 背隙=.2), a=a, b=b, c=c, e=e)


def cams(d, dirs):
    R0, e = "凸輪半徑", "偏心"
    guides, w = [], "推桿寬"
    ds = {0: (1, 0), 90: (0, 1), 180: (-1, 0), 270: (0, -1)}
    far = "凸輪半徑 + 偏心"
    for a in dirs:
        x, y = ds[a]
        q = f"({far} + 24)"
        b = d.cut(f"導座 {a}", d.box(f"導座毛坯 {a}", 16, f"{w} + 14", 16, [f"{q}*{x}", f"{q}*{y}", 0], [0, 0, a]), d.box(f"導槽 {a}", 40, f"{w} + 2*間隙", 20, [f"{q}*{x}", f"{q}*{y}", 6.4], [0, 0, a]))
        guides.append(b)
        guides.append(d.box(f"底臂 {a}", f"{q} + 8", f"{w} + 14", 5, [f"({q} + 8)/2*{x}", f"({q} + 8)/2*{y}", 0], [0, 0, a]))
    d.fuse("機座", d.cyl("中心台", 34, 5), d.cyl("中心軸", 8, 17), d.cyl("中心墊", 13, 6.4), *guides, **P(DARK))
    cam = d.cut("凸輪毛坯", d.fuse("凸輪加柄", d.cyl("凸輪體", f"2*{R0}", 7, [0, f"-{e}", 6.7]), d.cyl("搖柄", 8, 20, [0, f"-{e} - {R0} + 6", 12])), d.cyl("凸輪孔", 8.5, 40))
    d.d["nodes"][int(cam[1:]) - 1].update({"name": "偏心凸輪", "motion": turn("z", 1), **P(ORANGE)})
    for a in dirs:
        x, y = ds[a]
        r = f"({R0} + {e}*{round(math.cos(math.radians(-90 - a)), 6)} + 0.05)"
        s = d.fuse(f"推桿 {a}", d.box(f"推板 {a}", 5, 24, 6, [f"({r} + 2.5)*{x}", f"({r} + 2.5)*{y}", 6.8], [0, 0, a]), d.box(f"推桿身 {a}", 44, w, 6, [f"({r} + 24)*{x}", f"({r} + 24)*{y}", 6.8], [0, 0, a]), **P((TEAL, YELLOW, BLUE, RED)[a // 90]), motion=slide("x" if x else "y", f"{'-' if x + y < 0 else ''}2*{e}", round((-(a + 270) / 360) % 1, 6)))


for name, dirs, e in (("單推桿凸輪機構", (90,), 6), ("雙推桿凸輪機構", (0, 180), 8), ("四向凸輪機構", (0, 90, 180, 270), 7)):
    R(C, name, f"偏心凸輪把旋轉變成往復，行程 = 2 × 偏心 = {2 * e} mm。\n推桿靠凸輪推出，實物回程需加橡皮筋或彈簧。", cams, dict(凸輪半徑=18, 偏心=e, 推桿寬=10, 間隙=.35), dirs=dirs)


def bevels(d, a, b):
    h1, x1 = f"模數*{b}/2", f"模數*{a}/2"
    lo = f"-({h1}) - 2*模數 - 0.4"
    xw = f"{x1} + 2*模數 + 1.2"
    base = d.fuse("支架", d.box("底板", f"{x1} + 模數*{a}/2 + 24", f"模數*{max(a, b)} + 10", 5, [f"(2*模數 + 14 - 模數*{a}/2 + {x1})/2 - 3", 0, f"{lo} - 5"]), d.box("立板", 6, 24, f"-({lo}) + 14", [f"{xw} + 3", 0, f"{lo} - 1"]),
                  d.cyl("直立軸", 6, f"2*模數 + 齒寬 + 2", [0, 0, f"{lo} - 1"]), d.cyl("水平軸", 6, "2*模數 + 齒寬 + 1", [f"{xw} + 1", 0, 0], YN90), d.wedge("立板肋", 12, 0, 5, 14, [f"{xw} + 11.9", 0, f"{lo} - 0.1"]), **P(DARK))
    d.lib("主動傘齒輪", "bevel", [0, 0, f"-({h1})"], m="模數", z=a, z2=b, b="齒寬", bore=6.5, motion=turn("z", 1), **P(ORANGE))
    d.lib("從動傘齒輪", "bevel", [f"{x1} + {.3 if b < 30 else .7}", 0, 0], [0, -90, 0 if b % 2 else 180 / b], m="模數", z=b, z2=a, b="齒寬", bore=6.5, motion=turn("x", f"{a}/{b}"), **P(TEAL))


for a, b in ((20, 20), (16, 24), (16, 32)):
    R(C, f"傘齒輪組 {a}:{b}", f"把旋轉方向轉 90°，減速比 {b / a:.3g}。\n大端朝下列印即可免支撐。", bevels, dict(模數=2, 齒寬=8), a=a, b=b)
