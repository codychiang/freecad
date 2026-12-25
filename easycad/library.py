"""標準零件庫。每個零件：分類、名稱、參數定義、建構函式 → [(實體, 顏色)]。

慣例：單位 mm；螺絲承面在 z=0、螺桿朝 -Z；其他零件底面在 z=0、軸心在原點。
"""
import math

import build123d as bd
from nanocct.BRepBuilderAPI import BRepBuilderAPI_Sewing
from nanocct.BRepLib import BRepLib

STEEL, DARK, BRASS, ALU = "#b9c0ca", "#2b3038", "#cfa64a", "#d3d8de"
BLACK, PCB, WHITE, COPPER = "#1d2025", "#1f7a4d", "#e9ecef", "#c77b4a"
BLUE, ORANGE, RED = "#2f6fdb", "#ee7b30", "#d2453c"

PARTS = {}
CATEGORIES = ["螺絲", "螺帽", "墊圈", "銷・鍵・扣環", "軸承", "齒輪", "傳動", "型材", "管件", "馬達・致動", "電子", "結構・五金"]


class PartError(ValueError):
    pass


def N(key, label, default, lo=0.01, hi=5000, hint=""):
    return {"key": key, "label": label, "type": "num", "default": default, "min": lo, "max": hi, "hint": hint}


def I(key, label, default, lo=1, hi=300):
    return {**N(key, label, default, lo, hi), "int": True}


def S(key, label, options, default=None):
    options = list(options)
    return {"key": key, "label": label, "type": "sel", "options": options, "default": default or options[0]}


def B(key, label, default=False):
    return {"key": key, "label": label, "type": "bool", "default": default}


THREAD = B("thread", "真實螺紋（可列印）")


def part(pid, cat, name, params, std="", tags=""):
    def deco(fn):
        PARTS[pid] = {"id": pid, "cat": cat, "name": name, "std": std, "tags": tags, "params": params, "fn": fn}
        return fn
    return deco


def catalog():
    return {"categories": CATEGORIES, "parts": [{k: v for k, v in p.items() if k != "fn"} for p in PARTS.values()]}


def build(pid, values):
    spec, args = PARTS[pid], {}
    for q in spec["params"]:
        v = values.get(q["key"], q["default"])
        if q["type"] == "num":
            v = float(v)
            if not q["min"] <= v <= q["max"]:
                raise PartError(f"「{q['label']}」需介於 {q['min']:g} 與 {q['max']:g}（目前 {v:g}）")
            if q.get("int"):
                v = int(round(v))
        elif q["type"] == "sel" and v not in q["options"]:
            raise PartError(f"「{q['label']}」沒有 {v} 這個選項")
        args[q["key"]] = v
    out = spec["fn"](**args)
    if not isinstance(out, list):
        out = [(out, STEEL)]
    return [(one(s), c) for s, c in out]


# ================= 幾何工具 =================
def one(x):
    items = x if isinstance(x, (list, tuple)) else [x]
    s = [q for i in items for q in i.solids()]
    if not s:
        raise PartError("尺寸組合無法產生實體")
    return s[0] if len(s) == 1 else bd.Compound(s)


def at(x=0, y=0, z=0):
    return bd.Location((x, y, z))


def cyl(d, h, z=0, x=0, y=0, dir=(0, 0, 1)):
    return bd.Solid.make_cylinder(d / 2, h, bd.Plane((x, y, z), z_dir=dir))


def cone(d1, d2, h, z=0, x=0, y=0):
    if abs(d1 - d2) < 1e-9:
        return cyl(d1, h, z, x, y)
    return bd.Solid.make_cone(d1 / 2, d2 / 2, h, bd.Plane((x, y, z)))


def box(l, w, h, x=0, y=0, z=0):
    """x,y 置中，z 為底面。"""
    return bd.Solid.make_box(l, w, h, bd.Plane((x - l / 2, y - w / 2, z)))


def tube(do, di, h, z=0):
    if di >= do:
        raise PartError("內徑必須小於外徑")
    return cyl(do, h, z).cut(cyl(di, h, z))


def ngon(n, r, rot=0):
    return [(r * math.cos(2 * math.pi * i / n + rot), r * math.sin(2 * math.pi * i / n + rot)) for i in range(n)]


def poly_face(pts):
    pts = [p if len(p) == 3 else (*p, 0) for p in pts]
    return bd.Face(bd.Wire.make_polygon([bd.Vector(*p) for p in pts], close=True))


def prism(pts, h, z=0):
    return bd.Solid.extrude(poly_face([(x, y, z) for x, y in pts]), (0, 0, h))


def hexa(s, h, z=0):
    return prism(ngon(6, s / math.sqrt(3), math.pi / 6), h, z)


def lathe(pts, ang=360):
    """(r, z) 輪廓繞 Z 軸旋轉。"""
    return bd.Solid.revolve(poly_face([(r, 0, z) for r, z in pts]), ang, bd.Axis.Z)


def rbox(l, w, h, r, z=0):
    r = min(r, l / 2 - 0.01, w / 2 - 0.01)
    b = box(l, w, h, z=z)
    return b.fillet(r, [e for e in b.edges() if abs((e % 0.5).Z) > 0.99]) if r > 0.01 else b


def fuse(*s):
    return s[0].fuse(*s[1:]) if len(s) > 1 else s[0]


def ring(n, r, start=0):
    return [(r * math.cos(math.radians(start) + 2 * math.pi * i / n), r * math.sin(math.radians(start) + 2 * math.pi * i / n)) for i in range(n)]


def chamfer_cut(s, d, h):
    """六角螺帽/螺絲頭的 30 度倒角：與圓錐體取交集。"""
    k = d * 0.08
    c = lathe([(0, 0), (d / 2 * 0.95, 0), (d / 2 * 1.16, k), (d / 2 * 1.16, h - k), (d / 2 * 0.95, h), (0, h)])
    return one(s.intersect(c))


def sewn(faces):
    """把邊界相接的面縫成實體（比布林聯集快很多）。"""
    sew = BRepBuilderAPI_Sewing(1e-4)
    for f in faces:
        sew.Add(f.wrapped)
    sew.Perform()
    shells = bd.Shape.cast(sew.SewedShape()).shells()
    if len(shells) != 1:
        raise PartError("曲面縫合失敗，請調整尺寸")
    s = bd.Solid(shells[0])
    BRepLib.OrientClosedSolid_s(s.wrapped)
    return s


def screw_solid(d, depth, lead, L, starts=1, crest=0.125, root=0.25, tip=0.0, bottom=False, top=False):
    """螺旋體：把截面沿軸扭轉擠出，得到精確的螺旋面。z=0 往 +Z。

    每圈各自成面再縫合：單一長螺旋面的三角化時間會隨圈數急遽增加。
    """
    R, r = d / 2, d / 2 - depth
    fl = (1 - crest - root) / 2

    def pt(u, rad):
        a = 2 * math.pi * u / starts
        return bd.Vector(rad * math.cos(a), rad * math.sin(a), 0)

    def arc(u0, u1, rad):
        return bd.Edge.make_three_point_arc(pt(u0, rad), pt((u0 + u1) / 2, rad), pt(u1, rad))

    def flank(u0, u1, a, b):
        return bd.Edge.make_spline([pt(u0 + (u1 - u0) * k / 8, a + (b - a) * k / 8) for k in range(9)])

    es = []
    for i in range(starts):
        c = i + crest / 2
        es += [arc(i - crest / 2, c, R), flank(c, c + fl, R, r), arc(c + fl, c + fl + root, r),
               flank(c + fl + root, i + 1 - crest / 2, r, R)]
    face = bd.Face(bd.Wire(es))
    seg = lambda h: bd.Solid.extrude_linear_with_rotation(face, (0, 0, 0), (0, 0, h), 360 * h / lead)

    # tip 為導入錐長度，錐面縮徑 0.6*tip
    tip = min(tip, r * 1.5)
    L -= tip * (bottom + top)

    planar = lambda s, z: [f for f in s.faces() if f.geom_type.name == "PLANE" and abs(f.center().Z - z) < 1e-6]
    side = lambda s: [f for f in s.faces() if f.geom_type.name != "PLANE"]

    def end(s, z, up, tapered):
        """端面；tapered 時換成環形面＋導入錐，全程不需布林運算。"""
        cap = planar(s, z)[0]
        if not tapered:
            return [cap]
        w = 2 * r * .97
        k = cone(w, 2 * (r - tip * .6), tip, z) if up else cone(2 * (r - tip * .6), w, tip, z - tip)
        rim = bd.Wire(bd.Edge.make_circle(w / 2, bd.Plane((0, 0, z))))
        return [bd.Face(cap.outer_wire(), [rim])] + [f for f in k.faces() if f not in planar(k, z)]

    n = max(1, int(L / lead + 1e-9))
    last = L - (n - 1) * lead  # 1~2 圈，含餘數
    tail = seg(last)
    turn = seg(lead) if n > 1 else tail
    faces = end(turn, 0, False, bottom)
    mid = side(turn)
    for i in range(n - 1):
        faces += [f.moved(at(z=i * lead)) for f in mid]
    up = at(z=(n - 1) * lead)
    faces += [f.moved(up) for f in side(tail) + end(tail, last, True, top)]
    return sewn(faces).moved(at(z=tip * bottom))


def rod(d, p, L, real, z=0, top=False):
    """外螺紋桿；底端（top 時含頂端）有導入錐。"""
    if not real:
        c = min(p * 0.6, L * 0.4)
        return lathe([(0, z), (d / 2 - c, z), (d / 2, z + c), (d / 2, z + L), (0, z + L)])
    if L / p > 150:
        raise PartError("螺紋圈數過多，請縮短長度或關閉真實螺紋")
    return screw_solid(d - 0.05, 0.6134 * p, p, L, tip=0.6 * p, bottom=True, top=top).moved(at(z=z))


def tap(s, d, p, h, real, z=0):
    """在實體上切出內螺紋。"""
    if real:
        tool = screw_solid(d + 0.15, 0.5413 * p + 0.05, p, h + 2 * p, crest=0.25, root=0.125).moved(at(z=z - p))
        return one(s.cut(tool))
    return one(s.cut(cyl(d * 0.86 if d < 4 else d - 1.0825 * p, h, z)))


# ================= 螺絲 =================
PITCH = {"M2": .4, "M2.5": .45, "M3": .5, "M4": .7, "M5": .8, "M6": 1, "M8": 1.25, "M10": 1.5, "M12": 1.75, "M16": 2, "M20": 2.5, "M24": 3}
dia = lambda s: float(s[1:])
SHCS = {"M2": (3.8, 2, 1.5), "M2.5": (4.5, 2.5, 2), "M3": (5.5, 3, 2.5), "M4": (7, 4, 3), "M5": (8.5, 5, 4), "M6": (10, 6, 5), "M8": (13, 8, 6),
        "M10": (16, 10, 8), "M12": (18, 12, 10), "M16": (24, 16, 14), "M20": (30, 20, 17), "M24": (36, 24, 19)}
HEXH = {"M2": (4, 1.4), "M2.5": (5, 1.7), "M3": (5.5, 2), "M4": (7, 2.8), "M5": (8, 3.5), "M6": (10, 4), "M8": (13, 5.3), "M10": (16, 6.4),
        "M12": (18, 7.5), "M16": (24, 10), "M20": (30, 12.5), "M24": (36, 15)}
CSK = {"M3": (6.72, 1.86, 2), "M4": (8.96, 2.48, 2.5), "M5": (11.2, 3.1, 3), "M6": (13.44, 3.72, 4), "M8": (17.92, 4.96, 5), "M10": (22.4, 6.2, 6), "M12": (26.88, 7.44, 8)}
BTN = {"M3": (5.7, 1.65, 2), "M4": (7.6, 2.2, 2.5), "M5": (9.5, 2.75, 3), "M6": (10.5, 3.3, 4), "M8": (14, 4.4, 5), "M10": (17.5, 5.5, 6), "M12": (21, 6.6, 8)}
PAN = {"M2": (4, 1.6), "M2.5": (5, 2.1), "M3": (5.6, 2.4), "M4": (8, 3.1), "M5": (9.5, 3.7), "M6": (12, 4.6), "M8": (16, 6)}
L_ = lambda v=16: N("L", "長度", v, 2, 300)


def shank(size, L, real):
    return rod(dia(size), PITCH[size], L, real, -L)


@part("shcs", "螺絲", "內六角圓柱頭螺絲", [S("size", "規格", SHCS, "M5"), L_(20), THREAD], "ISO 4762", "socket cap screw 內六角 杯頭")
def _(size, L, thread):
    dk, k, s = SHCS[size]
    h = lathe([(0, 0), (dk / 2, 0), (dk / 2, k * .92), (dk / 2 - k * .08, k), (0, k)]).cut(hexa(s, k * .55, k * .45))
    return [(fuse(h, shank(size, L, thread)), DARK)]


@part("hexbolt", "螺絲", "外六角螺栓", [S("size", "規格", HEXH, "M8"), L_(30), THREAD], "ISO 4017", "hex bolt 六角")
def _(size, L, thread):
    s, k = HEXH[size]
    return fuse(chamfer_cut(hexa(s, k), s, k), shank(size, L, thread))


@part("csk", "螺絲", "內六角沉頭螺絲", [S("size", "規格", CSK, "M5"), L_(16), THREAD], "ISO 10642", "countersunk flat 皿頭")
def _(size, L, thread):
    dk, k, s = CSK[size]
    d = dia(size)
    if L <= k + 1:
        raise PartError(f"長度需大於頭部高度 {k + 1:g}")
    neck = d * (.57 if thread else .5)  # 避免與螺紋外徑近乎重合，布林會極慢
    head = lathe([(0, -k), (neck, -k), (dk / 2 - .3, -.3), (dk / 2 - .3, 0), (0, 0)])
    body = rod(d, PITCH[size], L - k, thread, -L)
    return [(fuse(head, body).cut(hexa(s, k * .6, -k * .6)), DARK)]


@part("button", "螺絲", "內六角圓頭螺絲", [S("size", "規格", BTN, "M5"), L_(12), THREAD], "ISO 7380", "button head 半圓頭")
def _(size, L, thread):
    dk, k, s = BTN[size]
    R = ((dk / 2) ** 2 + k ** 2) / (2 * k)
    dome = one(bd.Solid.make_sphere(R).moved(at(z=k - R)).intersect(cyl(dk, k)))
    return [(fuse(dome.cut(hexa(s, k, k * .4)), shank(size, L, thread)), DARK)]


@part("pan", "螺絲", "十字盤頭螺絲", [S("size", "規格", PAN, "M4"), L_(12), THREAD], "ISO 7045", "pan phillips 十字")
def _(size, L, thread):
    dk, k = PAN[size]
    h = lathe([(0, 0), (dk / 2, 0), (dk / 2, k * .45), (dk / 2 * .86, k * .8), (dk / 2 * .6, k), (0, k)])
    a, w = dk * .52, dk * .12
    h = h.cut(box(a, w, k, z=k * .45), box(w, a, k, z=k * .45))
    return fuse(h, shank(size, L, thread))


@part("setscrew", "螺絲", "內六角止付螺絲", [S("size", "規格", ["M3", "M4", "M5", "M6", "M8", "M10", "M12"], "M5"), N("L", "長度", 8, 3, 100), THREAD], "ISO 4026", "set grub screw 無頭 基米")
def _(size, L, thread):
    s = {"M3": 1.5, "M4": 2, "M5": 2.5, "M6": 3, "M8": 4, "M10": 5, "M12": 6}[size]
    dp = min(dia(size) * .6, L * .6)
    return [(rod(dia(size), PITCH[size], L, thread).cut(hexa(s, dp, L - dp)), DARK)]


@part("stud", "螺絲", "全牙螺桿", [S("size", "規格", PITCH, "M8"), L_(80), THREAD], "DIN 975", "threaded rod stud 牙條")
def _(size, L, thread):
    return rod(dia(size), PITCH[size], L, thread, top=True)


@part("eyebolt", "螺絲", "吊環螺絲", [S("size", "規格", ["M6", "M8", "M10", "M12", "M16", "M20"], "M8"), N("L", "螺桿長度", 13, 5, 100), THREAD], "DIN 580", "eye bolt 吊環")
def _(size, L, thread):
    d = dia(size)
    r, t = d * 1.75, d * .9
    e = bd.Solid.make_torus(r, t / 2, bd.Plane((0, 0, d * .7 + r), z_dir=(0, 1, 0)))
    return fuse(cyl(d * 2.4, d * .7), e, cyl(d * 1.2, d * .5, d * .5), rod(d, PITCH[size], L, thread, -L))


@part("thumb", "螺絲", "滾花手轉螺絲", [S("size", "規格", ["M3", "M4", "M5", "M6", "M8"], "M4"), L_(12), THREAD], "DIN 464", "thumb screw 手擰")
def _(size, L, thread):
    d = dia(size)
    D, k = d * 3, d * 1.2
    n = 24
    h = cyl(D, k, d * .6).cut(*[cyl(D * .06, k, d * .6, x, y) for x, y in ring(n, D / 2)])
    return fuse(h, cyl(d * 1.8, d * .6), shank(size, L, thread))


@part("woodscrew", "螺絲", "木螺絲", [N("d", "直徑", 4, 2, 10), N("L", "長度", 30, 10, 150)], "DIN 7997", "wood screw 自攻")
def _(d, L):
    p = d * .45
    tip = d * 1.5
    if L < tip + d:
        raise PartError("長度過短")
    head = lathe([(0, -d * .55), (d * .33, -d * .55), (d, -.2), (d, 0), (0, 0)])
    body = screw_solid(d, d * .17, p, L - d * .3, crest=.1, root=.55, tip=tip, bottom=True).moved(at(z=-L))
    w = d * .22
    return [(fuse(head, body).cut(box(d, w, d * .4, z=-d * .4), box(w, d, d * .4, z=-d * .4)), BRASS)]


# ================= 螺帽 =================
NUT = {"M2": 1.6, "M2.5": 2, "M3": 2.4, "M4": 3.2, "M5": 4.7, "M6": 5.2, "M8": 6.8, "M10": 8.4, "M12": 10.8, "M16": 14.8, "M20": 18, "M24": 21.5}
THIN = {"M3": 1.8, "M4": 2.2, "M5": 2.7, "M6": 3.2, "M8": 4, "M10": 5, "M12": 6, "M16": 8, "M20": 10, "M24": 12}


def nut(size, m, thread):
    s = HEXH[size][0]
    return tap(chamfer_cut(hexa(s, m), s, m), dia(size), PITCH[size], m, thread)


@part("nut", "螺帽", "六角螺帽", [S("size", "規格", NUT, "M8"), THREAD], "ISO 4032", "hex nut")
def _(size, thread):
    return nut(size, NUT[size], thread)


@part("nutthin", "螺帽", "薄型六角螺帽", [S("size", "規格", THIN, "M8"), THREAD], "ISO 4035", "jam nut")
def _(size, thread):
    return nut(size, THIN[size], thread)


@part("nyloc", "螺帽", "尼龍防鬆螺帽", [S("size", "規格", ["M3", "M4", "M5", "M6", "M8", "M10", "M12", "M16", "M20"], "M6"), THREAD], "ISO 7040", "nyloc lock nut")
def _(size, thread):
    h = {"M3": 4.5, "M4": 6, "M5": 6.8, "M6": 8, "M8": 9.5, "M10": 11.9, "M12": 14.9, "M16": 19.1, "M20": 22.8}[size]
    s, d = HEXH[size][0], dia(size)
    m = h * .68
    body = fuse(nut(size, m, thread), tube(s * .92, s * .8, h - m, m))
    return [(body, STEEL), (tube(s * .8, d * .92, (h - m) * .8, m), BLUE)]


@part("flangenut", "螺帽", "法蘭螺帽", [S("size", "規格", ["M5", "M6", "M8", "M10", "M12"], "M6"), THREAD], "ISO 4161", "flange nut 帶墊")
def _(size, thread):
    s, dc, m = {"M5": (8, 11.8, 5), "M6": (10, 14.2, 6), "M8": (13, 17.9, 8), "M10": (15, 21.8, 10), "M12": (18, 26, 12)}[size]
    f = lathe([(0, 0), (dc / 2, 0), (dc / 2, m * .12), (s / 2, m * .4), (0, m * .4)])
    return tap(fuse(chamfer_cut(hexa(s, m), s, m), f), dia(size), PITCH[size], m, thread)


@part("sqnut", "螺帽", "四方螺帽", [S("size", "規格", ["M3", "M4", "M5", "M6", "M8", "M10"], "M4"), THREAD], "DIN 562", "square nut")
def _(size, thread):
    s, m = {"M3": (5.5, 1.8), "M4": (7, 2.2), "M5": (8, 2.7), "M6": (10, 3.2), "M8": (13, 4), "M10": (16, 5)}[size]
    return tap(box(s, s, m), dia(size), PITCH[size], m, thread)


@part("domenut", "螺帽", "蓋型螺帽", [S("size", "規格", ["M4", "M5", "M6", "M8", "M10", "M12"], "M6"), THREAD], "DIN 1587", "cap acorn dome nut")
def _(size, thread):
    s, h, dk, m = {"M4": (7, 8, 6.5, 3.2), "M5": (8, 10, 7.5, 4), "M6": (10, 12, 9.5, 5), "M8": (13, 15, 12.5, 6.5), "M10": (16, 18, 15, 8), "M12": (18, 22, 17, 10)}[size]
    dome = fuse(cyl(dk, h - m - dk / 2, m), one(bd.Solid.make_sphere(dk / 2).moved(at(z=h - dk / 2)))) if h - m > dk / 2 \
        else one(bd.Solid.make_sphere(dk / 2).moved(at(z=h - dk / 2)).intersect(cyl(dk, h - m + .01, m - .01)))
    body = fuse(chamfer_cut(hexa(s, m), s, m), dome)
    d, dep = dia(size), h * .72
    if not thread:
        return tap(body, d, PITCH[size], dep, False)
    tool = one(screw_solid(d + .15, .5413 * PITCH[size] + .05, PITCH[size], dep + 1, crest=.25, root=.125).moved(at(z=-1)))
    return one(body.cut(tool))


@part("wingnut", "螺帽", "蝶形螺帽", [S("size", "規格", ["M4", "M5", "M6", "M8", "M10"], "M6"), THREAD], "DIN 315", "wing nut 蝴蝶")
def _(size, thread):
    d = dia(size)
    b = cone(d * 2, d * 1.6, d * 1.3)
    t = d * .4
    w = [(d * .6, 0), (d * 1.9, d * 1.1), (d * 2.5, d * 2.3), (d * 1.7, d * 2.5), (d * .6, d * 1.2)]
    wings = [bd.Solid.extrude(poly_face([(s * x, t / 2, z) for x, z in w]), (0, -t, 0)) for s in (1, -1)]
    return tap(fuse(b, *wings), d, PITCH[size], d * 1.3, thread)


@part("tnut", "螺帽", "鋁擠型 T 型螺帽", [S("size", "規格", ["M3", "M4", "M5", "M6"], "M5"), S("series", "鋁擠系列", ["20", "30", "40"]), THREAD], "", "t-slot nut 滑塊")
def _(size, series, thread):
    a, b, h1, h2, L = {"20": (6, 10, 1.4, 3, 12), "30": (8, 15, 2, 5, 16), "40": (8, 18, 4, 6, 20)}[series]
    p = [(-b / 2, 1.5), (-b / 2, h2), (-a / 2, h2), (-a / 2, h2 + h1), (a / 2, h2 + h1), (a / 2, h2), (b / 2, h2), (b / 2, 1.5), (b / 2 - 2, 0), (-b / 2 + 2, 0)]
    f = poly_face([(x, L / 2, z) for x, z in p])
    return tap(bd.Solid.extrude(f, (0, -L, 0)), dia(size), PITCH[size], h1 + h2, thread)


@part("insert", "螺帽", "熱熔銅螺母", [S("size", "規格", ["M2", "M2.5", "M3", "M4", "M5", "M6"], "M3"), N("L", "長度", 5, 2, 20), THREAD], "", "heat set insert 銅柱 埋入")
def _(size, L, thread):
    D = {"M2": 3.2, "M2.5": 3.8, "M3": 4.6, "M4": 6, "M5": 7, "M6": 8.5}[size]
    b = fuse(cyl(D * .88, L), cyl(D, L * .32, L * .1), cyl(D, L * .36, L * .58))
    b = b.cut(*[cyl(D * .06, L, 0, x, y) for x, y in ring(20, D / 2)])
    return [(tap(b, dia(size), PITCH[size], L, thread), BRASS)]


# ================= 墊圈 =================
WASH = {"M2": (2.2, 5, .3), "M2.5": (2.7, 6, .5), "M3": (3.2, 7, .5), "M4": (4.3, 9, .8), "M5": (5.3, 10, 1), "M6": (6.4, 12, 1.6), "M8": (8.4, 16, 1.6), "M10": (10.5, 20, 2),
        "M12": (13, 24, 2.5), "M16": (17, 30, 3), "M20": (21, 37, 3), "M24": (25, 44, 4)}
WASHL = {"M3": (3.2, 9, .8), "M4": (4.3, 12, 1), "M5": (5.3, 15, 1), "M6": (6.4, 18, 1.6), "M8": (8.4, 24, 2), "M10": (10.5, 30, 2.5), "M12": (13, 37, 3), "M16": (17, 50, 3)}
WASHS = {"M3": (3.1, 6.2, .8), "M4": (4.1, 7.6, .9), "M5": (5.1, 9.2, 1.2), "M6": (6.1, 11.8, 1.6), "M8": (8.1, 14.8, 2), "M10": (10.2, 18.1, 2.2), "M12": (12.2, 21.1, 2.5), "M16": (16.2, 27.4, 3.5)}


@part("washer", "墊圈", "平墊圈", [S("size", "規格", WASH, "M8")], "ISO 7089", "flat washer 華司")
def _(size):
    a, b, h = WASH[size]
    return tube(b, a, h)


@part("washerl", "墊圈", "大外徑墊圈", [S("size", "規格", WASHL, "M8")], "ISO 7093", "fender washer")
def _(size):
    a, b, h = WASHL[size]
    return tube(b, a, h)


@part("washers", "墊圈", "彈簧墊圈", [S("size", "規格", WASHS, "M8")], "DIN 127", "spring lock washer")
def _(size):
    a, b, s = WASHS[size]
    p = s * 1.5
    cut = box(b, s * .5, s * 3, x=b / 2).moved(bd.Location((0, 0, s / 2), (30, 0, 0)))
    return tube(b, a, s).cut(cut)


@part("washert", "墊圈", "外齒墊圈", [S("size", "規格", ["M3", "M4", "M5", "M6", "M8", "M10"], "M5")], "DIN 6797", "tooth washer 菊花")
def _(size):
    a, b, h = WASH[size]
    n = 12
    w = 2 * math.pi * (b / 2) / n * .4
    cuts = [box(b * .22, w, h * 3, x=b / 2, z=-h).moved(bd.Location((0, 0, 0), (0, 0, 360 * i / n))) for i in range(n)]
    return tube(b, a, h).cut(*cuts)


@part("spacer", "墊圈", "間隔套筒", [N("do", "外徑", 10), N("di", "內徑", 5.2), N("h", "高度", 10)], "", "spacer sleeve 襯套")
def _(do, di, h):
    return [(tube(do, di, h), ALU)]


# ================= 銷鍵扣 =================
@part("dowel", "銷・鍵・扣環", "圓柱定位銷", [N("d", "直徑", 6, 1, 50), N("L", "長度", 24, 2, 300)], "ISO 2338", "dowel pin")
def _(d, L):
    c = min(d * .12, L * .2)
    return lathe([(0, 0), (d / 2 - c, 0), (d / 2, c), (d / 2, L - c), (d / 2 - c, L), (0, L)])


@part("taperpin", "銷・鍵・扣環", "錐度銷 1:50", [N("d", "小端直徑", 5, 1, 50), N("L", "長度", 30, 4, 300)], "ISO 2339", "taper pin 推拔銷")
def _(d, L):
    return cone(d, d + L / 50, L)


@part("springpin", "銷・鍵・扣環", "彈簧銷", [N("d", "直徑", 5, 1.5, 30), N("L", "長度", 24, 4, 200)], "ISO 8752", "roll spring pin 開口")
def _(d, L):
    return tube(d, d * .62, L).cut(box(d, d * .18, L, x=d / 2))


@part("cotter", "銷・鍵・扣環", "開口銷", [N("d", "孔徑", 3.2, 1, 13), N("L", "長度", 25, 6, 160)], "ISO 1234", "cotter split pin")
def _(d, L):
    w = d * .9
    leg = lambda s, l: one(cyl(w, l, -l).split(bd.Plane((0, s * .04 * d, 0), z_dir=(0, s, 0)), bd.Keep.TOP))
    eye = bd.Solid.make_torus(d * .8, w * .25, bd.Plane((0, 0, d * .85), z_dir=(1, 0, 0)))
    return fuse(eye, box(w * .6, w * .9, d * .35, z=-d * .1), leg(1, L), leg(-1, L * .9))


@part("key", "銷・鍵・扣環", "平鍵（雙圓頭）", [N("b", "寬度", 6, 1, 60), N("h", "高度", 6, 1, 40), N("L", "長度", 25, 4, 300)], "DIN 6885 A", "parallel key 鍵條")
def _(b, h, L):
    if L <= b:
        raise PartError("長度必須大於寬度")
    return fuse(box(L - b, b, h), cyl(b, h, 0, L / 2 - b / 2), cyl(b, h, 0, b / 2 - L / 2))


@part("woodruff", "銷・鍵・扣環", "半圓鍵", [N("b", "寬度", 5, 1, 12), N("d", "直徑", 19, 4, 60)], "DIN 6888", "woodruff key")
def _(b, d):
    s = cyl(d, b, dir=(0, 1, 0)).moved(at(y=-b / 2))
    return one(s.split(bd.Plane((0, 0, d * .1), z_dir=(0, 0, 1)), bd.Keep.BOTTOM)).moved(at(z=d / 2))


CLIP = {"5": .6, "6": .7, "8": .8, "10": 1, "12": 1, "15": 1, "17": 1, "20": 1.2, "25": 1.2, "30": 1.5, "40": 1.75, "50": 2}


@part("circlip", "銷・鍵・扣環", "軸用 C 型扣環", [S("d", "軸徑", CLIP, "10")], "DIN 471", "external circlip retaining ring")
def _(d):
    s, d = CLIP[d], float(d)
    ri, w = d * .465, d * .1 + .8
    ear = d * .09 + 1
    a = 24
    body = one(cyl(2 * (ri + w), s, 0, w * .15).cut(cyl(2 * ri, s)))
    cut = prism([(0, 0), (3 * d, -3 * d * math.tan(math.radians(a))), (3 * d, 3 * d * math.tan(math.radians(a)))], s)
    # 扣環開口在 +X，較薄的一側
    body = body.moved(bd.Location((0, 0, 0), (0, 0, 180))).cut(cut)
    ears = []
    for sg in (1, -1):
        t = math.radians(a + 10) * sg
        x, y = (ri + ear) * math.cos(t), (ri + ear) * math.sin(t)
        ears.append(cyl(2 * ear, s, 0, x, y).cut(cyl(ear * .9, s, 0, x, y), cyl(2 * ri, s)))
    hole = [cyl(ear * .9, s, 0, (ri + ear) * math.cos(math.radians(34) * q), (ri + ear) * math.sin(math.radians(34) * q)) for q in (1, -1)]
    return [(fuse(body, *ears).cut(*hole), DARK)]


@part("circlipi", "銷・鍵・扣環", "孔用 C 型扣環", [S("d", "孔徑", ["10", "12", "16", "20", "22", "26", "32", "35", "42", "47", "52"], "22")], "DIN 472", "internal circlip")
def _(d):
    d = float(d)
    s = 1 if d < 24 else 1.2 if d < 34 else 1.75
    ro, w, ear = d * .525, d * .08 + .5, d * .05 + 1
    a = 22
    body = tube(2 * ro, 2 * (ro - w), s).cut(prism([(0, 0), (3 * d, -3 * d * math.tan(math.radians(a))), (3 * d, 3 * d * math.tan(math.radians(a)))], s))
    pos = [((ro - ear) * math.cos(q * math.radians(a + 6)), (ro - ear) * math.sin(q * math.radians(a + 6))) for q in (1, -1)]
    return [(fuse(body, *[cyl(2 * ear, s, 0, x, y) for x, y in pos]).cut(*[cyl(ear * .9, s, 0, x, y) for x, y in pos]), DARK)]


@part("eclip", "銷・鍵・扣環", "E 型扣環", [N("d", "溝槽直徑", 6, 1.5, 25)], "DIN 6799", "e-clip")
def _(d):
    D, s = d * 2.1, max(.4, d * .1)
    b = cyl(D, s).cut(cyl(d, s), box(D, d * .82, s, x=D / 2))
    b = b.cut(*[cyl(d * .55, s, 0, x, y) for x, y in ((-d * .12, d * .68), (-d * .12, -d * .68), (-d * .6, 0))])
    return [(max(b.solids(), key=lambda q: q.volume), DARK)]


# ================= 軸承 =================
BRG = {"MR105": (5, 10, 4), "623": (3, 10, 4), "624": (4, 13, 5), "625": (5, 16, 5), "626": (6, 19, 6), "608": (8, 22, 7), "688": (8, 16, 5), "6800": (10, 19, 5), "6802": (15, 24, 5),
       "6000": (10, 26, 8), "6001": (12, 28, 8), "6002": (15, 32, 9), "6003": (17, 35, 10), "6004": (20, 42, 12), "6005": (25, 47, 12), "6006": (30, 55, 13),
       "6200": (10, 30, 9), "6201": (12, 32, 10), "6202": (15, 35, 11), "6203": (17, 40, 12), "6204": (20, 47, 14), "6205": (25, 52, 15), "6206": (30, 62, 16)}


def bearing(d, D, B_, shield, color=BLACK, flange=0):
    pd, t = (d + D) / 2, (D - d) / 2
    bdia = t * .58
    e = min(.3, B_ * .06)

    def rng(a, b):
        return lathe([(a + e, 0), (b - e, 0), (b, e), (b, B_ - e), (b - e, B_), (a + e, B_), (a, B_ - e), (a, e)])
    groove = bd.Solid.make_torus(pd / 2, bdia / 2 * 1.02, bd.Plane((0, 0, B_ / 2)))
    outer = rng(D / 2 - t * .28, D / 2)
    if flange:
        outer = fuse(outer, tube(D + 2 * flange, D - .4, flange))
    out = [(rng(d / 2, d / 2 + t * .28).cut(groove), STEEL), (one(outer).cut(groove), STEEL)]
    if shield:
        s = lambda z: tube(D - t * .56, d + t * .56, B_ * .1, z)
        out.append((bd.Compound([s(B_ * .06), s(B_ * .84)]), color))
    else:
        n = max(5, int(math.pi * pd / (bdia * 1.35)))
        out.append((bd.Compound([bd.Solid.make_sphere(bdia / 2).moved(at(x, y, B_ / 2)) for x, y in ring(n, pd / 2)]), ALU))
    return out


@part("bearing", "軸承", "深溝滾珠軸承", [S("size", "型號", BRG, "608"), S("seal", "密封", ["開放式", "鐵蓋 ZZ", "橡膠 2RS"], "開放式")], "ISO 15", "ball bearing 培林")
def _(size, seal):
    return bearing(*BRG[size], seal != "開放式", BLACK if "2RS" in seal else ALU)


@part("fbearing", "軸承", "法蘭滾珠軸承", [S("size", "型號", {"F623": 0, "F624": 0, "F625": 0, "F608": 0, "F688": 0}, "F625")], "", "flanged bearing 培林")
def _(size):
    d, D, b = BRG[size[1:]]
    return bearing(d, D, b, True, ALU, max(.8, D * .06))


@part("cbearing", "軸承", "自訂尺寸軸承", [N("d", "內徑", 12, 1), N("D", "外徑", 28, 2), N("w", "寬度", 8, .5)], "", "custom bearing 培林")
def _(d, D, w):
    if D < d * 1.15:
        raise PartError("外徑至少需為內徑的 1.15 倍")
    return bearing(d, D, w, False)


@part("thrust", "軸承", "推力滾珠軸承", [S("size", "型號", {"51100": 0, "51101": 0, "51102": 0, "51104": 0, "51105": 0}, "51101")], "ISO 104", "thrust bearing 止推")
def _(size):
    d, D, H = {"51100": (10, 24, 9), "51101": (12, 26, 9), "51102": (15, 28, 9), "51104": (20, 35, 10), "51105": (25, 42, 11)}[size]
    b, pd = H * .5, (d + D) / 2
    g = bd.Solid.make_torus(pd / 2, b / 2 * 1.02, bd.Plane((0, 0, H / 2)))
    n = int(math.pi * pd / (b * 1.3))
    balls = [bd.Solid.make_sphere(b / 2).moved(at(x, y, H / 2)) for x, y in ring(n, pd / 2)]
    cage = tube(D * .95, d * 1.08, H * .14, H * .43).cut(*[cyl(b * 1.04, H, 0, x, y) for x, y in ring(n, pd / 2)])
    return [(tube(D, d, H * .32).cut(g), STEEL), (tube(D, d, H * .32, H * .68).cut(g), STEEL), (bd.Compound(balls), ALU), (cage, BRASS)]


@part("linear", "軸承", "直線軸承 LM-UU", [S("size", "型號", {"LM6UU": 0, "LM8UU": 0, "LM10UU": 0, "LM12UU": 0, "LM16UU": 0, "LM20UU": 0}, "LM8UU")], "", "linear bearing 線性")
def _(size):
    d, D, L = {"LM6UU": (6, 12, 19), "LM8UU": (8, 15, 24), "LM10UU": (10, 19, 29), "LM12UU": (12, 21, 30), "LM16UU": (16, 28, 37), "LM20UU": (20, 32, 42)}[size]
    g = [tube(D + 1, D * .955, L * .045, z) for z in (L * .13, L * .825)]
    return [(tube(D, d * 1.25, L).cut(*g), STEEL), (tube(d * 1.25, d, L * .96, L * .02), BLACK)]


@part("needle", "軸承", "滾針軸承", [N("d", "內徑", 10, 3, 100), N("D", "外徑", 14, 4, 130), N("w", "寬度", 12, 4, 80)], "HK", "needle roller 滾針")
def _(d, D, w):
    if D - d < 1.5:
        raise PartError("內外徑差至少 1.5")
    b = (D - d) / 2 * .62
    r = d / 2 + b / 2
    n = max(6, int(2 * math.pi * r / (b * 1.5)))
    t = (D - d) / 2 - b
    shell = fuse(tube(D, D - 2 * t, w), tube(D, d + b * .5, t), tube(D, d + b * .5, t, w - t))
    return [(shell, STEEL), (bd.Compound([cyl(b * .98, w - 2.4 * t, 1.2 * t, x, y) for x, y in ring(n, r)]), ALU)]


@part("pillow", "軸承", "立式軸承座", [S("size", "型號", {"KP08": 0, "KP000": 0, "KP001": 0, "UCP204": 0, "UCP205": 0}, "KP08")], "", "pillow block 培林座")
def _(size):
    d, h, L, w, k, bore, H = {"KP08": (8, 15, 55, 13, 42, 5, 29), "KP000": (10, 18, 67, 16, 53, 7, 35), "KP001": (12, 19, 71, 16, 56, 7, 38),
                              "UCP204": (20, 33.3, 127, 38, 95, 13, 65), "UCP205": (25, 36.5, 140, 38, 105, 13, 71)}[size]
    r = H - h
    t = h * .4
    b = fuse(rbox(L, w, t, w * .3), cyl(2 * r, w, dir=(0, 1, 0)).moved(at(0, -w / 2, h)), box(2 * r, w, h))
    bore_c = cyl(r * 1.5, w * 1.2, dir=(0, 1, 0)).moved(at(0, -w * .6, h))
    b = b.cut(bore_c, *[cyl(bore, t, 0, x) for x in (-k / 2, k / 2)])
    brg = [(s.moved(bd.Location((0, 0, h)) * bd.Location((0, 0, 0), (90, 0, 0)) * at(z=-w / 2)), c) for s, c in bearing(d, r * 1.5, w, True, ALU)]
    return [(b, "#5c7f91")] + brg


# ================= 齒輪 =================
PA = S("pa", "壓力角", ["20", "14.5", "25"])


def gear_face(m, z, pa=20, add=1.0, ded=1.25, back=0.0, scale=1.0):
    r, a = m * z / 2, math.radians(pa)
    rb, ra, rf = r * math.cos(a), r + add * m, max(r - ded * m, m * .2)
    inv = lambda x: math.tan(x) - x
    half = math.pi / (2 * z) - back / (2 * r) + inv(a)
    psi = lambda q: half - (inv(math.acos(min(1, rb / q))) if q > rb else 0)
    while psi(ra) < .003:  # 避免齒尖相交
        ra -= m * .02
    r0 = max(rb, rf)
    rs = [r0 + (ra - r0) * (k / 8) for k in range(9)]
    es = []

    def P(q, t):
        return bd.Vector(q * scale * math.cos(t), q * scale * math.sin(t), 0)

    for i in range(z):
        c = 2 * math.pi * i / z
        nxt = c + 2 * math.pi / z
        if rf < r0 - 1e-6:
            es.append(bd.Edge.make_line(P(rf, c - psi(r0)), P(r0, c - psi(r0))))
        es.append(bd.Edge.make_spline([P(q, c - psi(q)) for q in rs]))
        es.append(bd.Edge.make_three_point_arc(P(ra, c - psi(ra)), P(ra, c), P(ra, c + psi(ra))))
        es.append(bd.Edge.make_spline([P(q, c + psi(q)) for q in reversed(rs)]))
        if rf < r0 - 1e-6:
            es.append(bd.Edge.make_line(P(r0, c + psi(r0)), P(rf, c + psi(r0))))
        es.append(bd.Edge.make_three_point_arc(P(rf, c + psi(r0)), P(rf, c + math.pi / z), P(rf, nxt - psi(r0))))
    return bd.Face(bd.Wire(es))


def bore_cut(s, bore, h, m, z, key=False):
    if bore <= 0:
        return s
    if bore >= m * z - 2.6 * m:
        raise PartError("軸孔過大，超過齒根圓")
    cuts = [cyl(bore, h * 3, -h)]
    if key:
        kw = max(2, bore * .28)
        cuts.append(box(kw, bore / 2 + kw * .45, h * 3, 0, (bore / 2 + kw * .45) / 2, -h))
    return one(s.cut(*cuts))


GEAR = [N("m", "模數", 2, .2, 20), I("z", "齒數", 24, 6, 200), N("h", "齒寬", 10, .5, 300), N("bore", "軸孔直徑", 8, 0, 1000)]


@part("spur", "齒輪", "正齒輪", GEAR + [N("hub_d", "輪轂直徑", 0, 0, 1000), N("hub_h", "輪轂高度", 0, 0, 300), B("key", "鍵槽"), N("back", "背隙", 0.05, 0, 1), PA], "ISO 53", "spur gear 直齒")
def _(m, z, h, bore, hub_d, hub_h, key, back, pa):
    s = bd.Solid.extrude(gear_face(m, z, float(pa), back=back), (0, 0, h))
    if hub_d > 0 and hub_h > 0:
        if hub_d <= bore:
            raise PartError("輪轂直徑必須大於軸孔")
        s = fuse(s, cyl(hub_d, hub_h, h))
    return bore_cut(s, bore, h + hub_h, m, z, key)


@part("helical", "齒輪", "螺旋齒輪", GEAR + [N("beta", "螺旋角", 20, -45, 45), N("back", "背隙", 0.05, 0, 1)], "ISO 53", "helical gear 斜齒")
def _(m, z, h, bore, beta, back):
    tw = math.degrees(h * math.tan(math.radians(beta)) / (m * z / 2))
    f = gear_face(m, z, back=back)
    s = bd.Solid.extrude_linear_with_rotation(f, (0, 0, 0), (0, 0, h), tw) if abs(tw) > .01 else bd.Solid.extrude(f, (0, 0, h))
    return bore_cut(s, bore, h, m, z)


@part("herring", "齒輪", "人字齒輪", GEAR + [N("beta", "螺旋角", 25, 5, 45), N("back", "背隙", 0.05, 0, 1)], "", "herringbone double helical")
def _(m, z, h, bore, beta, back):
    tw = math.degrees(h / 2 * math.tan(math.radians(beta)) / (m * z / 2))
    f = gear_face(m, z, back=back)
    a = bd.Solid.extrude_linear_with_rotation(f, (0, 0, 0), (0, 0, h / 2), tw)
    b = a.mirror(bd.Plane((0, 0, h / 2)))
    faces = [q for q in a.faces() + b.faces() if not (q.geom_type.name == "PLANE" and abs(q.center().Z - h / 2) < 1e-6)]
    return bore_cut(sewn(faces), bore, h, m, z)


@part("ringgear", "齒輪", "內齒環", [N("m", "模數", 2, .2, 20), I("z", "齒數", 48, 16, 200), N("h", "齒寬", 10, .5, 300), N("wall", "環壁厚", 5, .5, 200), N("back", "背隙", 0.05, 0, 1)], "", "internal ring gear 行星")
def _(m, z, h, wall, back):
    c = bd.Solid.extrude(gear_face(m, z, add=1.25, ded=1.0, back=-back), (0, 0, h))
    return one(cyl(m * z + 2.5 * m + 2 * wall, h).cut(c))


@part("rack", "齒輪", "齒條", [N("m", "模數", 2, .2, 20), I("z", "齒數", 16, 2, 200), N("h", "齒寬", 10, .5, 300), N("base", "基底厚度", 6, .5, 200)], "", "rack 直線")
def _(m, z, h, base):
    p, t = math.pi * m, math.tan(math.radians(20))
    q = [(0, 0)]
    for i in range(z):
        c = (i + .5) * p
        q += [(c - p / 4 - 1.25 * m * t, base), (c - p / 4 + m * t, base + 2.25 * m), (c + p / 4 - m * t, base + 2.25 * m), (c + p / 4 + 1.25 * m * t, base)]
    q += [(z * p, 0)]
    q.insert(1, (0, base))
    q.insert(-1, (z * p, base))
    f = poly_face([(x - z * p / 2, h / 2, y) for x, y in q])
    return bd.Solid.extrude(f, (0, -h, 0))


@part("bevel", "齒輪", "直齒傘齒輪", [N("m", "模數", 2, .3, 20), I("z", "齒數", 20, 10, 100), I("z2", "配對齒數", 20, 8, 200), N("b", "齒面寬", 10, 1, 200), N("bore", "軸孔直徑", 8, 0, 500)], "", "bevel gear 錐齒")
def _(m, z, z2, b, bore):
    d = math.atan2(z, z2)
    R = m * z / 2 / math.sin(d)
    if b > R * .45:
        raise PartError(f"齒面寬過大（此齒數上限約 {R * .45:.1f}）")
    k = (R - b) / R
    H = b * math.cos(d)
    w0 = gear_face(m, z).outer_wire()
    w1 = gear_face(m, z, scale=k).outer_wire().moved(at(z=H))
    s = bd.Solid.make_loft([w0, w1], True)
    r = m * z / 2 - 1.3 * m
    s = fuse(s, cone(r * 1.5, 2 * r, m * 2, -m * 2))
    return bore_cut(s, bore, H + m * 4, m, z * .75)


@part("worm", "齒輪", "蝸桿", [N("m", "模數", 2, .3, 10), I("st", "線數", 1, 1, 4), N("d", "節圓直徑", 20, 3, 200), N("L", "長度", 40, 3, 500), N("bore", "軸孔直徑", 6, 0, 150)], "", "worm 渦桿")
def _(m, st, d, L, bore):
    if d < 3.2 * m or bore > d - 3.2 * m:
        raise PartError("節圓直徑過小或軸孔過大")
    if L / (math.pi * m * st) > 60:
        raise PartError("圈數過多，請縮短長度")
    s = screw_solid(d + 2 * m, 2.2 * m, math.pi * m * st, L, st, .27, .22)
    return one(s.cut(cyl(bore, L))) if bore else s


@part("sprocket", "齒輪", "鏈輪", [S("chain", "鏈條", ["25", "35", "40", "50", "60"], "40"), I("z", "齒數", 17, 9, 80), N("bore", "軸孔直徑", 15, 1, 200), N("hub_h", "輪轂高度", 15, 0, 100)], "ANSI", "sprocket chain 鏈條")
def _(chain, z, bore, hub_h):
    p, dr, t = {"25": (6.35, 3.3, 2.8), "35": (9.525, 5.08, 4.3), "40": (12.7, 7.92, 7.2), "50": (15.875, 10.16, 8.7), "60": (19.05, 11.91, 11.7)}[chain]
    D = p / math.sin(math.pi / z)
    Do = p * (.6 + 1 / math.tan(math.pi / z))
    hub = D - dr * 2.2
    if bore > hub * .8:
        raise PartError("軸孔過大")
    # 齒形：每齒兩側以滾子半徑＋弧面收尖
    cuts = [cyl(dr * 1.03, t, 0, x, y) for x, y in ring(z, D / 2)]
    for i in range(z):
        a = 2 * math.pi * i / z
        q = [(D / 2, -dr * .515), (Do / 2 + p * .1, -p * .36), (Do / 2 + p * .1, p * .36), (D / 2, dr * .515)]
        cuts.append(prism([(x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)) for x, y in q], t))
    e = t * .28
    disc = lathe([(0, 0), (Do / 2 - e, 0), (Do / 2, e), (Do / 2, t - e), (Do / 2 - e, t), (0, t)])
    s = disc.cut(*cuts)
    if hub_h > 0:
        s = fuse(one(s), cyl(hub * .85, hub_h, t))
    return one(s.cut(cyl(bore, t + hub_h)))


@part("ratchet", "齒輪", "棘輪", [N("d", "外徑", 50, 5, 500), I("z", "齒數", 18, 6, 100), N("h", "厚度", 6, .5, 100), N("bore", "軸孔直徑", 8, 0, 300)], "", "ratchet 單向")
def _(d, z, h, bore):
    r, dp = d / 2, min(d * .09, math.pi * d / z * .8)
    if bore / 2 > r - dp - 1:
        raise PartError("軸孔過大")
    pts = []
    for i in range(z):
        a = 2 * math.pi * i / z
        pts += [((r - dp) * math.cos(a), (r - dp) * math.sin(a)), (r * math.cos(a), r * math.sin(a))]
    s = prism(pts, h)
    return one(s.cut(cyl(bore, h))) if bore else s


# ================= 傳動 =================
@part("gt2", "傳動", "GT2 同步帶輪", [I("z", "齒數", 20, 12, 100), N("w", "皮帶寬", 6, 3, 30), N("bore", "軸孔直徑", 5, 1, 60), B("flange", "擋邊", True)], "GT2 2mm", "timing pulley 皮帶 時規")
def _(z, w, bore, flange):
    D = z * 2 / math.pi - .508
    W = w + 1
    if bore > D - 2.6:
        raise PartError("軸孔過大")
    body = cyl(D, W, 8).cut(*[cyl(1.16, W, 8, x, y) for x, y in ring(z, D / 2 - .2)])
    F = max(D + 4, 12)
    s = fuse(body, cyl(F, 7), cyl(F, 1, 7), *([cyl(F, 1, 8 + W)] if flange else []))
    s = s.cut(cyl(bore, 20 + W), cyl(3, F, 3.5, dir=(1, 0, 0)))
    return [(one(s), ALU)]


@part("vpulley", "傳動", "V 型皮帶輪", [N("d", "外徑", 60, 15, 500), I("n", "溝數", 1, 1, 6), N("bore", "軸孔直徑", 12, 1, 200)], "", "v-belt pulley")
def _(d, n, bore):
    p, t, dp = 12, 10, 9
    if bore > d - 2 * dp - 6:
        raise PartError("軸孔過大")
    r, q, z = d / 2, [(0, 0), (d / 2, 0)], 2.0
    for i in range(n):
        q += [(r, z), (r - dp, z + 3), (r - dp, z + t - 3), (r, z + t)]
        z += p
    H = z - p + t + 2
    q += [(r, H), (0, H)]
    return [(one(lathe(q).cut(cyl(bore, H))), ALU)]


@part("shaft", "傳動", "光軸", [N("d", "直徑", 8, .5, 200), N("L", "長度", 100, 1, 2000), N("c", "端部倒角", .5, 0, 20)], "h6", "shaft rod 圓棒")
def _(d, L, c):
    c = min(c, d * .4, L * .4)
    if c < .01:
        return cyl(d, L)
    return lathe([(0, 0), (d / 2 - c, 0), (d / 2, c), (d / 2, L - c), (d / 2 - c, L), (0, L)])


@part("stepshaft", "傳動", "階梯軸（含鍵槽）", [N("d1", "左段直徑", 15, 1), N("l1", "左段長度", 25, 1), N("d2", "中段直徑", 22, 1), N("l2", "中段長度", 50, 1), N("d3", "右段直徑", 15, 1), N("l3", "右段長度", 25, 1), B("key", "右段鍵槽", True)], "", "stepped shaft 傳動軸")
def _(d1, l1, d2, l2, d3, l3, key):
    s = fuse(cyl(d1, l1), cyl(d2, l2, l1), cyl(d3, l3, l1 + l2))
    if key:
        b, L = d3 * .3, l3 * .6
        k = fuse(box(b, d3, L - b, 0, d3 / 2 + d3 * .32), *[cyl(b, d3, z, dir=(0, 1, 0)).moved(at(y=d3 * .32)) for z in (0, L - b)])
        s = s.cut(k.moved(at(z=l1 + l2 + (l3 - L) / 2 + b / 2)))
    return one(s)


@part("leadscrew", "傳動", "梯形導螺桿", [S("size", "規格", ["T8x2", "T8x8", "T10x2", "T12x3", "T16x4"], "T8x8"), N("L", "長度", 100, 5, 400)], "ISO 2904", "lead screw T8 trapezoidal")
def _(size, L):
    d, lead = (float(v) for v in size[1:].split("x"))
    st = 4 if size == "T8x8" else 1
    p = lead / st
    if L / lead > 60:
        raise PartError(f"此規格長度上限 {60 * lead:g}")
    return screw_solid(d, p * .5 + .1, lead, L, st, .33, .33)


@part("leadnut", "傳動", "導螺桿法蘭螺母", [S("size", "規格", ["T8x2", "T8x8", "T10x2", "T12x3"], "T8x8"), B("thread", "真實螺紋")], "", "lead screw nut T8")
def _(size, thread):
    d, lead = (float(v) for v in size[1:].split("x"))
    st = 4 if size == "T8x8" else 1
    D, F, k = d + 2.2, d * 2.75, d * 2
    s = fuse(cyl(D, 15), cyl(F, 3.5, 1.5))
    if thread:
        t = screw_solid(d + .3, lead / st * .5 + .1, lead, 15 + 2 * lead, st, .37, .29).moved(at(z=-lead))
    else:
        t = cyl(d - lead / st * .6, 15)
    return [(one(s.cut(t, *[cyl(3.5, 6, 0, x, y) for x, y in ring(4, k / 2)])), BRASS)]


@part("coupling", "傳動", "撓性聯軸器", [N("d1", "軸孔 1", 5, 1, 50), N("d2", "軸孔 2", 8, 1, 50), N("D", "外徑", 19, 5, 100), N("L", "長度", 25, 8, 200)], "", "flexible coupling 連軸器")
def _(d1, d2, D, L):
    if max(d1, d2) > D - 5:
        raise PartError("軸孔過大")
    cuts = [cyl(d1, L / 2), cyl(d2, L / 2, L / 2)]
    for i in range(5):
        c = box(D, D, .7, D * .28 * (1 if i % 2 else -1), 0, L * (.36 + .07 * i))
        cuts.append(c)
    cuts += [cyl(3, D, z, dir=v) for z in (L * .14, L * .86) for v in ((1, 0, 0), (0, 1, 0))]
    return [(one(cyl(D, L).cut(*cuts)), ALU)]


@part("spring", "傳動", "壓縮彈簧", [N("D", "外徑", 12, 1, 200), N("d", "線徑", 1.5, .1, 30), N("L", "自由長度", 30, 2, 500), N("n", "有效圈數", 7, 1, 40)], "", "compression spring")
def _(D, d, L, n):
    if d * 2.5 > D or L / n < d * 1.05:
        raise PartError("線徑過粗或圈數過多，彈簧會互相干涉")
    r, p = (D - d) / 2, (L - d) / n
    helix = bd.Edge.make_helix(p, L - d, r, (0, 0, d / 2))
    pl = bd.Plane(helix @ 0, z_dir=helix % 0)
    f = bd.Face(bd.Wire(bd.Edge.make_circle(d / 2, pl)))
    return bd.Solid.sweep(f, helix, is_frenet=True)


@part("tspring", "傳動", "拉伸彈簧", [N("D", "外徑", 10, 2, 100), N("d", "線徑", 1.2, .2, 10), I("n", "圈數", 12, 2, 40)], "", "tension extension spring")
def _(D, d, n):
    if d * 3 > D:
        raise PartError("線徑過粗")
    r, p = (D - d) / 2, d * 1.06
    H = p * n
    helix = bd.Edge.make_helix(p, H, r)
    f = bd.Face(bd.Wire(bd.Edge.make_circle(d / 2, bd.Plane(helix @ 0, z_dir=helix % 0))))
    body = bd.Solid.sweep(f, helix, is_frenet=True)
    # 兩端掛鉤：起訖點都在 (r,0)，以圓環接回中心線
    hook = [bd.Solid.make_torus(r, d / 2, bd.Plane((0, 0, z), z_dir=(0, 1, 0))) for z in (-r, H + r)]
    link = [bd.Solid.make_sphere(d * .62).moved(at(r, 0, z)) for z in (0, H)]
    arm = [cyl(d, r, z, dir=(1, 0, 0)) for z in (0, H)]
    return fuse(body, *hook, *link, *arm)


@part("cam", "傳動", "偏心凸輪", [N("d", "基圓直徑", 30, 3, 300), N("lift", "升程", 8, .5, 100), N("h", "厚度", 8, .5, 100), N("bore", "軸孔直徑", 8, 0, 200)], "", "cam 凸輪")
def _(d, lift, h, bore):
    r, q = d / 2, d / 4
    x = r + lift - q
    # 兩圓外公切線
    a = math.acos((r - q) / x)
    pts = [(r * math.cos(a), r * math.sin(a)), (x + q * math.cos(a), q * math.sin(a)), (x + q * math.cos(a), -q * math.sin(a)), (r * math.cos(a), -r * math.sin(a))]
    s = fuse(cyl(d, h), cyl(2 * q, h, 0, x), prism(pts, h))
    if bore >= d - 1:
        raise PartError("軸孔過大")
    return one(s.cut(cyl(bore, h))) if bore else s


# ================= 型材 =================
LEN = N("L", "長度", 100, 1, 3000)
EXTR = {"2020": (20, 1, 1), "2040": (20, 1, 2), "3030": (30, 1, 1), "3060": (30, 1, 2), "4040": (40, 1, 1), "4080": (40, 1, 2)}


@part("extrusion", "型材", "鋁擠型 T 溝", [S("size", "規格", EXTR, "2020"), LEN], "", "aluminium extrusion 2020 鋁擠 型材")
def _(size, L):
    u, nx, ny = EXTR[size]
    o, lip, hw, dp, nb, hole = {20: (3.1, 1.8, 5.5, 6.1, 2.8, 4.2), 30: (4.1, 2.2, 8.25, 9.3, 4, 6.8), 40: (4.1, 4.5, 10, 12.3, 5, 6.8)}[u]
    slot = [(-o, .01), (-o, -lip), (-hw, -lip), (-hw, -lip - 1.2), (-nb, -dp), (nb, -dp), (hw, -lip - 1.2), (hw, -lip), (o, -lip), (o, .01)]
    W, H = u * nx, u * ny
    b = rbox(W, H, L, 1.5)
    cuts = []

    def add(cx, cy, ang):
        c, s = math.cos(ang), math.sin(ang)
        cuts.append(prism([(cx + x * c - y * s, cy + x * s + y * c) for x, y in slot], L))
    for j in range(ny):
        y = (j - (ny - 1) / 2) * u
        add(W / 2, y, -math.pi / 2)
        add(-W / 2, y, math.pi / 2)
        cuts.append(cyl(hole, L, 0, 0, y))
    add(0, H / 2, 0)
    add(0, -H / 2, math.pi)
    if ny == 2:
        k = u / 2 - lip - 1.2
        cuts.append(prism([(-hw * .85, 0), (0, -k * .55), (hw * .85, 0), (0, k * .55)], L))
    return [(one(b.cut(*cuts)), ALU)]


@part("angle", "型材", "角鋼 L 型", [N("a", "邊長 A", 30, 3), N("b", "邊長 B", 30, 3), N("t", "厚度", 3, .3), LEN], "EN 10056", "angle iron 角鐵")
def _(a, b, t, L):
    if t >= min(a, b):
        raise PartError("厚度過大")
    return prism([(0, 0), (a, 0), (a, t), (t, t), (t, b), (0, b)], L)


@part("channel", "型材", "槽鋼 U 型", [N("w", "寬度", 40, 3), N("h", "翼高", 20, 3), N("t", "厚度", 3, .3), LEN], "EN 10279", "channel C 型鋼")
def _(w, h, t, L):
    if 2 * t >= w or t >= h:
        raise PartError("厚度過大")
    x = w / 2
    return prism([(-x, 0), (x, 0), (x, h), (x - t, h), (x - t, t), (-x + t, t), (-x + t, h), (-x, h)], L)


@part("ibeam", "型材", "H／I 型鋼", [N("h", "高度", 60, 5), N("b", "翼寬", 40, 5), N("tw", "腹板厚", 4, .3), N("tf", "翼板厚", 5, .3), LEN], "EN 10365", "i beam h 工字鋼")
def _(h, b, tw, tf, L):
    if tw >= b or 2 * tf >= h:
        raise PartError("板厚過大")
    x, y, w = b / 2, h / 2, tw / 2
    return prism([(-x, -y), (x, -y), (x, -y + tf), (w, -y + tf), (w, y - tf), (x, y - tf), (x, y), (-x, y), (-x, y - tf), (-w, y - tf), (-w, -y + tf), (-x, -y + tf)], L)


@part("tbar", "型材", "T 型鋼", [N("b", "翼寬", 40, 3), N("h", "高度", 40, 3), N("t", "厚度", 4, .3), LEN], "EN 10055", "t bar")
def _(b, h, t, L):
    if t >= min(b, h):
        raise PartError("厚度過大")
    return prism([(-b / 2, 0), (b / 2, 0), (b / 2, t), (t / 2, t), (t / 2, h), (-t / 2, h), (-t / 2, t), (-b / 2, t)], L)


@part("sqtube", "型材", "方管／矩形管", [N("w", "寬度", 30, 2), N("h", "高度", 30, 2), N("t", "壁厚", 2, .2), N("r", "外圓角", 3, 0), LEN], "EN 10219", "square tube 方通")
def _(w, h, t, r, L):
    if 2 * t >= min(w, h):
        raise PartError("壁厚過大")
    return one(rbox(w, h, L, r).cut(rbox(w - 2 * t, h - 2 * t, L, max(r - t, 0))))


@part("rtube", "型材", "圓管", [N("d", "外徑", 25, 1), N("t", "壁厚", 2, .1), LEN], "", "round tube pipe")
def _(d, t, L):
    return tube(d, d - 2 * t, L) if 2 * t < d else cyl(d, L)


@part("hexbar", "型材", "六角棒", [N("s", "對邊寬", 12, 1), LEN], "", "hex bar")
def _(s, L):
    return hexa(s, L)


@part("plate", "型材", "圓角孔板", [N("l", "長度", 80, 5), N("w", "寬度", 50, 5), N("t", "厚度", 5, .2), N("r", "圓角", 5, 0), N("d", "孔徑", 5.5, 0), N("e", "孔邊距", 8, 1)], "", "plate 安裝板 四孔")
def _(l, w, t, r, d, e):
    s = rbox(l, w, t, r)
    if d > 0:
        if e < d / 2 or 2 * e > min(l, w):
            raise PartError("孔邊距不合理")
        s = s.cut(*[cyl(d, t, 0, x, y) for x in (-l / 2 + e, l / 2 - e) for y in (-w / 2 + e, w / 2 - e)])
    return [(one(s), ALU)]


# ================= 管件 =================
FL = {"DN15": (95, 65, 4, 14, 16, 21.3), "DN20": (105, 75, 4, 14, 18, 26.9), "DN25": (115, 85, 4, 14, 18, 33.7), "DN32": (140, 100, 4, 18, 18, 42.4), "DN40": (150, 110, 4, 18, 18, 48.3),
      "DN50": (165, 125, 4, 18, 18, 60.3), "DN65": (185, 145, 8, 18, 18, 76.1), "DN80": (200, 160, 8, 18, 20, 88.9), "DN100": (220, 180, 8, 18, 20, 114.3)}


@part("flange", "管件", "平焊法蘭 PN16", [S("size", "公稱管徑", FL, "DN25"), B("blind", "盲板")], "EN 1092-1", "pipe flange 凸緣")
def _(size, blind):
    D, k, n, d, b, p = FL[size]
    s = fuse(cyl(D, b), cyl(k - d - 6, 2, b)).cut(*[cyl(d, b, 0, x, y) for x, y in ring(n, k / 2, 180 / n)])
    return one(s) if blind else one(s.cut(cyl(p + 1, b + 2)))


PIPE = [N("d", "外徑", 33.7, 3, 600), N("t", "壁厚", 3, .3, 50)]


def pipe_ok(d, t):
    if 2 * t >= d:
        raise PartError("壁厚過大")


@part("elbow", "管件", "彎頭", PIPE + [N("R", "彎曲半徑", 38, 3, 1000), N("a", "角度", 90, 5, 180)], "EN 10253", "elbow bend 彎管")
def _(d, t, R, a):
    pipe_ok(d, t)
    if R <= d / 2:
        raise PartError("彎曲半徑必須大於管半徑")
    ax = bd.Axis((0, 0, 0), (0, -1, 0))
    mk = lambda q: bd.Solid.revolve(bd.Face(bd.Wire(bd.Edge.make_circle(q / 2, bd.Plane((R, 0, 0))))), a, ax)
    return one(mk(d).cut(mk(d - 2 * t))).moved(at(x=-R))


@part("tee", "管件", "三通", PIPE + [N("L", "總長", 76, 10, 1500), N("H", "支管高度", 38, 5, 800)], "EN 10253", "tee T 型")
def _(d, t, L, H):
    pipe_ok(d, t)
    if H <= d / 2 or L <= d:
        raise PartError("長度過短")
    mk = lambda q: fuse(cyl(q, L, dir=(1, 0, 0)).moved(at(x=-L / 2)), cyl(q, H))
    return one(mk(d).cut(mk(d - 2 * t)))


@part("cross", "管件", "四通", PIPE + [N("L", "總長", 76, 10, 1500)], "", "cross 十字")
def _(d, t, L):
    pipe_ok(d, t)
    if L <= d:
        raise PartError("長度過短")
    mk = lambda q: fuse(cyl(q, L, dir=(1, 0, 0)).moved(at(x=-L / 2)), cyl(q, L, -L / 2))
    return one(mk(d).cut(mk(d - 2 * t)))


@part("reducer", "管件", "異徑接頭", [N("d1", "大端外徑", 48.3, 3), N("d2", "小端外徑", 33.7, 2), N("t", "壁厚", 3, .3), N("L", "長度", 64, 5)], "EN 10253", "reducer 大小頭")
def _(d1, d2, t, L):
    pipe_ok(min(d1, d2), t)
    a = L * .2

    def mk(q):
        x, y = d1 / 2 - q, d2 / 2 - q
        return lathe([(0, 0), (x, 0), (x, a), (y, L - a), (y, L), (0, L)])
    return one(mk(0).cut(mk(t)))


@part("cap", "管件", "管帽", PIPE + [N("L", "直段長度", 20, 1)], "EN 10253", "end cap 封頭")
def _(d, t, L):
    pipe_ok(d, t)

    def mk(q):
        dome = one(bd.Solid.make_sphere(q / 2).scale((1, 1, .5)).split(bd.Plane.XY, bd.Keep.TOP))
        return fuse(cyl(q, L), dome.moved(at(z=L)))
    return one(mk(d).cut(mk(d - 2 * t)))


@part("clamp", "管件", "管夾", [N("d", "管徑", 25, 3, 300), N("w", "寬度", 15, 3, 100), N("t", "厚度", 3, .5, 20), N("hole", "螺絲孔", 5.5, 1, 20)], "", "pipe clamp 管束")
def _(d, w, t, hole):
    f = hole * 2.4
    r = d / 2 + t
    b = fuse(cyl(2 * r, w, dir=(0, 1, 0)).moved(at(0, -w / 2, d / 2)), box(2 * r, w, d / 2), box(2 * (r + f), w, t))
    b = b.cut(cyl(d, w, dir=(0, 1, 0)).moved(at(0, -w / 2, d / 2)), box(d, w, d / 2), *[cyl(hole, t, 0, s * (r + f / 2)) for s in (1, -1)])
    return one(b)


@part("barb", "管件", "寶塔接頭", [N("d", "軟管內徑", 8, 2, 50), I("n", "倒鉤數", 4, 1, 10), N("s", "六角對邊", 14, 4, 80)], "", "hose barb 軟管")
def _(d, n, s):
    if s < d * 1.3:
        raise PartError("六角對邊過小")
    p, z = d * .55, s * .4
    q = [(0, z), (d * .5, z), (d * .5, z + 2)]
    for i in range(n):
        q += [(d * .59, z + 2 + i * p), (d * .5, z + 2 + (i + 1) * p)]
    H = z + 2 + n * p
    q.append((0, H))
    b = fuse(hexa(s, s * .4), lathe(q), cyl(s * .75, s * .7, -s * .7))
    return [(one(b.cut(cyl(d * .65, H + s, -s))), BRASS)]


# ================= 馬達 =================
NEMA = {"NEMA 14": (35.2, 26, 22, 2, 5, 3), "NEMA 17": (42.3, 31, 22, 2, 5, 3), "NEMA 23": (56.4, 47.14, 38.1, 1.6, 6.35, 5), "NEMA 34": (86, 69.6, 73, 2, 14, 6.5)}


@part("nema", "馬達・致動", "步進馬達", [S("size", "規格", NEMA, "NEMA 17"), N("L", "機身長度", 40, 15, 200), N("sl", "出軸長度", 24, 3, 100)], "NEMA", "stepper motor nema17 步進")
def _(size, L, sl):
    w, k, pd, ph, sd, hole = NEMA[size]
    e = w * .11
    H = [cyl(hole, 5, -4.5, x * k / 2, y * k / 2) for x in (1, -1) for y in (1, -1)]

    def block(h, z):
        b = box(w, w, h, z=z)
        return b.chamfer(e, None, [q for q in b.edges() if abs((q % .5).Z) > .99])
    cap = min(L * .22, 10)
    front = fuse(block(cap, -cap), cyl(pd, ph)).cut(*H)
    shaft = cyl(sd, sl + 2, 0)
    if sl > 8:
        shaft = shaft.cut(box(sd, sd, sl, sd * .9, 0, sl * .3 + 2))
    return [(one(front), ALU), (block(L - 2 * cap, -L + cap), BLACK), (block(cap, -L), ALU), (one(shaft.cut(cyl(sd, ph))) if False else one(shaft), STEEL),
            (box(w * .38, 6, cap * .7, 0, -w / 2 - 3, -L + cap * .2), WHITE)]


SERVO = {"SG90": (22.8, 12.2, 22.5, 32.2, 15.9, 28, 4.6), "MG90S": (22.8, 12.4, 22.8, 32.5, 16.2, 28, 4.8), "MG996R": (40.7, 19.7, 37.5, 54.5, 26.5, 49.5, 5.8)}


@part("servo", "馬達・致動", "舵機／伺服機", [S("size", "型號", SERVO, "SG90")], "", "servo sg90 mg996r rc")
def _(size):
    l, w, h, tl, tz, k, sd = SERVO[size]
    c = BLUE if size == "SG90" else BLACK
    big = size == "MG996R"
    ys = (w * .25, -w * .25) if big else (0,)
    tab = box(tl, w, 2.5, z=tz).cut(*[cyl(w * .2, 2.5, tz, x, y) for x in (k / 2, -k / 2) for y in ys])
    x = l / 2 - w / 2
    body = fuse(box(l, w, h), tab, cyl(w * .98, h * .18, h, x), cyl(w * .45, h * .18, h, x - w * .55))
    return [(one(body), c), (cyl(sd, 3.6, h * 1.18, x), WHITE if size == "SG90" else BRASS)]


@part("dcmotor", "馬達・致動", "直流馬達", [S("size", "型號", ["130", "370", "550", "775"], "370")], "", "dc motor 有刷")
def _(size):
    D, L, sd, sl, bd_, k, sc = {"130": (20, 25, 2, 9, 6.2, 0, 0), "370": (24.4, 31, 2, 12, 7, 17, 2.5), "550": (35.8, 57, 3.17, 14, 13, 25, 3), "775": (42, 66.7, 5, 20, 17.5, 29, 4)}[size]
    b = cyl(D, L, -L)
    if size == "130":
        b = one(b.intersect(box(D, 15, L, z=-L)))
    s = fuse(b, cyl(bd_, 2))
    if k:
        s = s.cut(*[cyl(sc, 3, -3, x) for x in (k / 2, -k / 2)])
    return [(one(s), STEEL), (cyl(sd, sl + 2), ALU), (cyl(D * .55, 2, -L - 2), BLACK),
            (bd.Compound([box(.6, 2.5, 5, x, 0, -L - 5) for x in (D * .22, -D * .22)]), COPPER)]


@part("fan", "馬達・致動", "散熱風扇", [S("size", "尺寸", ["40", "60", "80", "92", "120"], "40")], "", "cooling fan 風扇")
def _(size):
    w, k, h, d = {"40": (40, 32, 10, 3.4), "60": (60, 50, 15, 4.4), "80": (80, 71.5, 25, 4.4), "92": (92, 82.5, 25, 4.4), "120": (120, 105, 25, 4.4)}[size]
    r = w * .475
    fr = rbox(w, w, h, w * .06).cut(cyl(2 * r, h), *[cyl(d, h, 0, x * k / 2, y * k / 2) for x in (1, -1) for y in (1, -1)])
    spokes = [one(box(w * .3, w * .03, h * .12, w * .345).moved(bd.Location((0, 0, 0), (0, 0, a)))) for a in (30, 150, 270)]
    hub = w * .2
    fr = fuse(one(fr), *spokes, cyl(hub * 2, h * .12))
    blades = [cyl(hub * 2 * .97, h * .82, h * .14)]
    b0 = box(r - hub, w * .018, h * .85, hub + (r - hub) / 2 - .8, 0, -h * .425).moved(bd.Location((0, 0, h * .56), (42, 0, 0)))
    b0 = one(b0.intersect(cyl(2 * r * .97, h * .8, h * .16)))
    blades += [b0.moved(bd.Location((0, 0, 0), (0, 0, 360 * i / 7))) for i in range(7)]
    return [(one(fr), BLACK), (one(fuse(*blades)), "#3b424d")]


@part("cylinder", "馬達・致動", "氣壓缸", [N("bore", "缸徑", 20, 6, 100), N("st", "行程", 50, 5, 500), N("ext", "伸出量", 20, 0, 500)], "ISO 6432", "pneumatic cylinder 汽缸")
def _(bore, st, ext):
    if ext > st:
        raise PartError("伸出量不可大於行程")
    D, L, r = bore * 1.15, st + bore * 1.4, bore * .4
    cap = lambda z: cyl(bore * 1.4, bore * .8, z)
    ends = fuse(cap(0), cyl(bore, bore * .5, -bore * .5)).cut(cyl(bore * .22, bore, bore * .4, dir=(1, 0, 0)))
    top = fuse(cap(L - bore * .8), cyl(bore, bore * .5, L)).cut(cyl(bore * .22, bore, L - bore * .4, dir=(1, 0, 0)))
    return [(cyl(D, L - bore * 1.6, bore * .8), ALU), (one(ends), DARK), (one(top), DARK), (cyl(r, ext + bore * .8, L + bore * .5), STEEL)]


# ================= 電子 =================
def pins(n, m, x0, y0, z, h=8.5, p=2.54):
    """排針：塑膠座 + 金屬針。"""
    b = box(n * p, m * p, 2.5, x0, y0, z)
    q = [box(.64, .64, h, x0 + (i - (n - 1) / 2) * p, y0 + (j - (m - 1) / 2) * p, z + 2.5) for i in range(n) for j in range(m)]
    return b, q


@part("rpi", "電子", "Raspberry Pi 4B", [], "", "raspberry pi 樹莓派")
def _():
    t = 1.4
    o = (-42.5, -28)
    holes = [(3.5, 3.5), (61.5, 3.5), (3.5, 52.5), (61.5, 52.5)]
    pcb = rbox(85, 56, t, 3).cut(*[cyl(2.7, t, 0, x + o[0], y + o[1]) for x, y in holes])
    bx = lambda l, w, h, x, y: box(l, w, h, x + o[0], y + o[1], t)
    metal = [bx(21, 16, 13.5, 77.5, 45.75), bx(17.5, 13.2, 16, 79.3, 9), bx(17.5, 13.2, 16, 79.3, 27), bx(9, 7.5, 3.2, 11.2, 3), bx(7.5, 7, 3, 26, 3), bx(7.5, 7, 3, 39.5, 3)]
    b, q = pins(20, 2, 32.5 + o[0], 52.5 + o[1], t, 6)
    return [(one(pcb), PCB), (bd.Compound(metal), STEEL), (bd.Compound([bx(15, 15, 2.4, 29.3, 32.5)]), "#8d949e"),
            (bd.Compound([b, bx(7, 12, 6, 54, 7), bx(12, 15, 1, 46.5, 33), bx(9, 9, 1, 62, 33)]), BLACK), (bd.Compound(q), BRASS)]


@part("uno", "電子", "Arduino Uno", [], "", "arduino uno 開發板")
def _():
    t, X, Y = 1.6, 34.3, 26.65
    out = [(0, 0), (66, 0), (66, 1.3), (68.6, 3.8), (68.6, 36.6), (66, 39.2), (66, 51.8), (64.5, 53.3), (0, 53.3)]
    pcb = prism([(x - X, y - Y) for x, y in out], t).cut(*[cyl(3.2, t, 0, x - X, y - Y) for x, y in ((14, 2.5), (15.3, 50.7), (66.1, 7.6), (66.1, 35.5))])
    bx = lambda l, w, h, x, y: box(l, w, h, x - X, y - Y, t)
    hdr = [bx(25.4, 2.54, 8.5, 31.5, 50.8), bx(20.3, 2.54, 8.5, 54.3, 50.8), bx(20.3, 2.54, 8.5, 37.8, 2.5), bx(15.2, 2.54, 8.5, 57.1, 2.5)]
    return [(one(pcb), "#1f6f86"), (bd.Compound([bx(16.2, 12, 10.9, 1.7, 38.1)]), STEEL),
            (bd.Compound(hdr + [bx(14, 9, 11, 5, 7.6), bx(35.5, 7.5, 4, 46, 14)]), BLACK)]


@part("esp32", "電子", "ESP32 DevKit", [], "", "esp32 wifi 開發板")
def _():
    t = 1.6
    pcb = rbox(55, 28, t, 1.5).cut(*[cyl(3, t, 0, x, y) for x in (-25, 25) for y in (-11.5, 11.5)])
    p = [pins(19, 1, 0, y, 0, 6) for y in (-12.7, 12.7)]
    down = [one(b).moved(at(z=-2.5)) for b, _ in p]
    legs = [q.moved(at(z=-11)) for _, qs in p for q in qs]
    return [(one(pcb), BLACK), (bd.Compound(down), DARK), (bd.Compound(legs), BRASS),
            (bd.Compound([box(18, 16, 3.1, -14, 0, t), box(6, 8, 2.8, 25.5, 0, t)]), STEEL)]


@part("oled", "電子", "OLED 顯示模組 0.96\"", [], "", "oled lcd 螢幕 顯示器")
def _():
    t = 1.2
    pcb = rbox(27.3, 27.8, t, 1.5).cut(*[cyl(2.2, t, 0, x, y) for x in (-11.65, 11.65) for y in (-11.9, 11.9)])
    b, q = pins(4, 1, 0, 12.4, 0, 6)
    return [(one(pcb), "#1c4f9c"), (box(26.7, 19.3, 1.5, 0, -.5, t), BLACK), (box(21.7, 10.9, .1, 0, 1, t + 1.5), "#4fb7ff"),
            (one(b).moved(at(z=-2.5)), DARK), (bd.Compound([x.moved(at(z=-11)) for x in q]), BRASS)]


@part("battery", "電子", "圓柱電池", [S("size", "規格", ["AAA", "AA", "18650", "21700"], "18650")], "IEC", "battery 電池 鋰電")
def _(size):
    d, L = {"AAA": (10.5, 44.5), "AA": (14.5, 50.5), "18650": (18.4, 65), "21700": (21.2, 70)}[size]
    return [(cyl(d, L - 1.5), {"AAA": DARK, "AA": DARK, "18650": BLUE, "21700": "#3aa577"}[size]), (cyl(d * .38, 1.5, L - 1.5), STEEL)]


@part("holder18650", "電子", "18650 電池盒", [I("n", "節數", 2, 1, 8)], "", "battery holder 電池座")
def _(n):
    p, L, t = 20, 78, 1.6
    W = n * p + 2 * t
    b = box(W, L, 15).cut(*[fuse(cyl(18.9, L - 2 * t, dir=(0, 1, 0)), box(18.9, L - 2 * t, 12, 0, L / 2 - t)).moved(at((i - (n - 1) / 2) * p, -L / 2 + t, 11)) for i in range(n)])
    return [(one(b), BLACK)]


@part("standoff", "電子", "六角銅柱", [S("size", "規格", ["M2", "M2.5", "M3", "M4", "M5"], "M3"), N("L", "柱身長度", 10, 3, 100), S("kind", "型式", ["公母", "雙母"]), THREAD], "", "standoff 六角柱 隔離柱")
def _(size, L, kind, thread):
    s = {"M2": 4, "M2.5": 4.5, "M3": 5.5, "M4": 7, "M5": 8}[size]
    d, p = dia(size), PITCH[size]
    b = hexa(s, L)
    if kind == "雙母":
        return [(tap(b, d, p, L, thread), BRASS)]
    dep = min(L * .7, 8)
    tool = screw_solid(d + .15, .5413 * p + .05, p, dep + 1, crest=.25, root=.125) if thread else cyl(d * .85, dep + 1)
    return [(fuse(one(b.cut(tool.moved(at(z=L - dep)))), rod(d, p, 6, thread, -6)), BRASS)]


@part("pushbtn", "電子", "金屬按鈕開關", [S("d", "安裝孔徑", ["12", "16", "19", "22"], "16"), S("color", "燈圈", ["藍", "紅", "綠"])], "", "push button switch 按鈕")
def _(d, color):
    d = float(d)
    f = d * 1.2
    nutz = -d * .5
    return [(one(fuse(tube(f, d * .85, 2), tube(d, d * .85, d * 1.6, -d * 1.6))), STEEL), (cyl(d * .7, 2.4), ALU),
            (tube(d * .85, d * .7, 1.9), {"藍": "#38a7ff", "紅": RED, "綠": "#38c172"}[color]),
            (one(hexa(d * 1.25, 2.5, nutz).cut(cyl(d, 2.5, nutz))), STEEL), (cyl(d * .84, d * .6, -d * 2), BLACK)]


@part("led", "電子", "LED 燈", [S("d", "直徑", ["3", "5", "10"], "5"), S("color", "顏色", ["紅", "綠", "藍", "白"])], "", "led 發光二極體")
def _(d, color):
    d = float(d)
    h = d * 1.7
    body = fuse(cyl(d, h - d / 2), bd.Solid.make_sphere(d / 2).moved(at(z=h - d / 2)), cyl(d * 1.16, 1))
    legs = [box(.5, .5, L, x, 0, -L) for x, L in ((1.27, 25), (-1.27, 23))]
    return [(one(body), {"紅": RED, "綠": "#38c172", "藍": "#3b82f6", "白": WHITE}[color]), (bd.Compound(legs), STEEL)]


# ================= 結構五金 =================
@part("lbracket", "結構・五金", "L 型支架", [N("a", "底邊長", 40, 5), N("b", "立邊高", 40, 5), N("w", "寬度", 30, 5), N("t", "厚度", 4, .5), N("d", "孔徑", 5.5, 0), I("n", "每邊孔數", 2, 0, 6), B("rib", "加強肋", True)], "", "bracket 角碼 支架")
def _(a, b, w, t, d, n, rib):
    if t >= min(a, b):
        raise PartError("厚度過大")
    s = fuse(box(a, w, t, a / 2), box(t, w, b, t / 2))
    if rib:
        q = min(a, b) * .6
        f = poly_face([(t, t / 2, t), (q, t / 2, t), (t, t / 2, q)])
        s = fuse(s, bd.Solid.extrude(f, (0, -t, 0)))
    if d > 0 and n:
        cuts = []
        for i in range(n):
            y = (i - (n - 1) / 2) * w * .6 if n > 1 else 0
            if rib and abs(y) < t / 2 + d / 2:
                y = 0 if n == 1 else y
            cuts += [cyl(d, t * 3, -t, t + (a - t) * .68, y), cyl(d, t * 3, t + (b - t) * .68, dir=(1, 0, 0)).moved(at(-t, y, 0))]
        s = s.cut(*cuts)
    return one(s)


@part("gusset", "結構・五金", "三角補強板", [N("a", "邊長", 40, 5), N("t", "厚度", 4, .3), N("d", "孔徑", 5.5, 0)], "", "gusset 角板")
def _(a, t, d):
    s = prism([(0, 0), (a, 0), (a, a * .25), (a * .25, a), (0, a)], t)
    if d > 0:
        e = a * .14
        s = s.cut(*[cyl(d, t, 0, x, y) for x, y in ((e, e), (a * .78, e), (e, a * .78))])
    return [(one(s), ALU)]


@part("cornerbr", "結構・五金", "鋁擠角件", [S("series", "鋁擠系列", ["20", "30", "40"])], "", "corner bracket 角碼 鋁擠")
def _(series):
    w, d = {"20": (20, 5.5), "30": (30, 6.6), "40": (40, 8.8)}[series]
    t, a = w * .15, w * 1.0
    s = fuse(box(a, w * .9, t, a / 2), box(t, w * .9, a, t / 2))
    for y in (w * .45 - t / 2, -w * .45 + t / 2):
        f = poly_face([(0, y + t / 2, 0), (a, y + t / 2, 0), (a, y + t / 2, t), (t, y + t / 2, a), (0, y + t / 2, a)])
        s = fuse(s, bd.Solid.extrude(f, (0, -t, 0)))
    c = a * .58
    return [(one(s.cut(cyl(d, 3 * t, -t, c), cyl(d, 3 * t, c, dir=(1, 0, 0)).moved(at(x=-t)))), ALU)]


@part("hinge", "結構・五金", "鉸鏈", [N("L", "長度", 50, 10, 500), N("w", "葉片寬", 20, 5, 200), N("t", "厚度", 2, .5, 10), N("d", "孔徑", 4.2, 0, 20), N("a", "開啟角度", 180, 0, 270)], "", "hinge 合頁")
def _(L, w, t, d, a):
    pin = t * 1.6
    R = pin / 2 + t
    n = 5
    k = L / n

    def leaf(odd):
        s = box(w, L, t, R * .6 + w / 2, 0, -t / 2)
        idx = [i for i in range(n) if (i % 2 == 1) == odd]
        kn = [cyl(2 * R, k - .3, dir=(0, 1, 0)).moved(at(y=-L / 2 + i * k + .15)) for i in idx]
        gap = [cyl(2 * R + .6, k, dir=(0, 1, 0)).moved(at(y=-L / 2 + i * k)) for i in range(n) if i not in idx]
        s = one(fuse(s, *kn).cut(cyl(pin + .2, L, dir=(0, 1, 0)).moved(at(y=-L / 2)), *gap))
        if d > 0:
            s = s.cut(*[cyl(d, 3 * t, -t * 1.5, R * .6 + w * .55, y) for y in (-L * .3, 0, L * .3)])
        return one(s)
    up = bd.Location((0, 0, R))
    return [(leaf(False).moved(up), STEEL), (leaf(True).moved(up * bd.Location((0, 0, 0), (0, -a, 0))), ALU), (cyl(pin, L, dir=(0, 1, 0)).moved(at(0, -L / 2, R)), DARK)]


@part("knob", "結構・五金", "滾花旋鈕", [N("d", "直徑", 30, 5, 200), N("h", "高度", 16, 3, 100), N("bore", "軸孔直徑", 6, 1, 50), B("dcut", "D 型軸孔", True)], "", "knob 旋鈕 電位器")
def _(d, h, bore, dcut):
    if bore > d * .7:
        raise PartError("軸孔過大")
    n = max(12, int(d))
    s = lathe([(0, 0), (d / 2, 0), (d / 2, h * .85), (d / 2 - h * .15, h), (0, h)])
    s = s.cut(*[cyl(d * .06, h, 0, x, y) for x, y in ring(n, d / 2)])
    hole = cyl(bore, h * .75)
    if dcut:
        hole = one(hole.cut(box(bore, bore, h, bore * .8)))
    return [(one(s.cut(hole)), BLACK), (box(d * .3, d * .05, .5, d * .28, 0, h - .1), WHITE)]


@part("star", "結構・五金", "星形把手", [N("d", "直徑", 40, 10, 200), I("n", "瓣數", 5, 3, 12), S("size", "螺紋", ["M4", "M5", "M6", "M8", "M10"], "M6")], "DIN 6336", "star knob 梅花")
def _(d, n, size):
    h = d * .35
    b = cyl(d * .8, h, h * .6)
    b = fuse(b, *[cyl(d * .3, h, h * .6, x, y) for x, y in ring(n, d * .35)])
    b = fuse(one(b), cyl(d * .4, h * .7))
    return [(one(b.cut(cyl(dia(size) - PITCH[size], h * 1.1))), BLACK)]


@part("handle", "結構・五金", "U 型把手", [N("k", "孔距", 96, 20, 500), N("h", "高度", 32, 10, 200), N("d", "桿徑", 10, 3, 40)], "", "handle 拉手 把手")
def _(k, h, d):
    r = min(h * .45, k * .3)
    if r <= d / 2:
        raise PartError("桿徑過粗")
    q = math.sqrt(.5)
    x = k / 2
    hh = h - d / 2
    w = bd.Wire([bd.Edge.make_line((-x, 0, 0), (-x, 0, hh - r)),
                 bd.Edge.make_three_point_arc((-x, 0, hh - r), (-x + r - r * q, 0, hh - r + r * q), (-x + r, 0, hh)),
                 bd.Edge.make_line((-x + r, 0, hh), (x - r, 0, hh)),
                 bd.Edge.make_three_point_arc((x - r, 0, hh), (x - r + r * q, 0, hh - r + r * q), (x, 0, hh - r)),
                 bd.Edge.make_line((x, 0, hh - r), (x, 0, 0))])
    s = bd.Solid.sweep(bd.Face(bd.Wire(bd.Edge.make_circle(d / 2, bd.Plane((-x, 0, 0))))), w)
    return one(s.cut(*[cyl(d * .45, h * .4, 0, p) for p in (-x, x)]))


@part("foot", "結構・五金", "橡膠腳墊", [N("d", "底徑", 20, 5, 150), N("h", "高度", 10, 2, 100), N("hole", "螺絲孔", 4.5, 1, 20)], "", "rubber foot 腳墊 防滑")
def _(d, h, hole):
    if hole * 2 > d * .8:
        raise PartError("螺絲孔過大")
    return [(one(cone(d * .84, d, h).cut(cyl(hole, h), cyl(hole * 2, h * .5, h * .5))), BLACK)]


@part("levelfoot", "結構・五金", "調整腳", [N("d", "底盤直徑", 40, 10, 200), S("size", "螺紋", ["M6", "M8", "M10", "M12"], "M8"), N("L", "螺桿長度", 50, 10, 200)], "", "leveling foot 腳杯")
def _(d, size, L):
    s, k = HEXH[size]
    q = dia(size)
    z = d * .28
    return [(lathe([(0, 0), (d / 2, 0), (d / 2, d * .08), (d * .22, z), (0, z)]), BLACK), (fuse(hexa(s, k, z), rod(q, PITCH[size], L, False, z)), STEEL)]


@part("caster", "結構・五金", "萬向輪", [N("d", "輪徑", 50, 15, 200)], "", "caster wheel 腳輪 輪子")
def _(d):
    w, t = d * .38, d * .05
    H = d * 1.35
    off = d * .28
    wheel = cyl(d, w, dir=(0, 1, 0)).moved(at(off, -w / 2, d / 2))
    wheel = one(wheel).fillet(d * .05, [e for e in wheel.edges() if e.geom_type.name == "CIRCLE"])
    y = w / 2 + t * 1.5
    top = H - t * 3
    arms = []
    for s in (1, -1):
        f = poly_face([(off - d * .14, s * y, d * .38), (off + d * .14, s * y, d * .38), (d * .36, s * y, top), (-d * .3, s * y, top)])
        arms.append(bd.Solid.extrude(f, (0, t * s, 0)))
    fork = fuse(box(d * .66, 2 * y + 2 * t, t, d * .03, 0, top - t * .01), *arms)
    pl = box(d * 1.05, d * .85, t, z=H - t).cut(*[cyl(d * .11, t, H - t, x * d * .4, q * d * .3) for x in (1, -1) for q in (1, -1)])
    return [(wheel, BLACK), (one(fork), STEEL), (one(fuse(one(pl), cyl(d * .5, t * 2.02, H - t * 3))), STEEL), (cyl(d * .16, 2 * y + 4 * t, dir=(0, 1, 0)).moved(at(off, -y - 2 * t, d / 2)), DARK)]


@part("enclosure", "結構・五金", "圓角外殼盒", [N("l", "外長", 80, 10), N("w", "外寬", 50, 10), N("h", "外高", 30, 5), N("t", "壁厚", 2, .4), N("r", "圓角", 5, 0), B("posts", "四角螺絲柱", True), B("lid", "含上蓋", True)], "", "enclosure box case 外殼 盒子")
def _(l, w, h, t, r, posts, lid):
    if 2 * t + 2 > min(l, w, h):
        raise PartError("壁厚過大")
    ri = max(r - t, 0)
    b = one(rbox(l, w, h, r).cut(rbox(l - 2 * t, w - 2 * t, h, ri, t)))
    pos = [(sx * (l / 2 - t - 2.6), sy * (w / 2 - t - 2.6)) for sx in (1, -1) for sy in (1, -1)]
    if posts:
        env = rbox(l - t, w - t, h - 3, max(r - t / 2, 0))
        q = [one(cyl(7, h - 3, 0, x, y).intersect(env)) for x, y in pos]
        b = one(fuse(b, *q).cut(*[cyl(2.5, h - 3 - t, t, x, y) for x, y in pos]))
    out = [(b, "#4a5568")]
    if lid:
        c = .2
        k = fuse(rbox(l, w, t, r, h), rbox(l - 2 * t - 2 * c, w - 2 * t - 2 * c, 2, ri, h - 2))
        if posts:
            k = k.cut(*[cyl(3.4, t + 4, h - 3, x, y) for x, y in pos])
        out.append((one(k), "#e2e8f0"))
    return out


@part("spacerfoot", "結構・五金", "束線帶固定座", [N("w", "底座邊長", 20, 8, 60), N("tw", "束帶寬", 4, 1.5, 15)], "", "cable tie mount 理線")
def _(w, tw):
    h = w * .32
    if tw > w * .5:
        raise PartError("束帶過寬")
    b = fuse(rbox(w, w, 1.5, 2), box(w * .6, w * .6, h))
    cut = box(tw, w, h * .4, 0, 0, 1.5 + h * .1)
    cut2 = box(w, tw, h * .4, 0, 0, 1.5 + h * .1)
    return [(one(b.cut(cut, cut2)), WHITE)]


@part("magnet", "結構・五金", "釹磁鐵", [N("d", "直徑", 10, 1, 100), N("h", "厚度", 3, .5, 50), N("hole", "沉頭孔徑", 0, 0, 20)], "", "magnet 磁鐵")
def _(d, h, hole):
    s = cyl(d, h)
    if hole:
        if hole * 2 >= d:
            raise PartError("沉頭孔過大")
        k = min(hole / 2, h * .8)
        s = one(s.cut(cyl(hole, h), cone(hole, hole + 2 * k, k, h - k)))
    return s
