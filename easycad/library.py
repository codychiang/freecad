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
CATEGORIES = ["螺絲", "螺帽", "墊圈", "銷・鍵・扣環", "軸承", "齒輪", "傳動", "型材", "管件", "馬達・致動", "電子", "結構・五金", "機器人・支架", "流體・葉輪", "建築・模型・光學", "3D列印・機構", "居家・創客"]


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


# ================= 新增標準零件（3D列印・機構 / 傳動 / 電子 / 五金）=================
@part("dovetail_rail", "3D列印・機構", "燕尾滑軌（公／母）", [
    S("side", "類型", ["成對組裝", "公軌", "母槽"], "成對組裝"),
    N("w", "燕尾底寬", 18, 6, 120), N("h", "燕尾高", 8, 3, 60),
    N("L", "長度", 60, 10, 400), N("ang", "斜角°", 60, 35, 75),
    N("gap", "單邊間隙", 0.25, 0, 1.5),
], "", "dovetail rail slide 滑台 燕尾槽 滑軌")
def _(side, w, h, L, ang, gap):
    dx = h / math.tan(math.radians(ang))
    top_w = w - 2 * dx
    if top_w < 2:
        raise PartError("燕尾頂寬過小，請增大底寬或斜角")
    base_h = max(3.0, h * 0.45)
    # 公軌：沿 Y 軸拉伸，截面在 XZ 平面
    m_pts = [(-w / 2, base_h), (w / 2, base_h), (top_w / 2, base_h + h), (-top_w / 2, base_h + h)]
    male_tail = bd.Solid.extrude(poly_face([(x, -L / 2, z) for x, z in m_pts]), (0, L, 0))
    male = one(fuse(box(w + 6, L, base_h), male_tail))
    # 母槽：外框挖掉放大 gap 的燕尾槽
    g = gap
    fw = w + 12
    fh = h + base_h + 4
    f_cut = [(-w / 2 - g, base_h - g), (w / 2 + g, base_h - g), (top_w / 2 + g, base_h + h + 0.2), (-top_w / 2 - g, base_h + h + 0.2)]
    cut_solid = bd.Solid.extrude(poly_face([(x, -L / 2 - 1, z) for x, z in f_cut]), (0, L + 2, 0))
    female = one(box(fw, L, fh - base_h, 0, 0, base_h).cut(cut_solid))
    if side == "公軌":
        return [(male, ORANGE)]
    if side == "母槽":
        return [(female.moved(at(0, 0, -base_h)), BLUE)]
    return [(male, ORANGE), (female, "#4a5568")]


@part("snap_clip", "3D列印・機構", "彈性卡扣（懸臂卡勾）", [
    N("L", "懸臂長", 20, 6, 80), N("w", "寬度", 8, 3, 50),
    N("t", "臂厚", 2.2, 0.8, 10), N("hook", "勾深", 2.5, 0.6, 12),
    N("base", "底座高", 4, 1.5, 20),
], "", "snap fit cantilever clip 卡扣 扣具")
def _(L, w, t, hook, base):
    # 截面在 XZ 平面，沿 Y 拉伸 w
    pts = [
        (-t * 1.6, 0), (t * 1.6, 0), (t * 1.6, base), (t / 2, base),
        (t / 2, base + L - hook * 2.2), (t / 2 + hook, base + L - hook * 1.6),
        (t / 2 + hook, base + L - hook * 1.1), (t / 2, base + L),
        (-t / 2, base + L), (-t / 2, base), (-t * 1.6, base),
    ]
    s = bd.Solid.extrude(poly_face([(x, -w / 2, z) for x, z in pts]), (0, w, 0))
    return [(one(s), ORANGE)]


@part("living_hinge", "3D列印・機構", "一體活動鉸鏈（原位列印）", [
    N("L", "總長", 50, 18, 200), N("w", "單翼寬", 18, 8, 80),
    N("t", "板厚", 4, 2, 16), I("knuckles", "節數", 5, 3, 15),
    N("gap", "活動間隙", 0.35, 0.15, 1.2),
], "", "print in place hinge 一體鉸鏈 活頁 原位列印")
def _(L, w, t, knuckles, gap):
    if knuckles % 2 == 0:
        knuckles += 1
    od = max(t * 1.6, 6.0)
    pin_d = max(od * 0.45, 2.4)
    seg = (L - (knuckles - 1) * gap) / knuckles
    if seg < 2.5:
        raise PartError("節數過多或總長過短")
    zc = od / 2
    leaf_a, leaf_b = [], []
    # 兩側翼板（留出軸筒半徑空間）
    leaf_a.append(box(w, L, t, -(w / 2 + od * 0.45), 0, 0).cut(
        cyl(3.4, t + 1, -0.5, -(w * 0.55 + od * 0.45), -L * 0.3),
        cyl(3.4, t + 1, -0.5, -(w * 0.55 + od * 0.45), L * 0.3),
    ))
    leaf_b.append(box(w, L, t, (w / 2 + od * 0.45), 0, 0).cut(
        cyl(3.4, t + 1, -0.5, (w * 0.55 + od * 0.45), -L * 0.3),
        cyl(3.4, t + 1, -0.5, (w * 0.55 + od * 0.45), L * 0.3),
    ))
    # 中心貫通銷屬於 A 側
    leaf_a.append(cyl(pin_d, L - 0.4, dir=(0, 1, 0)).moved(at(0, -(L - 0.4) / 2, zc)))
    y0 = -L / 2
    for i in range(knuckles):
        yc = y0 + i * (seg + gap)
        k_cyl = cyl(od, seg, dir=(0, 1, 0)).moved(at(0, yc, zc))
        if i % 2 == 0:
            bridge = box(od * 0.7, seg, t, -od * 0.35, yc + seg / 2, 0)
            leaf_a.append(fuse(k_cyl, bridge))
        else:
            bridge = box(od * 0.7, seg, t, od * 0.35, yc + seg / 2, 0)
            kn = fuse(k_cyl, bridge).cut(cyl(pin_d + 2 * gap, seg + 0.4, dir=(0, 1, 0)).moved(at(0, yc - 0.2, zc)))
            leaf_b.append(kn)
    return [(one(fuse(*leaf_a)), ORANGE), (one(fuse(*leaf_b)), BLUE)]


@part("ball_joint", "3D列印・機構", "萬向球頭關節（公／母）", [
    S("side", "類型", ["成對", "球頭", "球窩"], "成對"),
    N("d", "球徑", 14, 6, 50), N("neck", "頸徑", 7, 3, 30),
    N("wall", "球窩壁厚", 3, 1.2, 12), N("gap", "單邊間隙", 0.3, 0.05, 1.2),
], "", "ball socket joint 球關節 萬向節 機器人關節")
def _(side, d, neck, wall, gap):
    if neck >= d * 0.8:
        raise PartError("頸徑須小於球徑的 80%")
    zc = d * 0.9
    ball = fuse(cyl(d * 0.9, 3, 0), cyl(neck, zc, 2.5), bd.Solid.make_sphere(d / 2).moved(at(0, 0, zc)))
    od = d + 2 * gap + 2 * wall
    soc = fuse(bd.Solid.make_sphere(od / 2).moved(at(0, 0, zc)), cyl(od * 0.75, d * 0.6, zc + od * 0.32))
    # 切開下方讓球頭裝入＋兩側彈性開槽
    cut_bottom = box(od * 2, od * 2, od, 0, 0, zc - od - d * 0.28)
    slot = box(od + 2, max(1.6, wall * 0.6), d * 0.65, 0, 0, zc - d * 0.45)
    cavity = bd.Solid.make_sphere(d / 2 + gap).moved(at(0, 0, zc))
    socket = one(soc.cut(cavity, cut_bottom, slot))
    if side == "球頭":
        return [(one(ball), ORANGE)]
    if side == "球窩":
        return [(socket.moved(at(0, 0, -(zc - d * 0.28))), BLUE)]
    return [(one(ball), ORANGE), (socket.moved(at(0, 0, 0)), "#4a5568")]


@part("cable_chain", "3D列印・機構", "坦克拖鏈單節", [
    N("iw", "內寬", 15, 6, 60), N("ih", "內高", 10, 5, 40),
    N("pitch", "節距", 22, 12, 60), N("t", "壁厚", 2.2, 1.2, 6),
], "", "drag chain cable chain 拖鏈 履帶線槽")
def _(iw, ih, pitch, t):
    ow, oh = iw + 2 * t, ih + 2 * t
    L = pitch + oh * 0.65
    outer = box(L, ow, oh)
    inner = box(L + 2, iw, ih, 0, 0, t)
    body = outer.cut(inner)
    # 兩端樞軸孔與凸銷
    pin_r = max(1.6, oh * 0.16)
    hole = cyl(pin_r * 2 + 0.5, ow + 2, dir=(0, 1, 0)).moved(at(-pitch / 2, -(ow + 2) / 2, oh / 2))
    pin_l = cyl(pin_r * 2, t * 0.9, dir=(0, 1, 0)).moved(at(pitch / 2, ow / 2 - 0.1, oh / 2))
    pin_r_s = cyl(pin_r * 2, t * 0.9, dir=(0, -1, 0)).moved(at(pitch / 2, -ow / 2 + 0.1, oh / 2))
    # 上方壓線開窗
    top_cut = box(pitch * 0.55, iw * 0.85, t + 1, 0, 0, oh - t - 0.5)
    return [(one(fuse(body, pin_l, pin_r_s).cut(hole, top_cut)), DARK)]


@part("thumb_nut", "3D列印・機構", "滾花手轉螺帽", [
    S("size", "螺紋", ["M3", "M4", "M5", "M6", "M8", "M10"], "M5"),
    N("od", "外徑", 16, 8, 50), N("h", "厚度", 8, 3, 30), THREAD,
], "", "knurled thumb nut 手轉螺帽 旋鈕螺母")
def _(size, od, h, thread):
    q = dia(size)
    if od < q + 4:
        raise PartError("外徑須大於螺紋直徑 + 4 mm")
    n = max(12, int(round(od * 1.4)))
    knurls = [cyl(1.4, h, 0, x, y) for x, y in ring(n, od / 2)]
    body = fuse(cyl(od, h), *knurls)
    if thread:
        body = body.cut(cyl(q - PITCH[size] * 0.9, h + 1, -0.5))
    else:
        body = body.cut(cyl(q * 0.88, h + 1, -0.5))
    return [(one(body), ORANGE)]


@part("geneva_wheel", "齒輪", "槽輪間歇輪（馬爾他十字）", [
    I("slots", "槽數", 6, 4, 12), N("cd", "中心距", 40, 18, 200),
    N("h", "厚度", 8, 2, 50), N("bore", "軸孔", 6, 0, 50), N("pin_d", "撥銷直徑", 5, 2, 20),
], "", "geneva drive maltese cross 槽輪 間歇機構")
def _(slots, cd, h, bore, pin_d):
    a = math.pi / slots
    r_drive = cd * math.sin(a)
    r_wheel = math.sqrt(max(cd * cd - r_drive * r_drive, 1))
    if r_wheel <= bore / 2 + 2:
        raise PartError("軸孔過大")
    w = cyl(r_wheel * 2, h)
    slot_w = pin_d + 0.5
    slot_len = r_wheel - (cd - r_drive) + pin_d
    cuts = []
    for i in range(slots):
        th = 2 * math.pi * i / slots
        # 放射狀直槽
        c_box = box(slot_len + 4, slot_w, h + 2, r_wheel - slot_len / 2 + 2, 0, -1).moved(bd.Location((0, 0, 0), (0, 0, math.degrees(th))))
        cuts.append(c_box)
        # 槽底圓角孔
        rx = (r_wheel - slot_len) * math.cos(th)
        ry = (r_wheel - slot_len) * math.sin(th)
        cuts.append(cyl(slot_w, h + 2, -1, rx, ry))
        # 相鄰兩槽之間的鎖止圓弧
        th_m = th + a
        cuts.append(cyl(r_drive * 1.45, h + 2, -1, cd * math.cos(th_m), cd * math.sin(th_m)))
    if bore > 0.1:
        cuts.append(cyl(bore, h + 2, -1))
    return [(one(w.cut(*cuts)), BRASS)]


@part("universal_joint", "傳動", "萬向接頭（十字萬向節）", [
    N("od", "外徑", 16, 8, 60), N("bore", "軸孔", 6, 2, 30), N("L", "總長", 38, 18, 120),
], "", "universal joint u-joint cardan 萬向節")
def _(od, bore, L):
    if bore >= od - 3:
        raise PartError("軸孔過大")
    hub_l = L * 0.34
    yoke_l = L * 0.54
    gap = od * 0.44
    y1 = fuse(cyl(od, hub_l, 0), cyl(od, yoke_l - hub_l, hub_l).cut(box(gap, od + 2, yoke_l, 0, 0, hub_l))).cut(cyl(bore, hub_l + 1, -0.5))
    y2 = fuse(cyl(od, hub_l, L - hub_l), cyl(od, yoke_l - hub_l, L - yoke_l).cut(box(od + 2, gap, yoke_l, 0, 0, L - yoke_l - 0.5))).cut(cyl(bore, hub_l + 1, L - hub_l - 0.5))
    pin_d = max(2.5, od * 0.22)
    cross = fuse(
        cyl(pin_d, od * 0.96, dir=(1, 0, 0)).moved(at(-od * 0.48, 0, L / 2)),
        cyl(pin_d, od * 0.96, dir=(0, 1, 0)).moved(at(0, -od * 0.48, L / 2)),
        box(gap * 0.85, gap * 0.85, gap * 0.85, 0, 0, L / 2 - gap * 0.425),
    )
    return [(one(y1), STEEL), (one(y2), STEEL), (one(cross), DARK)]


@part("shaft_collar", "傳動", "軸用固定環（鎖緊環）", [
    N("bore", "軸徑", 8, 3, 60), N("od", "外徑", 18, 8, 100), N("w", "寬度", 9, 4, 40),
], "", "shaft collar clamp 軸環 止動環 固定環")
def _(bore, od, w):
    if od < bore + 5:
        raise PartError("外徑須大於軸徑 + 5 mm")
    s = tube(od, bore, w).cut(
        box(od, max(1.2, (od - bore) * 0.16), w + 2, od / 2, 0, -1),
        cyl(3.2, od, dir=(0, 1, 0)).moved(at((bore + od) / 4 + 1, -od / 2, w / 2)),
    )
    return [(one(s), DARK)]


@part("belt_clamp", "傳動", "GT2 同步帶壓塊", [
    I("teeth", "咬合齒數", 6, 3, 20), N("bw", "皮帶寬", 6, 4, 15), N("hole", "鎖固孔徑", 3.4, 2, 6),
], "", "gt2 belt clamp timing belt 同步帶 壓塊")
def _(teeth, bw, hole):
    L = teeth * 2.0 + 14.0
    W = bw + 10.0
    H = 6.5
    b = rbox(L, W, H, 1.5)
    cuts = [cyl(hole, H + 2, -1, sx * (L / 2 - 4), 0) for sx in (-1, 1)]
    for i in range(teeth):
        x = (i - (teeth - 1) / 2) * 2.0
        cuts.append(box(1.0, bw + 0.6, 1.4, x, 0, -0.1))
    return [(one(b.cut(*cuts)), ORANGE)]


@part("usbc_port", "電子", "USB-C 母座開孔模組", [
    N("panel", "面板厚", 2.5, 0.8, 10), B("cutout_only", "僅輸出開孔刀具", False),
], "", "usb-c type-c connector port 開孔 面板")
def _(panel, cutout_only):
    # 標準 USB-C 開孔：9.2 x 3.4 mm 圓角槽
    l, w, r = 9.2, 3.4, 1.5
    plug = fuse(box(l - 2 * r, w, panel + 8, 0, 0, 0), cyl(w, panel + 8, 0, -(l / 2 - r), 0), cyl(w, panel + 8, 0, (l / 2 - r), 0))
    if cutout_only:
        return [(one(plug), RED)]
    pcb_s = box(14, 12, 1.6, 0, 0, -1.6)
    shell = fuse(box(l - 2 * r, w, 7.5, 0, 0, 0), cyl(w, 7.5, 0, -(l / 2 - r), 0), cyl(w, 7.5, 0, (l / 2 - r), 0))
    return [(one(pcb_s), PCB), (one(shell), STEEL)]


@part("rocker_switch", "電子", "船型開關（KCD1）", [
    S("spec", "規格", ["15×21 標準", "13×19 迷你"], "15×21 標準"),
], "", "rocker switch power switch 船型開關 電源開關")
def _(spec):
    l, w = (21.0, 15.0) if "21" in spec else (19.0, 13.0)
    body = box(l - 1.6, w - 1.6, 14, 0, 0, -14)
    bezel = rbox(l, w, 2.4, 1.0, 0)
    rocker = box(l - 5, w - 4.5, 4.5, 0, 0, 2.0).moved(bd.Location((0, 0, 0), (0, 10, 0)))
    pins = fuse(box(0.8, 4.8, 6, -4.5, 0, -20), box(0.8, 4.8, 6, 4.5, 0, -20))
    return [(one(fuse(body, bezel)), DARK), (one(rocker), RED), (one(pins), BRASS)]


@part("limit_switch", "電子", "微動開關（KW11 限位）", [
    B("lever", "含金屬壓柄", True),
], "", "micro switch endstop limit switch 微動開關 限位開關")
def _(lever):
    body = box(20, 6.5, 10.5).cut(
        cyl(2.4, 8, dir=(0, 1, 0)).moved(at(-4.8, -4, 2.8)),
        cyl(2.4, 8, dir=(0, 1, 0)).moved(at(4.8, -4, 2.8)),
    )
    btn = box(2.5, 3.0, 2.0, -4.5, 0, 10.5)
    pins = fuse(*[box(0.6, 3.2, 4.5, x, 0, -4.5) for x in (-6.5, 0, 6.5)])
    out = [(one(body), DARK), (one(btn), RED), (one(pins), STEEL)]
    if lever:
        lv = box(18, 4.0, 0.5, -1, 0, 12.2).moved(bd.Location((0, 0, 0), (0, -8, 0)))
        out.append((one(lv), STEEL))
    return out


@part("potentiometer", "電子", "旋轉電位器（WH148）", [
    N("shaft_l", "軸長", 15, 6, 30),
], "", "potentiometer rotary knob wh148 可變電阻 電位器")
def _(shaft_l):
    base = cyl(16.5, 9, 0)
    bushing = cyl(7.0, 6.5, 9)
    shaft = cyl(6.0, shaft_l, 15.5).cut(box(6, 2.2, shaft_l * 0.65, 0, 2.6, 15.5 + shaft_l * 0.35))
    pins = fuse(*[box(0.8, 1.2, 5.5, x, -8.5, 1.0) for x in (-5, 0, 5)])
    return [(one(base), BLUE), (one(fuse(bushing, shaft)), ALU), (one(pins), STEEL)]


@part("dc_jack", "電子", "DC 5.5×2.1 電源母座", [
    N("d", "安裝孔徑", 11, 8, 14),
], "", "dc barrel jack power socket 電源插座")
def _(d):
    body = cyl(d, 12, -12)
    nut = hexa(d + 3, 2.5, 0).cut(cyl(d - 0.5, 3, -0.2))
    rim = cyl(d + 2.5, 2.0, -2.0)
    hole = cyl(5.6, 10, -8)
    pin = cyl(2.1, 8, -8)
    return [(one(fuse(body, rim).cut(hole)), DARK), (one(nut), STEEL), (one(pin), BRASS)]


@part("din_rail", "結構・五金", "DIN 35 導軌（TH35）", [
    N("L", "長度", 120, 20, 1000), B("slotted", "帶長條安裝孔", True),
], "IEC 60715", "din rail th35 配電箱 導軌")
def _(L, slotted):
    t = 1.0
    pts = [
        (-17.5, 7.5), (-12.5, 7.5), (-12.5, 0), (12.5, 0), (12.5, 7.5), (17.5, 7.5),
        (17.5, 7.5 - t), (12.5 + t, 7.5 - t), (12.5 + t, t), (-12.5 - t, t), (-12.5 - t, 7.5 - t), (-17.5, 7.5 - t),
    ]
    s = bd.Solid.extrude(poly_face([(x, -L / 2, z) for x, z in pts]), (0, L, 0))
    if slotted and L >= 35:
        n = max(1, int(L // 25))
        cuts = []
        for i in range(n):
            y = (i - (n - 1) / 2) * 25.0
            cuts.append(fuse(box(6.2, 12, 3, 0, y, -1), cyl(6.2, 3, -1, 0, y - 6), cyl(6.2, 3, -1, 0, y + 6)))
        s = s.cut(*cuts)
    return [(one(s), ALU)]


@part("din_clip", "結構・五金", "DIN 35 導軌卡扣座", [
    N("w", "寬度", 25, 10, 120), N("hole", "固定孔徑", 3.4, 2, 6),
], "", "din rail clip mount 導軌卡扣")
def _(w, hole):
    pts = [
        (-22, 0), (22, 0), (22, 8), (18, 8), (18, 4.5), (14, 4.5), (14, 6.2),
        (18.2, 6.2), (18.2, 9.5), (-18.2, 9.5), (-18.2, 6.2), (-14, 6.2), (-14, 4.5), (-18, 4.5), (-18, 8), (-22, 8),
    ]
    s = bd.Solid.extrude(poly_face([(x, -w / 2, z) for x, z in pts]), (0, w, 0))
    s = s.cut(cyl(hole, 12, -1, -10, 0), cyl(hole, 12, -1, 10, 0))
    return [(one(s), ORANGE)]


@part("cable_grommet", "結構・五金", "過線護圈／防折護套", [
    N("panel_d", "面板孔徑", 14, 6, 60), N("cable_d", "線徑", 8, 2, 50), N("panel_t", "面板厚", 2.5, 1, 10),
], "", "cable grommet bushing 過線圈 護線套")
def _(panel_d, cable_d, panel_t):
    if cable_d >= panel_d - 1.5:
        raise PartError("線徑須小於面板孔徑 - 1.5 mm")
    flange = panel_d + 5.0
    ft = 2.0
    s = fuse(
        cyl(flange, ft, 0),
        cyl(panel_d - 0.2, panel_t, ft),
        cyl(flange, ft, ft + panel_t),
    ).cut(cyl(cable_d, ft * 2 + panel_t + 2, -1))
    return [(one(s), BLACK)]


# ================= 第二批擴充標準零件（+20 種，共 141 種）=================
@part("gridfinity_bin", "3D列印・機構", "Gridfinity 收納格（42mm）", [
    I("nx", "X 格數", 2, 1, 6), I("ny", "Y 格數", 1, 1, 6),
    I("u", "高度單位 (×7mm)", 3, 2, 10), N("t", "壁厚", 1.6, 0.8, 4),
    B("magnet", "底部 6×2 磁鐵孔", True),
], "Gridfinity 42mm", "gridfinity bin organizer box 收納盒 模組收納")
def _(nx, ny, u, t, magnet):
    L, W, H = nx * 42.0 - 0.5, ny * 42.0 - 0.5, u * 7.0
    base_h = 4.75
    body = rbox(L, W, H - base_h, 3.75, base_h)
    cavity = rbox(L - 2 * t, W - 2 * t, H - base_h, max(1.0, 3.75 - t), base_h + 2.0)
    feet = []
    mag_cuts = []
    for ix in range(nx):
        for iy in range(ny):
            cx = (ix - (nx - 1) / 2) * 42.0
            cy = (iy - (ny - 1) / 2) * 42.0
            feet.append(rbox(36.0, 36.0, base_h + 0.2, 2.0, 0).moved(at(cx, cy, 0)))
            if magnet:
                for sx in (-1, 1):
                    for sy in (-1, 1):
                        mag_cuts.append(cyl(6.2, 2.4, -0.1, cx + sx * 13.0, cy + sy * 13.0))
    s = fuse(body, *feet).cut(cavity, *mag_cuts)
    return [(one(s), "#2a9d9a")]


@part("compliant_flexure", "3D列印・機構", "柔性彈片鉸鏈（無軸承）", [
    N("L", "總長", 44, 16, 150), N("w", "寬度", 14, 4, 60),
    N("h", "底座厚", 6, 3, 25), N("flex_l", "彈片長", 14, 4, 60), N("flex_t", "彈片厚", 0.9, 0.4, 3),
], "", "compliant mechanism living flexure 柔性機構 彈片")
def _(L, w, h, flex_l, flex_t):
    if flex_l >= L - 8:
        raise PartError("彈片長須小於總長 - 8 mm")
    end_l = (L - flex_l) / 2
    s = fuse(
        box(end_l, w, h, -(flex_l / 2 + end_l / 2), 0, 0),
        box(end_l, w, h, (flex_l / 2 + end_l / 2), 0, 0),
        box(flex_l + 0.4, w, flex_t, 0, 0, (h - flex_t) / 2),
    ).cut(
        cyl(3.4, h + 2, -1, -(flex_l / 2 + end_l / 2), 0),
        cyl(3.4, h + 2, -1, (flex_l / 2 + end_l / 2), 0),
    )
    return [(one(s), ORANGE)]


@part("twist_lock", "3D列印・機構", "旋轉卡口（快拆接頭）", [
    S("side", "類型", ["成對", "公口", "母座"], "成對"),
    N("d", "外徑", 36, 16, 120), N("h", "單邊高度", 12, 6, 40),
    I("tabs", "卡耳數", 3, 2, 4), N("gap", "間隙", 0.3, 0.1, 1.0),
], "", "bayonet twist lock 卡口 快拆 旋轉鎖")
def _(side, d, h, tabs, gap):
    di = d * 0.62
    # 公口：底座＋圓筒＋外凸卡耳
    m_base = cyl(d, 3, 0)
    m_cyl = tube(di, di - 4.4, h - 3, 3)
    m_tabs = [box(d * 0.18, 4.0, 2.4, di / 2 + d * 0.05, 0, h - 3.2).moved(bd.Location((0, 0, 0), (0, 0, 360 * i / tabs))) for i in range(tabs)]
    male = one(fuse(m_base, m_cyl, *m_tabs))
    # 母座：外殼＋內孔＋讓位槽與鎖槽
    f_outer = tube(d, di + 2 * gap, h, 0)
    f_top = cyl(d, 3, h)
    f_cuts = []
    for i in range(tabs):
        a = 360 * i / tabs
        f_cuts.append(box(d * 0.22, 4.8 + 2 * gap, h + 1, di / 2 + d * 0.06, 0, -0.5).moved(bd.Location((0, 0, 0), (0, 0, a))))
        f_cuts.append(box(d * 0.22, 4.8 + 2 * gap, 3.0 + 2 * gap, di / 2 + d * 0.06, 0, 2.5).moved(bd.Location((0, 0, 0), (0, 0, a + 22))))
    female = one(fuse(f_outer, f_top).cut(*f_cuts))
    if side == "公口":
        return [(male, ORANGE)]
    if side == "母座":
        return [(female, BLUE)]
    return [(male, ORANGE), (female.moved(at(0, 0, 3.2)), "#4a5568")]


@part("cable_clip", "3D列印・機構", "桌面多槽理線夾", [
    I("slots", "線槽數", 3, 1, 8), N("cd", "線徑", 5.5, 2.5, 14), N("L", "長度", 22, 10, 80),
], "", "cable organizer clip desk cord holder 理線夾 線夾")
def _(slots, cd, L):
    pitch = cd + 4.0
    W = slots * pitch + 5.0
    H = cd + 5.0
    b = rbox(W, L, H, 2.5)
    cuts = []
    for i in range(slots):
        x = (i - (slots - 1) / 2) * pitch
        cuts.append(cyl(cd, L + 2, dir=(0, 1, 0)).moved(at(x, -(L + 2) / 2, H - cd / 2 - 1.2)))
        cuts.append(box(cd * 0.68, L + 2, cd, x, 0, H - cd * 0.6))
    return [(one(b.cut(*cuts)), DARK)]


@part("pegboard_hook", "3D列印・機構", "洞洞板掛鉤（通用）", [
    N("pitch", "孔距", 25.4, 15, 45), N("hook_l", "掛臂長", 35, 12, 120), N("peg_d", "插銷徑", 5.6, 3, 10),
], "", "pegboard skadis hook 洞洞板 掛鉤")
def _(pitch, hook_l, peg_d):
    back = rbox(pitch + 14, 4.5, 16, 2.0, 0)
    peg1 = fuse(cyl(peg_d, 8, dir=(0, -1, 0)).moved(at(-pitch / 2, -2, 8)), cyl(peg_d, 6, 8, -pitch / 2, -8.5))
    peg2 = cyl(peg_d, 8, dir=(0, -1, 0)).moved(at(pitch / 2, -2, 8))
    arm = fuse(
        cyl(6.5, hook_l, dir=(0, 1, 0)).moved(at(0, 2, 7)),
        cyl(6.5, 12, 7, 0, hook_l + 2),
        bd.Solid.make_sphere(3.25).moved(at(0, hook_l + 2, 7)),
        bd.Solid.make_sphere(3.25).moved(at(0, hook_l + 2, 19)),
    )
    return [(one(fuse(back, peg1, peg2, arm)), ORANGE)]


@part("filament_clip", "3D列印・機構", "3D 列印線材防鬆夾", [
    S("fd", "線徑", ["1.75", "2.85"], "1.75"), N("L", "長度", 22, 14, 40),
], "", "filament clip spool clip 線材夾 耗材夾")
def _(fd, L):
    d = float(fd) + 0.15
    b = rbox(L, 12, 4.5, 2.0)
    c1 = cyl(d, 14, dir=(0, 1, 0)).moved(at(-L * 0.25, -7, 2.25))
    c2 = cyl(d, 14, dir=(0, 1, 0)).moved(at(L * 0.25, -7, 2.25))
    s1 = box(d * 0.72, 14, 3.0, -L * 0.25, 0, 2.5)
    s2 = box(d * 0.72, 14, 3.0, L * 0.25, 0, 2.5)
    return [(one(b.cut(c1, c2, s1, s2)), ORANGE)]


@part("ratchet_pawl", "齒輪", "單向棘輪＋棘爪組", [
    I("z", "齒數", 16, 8, 48), N("od", "棘輪外徑", 44, 18, 160), N("h", "厚度", 8, 3, 30), N("bore", "軸孔", 8, 2, 40),
], "", "ratchet pawl one way clutch 棘輪 棘爪 單向機構")
def _(z, od, h, bore):
    r_out = od / 2
    r_in = r_out * 0.82
    if bore >= r_in * 1.6:
        raise PartError("軸孔過大")
    pts = []
    for i in range(z):
        a0 = 2 * math.pi * i / z
        a1 = 2 * math.pi * (i + 0.18) / z
        pts.append((r_in * math.cos(a0), r_in * math.sin(a0)))
        pts.append((r_out * math.cos(a1), r_out * math.sin(a1)))
    wheel = prism(pts, h).cut(cyl(bore, h + 2, -1))
    # 棘爪放在右側外緣
    px, py = r_out + 10, -8
    pawl = fuse(cyl(9, h, 0, px, py), box(14, 5, h, px - 6, py + 5, 0).moved(bd.Location((0, 0, 0), (0, 0, -25)))).cut(cyl(4.2, h + 2, -1, px, py))
    return [(one(wheel), ORANGE), (one(pawl), DARK)]


@part("htd5m_pulley", "傳動", "HTD 5M 同步帶輪", [
    I("z", "齒數", 20, 12, 80), N("bw", "帶寬", 15, 6, 30), N("bore", "軸孔", 8, 3, 40),
], "HTD 5M", "htd 5m timing pulley 同步帶輪")
def _(z, bw, bore):
    pd = z * 5.0 / math.pi
    od = pd - 1.14
    if bore >= od - 4:
        raise PartError("軸孔過大")
    fl_d = od + 5.0
    body = fuse(cyl(fl_d, 1.6, 0), cyl(od, bw, 1.6), cyl(fl_d, 1.6, 1.6 + bw), cyl(max(bore + 8, od * 0.6), 6, 3.2 + bw))
    cuts = [cyl(bore, bw + 12, -1)]
    for i in range(z):
        a = 2 * math.pi * i / z
        cuts.append(cyl(2.6, bw + 0.4, 1.4, (od / 2 + 0.3) * math.cos(a), (od / 2 + 0.3) * math.sin(a)))
    return [(one(body.cut(*cuts)), ALU)]


@part("linear_rail", "傳動", "MGN12 線性滑軌（軌＋滑塊）", [
    N("L", "導軌長度", 150, 50, 800), B("block", "含 MGN12H 滑塊", True),
], "MGN12", "mgn12 linear rail guide 線軌 滑軌 滑塊")
def _(L, block):
    # MGN12 導軌截面 12 x 8 mm
    rail = box(12, L, 8).cut(
        box(1.4, L + 2, 2.2, 5.6, 0, 3.2),
        box(1.4, L + 2, 2.2, -5.6, 0, 3.2),
    )
    n = max(2, int(L // 25))
    holes = [fuse(cyl(3.5, 10, -1, 0, (i - (n - 1) / 2) * 25), cyl(6.2, 4.5, 4.2, 0, (i - (n - 1) / 2) * 25)) for i in range(n)]
    rail = one(rail.cut(*holes))
    if not block:
        return [(rail, STEEL)]
    blk = box(27, 45.4, 10, 0, 0, 3).cut(
        box(12.6, 47, 6, 0, 0, 2.5),
        *[cyl(3.0, 5, 9, sx * 10, sy * 10) for sx in (-1, 1) for sy in (-1, 1)],
    )
    return [(rail, STEEL), (one(blk), "#1f7a4d")]


@part("jaw_coupler", "傳動", "梅花彈性聯軸器（Jaw）", [
    N("od", "外徑", 20, 12, 65), N("L", "總長", 25, 16, 90), N("d1", "下軸孔", 5, 2, 30), N("d2", "上軸孔", 8, 2, 30),
], "", "jaw coupler spider coupling 梅花聯軸器 聯軸器")
def _(od, L, d1, d2):
    if max(d1, d2) >= od - 4:
        raise PartError("軸孔過大")
    h1 = L * 0.36
    spider_h = L - 2 * h1
    j1 = fuse(cyl(od, h1, 0), *[box(od * 0.28, od * 0.32, spider_h, od * 0.3, 0, h1).moved(bd.Location((0, 0, 0), (0, 0, a))) for a in (0, 120, 240)]).cut(cyl(d1, L, -1))
    j2 = fuse(cyl(od, h1, L - h1), *[box(od * 0.28, od * 0.32, spider_h, od * 0.3, 0, h1).moved(bd.Location((0, 0, 0), (0, 0, a))) for a in (60, 180, 300)]).cut(cyl(d2, L, -1))
    sp = tube(od * 0.92, max(d1, d2) + 1.5, spider_h * 0.9, h1 + spider_h * 0.05)
    return [(one(j1), ALU), (one(j2), ALU), (one(sp), RED)]


@part("esp32_mini", "電子", "ESP32-C3 SuperMini 開發板", [], "", "esp32 c3 s3 supermini mcu 開發板")
def _():
    pcb = rbox(18, 22.5, 1.6, 1.0)
    usb = rbox(9.0, 7.5, 3.2, 1.0, 1.6).moved(at(0, 8.5, 0))
    chip = box(5.5, 5.5, 1.0, 0, -1, 1.6)
    ant = box(5.5, 3.2, 1.2, 0, -9.2, 1.6)
    return [(one(pcb), BLACK), (one(usb), STEEL), (one(chip), DARK), (one(ant), RED)]


@part("lcd_1602", "電子", "1602 LCD 液晶模組", [], "", "lcd 1602 display screen 顯示器 螢幕")
def _():
    pcb = box(80, 36, 1.6).cut(*[cyl(3.2, 4, -1, sx * 37.5, sy * 15.5) for sx in (-1, 1) for sy in (-1, 1)])
    bezel = box(71.2, 24.2, 8.8, 0, 0, 1.6)
    glass = box(64.5, 14.5, 0.6, 0, 0, 10.4)
    return [(one(pcb), PCB), (one(bezel), DARK), (one(glass), BLUE)]


@part("rotary_encoder", "電子", "EC11 旋轉編碼器", [
    N("shaft_l", "軸長", 15, 8, 25),
], "EC11", "rotary encoder ec11 旋鈕編碼器")
def _(shaft_l):
    body = box(12, 12.5, 6.2)
    bushing = cyl(7.0, 5.0, 6.2)
    shaft = cyl(6.0, shaft_l, 11.2).cut(box(6, 2.0, shaft_l * 0.65, 0, 2.5, 11.2 + shaft_l * 0.35))
    return [(one(body), BLUE), (one(fuse(bushing, shaft)), STEEL)]


@part("tact_switch", "電子", "6×6 微動按鍵開關", [
    N("h", "按鍵總高", 5.0, 4.3, 17),
], "", "tactile switch button 6x6 輕觸開關 按鍵")
def _(h):
    body = box(6, 6, 3.5)
    cap = cyl(3.5, max(0.8, h - 3.5), 3.5)
    pins = fuse(*[box(0.7, 0.4, 3.5, sx * 3.2, sy * 2.2, -3.5) for sx in (-1, 1) for sy in (-1, 1)])
    return [(one(body), DARK), (one(cap), BLACK), (one(pins), STEEL)]


@part("terminal_block", "電子", "KF301 螺絲接線端子", [
    I("poles", "腳位數 (P)", 3, 2, 10),
], "5.08mm", "terminal block kf301 端子台 接線柱")
def _(poles):
    L = poles * 5.08 + 1.0
    body = box(L, 7.6, 10.2)
    cuts = []
    screws = []
    for i in range(poles):
        x = (i - (poles - 1) / 2) * 5.08
        cuts.append(box(3.2, 4.5, 3.6, x, -2.5, 1.8))
        screws.append(cyl(3.0, 1.2, 9.5, x, 0))
    pins = fuse(*[cyl(1.0, 4.2, -4.2, (i - (poles - 1) / 2) * 5.08, 0) for i in range(poles)])
    return [(one(body.cut(*cuts)), BLUE), (one(fuse(*screws)), STEEL), (one(pins), STEEL)]


@part("wall_hook", "結構・五金", "壁掛承重掛鉤", [
    N("w", "寬度", 20, 10, 60), N("depth", "掛鉤深", 28, 12, 100), N("t", "厚度", 5, 2.5, 15),
], "", "wall hook coat hanger 壁掛 掛鉤")
def _(w, depth, t):
    pts = [
        (0, 0), (t, 0), (t, 28), (t + depth, 28), (t + depth, 42),
        (t + depth - t, 42), (t + depth - t, 28 + t), (0, 28 + t),
    ]
    # 轉成正確掛鉤造型（底板靠 Y=0 向上，掛臂向 +X）
    pts = [
        (0, 0), (t, 0), (t, 12), (t + depth, 12), (t + depth, 24),
        (depth, 24), (depth, 12 + t), (t, 12 + t), (t, 42), (0, 42),
    ]
    s = bd.Solid.extrude(poly_face([(x, -w / 2, z) for x, z in pts]), (0, w, 0))
    s = s.cut(cyl(4.4, t + 4, dir=(1, 0, 0)).moved(at(-2, 0, 32)), cyl(4.4, t + 4, dir=(1, 0, 0)).moved(at(-2, 0, 6)))
    return [(one(s), DARK)]


@part("pipe_saddle", "結構・五金", "U 型鞍式管夾（雙耳）", [
    N("d", "管外徑", 20, 6, 100), N("w", "夾帶寬", 14, 6, 40), N("t", "厚度", 3, 1.5, 10), N("hole", "螺絲孔徑", 4.4, 2.5, 12),
], "", "pipe saddle clamp u-clamp 管夾 鞍型夾")
def _(d, w, t, hole):
    r = d / 2
    ear = max(10.0, hole * 2.6)
    ring_s = tube(d + 2 * t, d, w, 0).moved(bd.Location((0, 0, 0), (90, 0, 0))).moved(at(0, w / 2, r))
    ring_s = ring_s.cut(box(d + 2 * t + 4, w + 4, r + t + 2, 0, 0, -(r + t + 2)))
    ears = fuse(
        box(ear, w, t, -(r + t + ear / 2 - 0.5), 0, 0),
        box(ear, w, t, (r + t + ear / 2 - 0.5), 0, 0),
    )
    cuts = [
        cyl(hole, t + 4, -1, -(r + t + ear / 2), 0),
        cyl(hole, t + 4, -1, (r + t + ear / 2), 0),
    ]
    return [(one(fuse(ring_s, ears).cut(*cuts)), STEEL)]


@part("corner_gusset", "結構・五金", "重型角碼加強肋", [
    N("L", "單邊長", 35, 15, 120), N("w", "寬度", 24, 10, 80), N("t", "板厚", 4, 2, 12), N("hole", "孔徑", 4.5, 2.5, 12),
], "", "corner gusset bracket 角碼 加強角鐵 支架")
def _(L, w, t, hole):
    b1 = box(L, w, t, L / 2, 0, 0)
    b2 = box(t, w, L, t / 2, 0, 0)
    rib_f = poly_face([(t, -w / 2, t), (L, -w / 2, t), (t, -w / 2, L)])
    rib1 = bd.Solid.extrude(rib_f, (0, t, 0))
    rib2 = bd.Solid.extrude(poly_face([(t, w / 2 - t, t), (L, w / 2 - t, t), (t, w / 2 - t, L)]), (0, t, 0))
    s = fuse(b1, b2, rib1, rib2).cut(
        cyl(hole, t + 4, -1, L * 0.65, 0),
        cyl(hole, t + 4, dir=(1, 0, 0)).moved(at(-1, 0, L * 0.65)),
    )
    return [(one(s), ALU)]


@part("handle_pull", "結構・五金", "人體工學拱形把手", [
    N("cd", "孔距", 96, 40, 250), N("h", "高度", 32, 18, 70), N("d", "握桿直徑", 12, 6, 24),
], "", "pull handle arch grip 把手 拉手 門把")
def _(cd, h, d):
    leg1 = cyl(d, h - d / 2, 0, -cd / 2, 0)
    leg2 = cyl(d, h - d / 2, 0, cd / 2, 0)
    bar = cyl(d, cd, dir=(1, 0, 0)).moved(at(-cd / 2, 0, h - d / 2))
    c1 = bd.Solid.make_sphere(d / 2).moved(at(-cd / 2, 0, h - d / 2))
    c2 = bd.Solid.make_sphere(d / 2).moved(at(cd / 2, 0, h - d / 2))
    s = fuse(leg1, leg2, bar, c1, c2).cut(
        cyl(4.2, 12, -1, -cd / 2, 0),
        cyl(4.2, 12, -1, cd / 2, 0),
    )
    return [(one(s), DARK)]


@part("phone_stand", "結構・五金", "桌面手機／平板立架", [
    N("w", "寬度", 72, 40, 180), N("ang", "傾角°", 65, 45, 80), N("slot", "卡槽寬", 13, 8, 22),
], "", "phone tablet stand holder 手機架 平板架 立架")
def _(w, ang, slot):
    t = 4.5
    rad = math.radians(ang)
    back_l = 92.0
    bx, bz = back_l * math.cos(rad), back_l * math.sin(rad)
    base = rbox(76, w, t, 4.0, 0)
    back = box(t, w, back_l, 0, 0, 0).moved(bd.Location((-20, 0, t / 2), (0, 90 - ang, 0)))
    lip = fuse(box(slot + t, w, t, 20, 0, 0), box(t, w, 14, 20 + (slot + t) / 2 - t / 2, 0, 0))
    # 底部線槽開孔
    cut = box(30, 18, 20, -15, 0, 8)
    return [(one(fuse(base, back, lip).cut(cut)), ORANGE)]


# ================= 第三批大幅擴充標準零件（+30 種，共 171 種）=================
@part("coaster_hex", "居家・創客", "六角防滑杯墊", [
    N("d", "對角直徑", 96, 50, 160), N("h", "總高", 5, 2.5, 12), N("rim", "邊框寬", 5, 2, 15),
], "", "coaster cup mat hex 杯墊 六角")
def _(d, h, rim):
    base = prism(ngon(6, d / 2), h)
    well = prism(ngon(6, d / 2 - rim), h, h - 1.8)
    ribs = [box(d * 0.62, 2.0, 1.0, 0, (i - 2) * 11, h - 1.8) for i in range(5)]
    s = one(base.cut(well))
    return [(one(fuse(s, *[one(r.intersect(prism(ngon(6, d / 2 - rim - 1), h))) for r in ribs])), "#2a9d9a")]


@part("pen_holder", "居家・創客", "幾何多邊形筆筒", [
    I("n", "邊數", 8, 5, 16), N("d", "外接直徑", 76, 40, 140), N("h", "高度", 95, 40, 180), N("t", "壁厚", 2.8, 1.2, 8),
], "", "pen holder desk cup 筆筒 文具筒")
def _(n, d, h, t):
    if 2 * t >= d * 0.4:
        raise PartError("壁厚過大")
    s = prism(ngon(n, d / 2), h).cut(prism(ngon(n, d / 2 - t), h, t))
    return [(one(s), "#2f6fdb")]


@part("sd_holder", "居家・創客", "SD／MicroSD 記憶卡座", [
    I("sd", "SD 槽數", 4, 0, 10), I("msd", "MicroSD 槽數", 6, 0, 12),
], "", "sd card microsd holder 記憶卡 收納座")
def _(sd, msd):
    if sd + msd < 1:
        raise PartError("至少需要 1 個卡槽")
    L = max(sd * 7.5 + 14, msd * 5.2 + 14, 42)
    W = 34 if (sd and msd) else 20
    H = 14
    b = rbox(L, W, H, 3.0)
    cuts = []
    y_sd = -6.5 if msd else 0
    y_msd = 7.5 if sd else 0
    for i in range(sd):
        x = (i - (sd - 1) / 2) * 7.2
        cuts.append(box(3.0, 25.0, 11, x, y_sd, 3.5))
    for i in range(msd):
        x = (i - (msd - 1) / 2) * 5.0
        cuts.append(box(1.8, 12.2, 9, x, y_msd, 5.5))
    return [(one(b.cut(*cuts)), DARK)]


@part("battery_tray", "居家・創客", "AA／AAA 電池收納盤", [
    S("kind", "電池規格", ["AA (3號)", "AAA (4號)", "18650"], "AA (3號)"),
    I("nx", "X 排數", 4, 1, 10), I("ny", "Y 排數", 2, 1, 6),
], "", "battery organizer tray holder 電池盒 電池架")
def _(kind, nx, ny):
    d = 15.0 if "AA (" in kind else (11.2 if "AAA" in kind else 19.0)
    h = 24.0 if "18650" in kind else 18.0
    p = d + 3.2
    b = rbox(nx * p + 6, ny * p + 6, h, 3.0)
    cuts = [cyl(d, h, 2.5, (ix - (nx - 1) / 2) * p, (iy - (ny - 1) / 2) * p) for ix in range(nx) for iy in range(ny)]
    return [(one(b.cut(*cuts)), "#e8b93a")]


@part("headphone_hanger", "居家・創客", "桌邊夾式耳機掛架", [
    N("desk", "桌板厚度", 25, 10, 60), N("w", "掛架寬", 30, 15, 60), N("hook", "掛臂長", 55, 30, 100),
], "", "headphone hanger desk clamp 耳機架 桌邊掛架")
def _(desk, w, hook):
    t = 6.0
    pts = [
        (0, 0), (38, 0), (38, t), (t, t), (t, t + desk), (38, t + desk), (38, 2 * t + desk),
        (0, 2 * t + desk), (0, t), (-hook, t), (-hook, t + 14), (-hook + t, t + 14), (-hook + t, t + t * 0.8), (0, t + t * 0.8),
    ]
    # 簡潔穩固 C 夾＋下方掛臂
    c_clamp = fuse(
        box(38, w, t, 19, 0, desk + t),
        box(t, w, desk + 2 * t, t / 2, 0, 0),
        box(38, w, t, 19, 0, 0),
    )
    arm = fuse(
        box(hook, w, t, -hook / 2, 0, 0),
        box(t, w, 16, -hook + t / 2, 0, 0),
    )
    return [(one(fuse(c_clamp, arm)), DARK)]


@part("bookend_l", "居家・創客", "簡約加強 L 型書擋", [
    N("w", "寬度", 100, 50, 200), N("h", "高度", 130, 60, 220), N("base", "底長", 80, 40, 160), N("t", "厚度", 4.5, 2.5, 10),
], "", "bookend desk organizer 書擋 書立")
def _(w, h, base, t):
    v = box(t, w, h, t / 2, 0, 0)
    b = box(base, w, t, base / 2, 0, 0)
    r1 = bd.Solid.extrude(poly_face([(t, -w * 0.35, t), (base * 0.6, -w * 0.35, t), (t, -w * 0.35, h * 0.55)]), (0, t, 0))
    r2 = bd.Solid.extrude(poly_face([(t, w * 0.35 - t, t), (base * 0.6, w * 0.35 - t, t), (t, w * 0.35 - t, h * 0.55)]), (0, t, 0))
    return [(one(fuse(v, b, r1, r2)), "#2b3038")]


@part("soap_dish", "居家・創客", "瀝水斜槽肥皂盤", [
    N("l", "長度", 110, 60, 180), N("w", "寬度", 75, 45, 140), N("h", "高度", 18, 10, 40),
], "", "soap dish drain tray 肥皂盒 瀝水盤")
def _(l, w, h):
    outer = rbox(l, w, h, 8.0)
    inner = rbox(l - 8, w - 8, h, 5.0, 4.0)
    tray = one(outer.cut(inner))
    ribs = [rbox(l - 14, 3.5, h * 0.5, 1.2, 4.0).moved(at(0, (i - 2) * ((w - 22) / 4), 0)) for i in range(5)]
    slots = [box(l - 20, 3.0, 6.0, 0, (i - 1.5) * ((w - 22) / 4), -1) for i in range(4)]
    return [(one(fuse(tray, *ribs).cut(*slots)), WHITE)]


@part("plant_pot", "居家・創客", "幾何多面花盆（含排水孔）", [
    I("n", "邊數", 8, 5, 16), N("d1", "底徑", 65, 30, 180), N("d2", "口徑", 92, 35, 220), N("h", "高度", 85, 35, 200), N("t", "壁厚", 3.2, 1.5, 10),
], "", "planter pot succulent vase 花盆 多肉盆")
def _(n, d1, d2, h, t):
    w1 = bd.Wire.make_polygon([bd.Vector(x, y, 0) for x, y in ngon(n, d1 / 2)], close=True)
    w2 = bd.Wire.make_polygon([bd.Vector(x, y, h) for x, y in ngon(n, d2 / 2)], close=True)
    outer = bd.Solid.make_loft([w1, w2], ruled=True)
    wi1 = bd.Wire.make_polygon([bd.Vector(x, y, t + 1) for x, y in ngon(n, d1 / 2 - t)], close=True)
    wi2 = bd.Wire.make_polygon([bd.Vector(x, y, h + 1) for x, y in ngon(n, d2 / 2 - t)], close=True)
    inner = bd.Solid.make_loft([wi1, wi2], ruled=True)
    hole = cyl(10, t + 4, -1)
    return [(one(outer.cut(inner, hole)), COPPER)]


@part("door_stop", "居家・創客", "防滑門擋楔塊", [
    N("l", "長度", 105, 50, 180), N("w", "寬度", 36, 20, 80), N("h", "最大高度", 26, 10, 60),
], "", "door stop wedge 門擋 門塞")
def _(l, w, h):
    pts = [(0, 0), (l, 0), (l, h), (0, 2.5)]
    s = bd.Solid.extrude(poly_face([(x - l / 2, -w / 2, z) for x, z in pts]), (0, w, 0))
    # 表面防滑槽
    cuts = [box(3.0, w + 2, 2.0, -l * 0.25 + i * 12, 0, h * (0.25 + i * 0.11)) for i in range(5)]
    return [(one(s.cut(*cuts)), DARK)]


@part("spool_holder", "居家・創客", "3D 線盤掛軸座", [
    N("d", "軸徑", 28, 14, 52), N("L", "軸長", 85, 45, 160), N("fl", "底座外徑", 56, 30, 100),
], "", "filament spool holder 料盤架 掛軸")
def _(d, L, fl):
    base = cyl(fl, 5, 0).cut(*[cyl(4.4, 8, -1, x, y) for x, y in ring(4, fl * 0.38)])
    shaft = cyl(d, L, 5)
    lip = cyl(d + 8, 4, L + 5)
    return [(one(fuse(base, shaft, lip)), ORANGE)]


@part("gridfinity_base", "3D列印・機構", "Gridfinity 底座板（42mm）", [
    I("nx", "X 格數", 3, 1, 6), I("ny", "Y 格數", 2, 1, 6), B("magnet", "磁鐵孔", True),
], "Gridfinity 42mm", "gridfinity baseplate 底座板 網格底板")
def _(nx, ny, magnet):
    L, W, H = nx * 42.0, ny * 42.0, 4.8
    plate = rbox(L, W, H, 3.8)
    cuts = []
    for ix in range(nx):
        for iy in range(ny):
            cx = (ix - (nx - 1) / 2) * 42.0
            cy = (iy - (ny - 1) / 2) * 42.0
            cuts.append(rbox(35.6, 35.6, H + 2, 2.2, -1).moved(at(cx, cy, 0)))
            if magnet:
                for sx in (-1, 1):
                    for sy in (-1, 1):
                        cuts.append(cyl(6.2, 2.4, H - 2.3, cx + sx * 13.0, cy + sy * 13.0))
    return [(one(plate.cut(*cuts)), DARK)]


@part("planet_carrier", "3D列印・機構", "行星齒輪載架（N 銷盤）", [
    I("n", "銷數", 3, 2, 6), N("pcd", "公轉直徑 PCD", 48, 16, 180),
    N("pin_d", "銷徑", 5.6, 2.5, 20), N("pin_h", "銷高", 12, 4, 40), N("t", "盤厚", 4, 2, 15), N("bore", "中心孔", 8, 0, 40),
], "", "planetary carrier plate 行星架 轉盤")
def _(n, pcd, pin_d, pin_h, t, bore):
    od = pcd + pin_d + 10
    plate = cyl(od, t)
    pins = [cyl(pin_d, pin_h, t - 0.1, x, y) for x, y in ring(n, pcd / 2)]
    s = fuse(plate, *pins)
    if bore > 0.1:
        s = s.cut(cyl(bore, t + 2, -1))
    return [(one(s), BLUE)]


@part("scotch_yoke", "3D列印・機構", "蘇格蘭軛往復滑塊", [
    N("stroke", "往復行程", 30, 12, 100), N("slot_w", "銷槽寬", 6.6, 3, 20), N("t", "厚度", 8, 3, 24),
], "", "scotch yoke slider 蘇格蘭軛 往復機構")
def _(stroke, slot_w, t):
    h_yoke = stroke + slot_w + 14
    w_yoke = slot_w + 14
    frame = rbox(w_yoke, h_yoke, t, 3.0).cut(rbox(slot_w, stroke + slot_w, t + 2, slot_w / 2 - 0.1, -1))
    rod1 = box(36, 9, t, -(w_yoke / 2 + 17), 0, 0)
    rod2 = box(36, 9, t, (w_yoke / 2 + 17), 0, 0)
    return [(one(fuse(frame, rod1, rod2)), "#2a9d9a")]


@part("cam_follower", "3D列印・機構", "凸輪搖臂從動件", [
    N("L", "臂長", 48, 20, 150), N("bore", "樞軸孔", 6, 3, 20), N("rol_d", "滾輪直徑", 12, 6, 30), N("t", "厚度", 6, 3, 20),
], "", "cam follower rocker arm 凸輪從動件 搖臂")
def _(L, bore, rol_d, t):
    arm = fuse(cyl(bore + 8, t, 0, 0, 0), box(L, 9, t, L / 2, 0, 0), cyl(rol_d * 0.8, t, 0, L, 0)).cut(cyl(bore, t + 2, -1, 0, 0))
    roller = cyl(rol_d, t, t + 0.5, L, 0)
    pin = cyl(max(3, rol_d * 0.35), t * 2 + 0.6, 0, L, 0)
    return [(one(fuse(arm, pin)), ORANGE), (one(roller), DARK)]


@part("knob_dshaft", "3D列印・機構", "D 型軸滾花旋鈕（電位器用）", [
    N("od", "外徑", 22, 12, 60), N("h", "高度", 16, 8, 40), N("shaft", "軸徑", 6.2, 4, 12),
], "", "potentiometer knob d-shaft 旋鈕 電位器旋鈕")
def _(od, h, shaft):
    n = max(14, int(od * 1.1))
    kn = [cyl(1.4, h - 2, 0, x, y) for x, y in ring(n, od / 2)]
    body = fuse(cyl(od, h), *kn)
    ind = box(2.0, od * 0.32, 1.4, 0, od * 0.22, h - 0.6)
    hole = cyl(shaft, h - 3.5, -0.5).cut(box(shaft, 2.0, h, 0, shaft / 2 - 0.4, -0.5))
    return [(one(body.cut(hole, ind)), DARK)]


@part("fan_grill", "3D列印・機構", "風扇防護網罩（40~120mm）", [
    S("size", "風扇規格", ["40mm", "60mm", "80mm", "120mm"], "80mm"), N("t", "厚度", 3, 1.6, 8),
], "", "fan guard grill cover 風扇網罩 防護網")
def _(size, t):
    sz = int(size.replace("mm", ""))
    pcd = {40: 32, 60: 50, 80: 71.5, 120: 105}[sz]
    r_open = sz * 0.46
    frame = rbox(sz, sz, t, 4.0).cut(
        cyl(r_open * 2, t + 2, -1),
        *[cyl(4.4, t + 2, -1, sx * pcd / 2, sy * pcd / 2) for sx in (-1, 1) for sy in (-1, 1)],
    )
    rings = [tube(r_open * 2 * k + 1.8, r_open * 2 * k, t, 0) for k in (0.32, 0.58, 0.82)]
    spokes = [box(r_open * 2 + 2, 2.2, t).moved(bd.Location((0, 0, 0), (0, 0, a))) for a in (0, 60, 120)]
    return [(one(fuse(frame, *rings, *spokes)), DARK)]


@part("belt_idler", "傳動", "無齒同步帶惰輪", [
    N("od", "輪槽外徑", 16, 8, 60), N("bw", "帶寬", 7, 4, 25), N("bore", "內孔徑", 5, 3, 30),
], "", "idler pulley smooth 惰輪 導輪")
def _(od, bw, bore):
    if bore >= od - 3:
        raise PartError("內孔徑過大")
    fl = od + 5.0
    s = fuse(cyl(fl, 1.5, 0), cyl(od, bw, 1.5), cyl(fl, 1.5, 1.5 + bw)).cut(cyl(bore, bw + 5, -1))
    return [(one(s), ALU)]


@part("t8_nut_block", "傳動", "T8 導螺桿螺母安裝座", [
    N("w", "寬度", 34, 24, 60), N("h", "高度", 28, 22, 50),
], "T8", "t8 leadscrew nut block 螺母座 絲桿座")
def _(w, h):
    b = box(w, 24, h).cut(
        cyl(10.5, 28, dir=(0, 1, 0)).moved(at(0, -14, h / 2)),
        *[cyl(3.4, 28, dir=(0, 1, 0)).moved(at(x, -14, h / 2 + y)) for x, y in ring(4, 8.0, 45)],
        cyl(5.4, h + 2, -1, -w * 0.34, 0), cyl(5.4, h + 2, -1, w * 0.34, 0),
    )
    return [(one(b), ALU)]


@part("kfl_bearing", "傳動", "菱形法蘭軸承座（KFL）", [
    S("bore", "軸徑", ["8", "10", "12"], "8"),
], "KFL", "kfl08 kfl10 kfl12 flange bearing 法蘭軸承座")
def _(bore):
    d = float(bore)
    pcd = {8: 37, 10: 45, 12: 48}[int(d)]
    od = d + 16
    fl = fuse(cyl(od, 6), box(pcd, od * 0.65, 6), cyl(14, 6, 0, -pcd / 2, 0), cyl(14, 6, 0, pcd / 2, 0))
    boss = cyl(od * 0.85, 11, 0)
    s = fuse(fl, boss).cut(cyl(d, 15, -1), cyl(5.2, 10, -1, -pcd / 2, 0), cyl(5.2, 10, -1, pcd / 2, 0))
    return [(one(s), ALU)]


@part("double_gear", "齒輪", "雙聯減速階梯齒輪", [
    N("m", "模數", 1.5, 0.6, 6), I("z1", "大齒輪齒數", 28, 12, 80), I("z2", "小齒輪齒數", 12, 8, 50),
    N("h1", "大齒厚", 6, 2, 30), N("h2", "小齒厚", 6, 2, 30), N("bore", "軸孔", 5, 0, 30),
], "", "compound double gear 雙聯齒輪 階梯齒輪 減速齒輪")
def _(m, z1, z2, h1, h2, bore):
    g1 = build("spur", {"m": m, "z": z1, "h": h1, "bore": bore, "back": 0.2})[0][0]
    g2 = build("spur", {"m": m, "z": z2, "h": h2 + 0.2, "bore": bore, "back": 0.2})[0][0].moved(at(0, 0, h1 - 0.1))
    return [(one(fuse(g1, g2)), ORANGE)]


@part("buck_lm2596", "電子", "LM2596 降壓電源模組", [], "", "lm2596 buck converter dc-dc 降壓模組")
def _():
    pcb = box(43, 21, 1.6).cut(cyl(3.2, 4, -1, -15, 7.5), cyl(3.2, 4, -1, 15, -7.5))
    ind = box(12, 12, 7.0, 2, 0, 1.6)
    c1 = cyl(8, 10.5, 1.6, -13, 0)
    c2 = cyl(8, 10.5, 1.6, 14, 2)
    pot = box(9.5, 4.5, 10.0, -4, 6.5, 1.6)
    return [(one(pcb), BLUE), (one(ind), DARK), (one(fuse(c1, c2)), BLACK), (one(pot), "#2f6fdb")]


@part("relay_1ch", "電子", "單路繼電器模組（5V）", [], "", "relay module 1ch 繼電器模組")
def _():
    pcb = box(43, 17, 1.6).cut(*[cyl(3.0, 4, -1, sx * 19, sy * 6.5) for sx in (-1, 1) for sy in (-1, 1)])
    cube = box(19, 15.5, 15.5, -2, 0, 1.6)
    term = box(7.6, 15.2, 10.0, 15, 0, 1.6)
    return [(one(pcb), PCB), (one(cube), BLUE), (one(term), "#1f7a4d")]


@part("hc_sr04", "電子", "HC-SR04 超音波測距模組", [], "", "hc-sr04 ultrasonic sensor 超音波 感測器")
def _():
    pcb = box(45, 20, 1.6).cut(*[cyl(1.8, 4, -1, sx * 21, sy * 8.5) for sx in (-1, 1) for sy in (-1, 1)])
    t1 = cyl(16, 12, 1.6, -13, 0)
    t2 = cyl(16, 12, 1.6, 13, 0)
    xtal = box(10, 4, 3.5, 0, 7.5, 1.6)
    return [(one(pcb), BLUE), (one(fuse(t1, t2)), ALU), (one(xtal), STEEL)]


@part("servo_horn", "電子", "舵機擺臂（十字／一字）", [
    S("style", "型式", ["十字臂", "一字雙臂"], "十字臂"), N("L", "總長", 34, 16, 80),
], "", "servo horn arm sg90 mg996 舵機臂 擺臂")
def _(style, L):
    a1 = fuse(box(L - 6, 6, 2.2), cyl(6, 2.2, 0, -(L - 6) / 2, 0), cyl(6, 2.2, 0, (L - 6) / 2, 0))
    hub = cyl(8.5, 5.2, 0)
    s = fuse(a1, hub)
    if style == "十字臂":
        a2 = a1.moved(bd.Location((0, 0, 0), (0, 0, 90)))
        s = fuse(s, a2)
    s = s.cut(cyl(4.8, 4.0, -0.5), cyl(2.4, 8, -1))
    return [(one(s), WHITE)]


@part("xt60_conn", "電子", "XT60 大電流電源接頭", [], "XT60", "xt60 connector battery plug 電源接頭")
def _():
    body = box(15.5, 8.1, 16.0).cut(box(3.0, 3.0, 18, 7.5, 3.5, -1).moved(bd.Location((0, 0, 0), (0, 0, 45))))
    pins = fuse(cyl(3.5, 10, 6, -3.6, 0), cyl(3.5, 10, 6, 3.6, 0))
    return [(one(body), "#e8b93a"), (one(pins), BRASS)]


@part("hose_y", "管件", "Y 型三通寶塔分流接頭", [
    N("id", "適用管內徑", 8, 4, 25),
], "", "y splitter hose barb 分流接頭 三通管")
def _(id):
    od = id + 1.4
    b0 = cyl(od, 18, -18, 0, 0)
    b1 = cyl(od, 20, 0, 0, 0).moved(bd.Location((0, 0, 0), (0, 30, 0)))
    b2 = cyl(od, 20, 0, 0, 0).moved(bd.Location((0, 0, 0), (0, -30, 0)))
    c0 = cyl(id - 1.2, 22, -20, 0, 0)
    c1 = cyl(id - 1.2, 24, -1, 0, 0).moved(bd.Location((0, 0, 0), (0, 30, 0)))
    c2 = cyl(id - 1.2, 24, -1, 0, 0).moved(bd.Location((0, 0, 0), (0, -30, 0)))
    return [(one(fuse(b0, b1, b2, bd.Solid.make_sphere(od * 0.62)).cut(c0, c1, c2)), WHITE)]


@part("tslot_cover", "型材", "2020 鋁擠型槽蓋飾條", [
    N("L", "長度", 150, 20, 600),
], "2020", "2020 extrusion slot cover 鋁擠槽蓋")
def _(L):
    pts = [(-3.8, 0), (3.8, 0), (3.8, 1.2), (2.8, 1.2), (2.8, 3.6), (1.8, 3.6), (1.8, 1.6), (-1.8, 1.6), (-1.8, 3.6), (-2.8, 3.6), (-2.8, 1.2), (-3.8, 1.2)]
    s = bd.Solid.extrude(poly_face([(x, -L / 2, z) for x, z in pts]), (0, L, 0))
    return [(one(s), ORANGE)]


@part("joining_plate", "結構・五金", "鋁擠多孔連接板（L 型）", [
    I("nx", "X 孔數", 3, 2, 6), I("ny", "Y 孔數", 3, 2, 6), N("pitch", "孔距", 20, 10, 40), N("t", "板厚", 4, 2, 10),
], "2020", "joining plate bracket l-plate 連接板 鋁擠連接片")
def _(nx, ny, pitch, t):
    lx, ly = nx * pitch, ny * pitch
    b1 = rbox(lx, pitch, t, 2.0).moved(at((lx - pitch) / 2, 0, 0))
    b2 = rbox(pitch, ly, t, 2.0).moved(at(0, (ly - pitch) / 2, 0))
    holes = [cyl(5.4, t + 2, -1, i * pitch, 0) for i in range(nx)] + [cyl(5.4, t + 2, -1, 0, j * pitch) for j in range(1, ny)]
    return [(one(fuse(b1, b2).cut(*holes)), ALU)]


@part("clevis_fork", "結構・五金", "U 型叉頭連桿接頭（Clevis）", [
    N("w", "外寬", 18, 10, 50), N("L", "總長", 36, 18, 100), N("pin", "銷孔徑", 6, 3, 20), N("bore", "尾端螺紋孔", 6, 3, 20),
], "", "clevis fork joint y-joint 叉頭 連桿接頭")
def _(w, L, pin, bore):
    base_l = L * 0.42
    body = fuse(box(w, w, base_l, 0, 0, 0), box(w, w, L - base_l, 0, 0, base_l).cut(box(w * 0.46, w + 2, L, 0, 0, base_l)))
    cuts = [
        cyl(bore, base_l + 2, -1),
        cyl(pin, w + 2, dir=(1, 0, 0)).moved(at(-w / 2 - 1, 0, L - w * 0.42)),
    ]
    return [(one(body.cut(*cuts)), STEEL)]


@part("turnbuckle", "結構・五金", "伸縮拉桿套筒（花蘭本體）", [
    N("L", "總長", 60, 25, 160), N("s", "六角對邊", 12, 8, 30), N("bore", "兩端孔徑", 6, 3, 16),
], "", "turnbuckle sleeve tensioner 拉桿套筒 花蘭螺絲")
def _(L, s, bore):
    if bore >= s - 2.5:
        raise PartError("孔徑過大")
    body = hexa(s, L, 0).cut(
        cyl(bore, L + 2, -1),
        box(s + 2, s * 0.45, L * 0.56, 0, 0, L * 0.22),
    )
    return [(one(body), STEEL)]


# ================= 第四批擴充：簡單基礎件＋複雜精密機構與機器人配件（+35 種，共 206 種）=================
@part("o_ring", "墊圈", "O 型密封圈（O-Ring）", [
    N("id", "內徑 ID", 16, 2, 200), N("cs", "線徑 CS", 2.5, 0.8, 15),
], "ISO 3601", "o-ring seal gasket 密封圈 防水圈 膠圈")
def _(id, cs):
    t = bd.Solid.make_torus((id + cs) / 2, cs / 2).moved(at(0, 0, cs / 2))
    return [(one(t), BLACK)]


@part("shim_ring", "墊圈", "精密調整薄墊片（Shim）", [
    N("id", "內徑", 8, 2, 100), N("od", "外徑", 14, 4, 150), N("t", "厚度", 0.5, 0.1, 5),
], "DIN 988", "shim ring spacer washer 調整墊片 薄墊圈")
def _(id, od, t):
    if od <= id + 1.0:
        raise PartError("外徑須大於內徑 + 1 mm")
    return [(one(tube(od, id, t)), STEEL)]


@part("slot_plate", "型材", "長圓槽孔調節安裝板", [
    N("L", "總長", 70, 20, 300), N("w", "寬度", 24, 10, 120),
    N("t", "板厚", 4, 1.5, 16), N("sw", "槽寬（螺絲孔）", 5.4, 2.2, 16),
], "", "slotted mounting plate 長孔板 調節板 安裝片")
def _(L, w, t, sw):
    if sw >= w - 4 or L < sw * 3 + 10:
        raise PartError("槽寬過大或總長過短")
    b = rbox(L, w, t, min(4.0, w * 0.25))
    sl = (L - 18 - sw * 2) / 2
    cuts = []
    for sx in (-1, 1):
        cx = sx * (L / 4)
        cuts.append(fuse(
            box(max(1.0, sl), sw, t + 2, cx, 0, -1),
            cyl(sw, t + 2, -1, cx - sl / 2, 0),
            cyl(sw, t + 2, -1, cx + sl / 2, 0),
        ))
    return [(one(b.cut(*cuts)), ALU)]


@part("round_disc", "型材", "圓形底板／法蘭圓盤", [
    N("od", "外徑", 60, 10, 300), N("bore", "中心孔（0=無孔）", 8, 0, 200), N("t", "厚度", 4, 1, 40),
], "", "round disc circular plate 圓板 圓盤 墊板")
def _(od, bore, t):
    if bore >= od - 2:
        raise PartError("中心孔須小於外徑 - 2 mm")
    s = cyl(od, t)
    if bore > 0.1:
        s = s.cut(cyl(bore, t + 2, -1))
    return [(one(s), ALU)]


@part("end_cap_plug", "管件", "方管／圓管內塞防塵蓋", [
    S("shape", "管型", ["方管", "圓管"], "方管"),
    N("od", "管外徑／邊長", 25, 10, 120), N("wall", "管壁厚", 1.5, 0.8, 8), N("ins", "插入深", 12, 5, 40),
], "", "tube end cap plug 管塞 管帽 腳套")
def _(shape, od, wall, ins):
    id0 = od - 2 * wall - 0.2
    if id0 < 4:
        raise PartError("管壁厚過大")
    if shape == "圓管":
        head = cyl(od, 3.5, ins)
        shank = cyl(id0, ins + 0.2, 0).cut(cyl(max(2.0, id0 - 3.6), ins - 1.5, -0.5))
    else:
        head = rbox(od, od, 3.5, 2.0, ins)
        shank = rbox(id0, id0, ins + 0.2, 1.5, 0).cut(rbox(max(2.0, id0 - 3.6), max(2.0, id0 - 3.6), ins - 1.5, 1.0, -0.5))
    return [(one(fuse(head, shank)), BLACK)]


@part("standoff_round", "電子", "圓形尼龍隔離柱（直通）", [
    N("od", "外徑", 6, 3, 25), N("bore", "內孔徑", 3.2, 1.6, 12), N("L", "長度", 12, 2, 80),
], "", "round nylon standoff spacer 隔離柱 尼龍柱 墊高柱")
def _(od, bore, L):
    if od <= bore + 1.2:
        raise PartError("外徑須大於內孔徑 + 1.2 mm")
    return [(one(tube(od, bore, L)), WHITE)]


@part("rubber_bumper", "結構・五金", "半球防滑緩衝腳墊", [
    N("d", "直徑", 14, 5, 60), N("h", "高度", 6.5, 2, 30),
], "", "rubber bumper dome foot 防撞粒 腳墊 矽膠墊")
def _(d, h):
    r = (d * d / 4 + h * h) / (2 * h)
    sp = bd.Solid.make_sphere(r).moved(at(0, 0, h - r))
    s = sp.intersect(box(d * 2, d * 2, h * 2, 0, 0, 0))
    return [(one(s), BLACK)]


@part("weld_tab", "結構・五金", "圓頂鎖固吊耳片", [
    N("w", "寬度", 24, 10, 80), N("h", "中心高", 22, 10, 100), N("t", "板厚", 4, 1.5, 16), N("hole", "孔徑", 6.5, 2.5, 30),
], "", "mounting tab lug ear 吊耳 鎖耳 連接耳")
def _(w, h, t, hole):
    if hole >= w - 4:
        raise PartError("孔徑過大")
    body = fuse(
        box(t, w, h, 0, 0, 0),
        cyl(w, t, dir=(1, 0, 0)).moved(at(-t / 2, 0, h)),
    ).cut(cyl(hole, t + 4, dir=(1, 0, 0)).moved(at(-t / 2 - 2, 0, h)))
    return [(one(body), STEEL)]


@part("gopro_mount", "機器人・支架", "運動相機三耳／雙耳底座（GoPro）", [
    S("ears", "型式", ["三耳母座", "雙耳公頭"], "三耳母座"), N("base_d", "底座直徑", 34, 22, 80),
], "GoPro", "gopro action camera mount 運動相機架 轉接座")
def _(ears, base_d):
    base = rbox(base_d, 26, 4.0, 4.0)
    # GoPro 標準耳片厚 3.0 mm，間隙 3.2 mm，中心高 Z=15，孔 Ø5.2
    xs = (-6.2, 0.0, 6.2) if "三耳" in ears else (-3.1, 3.1)
    fins = []
    for x in xs:
        fin = fuse(
            box(3.0, 15.0, 11.0, x, 0, 3.8),
            cyl(15.0, 3.0, dir=(1, 0, 0)).moved(at(x - 1.5, 0, 14.8)),
        )
        fins.append(fin)
    s = fuse(base, *fins).cut(
        cyl(5.3, 24, dir=(1, 0, 0)).moved(at(-12, 0, 14.8)),
        cyl(4.4, 8, -1, -base_d * 0.34, 0),
        cyl(4.4, 8, -1, base_d * 0.34, 0),
    )
    return [(one(s), DARK)]


@part("tripod_plate", "機器人・支架", "Arca-Swiss 相機快拆板（38mm）", [
    N("L", "長度", 50, 30, 140), B("slot", "長條 1/4\" 螺絲槽", True),
], "Arca-Swiss 38mm", "arca swiss tripod quick release plate 快拆板 雲台板 腳架板")
def _(L, slot):
    # 標準 38mm 45° 燕尾底寬 38、中腰 33、頂寬 38、總高 9.5
    pts = [
        (-19.0, 0), (19.0, 0), (19.0, 2.0), (16.2, 4.8), (19.0, 7.6), (19.0, 9.6),
        (-19.0, 9.6), (-19.0, 7.6), (-16.2, 4.8), (-19.0, 2.0),
    ]
    s = bd.Solid.extrude(poly_face([(x, -L / 2, z) for x, z in pts]), (0, L, 0))
    if slot:
        sl = max(4.0, L * 0.4)
        c1 = fuse(box(6.6, sl, 12, 0, 0, -1), cyl(6.6, 12, -1, 0, -sl / 2), cyl(6.6, 12, -1, 0, sl / 2))
        c2 = fuse(box(12.5, sl, 5.2, 0, 0, -1), cyl(12.5, 5.2, -1, 0, -sl / 2), cyl(12.5, 5.2, -1, 0, sl / 2))
        s = s.cut(c1, c2)
    else:
        s = s.cut(cyl(6.6, 12, -1), cyl(13.0, 5.2, -1))
    return [(one(s), DARK)]


@part("vesa_plate", "機器人・支架", "VESA 螢幕壁掛轉接板（75/100）", [
    S("spec", "孔距規格", ["75+100 雙用", "100×100", "75×75"], "75+100 雙用"), N("t", "板厚", 5, 3, 12),
], "VESA FDMI", "vesa mount monitor plate 75 100 螢幕支架 壁掛板")
def _(spec, t):
    sz = 116.0 if "100" in spec else 92.0
    b = rbox(sz, sz, t, 8.0).cut(cyl(28, t + 2, -1))
    cuts = []
    if "75" in spec:
        cuts += [cyl(4.5, t + 2, -1, sx * 37.5, sy * 37.5) for sx in (-1, 1) for sy in (-1, 1)]
    if "100" in spec:
        cuts += [cyl(4.5, t + 2, -1, sx * 50.0, sy * 50.0) for sx in (-1, 1) for sy in (-1, 1)]
    return [(one(b.cut(*cuts)), DARK)]


@part("servo_bracket_u", "機器人・支架", "機器人關節 U 型舵機架", [
    N("span", "內跨距", 44, 24, 90), N("arm", "臂高", 52, 28, 110), N("w", "寬度", 25, 14, 50), N("t", "板厚", 3, 2, 8),
], "MG996R / 標準舵機", "robot servo u bracket joint 舵機支架 機器人關節 U型架")
def _(span, arm, w, t):
    ow = span + 2 * t
    base = rbox(ow, w, t, 3.0)
    l_arm = fuse(box(t, w, arm - w / 2, -(span / 2 + t / 2), 0, t - 0.2), cyl(w, t, dir=(1, 0, 0)).moved(at(-(span / 2 + t), 0, arm - w / 2 + t)))
    r_arm = fuse(box(t, w, arm - w / 2, (span / 2 + t / 2), 0, t - 0.2), cyl(w, t, dir=(1, 0, 0)).moved(at(span / 2, 0, arm - w / 2 + t)))
    cuts = [
        cyl(8.2, ow + 6, dir=(1, 0, 0)).moved(at(-ow / 2 - 3, 0, arm - w / 2 + t)),
        cyl(4.2, t + 2, -1, 0, 0),
        *[cyl(3.2, t + 2, -1, sx * 10, sy * 7) for sx in (-1, 1) for sy in (-1, 1)],
    ]
    return [(one(fuse(base, l_arm, r_arm).cut(*cuts)), ALU)]


@part("omni_wheel_hub", "機器人・支架", "全向輪／麥克納姆輪轂", [
    I("n", "滾子槽數", 6, 4, 10), N("od", "輪轂外徑", 56, 32, 140), N("w", "厚度", 14, 8, 36), N("bore", "中心軸孔", 6, 3, 20),
], "", "omni wheel mecanum hub 全向輪 麥克納姆輪 輪轂")
def _(n, od, w, bore):
    body = cyl(od, w)
    cuts = [cyl(bore, w + 2, -1)]
    for i in range(n):
        a = 360 * i / n
        slot = box(od * 0.34, od * 0.34, w + 2, od * 0.44, 0, -1).moved(bd.Location((0, 0, 0), (0, 0, a)))
        cuts.append(slot)
    return [(one(body.cut(*cuts)), ORANGE)]


@part("robot_wheel", "機器人・支架", "創客小車防滑胎紋輪（TT／N20）", [
    N("od", "輪胎外徑", 65, 30, 140), N("w", "輪寬", 22, 8, 50),
    S("shaft", "軸孔型式", ["TT 馬達雙扁軸", "N20 D 型軸 (3mm)", "6mm 圓軸"], "TT 馬達雙扁軸"),
], "", "robot car wheel tt n20 輪子 車輪 小車輪")
def _(od, w, shaft):
    rim_d = od * 0.72
    nt = max(14, int(od * 0.42))
    treads = [box(3.2, w, 3.2, od / 2 - 0.8, 0, 0).moved(bd.Location((0, 0, w / 2), (0, 0, 360 * i / nt))) for i in range(nt)]
    tire = one(fuse(tube(od - 1.2, rim_d, w), *[box(4.0, w, 2.6, od / 2 - 1.2, 0, 0).moved(bd.Location((0, 0, 0), (0, 0, 360 * i / nt))) for i in range(nt)]))
    hub = fuse(cyl(rim_d + 0.4, 3.5, (w - 3.5) / 2), cyl(14, w * 0.75, w * 0.125)).cut(
        *[cyl(rim_d * 0.22, 6, (w - 6) / 2, x, y) for x, y in ring(5, rim_d * 0.3)]
    )
    if "TT" in shaft:
        hole = one(cyl(5.5, w + 2, -1).intersect(box(3.8, 8, w + 2, 0, 0, -1)))
    elif "N20" in shaft:
        hole = cyl(3.2, w + 2, -1).cut(box(4, 2, w + 2, 0, 2.1, -1))
    else:
        hole = cyl(6.2, w + 2, -1)
    return [(tire, BLACK), (one(hub.cut(hole)), "#e8b93a")]


@part("gripper_finger", "機器人・支架", "機械夾爪防滑指爪（雙連桿孔）", [
    N("L", "連桿段長", 42, 20, 100), N("jaw", "夾持尖長", 28, 12, 80), N("t", "厚度", 7, 3, 20), N("hole", "銷孔徑", 3.4, 2, 8),
], "", "robot gripper finger claw 機械爪 夾爪 手爪")
def _(L, jaw, t, hole):
    pts = [
        (0, -5), (L, -5), (L + jaw, 8), (L + jaw, 14),
        (L + 4, 5), (0, 5),
    ]
    arm = bd.Solid.extrude(poly_face([(x, y, 0) for x, y in pts]), (0, 0, t))
    b1 = cyl(10, t, 0, 0, 0)
    b2 = cyl(10, t, 0, L * 0.45, -2)
    cuts = [cyl(hole, t + 2, -1, 0, 0), cyl(hole, t + 2, -1, L * 0.45, -2)]
    return [(one(fuse(arm, b1, b2).cut(*cuts)), ORANGE)]


@part("pan_tilt_base", "機器人・支架", "SG90 舵機雲台底座", [
    N("od", "底盤直徑", 54, 38, 100), N("h", "高度", 22, 16, 50),
], "SG90", "pan tilt servo base gimbal 雲台底座 伺服馬達座")
def _(od, h):
    base = fuse(cyl(od, 4, 0), cyl(38, h - 4, 4))
    cuts = [
        box(23.2, 12.6, h, 0, 0, 4.5),
        cyl(3.4, 8, -1, -od * 0.38, 0), cyl(3.4, 8, -1, od * 0.38, 0),
        cyl(3.4, 8, -1, 0, -od * 0.38), cyl(3.4, 8, -1, 0, od * 0.38),
        cyl(2.2, 12, h - 10, -14.2, 0), cyl(2.2, 12, h - 10, 14.2, 0),
    ]
    return [(one(base.cut(*cuts)), "#2b3038")]


@part("sensor_bracket_hc", "機器人・支架", "HC-SR04 超音波感測器立架", [
    N("t", "板厚", 3.2, 2, 6),
], "HC-SR04", "ultrasonic sensor bracket mount 超音波支架 感測器架")
def _(t):
    front = rbox(52, t, 28, 3.0).moved(at(0, 0, 0))
    # 轉立面：寬 52 (X)，厚 t (Y)，高 28 (Z)
    wall = box(52, t, 28, 0, 0, 0)
    base = box(52, 24, t, 0, 12 - t / 2, 0)
    cuts = [
        cyl(16.5, t + 4, dir=(0, 1, 0)).moved(at(-13, -t, 14.5)),
        cyl(16.5, t + 4, dir=(0, 1, 0)).moved(at(13, -t, 14.5)),
        box(11, t + 4, 5, 0, 0, 22),
        cyl(3.4, t + 4, -1, -18, 14), cyl(3.4, t + 4, -1, 18, 14),
    ]
    return [(one(fuse(wall, base).cut(*cuts)), BLUE)]


@part("pip_bearing", "3D列印・機構", "一體列印滾柱軸承（免組裝）", [
    N("od", "外徑", 42, 24, 120), N("id", "內徑", 16, 6, 80),
    N("h", "厚度", 12, 7, 35), I("n", "滾子數", 10, 6, 24), N("gap", "活動間隙", 0.35, 0.2, 0.8),
], "Print-in-Place", "print in place bearing roller 一體軸承 免組裝軸承 3D列印軸承")
def _(od, id, h, n, gap):
    if od - id < 16:
        raise PartError("外徑減內徑須至少 16 mm 以容納防脫滾子")
    rm = (od + id) / 4
    rd = (od - id) / 4 - 2.6
    if rd < 1.8:
        raise PartError("滾子半徑過小，請增大外徑")
    waist = rd * 0.72
    # 內環：外側帶凹 V 槽防滾子脫出
    ir_pts = [(id / 2, 0), (rm - rd - gap, 0), (rm - rd - gap, h * 0.22), (rm - waist - gap, h * 0.5), (rm - rd - gap, h * 0.78), (rm - rd - gap, h), (id / 2, h)]
    inner = lathe(ir_pts)
    # 外環：內側帶凹 V 槽防滾子脫出
    or_pts = [(rm + rd + gap, 0), (od / 2, 0), (od / 2, h), (rm + rd + gap, h), (rm + rd + gap, h * 0.78), (rm + waist + gap, h * 0.5), (rm + rd + gap, h * 0.22)]
    outer = lathe(or_pts)
    # 鼓形防脫滾子
    rl_pts = [(0, 0), (waist, 0), (waist, h * 0.2), (rd, h * 0.5), (waist, h * 0.8), (waist, h), (0, h)]
    roller0 = lathe(rl_pts)
    rollers = [one(roller0.moved(at(x, y, 0))) for x, y in ring(n, rm)]
    return [(one(outer), "#2b3038"), (one(inner), ORANGE), *[(r, "#9aa7b8") for r in rollers]]


@part("oldham_coupler", "傳動", "十字滑塊聯軸器（Oldham 三件組）", [
    N("od", "外徑", 26, 14, 80), N("L", "總長", 30, 16, 100), N("d1", "下軸孔", 6, 2, 35), N("d2", "上軸孔", 8, 2, 35),
], "", "oldham coupling slider coupler 十字滑塊聯軸器 偏心補償聯軸器")
def _(od, L, d1, d2):
    if max(d1, d2) >= od - 5:
        raise PartError("軸孔過大")
    tw = od * 0.26
    th = L * 0.16
    hub_h = L * 0.36
    mid_h = L - 2 * hub_h + 2 * th - 0.8
    # 下轂（X 向凹槽）
    h1 = cyl(od, hub_h, 0).cut(box(od + 2, tw + 0.4, th + 0.3, 0, 0, hub_h - th), cyl(d1, hub_h + 2, -1))
    # 中間十字滑塊（下 X 凸榫、上 Y 凸榫）
    z_m = hub_h - th + 0.2
    mid_core = cyl(od * 0.96, L - 2 * hub_h - 0.4, hub_h + 0.2)
    t_bot = one(box(od * 0.96, tw, th, 0, 0, z_m).intersect(cyl(od * 0.96, L, 0)))
    t_top = one(box(tw, od * 0.96, th, 0, 0, L - hub_h - 0.2).intersect(cyl(od * 0.96, L, 0)))
    mid = one(fuse(mid_core, t_bot, t_top).cut(cyl(max(d1, d2) * 0.7, L + 2, -1)))
    # 上轂（Y 向凹槽）
    h2 = cyl(od, hub_h, L - hub_h).cut(box(tw + 0.4, od + 2, th + 0.3, 0, 0, L - hub_h - 0.3), cyl(d2, hub_h + 2, L - hub_h - 1))
    return [(one(h1), ALU), (mid, ORANGE), (one(h2), ALU)]


@part("cycloid_disc", "齒輪", "擺線減速機擺線輪（Cycloid）", [
    I("lobes", "擺線齒數", 11, 5, 29), N("R", "針輪節圓半徑", 28, 12, 100),
    N("rp", "外針銷半徑", 2.5, 1.0, 10), N("e", "偏心量", 1.4, 0.4, 6),
    N("h", "厚度", 6, 2, 25), N("bore", "偏心軸承孔", 14, 4, 50), I("holes", "輸出銷孔數", 6, 3, 12),
], "", "cycloidal disc drive reducer 擺線輪 擺線減速機 RV減速")
def _(lobes, R, rp, e, h, bore, holes):
    N_pins = lobes + 1
    if e >= R / N_pins * 0.85:
        raise PartError("偏心量過大，擺線輪廓會自交，請減小偏心量")
    steps = max(180, lobes * 20)
    pts = []
    for i in range(steps):
        t = 2 * math.pi * i / steps
        psi = math.atan2(math.sin((1 - N_pins) * t), (R / (e * N_pins)) - math.cos((1 - N_pins) * t))
        x = R * math.cos(t) - rp * math.cos(t + psi) - e * math.cos(N_pins * t)
        y = -R * math.sin(t) + rp * math.sin(t + psi) + e * math.sin(N_pins * t)
        pts.append((x, y))
    disc = prism(pts, h)
    r_inner = R - rp - 2 * e
    if bore >= r_inner * 1.1:
        raise PartError("中心軸承孔過大")
    cuts = [cyl(bore, h + 2, -1)]
    pcd_out = (bore / 2 + r_inner * 0.72)
    hole_d = max(3.0, (r_inner - bore / 2) * 0.34 + 2 * e)
    if pcd_out - hole_d / 2 > bore / 2 + 1.2:
        cuts += [cyl(hole_d, h + 2, -1, x, y) for x, y in ring(holes, pcd_out)]
    return [(one(disc.cut(*cuts)), ORANGE)]


@part("worm_wheel", "齒輪", "直齒配對蝸輪（含輪轂）", [
    N("m", "模數", 1.5, 0.8, 6), I("z", "齒數", 28, 14, 80), N("h", "齒寬", 10, 4, 35), N("bore", "軸孔", 8, 3, 40),
], "", "worm wheel gear reducer 蝸輪 蝸桿減速")
def _(m, z, h, bore):
    g = build("spur", {"m": m, "z": z, "h": h, "bore": bore, "back": 0.2})[0][0]
    hub_d = min(m * z * 0.62, m * z - 5 * m)
    if hub_d > bore + 4:
        g = fuse(g, tube(hub_d, bore, h + 4, 0))
    return [(one(g), BRASS)]


@part("dovetail_rack", "齒輪", "燕尾滑軌底齒條", [
    N("m", "模數", 1.5, 0.8, 6), I("z", "齒數", 18, 6, 60), N("h", "齒寬", 12, 5, 40), N("base", "基底高", 8, 5, 25),
], "", "dovetail rack linear gear 燕尾齒條 滑軌齒條")
def _(m, z, h, base):
    rk = build("rack", {"m": m, "z": z, "h": h, "base": base * 0.55})[0][0].moved(at(0, 0, base * 0.45))
    L = z * math.pi * m
    bw = h * 0.82
    tw = bw * 0.58
    dt = bd.Solid.extrude(poly_face([(-L / 2, -bw / 2, 0), (-L / 2, bw / 2, 0), (-L / 2, tw / 2, base * 0.48), (-L / 2, -tw / 2, base * 0.48)]), (L, 0, 0))
    return [(one(fuse(rk, dt)), STEEL)]


@part("cam_heart", "傳動", "等速升降心形凸輪（Heart Cam）", [
    N("r0", "基圓半徑", 14, 6, 60), N("lift", "升程", 14, 4, 60), N("h", "厚度", 8, 2, 30), N("bore", "軸孔", 6, 2, 30),
], "", "heart cam constant velocity 心形凸輪 等速凸輪 繞線凸輪")
def _(r0, lift, h, bore):
    if bore >= r0 * 1.5:
        raise PartError("軸孔過大")
    steps = 120
    pts = []
    for i in range(steps):
        th = 2 * math.pi * i / steps
        u = th / math.pi if th <= math.pi else (2 * math.pi - th) / math.pi
        r = r0 + lift * u
        pts.append((r * math.cos(th), r * math.sin(th)))
    s = prism(pts, h).cut(cyl(bore, h + 2, -1))
    return [(one(s), ORANGE)]


@part("handwheel", "傳動", "機床刻度手輪（含搖柄）", [
    N("od", "手輪外徑", 80, 40, 200), I("spokes", "輻條數", 3, 3, 6), N("bore", "中心軸孔", 10, 4, 40), B("handle", "附旋轉握把", True),
], "", "handwheel crank wheel 手輪 搖輪 調整輪")
def _(od, spokes, bore, handle):
    rim_r = max(4.0, od * 0.065)
    if bore >= od * 0.35:
        raise PartError("中心軸孔過大")
    rim = bd.Solid.make_torus(od / 2 - rim_r, rim_r).moved(at(0, 0, rim_r))
    hub_d = max(bore + 10, od * 0.26)
    hub = cyl(hub_d, rim_r * 2.2, 0)
    arms = [cyl(rim_r * 1.15, od / 2 - rim_r, dir=(1, 0, 0)).moved(at(0, 0, rim_r)).moved(bd.Location((0, 0, 0), (0, 0, 360 * i / spokes))) for i in range(spokes)]
    wheel = one(fuse(rim, hub, *arms).cut(cyl(bore, rim_r * 3, -1)))
    out = [(wheel, DARK)]
    if handle:
        hx = od / 2 - rim_r
        grip = fuse(cyl(rim_r * 1.1, od * 0.22, rim_r * 1.5, hx, 0), cyl(rim_r * 1.65, od * 0.26, rim_r * 1.5 + od * 0.14, hx, 0))
        out.append((one(grip), ORANGE))
    return out


@part("hinge_box_pip", "3D列印・機構", "一體活頁卡扣收納盒（原位列印）", [
    N("l", "單邊外長", 55, 28, 120), N("w", "外寬", 45, 26, 120), N("h", "單邊高", 16, 8, 50), N("t", "壁厚", 2.2, 1.4, 5), N("gap", "鉸鏈間隙", 0.35, 0.2, 0.8),
], "Print-in-Place", "print in place hinged box 一體收納盒 活頁盒 免組裝盒")
def _(l, w, h, t, gap):
    od = 6.4
    pin_d = 2.8
    seg = (w - 10 - 2 * gap) / 3
    # 左盒身（底盒）與右盒蓋攤平在 Z=0 同一平面原位列印！
    off = l / 2 + od * 0.42
    b1 = rbox(l, w, h, 3.5).cut(rbox(l - 2 * t, w - 2 * t, h, 2.0, t)).moved(at(-off, 0, 0))
    b2 = rbox(l, w, h, 3.5).cut(rbox(l - 2 * t, w - 2 * t, h, 2.0, t)).moved(at(off, 0, 0))
    zc = h - od * 0.3
    # 中心鉸鏈軸沿 Y
    pin = cyl(pin_d, w - 10, dir=(0, 1, 0)).moved(at(0, -(w - 10) / 2, zc))
    k1 = fuse(
        cyl(od, seg, dir=(0, 1, 0)).moved(at(0, -(w - 10) / 2, zc)),
        box(od, seg, t * 1.5, -od / 2, -(w - 10) / 2 + seg / 2, zc - t * 0.75),
        cyl(od, seg, dir=(0, 1, 0)).moved(at(0, -(w - 10) / 2 + 2 * (seg + gap), zc)),
        box(od, seg, t * 1.5, -od / 2, -(w - 10) / 2 + 2 * (seg + gap) + seg / 2, zc - t * 0.75),
    )
    k2 = fuse(
        cyl(od, seg, dir=(0, 1, 0)).moved(at(0, -seg / 2, zc)),
        box(od, seg, t * 1.5, od / 2, 0, zc - t * 0.75),
    ).cut(cyl(pin_d + 2 * gap, seg + 0.6, dir=(0, 1, 0)).moved(at(0, -seg / 2 - 0.3, zc)))
    # 前緣簡易卡扣凸耳
    latch = box(2.2, 12, 3.5, -(off + l / 2 + 0.8), 0, h - 2.5)
    return [(one(fuse(b1, pin, k1, latch)), "#2a9d9a"), (one(fuse(b2, k2)), ORANGE)]


@part("fidget_tri", "3D列印・機構", "三葉指尖陀螺骨架（608 軸承）", [
    N("arm", "葉臂半徑", 28, 22, 50), N("t", "厚度", 7, 5, 14),
], "608 軸承 (Ø22)", "fidget spinner 608 toy 指尖陀螺 減壓玩具")
def _(arm, t):
    center = cyl(28.5, t)
    lobes = []
    cuts = [cyl(22.2, t + 2, -1)]
    for i in range(3):
        a = 2 * math.pi * i / 3
        x, y = arm * math.cos(a), arm * math.sin(a)
        lobes.append(cyl(27.5, t, 0, x, y))
        lobes.append(box(arm, 16, t, arm / 2, 0, 0).moved(bd.Location((0, 0, 0), (0, 0, math.degrees(a)))))
        cuts.append(cyl(22.2, t + 2, -1, x, y))
    return [(one(fuse(center, *lobes).cut(*cuts)), "#2f6fdb")]


@part("fluted_cup", "居家・創客", "羅馬柱凹槽造型筆筒／花瓶", [
    N("d", "外徑", 76, 40, 160), N("h", "高度", 92, 40, 200), I("flutes", "凹槽數", 16, 8, 32), N("t", "壁厚", 3, 1.6, 8),
], "", "fluted vase cup holder 羅馬柱 條紋花瓶 造型筆筒")
def _(d, h, flutes, t):
    fg = max(3.5, math.pi * d / flutes * 0.48)
    outer = cyl(d, h).cut(*[cyl(fg, h - 6, 3, x, y) for x, y in ring(flutes, d / 2 + fg * 0.18)])
    inner = cyl(d - 2 * t - fg * 0.6, h, t)
    return [(one(outer.cut(inner)), "#e8b93a")]


@part("cable_spool", "居家・創客", "雙法蘭收納繞線盤／線軸", [
    N("fd", "法蘭外徑", 70, 30, 180), N("cd", "軸心外徑", 28, 12, 100), N("h", "總寬", 36, 12, 120), N("bore", "中心孔", 10, 0, 50),
], "", "cable wire spool reel 繞線盤 線軸 收線器")
def _(fd, cd, h, bore):
    if cd >= fd - 6 or bore >= cd - 4:
        raise PartError("軸心外徑須小於法蘭外徑且大於中心孔")
    ft = max(2.5, h * 0.08)
    s = fuse(cyl(fd, ft, 0), cyl(cd, h, 0), cyl(fd, ft, h - ft)).cut(
        cyl(4.0, ft + 2, -1, fd * 0.38, 0),
    )
    if bore > 0.1:
        s = s.cut(cyl(bore, h + 2, -1))
    return [(one(s), ORANGE)]


@part("drawer_divider", "居家・創客", "抽屜隔板卡槽連接器（十／T／L）", [
    S("style", "型式", ["十字四向", "T 型三向", "L 型轉角"], "十字四向"),
    N("bt", "隔板厚度", 3.2, 1.5, 10), N("h", "高度", 35, 12, 120), N("arm", "單臂長", 20, 10, 60),
], "", "drawer divider connector joint 抽屜隔板 分隔夾 板材連接器")
def _(style, bt, h, arm):
    w = bt + 4.4
    dirs = [(1, 0), (-1, 0), (0, 1), (0, -1)] if "十字" in style else ([(1, 0), (-1, 0), (0, 1)] if "T" in style else [(1, 0), (0, 1)])
    arms = [box(w, w, h)]
    cuts = []
    for dx, dy in dirs:
        if dx:
            arms.append(box(arm, w, h, dx * arm / 2, 0, 0))
            cuts.append(box(arm - 3, bt, h + 2, dx * (arm / 2 + 2.5), 0, -1))
        else:
            arms.append(box(w, arm, h, 0, dy * arm / 2, 0))
            cuts.append(box(bt, arm - 3, h + 2, 0, dy * (arm / 2 + 2.5), -1))
    return [(one(fuse(*arms).cut(*cuts)), WHITE)]


@part("funnel_cone", "居家・創客", "防氣阻導流漏斗", [
    N("d1", "漏斗口徑", 75, 30, 180), N("d2", "出嘴外徑", 14, 6, 50), N("hc", "錐部高", 50, 20, 140), N("hs", "嘴部長", 24, 10, 80), N("t", "壁厚", 2.0, 1.2, 5),
], "", "funnel pour spout 漏斗 分裝漏斗")
def _(d1, d2, hc, hs, t):
    if d2 >= d1 - 10 or d2 <= 2 * t + 2:
        raise PartError("出嘴外徑須小於口徑且大於兩倍壁厚")
    # 倒放（大口在 Z=0 貼床免支撐列印！）
    pts = [
        (d1 / 2 - t, 0), (d1 / 2 + 2.5, 0), (d1 / 2 + 2.5, t), (d1 / 2, t),
        (d2 / 2, hc), (d2 / 2, hc + hs), (d2 / 2 - t, hc + hs), (d2 / 2 - t, hc),
    ]
    body = lathe(pts)
    tab = rbox(16, 12, t, 3.0, 0).moved(at(d1 / 2 + 7, 0, 0)).cut(cyl(5, t + 2, -1, d1 / 2 + 8.5, 0))
    return [(one(fuse(body, tab)), ORANGE)]


@part("corner_guard", "居家・創客", "桌角防撞 L 型保護套", [
    N("L", "邊長", 36, 20, 80), N("h", "包覆高", 22, 10, 60), N("t", "緩衝壁厚", 4, 2, 10),
], "", "table corner protector guard 防撞角 護角 桌角套")
def _(L, h, t):
    outer = rbox(L, L, h, 6.0).moved(at(L / 2 - t, L / 2 - t, 0))
    cut_in = box(L, L, h, L / 2, L / 2, t)
    return [(one(outer.cut(cut_in)), "#e8b93a")]


@part("breadboard_400", "電子", "400 孔免焊麵包板（佔位）", [], "BB-400", "breadboard 400 solderless 麵包板 實驗板")
def _():
    body = rbox(83, 55, 8.5, 1.5).cut(box(85, 2.2, 2.0, 0, 0, 7.0))
    strip1 = box(78, 1.2, 0.3, 0, 22, 8.4)
    strip2 = box(78, 1.2, 0.3, 0, -22, 8.4)
    return [(one(body), WHITE), (one(fuse(strip1, strip2)), RED)]


@part("sensor_bme280", "電子", "I2C 感測器模組（BME280／MPU6050）", [], "I2C 4-Pin", "bme280 mpu6050 i2c sensor breakout 溫濕度 陀螺儀 感測模組")
def _():
    pcb = box(15.5, 12.0, 1.6).cut(cyl(3.0, 4, -1, -5.2, 3.5), cyl(3.0, 4, -1, 5.2, 3.5))
    ic_chip = box(3.0, 3.0, 1.0, 0, 0.5, 1.6)
    hdr = box(10.2, 2.5, 2.5, 0, -4.4, 1.6)
    pins = fuse(*[box(0.64, 0.64, 8.5, -3.81 + i * 2.54, -4.4, -3.0) for i in range(4)])
    return [(one(pcb), "#7a5cc7"), (one(ic_chip), ALU), (one(hdr), BLACK), (one(pins), BRASS)]


@part("duct_elbow90", "管件", "90° 排風圓管彎頭（含插口）", [
    N("d", "管外徑", 50, 16, 150), N("t", "管壁厚", 2.2, 1.2, 6), N("cuff", "直管插口長", 16, 6, 50),
], "", "air duct elbow 90 pipe 風管彎頭 排風管")
def _(d, t, cuff):
    r_bend = d * 0.8
    # 在 XZ 平面對圓形截面繞 (x=-r_bend, z=cuff) 的 Y 軸旋轉 90°
    ax = bd.Axis((-r_bend, 0, cuff), (0, -1, 0))
    f_out = bd.Face(bd.Wire([bd.Edge.make_circle(d / 2, bd.Plane((0, 0, cuff), z_dir=(0, 0, 1)))]))
    f_in = bd.Face(bd.Wire([bd.Edge.make_circle(d / 2 - t, bd.Plane((0, 0, cuff), z_dir=(0, 0, 1)))]))
    el_out = bd.Solid.revolve(f_out, 90, ax)
    el_in = bd.Solid.revolve(f_in, 90, ax)
    c1_out = cyl(d, cuff, 0)
    c2_out = cyl(d, cuff, 0, dir=(-1, 0, 0)).moved(at(-r_bend, 0, cuff + r_bend))
    c1_in = cyl(d - 2 * t, cuff + 1.5, -1)
    c2_in = cyl(d - 2 * t, cuff + 1.5, -0.2, dir=(-1, 0, 0)).moved(at(-r_bend, 0, cuff + r_bend))
    outer = fuse(c1_out, el_out, c2_out)
    inner = fuse(c1_in, el_in, c2_in)
    return [(one(outer.cut(inner)), "#4a5568")]


@part("double_ear_clamp", "管件", "雙耳強力管束固定夾", [
    N("d", "夾持內徑", 25, 8, 120), N("w", "頻寬", 14, 6, 40), N("t", "壁厚", 3, 1.6, 8),
], "", "double ear pipe clamp hose clip 雙耳管夾 管束 抱箍")
def _(d, w, t):
    od = d + 2 * t
    ear_l = max(10.0, t * 3.5)
    ring_b = tube(od, d, w)
    ears = fuse(
        box(ear_l, t * 2 + 2.4, w, od / 2 + ear_l / 2 - 1, 0, 0),
        box(ear_l, t * 2 + 2.4, w, -(od / 2 + ear_l / 2 - 1), 0, 0),
    )
    s = fuse(ring_b, ears).cut(
        cyl(d, w + 2, -1),
        box(od + 2 * ear_l + 4, 2.0, w + 2, 0, 0, -1),
        cyl(4.4, t * 2 + 6, dir=(0, 1, 0)).moved(at(od / 2 + ear_l * 0.52, -(t + 3), w / 2)),
        cyl(4.4, t * 2 + 6, dir=(0, 1, 0)).moved(at(-(od / 2 + ear_l * 0.52), -(t + 3), w / 2)),
    )
    return [(one(s), STEEL)]


# ================= 第五批擴充：全新領域（流體葉輪、建築光學聲學、木工實驗室治具、特殊機構，+34 種＝240 種）=================
@part("propeller_fan", "流體・葉輪", "螺旋槳／軸流風扇葉輪", [
    I("n", "葉片數", 4, 2, 8), N("od", "葉輪外徑", 72, 24, 220),
    N("hub", "輪轂直徑", 18, 8, 60), N("h", "輪轂高", 14, 6, 40),
    N("pitch", "槳葉傾角°", 28, 10, 55), N("bore", "中心軸孔", 5, 2, 25),
], "", "propeller axial fan impeller 螺旋槳 扇葉 風葉 槳葉")
def _(n, od, hub, h, pitch, bore):
    if hub >= od * 0.65 or bore >= hub - 3:
        raise PartError("輪轂或軸孔尺寸不合理")
    core = fuse(cyl(hub, h * 0.78, 0), cone(hub, hub * 0.5, h * 0.22, h * 0.78))
    bl_len = (od - hub) / 2 + 2.5
    bl_w = min(h * 0.88, od * 0.22)
    blades = []
    for i in range(n):
        b0 = rbox(bl_len, bl_w, 2.2, min(3.0, bl_w * 0.35)).moved(at(bl_len / 2 - 1.5, 0, -1.1))
        b0 = b0.moved(bd.Location((0, 0, 0), (pitch, 0, 0))).moved(at(hub / 2, 0, h * 0.45))
        blades.append(b0.moved(bd.Location((0, 0, 0), (0, 0, 360 * i / n))))
    s = one(fuse(core, *blades).intersect(cyl(od, h * 3, -h)))
    return [(one(s.cut(cyl(bore, h + 4, -1))), "#2f6fdb")]


@part("centrifugal_impeller", "流體・葉輪", "離心式鼓風機／水泵葉輪", [
    I("n", "弧形葉片數", 8, 5, 16), N("od", "外徑", 68, 28, 200),
    N("h", "葉片高度", 14, 5, 50), N("bore", "軸孔", 6, 2, 30),
], "", "centrifugal blower pump impeller 離心葉輪 水泵葉輪 鼓風機")
def _(n, od, h, bore):
    r_out = od / 2
    r_in = r_out * 0.34
    if bore >= r_in * 1.3:
        raise PartError("軸孔過大")
    disc = cyl(od, 2.6, 0)
    boss = cyl(max(bore + 6, r_in * 1.1), h * 0.75 + 2.6, 0)
    vanes = []
    for i in range(n):
        # 後彎式圓弧葉片
        rc = r_out * 0.62
        ring_v = one(tube(rc * 2 + 4.4, rc * 2, h, 2.4).moved(at(rc * 0.48, -rc * 0.62, 0)).intersect(tube(od - 1.0, r_in * 2, h + 4, 1)))
        vanes.append(ring_v.moved(bd.Location((0, 0, 0), (0, 0, 360 * i / n))))
    return [(one(fuse(disc, boss, *vanes).cut(cyl(bore, h + 6, -1))), "#2a9d9a")]


@part("pelton_wheel", "流體・葉輪", "佩爾頓水輪機葉輪（雙勺水斗）", [
    I("n", "水斗數", 12, 6, 20), N("pd", "節圓直徑", 70, 36, 180), N("bw", "水斗寬", 14, 8, 35), N("bore", "軸孔", 8, 3, 30),
], "", "pelton turbine water wheel 水輪機 水斗輪 水力發電")
def _(n, pd, bw, bore):
    disc_d = pd - bw * 0.6
    if bore >= disc_d * 0.5:
        raise PartError("軸孔過大")
    disc = cyl(disc_d, 5.0, (bw * 0.65 - 5.0) / 2)
    hub = cyl(bore + 10, bw * 0.65, 0)
    buckets = []
    cup_r = bw * 0.28
    for i in range(n):
        cup_out = fuse(
            bd.Solid.make_sphere(cup_r + 2.0).moved(at(pd / 2, -cup_r * 0.78, bw * 0.325)),
            bd.Solid.make_sphere(cup_r + 2.0).moved(at(pd / 2, cup_r * 0.78, bw * 0.325)),
            box(pd * 0.16, 4.0, 5.0, pd / 2 - pd * 0.08, 0, (bw * 0.65 - 5.0) / 2),
        )
        cup_cut = fuse(
            bd.Solid.make_sphere(cup_r).moved(at(pd / 2 + 1.2, -cup_r * 0.82, bw * 0.45)),
            bd.Solid.make_sphere(cup_r).moved(at(pd / 2 + 1.2, cup_r * 0.82, bw * 0.45)),
        )
        bk = one(cup_out.cut(cup_cut, box(cup_r * 6, cup_r * 6, cup_r * 3, pd / 2, 0, bw * 0.65)))
        buckets.append(bk.moved(bd.Location((0, 0, 0), (0, 0, 360 * i / n))))
    return [(one(fuse(disc, hub, *buckets).cut(cyl(bore, bw, -1))), ORANGE)]


@part("venturi_tube", "流體・葉輪", "文丘里流量加速管（附測壓嘴）", [
    N("d_in", "進出口內徑", 22, 10, 80), N("d_th", "喉部收縮內徑", 10, 4, 50), N("L", "總長", 85, 40, 220), N("t", "管壁厚", 2.4, 1.4, 6),
], "", "venturi tube flow meter eductor 文丘里管 射流器 流量計")
def _(d_in, d_th, L, t):
    if d_th >= d_in - 3:
        raise PartError("喉部內徑須小於進出口內徑 - 3 mm")
    z1, z2, z3 = L * 0.18, L * 0.42, L * 0.54
    pts_out = [(0, 0), (d_in / 2 + t + 3, 0), (d_in / 2 + t + 3, 4), (d_in / 2 + t, 4), (d_in / 2 + t, z1), (d_th / 2 + t, z2), (d_th / 2 + t, z3), (d_in / 2 + t, L - 4), (d_in / 2 + t + 3, L - 4), (d_in / 2 + t + 3, L), (0, L)]
    pts_in = [(0, -1), (d_in / 2, -1), (d_in / 2, z1), (d_th / 2, z2), (d_th / 2, z3), (d_in / 2, L + 1), (0, L + 1)]
    outer = lathe(pts_out)
    inner = lathe(pts_in)
    zm = (z2 + z3) / 2
    tap1 = cyl(7, d_in * 0.75, dir=(1, 0, 0)).moved(at(0, 0, z1 * 0.5))
    tap2 = cyl(7, d_in * 0.75, dir=(1, 0, 0)).moved(at(0, 0, zm))
    tc1 = cyl(3.2, d_in * 0.85, dir=(1, 0, 0)).moved(at(0, 0, z1 * 0.5))
    tc2 = cyl(3.2, d_in * 0.85, dir=(1, 0, 0)).moved(at(0, 0, zm))
    return [(one(fuse(outer, tap1, tap2).cut(inner, tc1, tc2)), "#2f6fdb")]


@part("check_valve_ball", "流體・葉輪", "球型單向止逆閥（閥體＋球芯）", [
    N("d", "接管外徑", 14, 8, 50), N("L", "總長", 54, 30, 140),
], "", "ball check valve one way non-return 止逆閥 單向閥 逆止閥")
def _(d, L):
    id0 = d - 3.6
    ch_d = d * 1.45
    ball_d = id0 * 1.28
    # 閥體外殼＋內部閥座錐口＋上方擋球十字肋
    pts_o = [(0, 0), (d / 2, 0), (d / 2, L * 0.22), (ch_d / 2 + 2.6, L * 0.34), (ch_d / 2 + 2.6, L * 0.72), (d / 2, L * 0.82), (d / 2, L), (0, L)]
    pts_i = [(0, -1), (id0 / 2, -1), (id0 / 2, L * 0.26), (ch_d / 2, L * 0.38), (ch_d / 2, L * 0.68), (id0 / 2, L * 0.78), (id0 / 2, L + 1), (0, L + 1)]
    body = one(lathe(pts_o).cut(lathe(pts_i)))
    stop = one(box(ch_d + 2, 2.6, 3.5, 0, 0, L * 0.66).intersect(cyl(ch_d + 2, L, 0)))
    ball = bd.Solid.make_sphere(ball_d / 2).moved(at(0, 0, L * 0.44))
    return [(one(fuse(body, stop)), "#4a5568"), (one(ball), ORANGE)]


@part("static_mixer", "流體・葉輪", "靜態混合管葉片芯（AB膠混合芯）", [
    N("d", "外徑", 10, 5, 40), I("stages", "混合節數", 6, 3, 14), N("t", "葉片厚", 1.4, 0.8, 4),
], "", "static mixer nozzle ab glue epoxy 混合管 靜態混合器")
def _(d, stages, t):
    seg_h = d * 1.15
    elems = []
    for i in range(stages):
        z0 = i * (seg_h - 0.3)
        ang = 90 * (i % 2)
        p1 = box(d, t, seg_h, 0, 0, z0).moved(bd.Location((0, 0, 0), (0, 0, ang)))
        p2 = box(t, d * 0.92, t * 1.4, 0, 0, z0 + seg_h * 0.5).moved(bd.Location((0, 0, 0), (0, 0, ang + 45)))
        elems.append(fuse(p1, p2))
    s = one(fuse(*elems).intersect(cyl(d, stages * seg_h + 2, 0)))
    return [(s, WHITE)]


@part("spray_nozzle", "流體・葉輪", "扇形霧化噴嘴頭（六角底座）", [
    N("s", "六角對邊", 16, 10, 40), N("L", "總高", 24, 14, 60), N("slit", "噴縫寬", 1.6, 0.6, 5),
], "", "flat fan spray nozzle jet 噴嘴 霧化嘴 扇形噴頭")
def _(s, L, slit):
    td = s * 0.72
    body = fuse(cyl(td, L * 0.38, 0), hexa(s, L * 0.3, L * 0.38), cone(s * 0.86, s * 0.52, L * 0.32, L * 0.68))
    bore = fuse(cyl(td * 0.55, L * 0.68, -1), cone(td * 0.55, slit * 1.3, L * 0.24, L * 0.67))
    v_cut = box(s, slit, L * 0.22, 0, 0, L * 0.86)
    return [(one(body.cut(bore, v_cut)), BRASS)]


@part("spiral_stair", "建築・模型・光學", "旋轉樓梯（中柱＋扇形踏階）", [
    I("steps", "階數", 10, 4, 24), N("r", "樓梯半徑", 36, 16, 120), N("H", "總高", 70, 20, 220), N("turns", "旋轉總角度°", 270, 90, 720),
], "", "spiral staircase architecture model 旋轉樓梯 螺旋梯 建築模型")
def _(steps, r, H, turns):
    col_d = max(8.0, r * 0.24)
    pole = cyl(col_d, H + 8, 0)
    dh = H / steps
    da = math.radians(turns / steps * 1.18)
    treads = []
    for i in range(steps):
        z0 = (i + 1) * dh - 2.5
        pts = [(0, 0), (r * math.cos(-da / 2), r * math.sin(-da / 2)), (r, 0), (r * math.cos(da / 2), r * math.sin(da / 2))]
        tr = prism(pts, 2.8, max(0, z0)).moved(bd.Location((0, 0, 0), (0, 0, i * turns / steps)))
        post = cyl(2.4, dh + 6, max(0, z0), r - 2.2, 0).moved(bd.Location((0, 0, 0), (0, 0, i * turns / steps)))
        treads.append(fuse(tr, post))
    return [(one(fuse(pole, *treads)), "#e2e8f0")]


@part("truss_beam", "建築・模型・光學", "華倫三角桁架橋樑（Warren Truss）", [
    I("bays", "跨格數", 5, 2, 12), N("bl", "單格長", 24, 12, 60), N("h", "桁架高", 22, 10, 60), N("w", "樑寬", 12, 4, 40), N("t", "桿件粗細", 3.2, 1.6, 10),
], "", "warren truss bridge beam 桁架 橋樑 三角樑 結構樑")
def _(bays, bl, h, w, t):
    L = bays * bl
    bot = box(L + t, w, t, 0, 0, 0)
    top = box(L - bl + t, w, t, 0, 0, h - t)
    diags = []
    diag_l = math.hypot(bl / 2, h - t) + t * 0.8
    ang = math.degrees(math.atan2(bl / 2, h - t))
    x0 = -L / 2
    for i in range(bays):
        xm1 = x0 + i * bl + bl * 0.25
        xm2 = x0 + i * bl + bl * 0.75
        d1 = box(t, w, diag_l, 0, 0, -diag_l / 2).moved(bd.Location((xm1, 0, h / 2), (0, ang, 0)))
        d2 = box(t, w, diag_l, 0, 0, -diag_l / 2).moved(bd.Location((xm2, 0, h / 2), (0, -ang, 0)))
        diags += [d1, d2]
    s = one(fuse(bot, top, *diags).intersect(box(L + t * 2, w + 2, h, 0, 0, 0)))
    return [(s, "#d2453c")]


@part("arch_bridge", "建築・模型・光學", "古典圓拱門／石拱橋單元", [
    N("span", "拱門淨跨距", 56, 20, 180), N("pier_h", "橋墩直高", 22, 5, 100), N("w", "橋面深度", 24, 8, 80), N("pier_w", "橋墩厚", 12, 5, 40),
], "", "arch gate bridge roman 拱門 拱橋 城門 建築")
def _(span, pier_h, w, pier_w):
    r = span / 2
    H = pier_h + r + pier_w * 0.75
    L = span + 2 * pier_w
    block = box(L, w, H)
    top_cap = box(L + 4, w + 3, 3.5, 0, 0, H)
    hole_low = box(span, w + 4, pier_h + 0.5, 0, 0, -0.5)
    hole_arch = cyl(span, w + 4, dir=(0, 1, 0)).moved(at(0, -(w + 4) / 2, pier_h))
    # 拱頂楔石裝飾
    key = box(pier_w * 0.65, w + 2, pier_w * 0.65, 0, 0, pier_h + r - 1.5)
    return [(one(fuse(block.cut(hole_low, hole_arch), top_cap, key)), "#9aa7b8")]


@part("pagoda_roof", "建築・模型・光學", "東方飛簷四角攢尖亭頂", [
    N("w", "簷口邊長", 72, 30, 200), N("h", "屋頂總高", 28, 12, 100), N("wall", "下方柱距寬", 48, 18, 160),
], "", "pagoda pavilion roof oriental 涼亭屋頂 飛簷 古建築")
def _(w, h, wall):
    # 多層漸縮疊澀＋頂部寶珠，100% 免支撐金字塔斜角
    tiers = 5
    parts = []
    for i in range(tiers):
        k0, k1 = i / tiers, (i + 1) / tiers
        s0 = w * (1 - k0) ** 0.78 + 4
        s1 = w * (1 - k1) ** 0.78 + 4
        z0 = h * k0 * 0.82
        dh = h * 0.82 / tiers + 0.4
        w_bot = bd.Wire.make_polygon([bd.Vector(x, y, z0) for x, y in [(-s0 / 2, -s0 / 2), (s0 / 2, -s0 / 2), (s0 / 2, s0 / 2), (-s0 / 2, s0 / 2)]], close=True)
        w_top = bd.Wire.make_polygon([bd.Vector(x, y, z0 + dh) for x, y in [(-s1 / 2, -s1 / 2), (s1 / 2, -s1 / 2), (s1 / 2, s1 / 2), (-s1 / 2, s1 / 2)]], close=True)
        parts.append(bd.Solid.make_loft([w_bot, w_top], ruled=True))
    finial = fuse(cyl(8, h * 0.14, h * 0.8), bd.Solid.make_sphere(4.5).moved(at(0, 0, h * 0.94)))
    cavity = box(min(wall, w * 0.72), min(wall, w * 0.72), h * 0.35, 0, 0, -0.5)
    return [(one(fuse(*parts, finial).cut(cavity)), "#d2453c")]


@part("optical_post_holder", "建築・模型・光學", "光學平台立柱支座（Ø12.7mm）", [
    N("post_d", "光學立柱徑", 12.9, 6, 26), N("H", "套筒高", 50, 25, 120),
], "1/2\" Optical", "optical post holder breadboard Thorlabs 光學立柱座 實驗平台")
def _(post_d, H):
    od = post_d + 11.0
    base = fuse(rbox(od + 22, od + 6, 7, 3.0), cyl(od, H, 0))
    # 底部 M6 滑槽與側面止付螺絲鎖孔
    slot = fuse(box(12, 6.5, 9, -(od / 2 + 5), 0, -1), cyl(6.5, 9, -1, -(od / 2 + 11), 0))
    bore = cyl(post_d, H - 5, 7)
    side_lock = cyl(5.2, od, dir=(1, 0, 0)).moved(at(0, 0, H - 10))
    return [(one(base.cut(slot, bore, side_lock)), BLACK)]


@part("lens_tube", "建築・模型・光學", "光學透鏡鏡筒（含擋圈台階）", [
    S("lens", "鏡片直徑", ["25.4mm (1\")", "30mm", "50.8mm (2\")"], "25.4mm (1\")"), N("L", "鏡筒長", 32, 12, 120),
], "SM1 / SM2", "optical lens tube mount ring 鏡筒 透鏡座 望遠鏡筒")
def _(lens, L):
    ld = 25.6 if "25.4" in lens else (30.2 if "30" in lens else 51.0)
    od = ld + 7.0
    ap = ld - 3.6
    # 外筒＋外防滑圈槽，內部留擋鏡肩台
    body = tube(od, ap, L).cut(
        cyl(ld, L - 4.0, 4.0),
        tube(od + 1, od - 1.2, 2.0, L * 0.35),
        tube(od + 1, od - 1.2, 2.0, L * 0.65),
    )
    return [(one(body), BLACK)]


@part("whistle_pea", "建築・模型・光學", "一體免支撐高頻求生哨", [
    N("L", "總長", 52, 36, 90), N("w", "寬度", 18, 12, 36), N("h", "厚度", 16, 11, 28),
], "", "survival whistle acoustic 求生哨 哨子 口哨")
def _(L, w, h):
    # 平躺設計（側面貼床或底面貼床皆免支撐）：共鳴圓腔＋吹嘴風道＋破風斜唇口＋尾吊環
    r = h / 2
    chamber = cyl(h, w, 0).moved(at(0, 0, 0))
    # 以 Z 為寬度方向平放，完全無懸空！
    drum = cyl(L * 0.52, w, 0)
    mouth = box(L * 0.56, h * 0.52, w, -L * 0.36, h * 0.24, 0)
    loop = tube(12, 6, w * 0.5, 0).moved(at(L * 0.26 + 4, 0, 0))
    outer = fuse(drum, mouth, loop)
    cav = cyl(L * 0.52 - 4.4, w - 3.6, 1.8)
    airway = box(L * 0.5, 2.4, w - 3.6, -L * 0.38, h * 0.32, 1.8)
    window = box(6.5, h * 0.38, w - 3.6, -L * 0.1, h * 0.34, 1.8)
    return [(one(outer.cut(cav, airway, window)), ORANGE)]


@part("tuning_fork", "建築・模型・光學", "聲學共振音叉教具", [
    N("L", "叉臂長", 72, 35, 160), N("gap", "叉臂內距", 14, 8, 36), N("t", "截面粗細", 6.5, 3.5, 14),
], "", "tuning fork acoustic physics 音叉 共振 聲學教具")
def _(L, gap, t):
    r = (gap + t) / 2
    u_turn = one(tube(gap + 2 * t, gap, t, 0).intersect(box(gap + 2 * t + 2, r + 2, t + 2, 0, -(r + 2) / 2, -1)))
    p1 = box(t, L, t, -r, L / 2, 0)
    p2 = box(t, L, t, r, L / 2, 0)
    stem = fuse(cyl(t * 0.95, 34, dir=(0, -1, 0)).moved(at(0, -r, t / 2)), bd.Solid.make_sphere(t * 0.85).moved(at(0, -r - 34, t / 2)))
    return [(one(fuse(u_turn, p1, p2, stem)), ALU)]


@part("drill_guide", "結構・五金", "圓管／平面垂直鑽孔導規塊（3~10mm）", [
    N("L", "長度", 84, 55, 160), N("w", "寬度", 32, 22, 60), N("h", "高度", 24, 14, 50),
], "", "drill guide jig block v-groove 鑽孔導規 垂直鑽孔器 木工治具")
def _(L, w, h):
    b = rbox(L, w, h, 3.0)
    # 底部 90° V 型槽可跨在圓管或圓棒正中央不滑動！
    vw = w * 0.48
    v_groove = bd.Solid.extrude(poly_face([(-L / 2 - 1, -vw / 2, -0.1), (-L / 2 - 1, vw / 2, -0.1), (-L / 2 - 1, 0, vw / 2)]), (L + 2, 0, 0))
    sizes = [3.1, 4.1, 5.1, 6.1, 8.1]
    step = (L - 20) / (len(sizes) - 1)
    holes = [cyl(d, h + 2, -1, -L / 2 + 10 + i * step, 0) for i, d in enumerate(sizes)]
    return [(one(b.cut(v_groove, *holes)), "#d2453c")]


@part("center_finder", "居家・創客", "圓棒／圓盤中心劃線規（45°角尺）", [
    N("arm", "角尺邊長", 75, 40, 160), N("blade", "中心尺長", 95, 50, 200), N("h", "高度", 16, 8, 35),
], "", "center finder gauge woodworking 圓心尋心規 中心劃線器 木工角尺")
def _(arm, blade, h):
    t = 4.5
    # 兩邊 90° 擋邊（+X 與 +Y）＋正 45° 對角劃線直尺面（邊緣正好通過角頂內緣！）
    leg_x = box(arm, t, h, arm / 2 - t / 2, -t / 2, 0)
    leg_y = box(t, arm, h, -t / 2, arm / 2 - t / 2, 0)
    ruler = box(blade, 12, 3.5, blade / 2 - 4, -6, h - 3.5).moved(bd.Location((0, 0, 0), (0, 0, 45)))
    gus = box(22, 22, h, 3, 3, 0).cut(cyl(32, h + 2, -1, 18, 18))
    return [(one(fuse(leg_x, leg_y, ruler)), ORANGE)]


@part("miter_box", "居家・創客", "45°／90° 斜切鋸導引盒", [
    N("iw", "內部夾持寬", 42, 16, 120), N("ih", "內部夾持高", 32, 12, 90), N("L", "盒長", 110, 70, 240), N("t", "壁厚", 6, 4, 14),
], "", "miter box saw guide 45 90 斜切盒 鋸弓導規 木工鋸盒")
def _(iw, ih, L, t):
    ow = iw + 2 * t
    oh = ih + t + 3
    u_box = box(L, ow, oh).cut(box(L + 2, iw, ih + 4, 0, 0, t + 3))
    kerf = 1.6
    cut90 = box(kerf, ow + 6, ih + 6, -L * 0.25, 0, t)
    cut45a = box(kerf, ow * 1.6, ih + 6, 0, 0, t).moved(bd.Location((L * 0.16, 0, 0), (0, 0, 45)))
    cut45b = box(kerf, ow * 1.6, ih + 6, 0, 0, t).moved(bd.Location((L * 0.16, 0, 0), (0, 0, -45)))
    return [(one(u_box.cut(cut90, cut45a, cut45b)), "#e8b93a")]


@part("test_tube_rack", "居家・創客", "實驗室雙層試管／離心管架", [
    N("td", "試管孔徑", 17, 9, 34), I("nx", "每排孔數", 5, 2, 10), I("ny", "排數", 2, 1, 4), N("H", "總高", 62, 35, 130),
], "", "test tube centrifuge rack lab 試管架 離心管架 顏料瓶架")
def _(td, nx, ny, H):
    pitch = td + 6.0
    L = nx * pitch + 18.0
    W = ny * pitch + 16.0
    t = 4.0
    bot = rbox(L, W, t, 4.0, 0)
    mid = rbox(L, W, t, 4.0, H * 0.34)
    top = rbox(L, W, t, 4.0, H - t)
    posts = [cyl(7.5, H, 0, sx * (L / 2 - 5.5), sy * (W / 2 - 5.5)) for sx in (-1, 1) for sy in (-1, 1)]
    holes = []
    wells = []
    for ix in range(nx):
        for iy in range(ny):
            x = (ix - (nx - 1) / 2) * pitch
            y = (iy - (ny - 1) / 2) * pitch
            holes.append(cyl(td, H, H * 0.3, x, y))
            wells.append(cyl(td * 0.65, t, 1.6, x, y))
    return [(one(fuse(bot, mid, top, *posts).cut(*holes, *wells)), "#2f6fdb")]


@part("syringe_clamp", "機器人・支架", "微量注射幫浦針筒夾座（10~60mL）", [
    N("bd", "針筒外徑", 20.5, 10, 36), N("w", "座厚", 18, 10, 40),
], "", "syringe pump barrel clamp holder 注射器座 針筒夾 點膠機座")
def _(bd, w):
    W = bd + 24.0
    H = bd + 14.0
    base = rbox(W, w, H, 3.0)
    # 上方彈性 C 型卡口（開口 0.86*bd 可直接扣入針筒）＋翼緣限位槽＋底座 M4 固定孔
    cuts = [
        cyl(bd + 0.3, w + 2, dir=(0, 1, 0)).moved(at(0, -(w + 2) / 2, H - bd / 2 - 2)),
        box(bd * 0.84, w + 2, bd, 0, 0, H - bd / 2),
        cyl(bd + 12, 2.6, dir=(0, 1, 0)).moved(at(0, w / 2 - 3.5, H - bd / 2 - 2)),
        cyl(4.4, 12, -1, -(W / 2 - 6), 0),
        cyl(4.4, 12, -1, (W / 2 - 6), 0),
    ]
    return [(one(base.cut(*cuts)), "#2a9d9a")]


@part("pinch_valve", "管件", "軟管螺旋流量調節夾（擠壓閥架）", [
    N("td", "軟管外徑", 10, 4, 25), S("screw", "壓緊螺絲", ["M4", "M5", "M6"], "M5"),
], "", "hose pinch valve tube clamp 軟管夾 止水夾 流量調節閥")
def _(td, screw):
    sd = dia(screw) * 0.86
    W = td + 18.0
    H = td + 18.0
    L = 16.0
    frame = rbox(W, L, H, 3.0).cut(
        rbox(td + 2.0, L + 2, td + 4.0, 2.0, 4.5),
        box(td * 0.75, L + 2, 10, -(W / 2 - 2), 0, 5.5),
        cyl(sd, 12, H - 10),
    )
    bar = rbox(td + 1.2, L - 2, 4.0, 1.2, 4.5 + td * 0.65)
    return [(one(frame), "#2f6fdb"), (one(bar), ORANGE)]


@part("side_buckle", "3D列印・機構", "快拆背包插扣（公插＋母座）", [
    S("side", "類型", ["成對扣合", "三叉公插", "卡槽母座"], "成對扣合"),
    N("sw", "織帶寬度", 25, 15, 50), N("gap", "配合間隙", 0.3, 0.15, 0.6),
], "", "side release strap buckle clip 插扣 背包扣 安全扣 織帶扣")
def _(side, sw, gap):
    W = sw + 8.0
    H = 9.5
    # 母座：中空扁殼＋兩側按壓釋放缺口＋尾端穿帶槽
    f_len = 34.0
    female = rbox(f_len, W, H, 2.5).cut(
        box(f_len - 10, sw + 1.0, H - 3.6, -5.5, 0, 1.8),
        box(11, W + 4, H - 3.6, -2.0, 0, 1.8),
        rbox(4.5, sw, H + 2, 1.5, -1).moved(at(f_len / 2 - 5.5, 0, 0)),
    )
    # 公插：穿帶基座＋中心導引舌＋左右彈性倒勾臂
    m_base = rbox(16, W, H, 2.5).moved(at(-f_len / 2 - 7, 0, 0)).cut(
        rbox(4.5, sw, H + 2, 1.5, -1).moved(at(-f_len / 2 - 9.5, 0, 0)),
        rbox(4.5, sw, H + 2, 1.5, -1).moved(at(-f_len / 2 - 3.0, 0, 0)),
    )
    z_t = 1.8 + gap
    ht = H - 3.6 - 2 * gap
    guide = box(21, 4.4, ht, -f_len / 2 + 10, 0, z_t)
    arms = []
    yw = sw / 2 - 2.2
    for sy in (-1, 1):
        arm = fuse(
            box(22, 3.0, ht, -f_len / 2 + 10.5, sy * yw, z_t),
            cyl(6.2, ht, z_t, -2.0, sy * (yw + 1.2)),
        )
        arms.append(arm)
    male = one(fuse(m_base, guide, *arms))
    if "公插" in side:
        return [(male.moved(at(f_len / 2 + 7, 0, 0)), ORANGE)]
    if "母座" in side:
        return [(one(female), DARK)]
    return [(one(female), DARK), (male, ORANGE)]


@part("toggle_clamp_arm", "結構・五金", "肘節快速夾具壓臂（含連桿雙孔）", [
    N("L", "壓臂長", 58, 30, 140), N("H", "手把高", 46, 25, 110), N("t", "板厚", 5, 3, 12), N("pin", "樞軸銷孔", 5.2, 3, 12),
], "", "toggle clamp arm quick jig 肘節夾 快速夾具 壓板")
def _(L, H, t, pin):
    horiz = fuse(rbox(L, 14, t, 4.0).moved(at(L / 2 - 6, 0, 0)), rbox(14, H, t, 4.0).moved(at(0, H / 2 - 6, 0)))
    # 前端壓頭長槽孔＋雙樞軸銷孔
    slot = fuse(box(L * 0.35, 5.4, t + 2, L * 0.62, 0, -1), cyl(5.4, t + 2, -1, L * 0.62 - L * 0.175, 0), cyl(5.4, t + 2, -1, L * 0.62 + L * 0.175, 0))
    p1 = cyl(pin, t + 2, -1, 0, 0)
    p2 = cyl(pin, t + 2, -1, 0, 14)
    return [(one(horiz.cut(slot, p1, p2)), "#d2453c")]


@part("ball_plunger", "銷・鍵・扣環", "波子螺絲／彈簧鋼珠定位柱", [
    S("size", "外螺紋規格", ["M6", "M8", "M10", "M12"], "M8"), N("L", "筒身長", 16, 8, 45),
], "ISO 7379", "spring ball plunger detent 波子螺絲 定位珠 珠頭柱塞")
def _(size, L):
    d = dia(size)
    bd0 = d * 0.58
    body = rod(d, PITCH[size], L, False, 0).cut(
        cyl(d * 0.62, 3.0, -0.5),
        box(d + 2, 1.6, 2.5, 0, 0, -0.2),
    )
    ball = bd.Solid.make_sphere(bd0 / 2).moved(at(0, 0, L - bd0 * 0.15))
    return [(one(body), DARK), (one(ball), STEEL)]


@part("clevis_pin", "銷・鍵・扣環", "平頭帶孔插銷（ISO 2341）", [
    N("d", "銷桿直徑", 8, 3, 30), N("L", "銷桿長", 32, 10, 150),
], "ISO 2341", "clevis pin with hole 平頭銷 帶孔插銷 開口銷軸")
def _(d, L):
    hd = d * 1.5
    hh = max(2.0, d * 0.35)
    ch = max(1.6, d * 0.25)
    s = fuse(cyl(hd, hh, 0), cyl(d, L, hh)).cut(
        cyl(ch, d + 4, dir=(1, 0, 0)).moved(at(-d / 2 - 2, 0, hh + L - ch * 1.6))
    )
    return [(one(s), STEEL)]


@part("blind_rivet", "螺絲", "圓頭抽芯鉚釘（拉釘）", [
    S("d", "鉚釘徑", ["3.2", "4.0", "4.8"], "4.0"), N("L", "鉚接筒長", 10, 5, 30),
], "ISO 15977", "blind pop rivet 拉釘 抽芯鉚釘 鉚釘")
def _(d, L):
    q = float(d)
    head = one(bd.Solid.make_sphere(q * 0.95).intersect(box(q * 3, q * 3, q * 0.65, 0, 0, 0)))
    sleeve = cyl(q, L, -L).cut(cyl(q * 0.56, L + 1, -L - 0.5))
    mandrel = fuse(cyl(q * 0.52, L + 22, -L - 2), bd.Solid.make_sphere(q * 0.42).moved(at(0, 0, -L - 1.5)))
    return [(one(fuse(head, sleeve)), ALU), (one(mandrel), STEEL)]


@part("square_ubolt", "螺絲", "方型 U 型抱箍螺栓（夾方管）", [
    N("iw", "內跨寬（方管寬）", 30, 12, 120), N("ih", "內深", 45, 20, 160), N("d", "螺桿徑", 6, 4, 14),
], "", "square u-bolt pipe clamp 方型U型螺栓 抱箍 方管卡")
def _(iw, ih, d):
    top = cyl(d, iw + d, dir=(1, 0, 0)).moved(at(-(iw + d) / 2, 0, ih))
    leg1 = cyl(d, ih, 0, -iw / 2, 0)
    leg2 = cyl(d, ih, 0, iw / 2, 0)
    c1 = bd.Solid.make_sphere(d / 2).moved(at(-iw / 2, 0, ih))
    c2 = bd.Solid.make_sphere(d / 2).moved(at(iw / 2, 0, ih))
    return [(one(fuse(top, leg1, leg2, c1, c2)), STEEL)]


@part("carriage_bolt", "螺絲", "方頸圓頭馬車螺栓（DIN 603）", [
    S("size", "規格", ["M5", "M6", "M8", "M10"], "M6"), N("L", "螺桿長", 30, 12, 150), THREAD,
], "DIN 603", "carriage bolt coach square neck 馬車螺絲 方頸螺栓 木工螺栓")
def _(size, L, thread):
    d = dia(size)
    hd = d * 2.2
    hh = d * 0.55
    dome = one(bd.Solid.make_sphere(hd * 0.62).moved(at(0, 0, hh - hd * 0.62)).intersect(box(hd * 2, hd * 2, hh * 2, 0, 0, 0)))
    neck_h = min(d * 0.85, L * 0.35)
    neck = box(d, d, neck_h + 0.4, 0, 0, -neck_h)
    shank = rod(d, PITCH[size], L - neck_h, thread, -L)
    return [(one(fuse(dome, neck, shank)), STEEL)]


@part("rod_end_bearing", "軸承", "魚眼桿端關節軸承（Heim Joint）", [
    S("bore", "球眼孔徑", ["5", "6", "8", "10"], "6"), N("L", "柄部長", 24, 12, 60),
], "ISO 12240", "rod end heim joint rose bearing 魚眼軸承 桿端關節 連桿球頭")
def _(bore, L):
    b = float(bore)
    od = b * 2.8
    w = b * 1.35
    zc = L + od * 0.46
    ring_h = cyl(od, w, dir=(0, 1, 0)).moved(at(0, -w / 2, zc))
    shank = fuse(cyl(b * 1.35, L, 0), hexa(b * 1.65, b * 0.8, L * 0.55))
    housing = one(fuse(ring_h, shank).cut(cyl(b * 1.75, w + 2, dir=(0, 1, 0)).moved(at(0, -(w + 2) / 2, zc)), cyl(b * 0.82, L * 0.55, -1)))
    ball = one(one(bd.Solid.make_sphere(b * 0.88).moved(at(0, 0, zc)).intersect(box(od * 2, w * 1.25, od * 2, 0, 0, zc - od))).cut(cyl(b, w * 2, dir=(0, 1, 0)).moved(at(0, -w, zc))))
    return [(housing, STEEL), (ball, BRASS)]


@part("solenoid_push", "馬達・致動", "推拉式電磁鐵（佔位模型）", [
    S("spec", "規格", ["小型 20×13×16", "中型 30×16×20", "大型 45×26×30"], "中型 30×16×20"),
], "", "push pull solenoid actuator 電磁鐵 電磁閥 推拉致動器")
def _(spec):
    L, W, H = (20, 13, 16) if "20" in spec else ((30, 16, 20) if "30" in spec else (45, 26, 30))
    frame = box(L, W, H).cut(box(L * 0.72, W + 2, H - 3.6, 0, 0, 1.8), cyl(3.0, 4, -1, -L * 0.25, 0), cyl(3.0, 4, -1, L * 0.25, 0))
    coil = cyl(min(W, H) * 0.78, L * 0.68, dir=(1, 0, 0)).moved(at(-L * 0.34, 0, H / 2))
    plunger = fuse(
        cyl(min(W, H) * 0.32, L + 16, dir=(1, 0, 0)).moved(at(-L / 2 - 4, 0, H / 2)),
        cyl(min(W, H) * 0.52, 3.0, dir=(1, 0, 0)).moved(at(L / 2 + 9, 0, H / 2)),
    )
    return [(one(frame), STEEL), (one(coil), COPPER), (one(plunger), ALU)]


@part("linear_actuator", "馬達・致動", "微型電動推桿致動器（雙耳）", [
    N("body", "筒身長", 85, 50, 220), N("ext", "伸出行程", 30, 5, 150),
], "", "electric linear actuator 電動推桿 線性致動器 升降桿")
def _(body, ext):
    tube_b = fuse(rbox(20, 20, body, 3.0, 8), box(18, 32, 32, 0, 12, 10))
    ear_b = fuse(box(8, 14, 10, 0, 0, 0), cyl(14, 8, dir=(1, 0, 0)).moved(at(-4, 0, 4))).cut(cyl(6.0, 12, dir=(1, 0, 0)).moved(at(-6, 0, 4)))
    rod_t = fuse(cyl(12, ext + 12, 8 + body - 6), box(8, 14, 12, 0, 0, 8 + body + ext)).cut(cyl(6.0, 12, dir=(1, 0, 0)).moved(at(-6, 0, 8 + body + ext + 6)))
    return [(one(fuse(tube_b, ear_b)), DARK), (one(rod_t), ALU)]


@part("din_psu", "電子", "DIN 導軌式開關電源（MDR 佔位）", [
    S("w", "模組寬度", ["22.5mm (20W)", "40mm (60W)", "55mm (100W)"], "40mm (60W)"),
], "DIN TH35", "din rail power supply meanwell mdr 軌道電源 明緯電源")
def _(w):
    W = float(w.split("mm")[0])
    body = box(W, 100, 90).cut(
        box(W + 2, 35.8, 6.5, 0, -48, 42),
        box(W - 4, 14, 12, 0, 44, 78),
        box(W - 4, 14, 12, 0, 44, 2),
    )
    return [(one(body), "#2f6fdb")]


@part("sma_jack", "電子", "SMA／BNC 射頻天線穿牆座", [
    S("kind", "接頭規格", ["SMA (Ø6.35 穿牆)", "BNC (Ø9.6 穿牆)"], "SMA (Ø6.35 穿牆)"),
], "", "sma bnc rf antenna bulkhead connector 天線座 射頻接頭")
def _(kind):
    d = 6.35 if "SMA" in kind else 9.6
    nut_s = 8.0 if "SMA" in kind else 13.0
    L = 16.0 if "SMA" in kind else 22.0
    base = fuse(box(10, 10, 2.0, 0, 0, 0), cyl(d, L, 2.0))
    nut = hexa(nut_s, 2.4, 5.5).cut(cyl(d - 0.2, 3, 5.2))
    pin = cyl(1.3, L + 5, -2.0)
    return [(one(base.cut(cyl(d * 0.62, 6, L - 3))), BRASS), (one(nut), BRASS), (one(pin), COPPER)]


@part("reuleaux_cam", "齒輪", "勒洛三角形等寬凸輪（方孔間歇輪）", [
    N("w", "等寬直徑", 40, 16, 140), N("h", "厚度", 8, 2, 35), N("bore", "中心軸孔", 6, 0, 40),
], "", "reuleaux triangle constant width cam 勒洛三角形 等寬凸輪 間歇凸輪")
def _(w, h, bore):
    # 以正三角形三頂點為圓心、邊長 w 為半徑的三個圓柱取交集，即為精確勒洛等寬三角形！
    r_v = w / math.sqrt(3)
    vs = [(r_v * math.cos(math.radians(90 + 120 * i)), r_v * math.sin(math.radians(90 + 120 * i))) for i in range(3)]
    c0 = cyl(w * 2, h, 0, *vs[0])
    c1 = cyl(w * 2, h, 0, *vs[1])
    c2 = cyl(w * 2, h, 0, *vs[2])
    s = one(one(c0.intersect(c1)).intersect(c2))
    if bore > 0.1:
        if bore >= w * 0.55:
            raise PartError("中心軸孔過大")
        s = one(s.cut(cyl(bore, h + 2, -1)))
    return [(s, ORANGE)]
