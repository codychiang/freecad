"""範例目錄：每個類別一個模組，以 R() 登記（設計函式 × 規格）。

編號 = 類別起始號 + 登記順序，新增項目請加在該類別最後，編號才不會變動。
"""
import math  # noqa: F401
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parents[2])]
from easycad.expr import evaluate  # noqa: E402
from make_more import (  # noqa: E402,F401
    BLUE, DARK, GREEN, GREY, ORANGE, RED, TEAL, WHITE, X90, XN90, Y90, YELLOW, YN90, D, slide, swing, turn)

PURPLE, WOOD, PINK, BROWN = "#7a5cc7", "#c79a5b", "#e58fb1", "#7a4e2d"
CATS = {"收納整理": 100, "居家桌面": 200, "工具治具": 300, "電子創客": 400, "機械零件": 500, "齒輪機構": 600, "可動玩具": 700, "教學模型": 800, "建築造型": 900, "節慶裝飾": 1000, "列印機配件": 1100}
REG = []


def R(cat, name, desc, fn, params=None, **opts):
    n = CATS[cat] + 1 + sum(r[1] == cat for r in REG)
    REG.append((n, cat, name, desc, fn, params or {}, opts))


class E(D):
    """範例用的進一步簡寫。"""

    def fuse(s, n, *i, **k):
        """聯集；只有一個來源時直接改名沿用"""
        if len(i) > 1: return super().fuse(n, *i, **k)
        s.d["nodes"][int(i[0][1:]) - 1].update({"name": n, **k})
        return i[0]

    def rbox(s, n, l, w, h, r, pos=(0, 0, 0), rot=(0, 0, 0), **k): return s.fil(n, s.box(n + "毛坯", l, w, h, pos, rot), r, **k)
    def poly(s, n, sides, d, h, pos=(0, 0, 0), rot=(0, 0, 0), **k): return s.add("prism", n, {"n": sides, "d": d, "h": h}, pos=list(pos), rot=list(rot), **k)
    def pie(s, n, d, h, a, pos=(0, 0, 0), rot=(0, 0, 0), **k): return s.add("cylinder", n, {"d": d, "h": h, "angle": a}, pos=list(pos), rot=list(rot), **k)
    def wedge(s, n, l, t, w, h, pos=(0, 0, 0), rot=(0, 0, 0), **k): return s.add("wedge", n, {"l": l, "t": t, "w": w, "h": h}, pos=list(pos), rot=list(rot), **k)
    def torus(s, n, d1, d2, pos=(0, 0, 0), rot=(0, 0, 0), **k): return s.add("torus", n, {"d1": d1, "d2": d2}, pos=list(pos), rot=list(rot), **k)
    def txt(s, n, t, size, h, pos, rot=(0, 0, 0), font="Microsoft JhengHei", **k): return s.add("text", n, {"text": t, "size": size, "h": h, "font": font}, pos=list(pos), rot=list(rot), **k)
    def bolts4(s, n, d, h, kx, ky, pos=(0, 0, 0)):
        """四角孔位（kx × ky 孔距）"""
        x, y, z = pos
        return s.lin(n, s.cyl(n + "單孔", d, h, [x, y, z]), (2, kx), (2, ky), center=True)


    def prof(s, n, pts, h, pos=(0, 0, 0), rot=(0, 0, 0), holes=(), taper=0, **k):
        """任意多邊形輪廓擠出；holes 為 [(x, y, 直徑)]"""
        return s.add("extrude", n, {"op": "new", "height": h, "taper": taper}, [s.sketch(n, pts, holes)], pos=list(pos), rot=list(rot), **k)

    def rev(s, n, pts, pos=(0, 0, 0), rot=(0, 0, 0), angle=360, **k):
        """輪廓 (半徑, 高度) 繞 Z 軸旋轉"""
        return s.add("revolve", n, {"op": "new", "axis": "y", "angle": angle}, [s.sketch(n, pts, plane="XZ")], pos=list(pos), rot=list(rot), **k)

    def loft(s, n, secs, ruled=True, pos=(0, 0, 0), rot=(0, 0, 0), **k):
        """各高度的輪廓 [(點列, z)] 放樣"""
        return s.add("loft", n, {"ruled": ruled}, [s.sketch(f"{n}截面 {i + 1}", q, z=z) for i, (q, z) in enumerate(secs)], pos=list(pos), rot=list(rot), **k)

    def sketch(s, n, pts, holes=(), z=0, plane="XY"):
        P = {f"p{i}": [round(float(c), 4) for c in q] for i, q in enumerate(pts)}
        m = len(P)
        E = [{"id": f"e{i}", "type": "line", "p": [f"p{i}", f"p{(i + 1) % m}"]} for i in range(m)]
        for i, (x, y, dia) in enumerate(holes):
            P[f"c{i}"] = [x, y]
            E.append({"id": f"h{i}", "type": "circle", "p": [f"c{i}"], "r": dia / 2})
        return s.add("sketch", n + "輪廓", {"plane": plane, "offset": z}, sk={"points": P, "entities": E, "constraints": []})

    def last(s, **k):
        """補上最後一個節點的屬性（顏色、運動、擺放）"""
        s.d["nodes"][-1].update(k)
        return s.d["nodes"][-1]["id"]


def circ(r, n=48, cx=0, cy=0, a0=0): return [(cx + r * math.cos(math.tau * i / n + a0), cy + r * math.sin(math.tau * i / n + a0)) for i in range(n)]
def rect(l, w, cx=0, cy=0): return [(cx - l / 2, cy - w / 2), (cx + l / 2, cy - w / 2), (cx + l / 2, cy + w / 2), (cx - l / 2, cy + w / 2)]


class Mech:
    """平面機構：在 (u, v) 平面定義各點隨主動件轉動的位置，零件層高為 w。

    up=True 時機構直立（u=X、v=Z、w=-Y），否則平放（u=X、v=Y、w=Z）。逆時針為正。
    """

    def __init__(s, d, up=True, turns=1): s.d, s.up, s.turns, s.lets, s.env = d, up, turns, [], {"t": 0.0, "q": 0.0}

    def let(s, n, x):
        s.lets.append(f"{n}={x}")
        s.env[n] = evaluate(x, s.env)
        return n

    def pt(s, n, x, y): s.let(n + "x", str(x)); s.let(n + "y", str(y)); return n
    def crank(s, n, o, r, ph=0, k=1):
        s.let(n + "q", f"{ph}+({k})*q")
        return s.pt(n, f"{o[0]}+{r}*cos({n}q)", f"{o[1]}+{r}*sin({n}q)")

    def on(s, n, a, r, ang, off=0):
        """固定在某桿上的點：從 a 沿角度變數 ang + off 走 r"""
        return s.pt(n, f"{a}x+{r}*cos({ang}+{off})", f"{a}y+{r}*sin({ang}+{off})")

    def dyad(s, n, a, la, b, lb, side=1):
        """a、b 兩點以 la、lb 兩桿相接的關節；side=1 在 a→b 左側"""
        D = s.let(n + "d", f"sqrt(({b}x-{a}x)^2+({b}y-{a}y)^2)")
        k = s.let(n + "k", f"({la}^2-{lb}^2+{D}^2)/(2*{D})")
        h = s.let(n + "h", f"{side}*sqrt({la}^2-{k}^2)")
        return s.pt(n, f"{a}x+({k}*({b}x-{a}x)-{h}*({b}y-{a}y))/{D}", f"{a}y+({k}*({b}y-{a}y)+{h}*({b}x-{a}x))/{D}")

    def sl(s, n, a, L, x=None, y=None, side=1):
        """a 以長 L 的連桿推動、被限制在 x=常數 或 y=常數 直線上的點"""
        return s.pt(n, f"{a}x+{side}*sqrt({L}^2-({y}-{a}y)^2)", y) if x is None else s.pt(n, x, f"{a}y+{side}*sqrt({L}^2-({x}-{a}x)^2)")

    def at(s, p): return (s.env[p + "x"], s.env[p + "y"]) if isinstance(p, str) else p
    def ang(s, a, b): (x, y), (u, v) = s.at(a), s.at(b); return math.degrees(math.atan2(v - y, u - x))
    def W(s, u, v, w=0): return [u, -w if not isinstance(w, str) else f"-({w})", v] if s.up else [u, v, w]
    def R(s, a=0): return [90, 0, a] if s.up else [0, 0, a]

    def _mv(s, c, x, y, a):
        X = {"x": x, "y": "0", "z": y, "a": f"-({a})"} if s.up else {"x": x, "y": y, "z": "0", "a": a}
        o = s.W(*c)
        return {"kind": "path", "axis": "y" if s.up else "z", "cx": o[0], "cy": o[1], "cz": o[2], "let": "; ".join(s.lets), **X, "turns": s.turns}

    def mv(s, a, b=None):
        """跟著 a 平移；給 b 時同時沿 a→b 轉向"""
        return s._mv(s.at(a), a + "x", a + "y", f"atan2({b}y-{a}y, {b}x-{a}x)" if b else "0")

    def rot(s, o, ang): return s._mv(s.at(o), "0", "0", str(ang))
    def turn(s, o=(0, 0), k=1): c = s.W(*s.at(o)); return turn("y" if s.up else "z", (f"-({k})" if isinstance(k, str) else -k) if s.up else k, c)

    def fin(s, color, motion=None, **k):
        """把最後一個節點由機構平面立起來，並上色、加運動"""
        n = s.d.d["nodes"][-1]
        assert n["rot"] == [0, 0, 0] and n["pos"] == [0, 0, 0], n["name"]
        return s.d.last(rot=s.R(), **P(color), **({"motion": motion} if motion else {}), **k)

    def bar(s, n, a, b, w, h, z, color, hole=4.4, motion=None, add=(), sub=(), ends=None):
        """兩端圓頭的連桿；add／sub 為要合併／切除的其他節點"""
        A, B = s.at(a), s.at(b)
        L, t = math.dist(A, B), s.ang(a, b)
        d = s.d
        e = ends or (w, w)
        q = d.fuse(n + "外形", d.box(n + "桿", round(L, 4), min(w, *e), h, [round((A[0] + B[0]) / 2, 4), round((A[1] + B[1]) / 2, 4), z], [0, 0, round(t, 4)]), *[d.cyl(f"{n}端 {i + 1}", r, h, [round(c, 4) for c in p] + [z]) for i, (p, r) in enumerate(((A, e[0]), (B, e[1])))], *add)
        hs = hole if isinstance(hole, (tuple, list)) else (hole, hole)
        d.cut(n, q, *[d.cyl(f"{n}孔 {i + 1}", r, h + 60, [round(c, 4) for c in p] + [z - 30]) for i, (p, r) in enumerate(zip((A, B), hs)) if r], *sub) if any(hs) or sub else d.last(name=n)
        if motion is None: motion = s.mv(a, b) if isinstance(a, str) and isinstance(b, str) else None
        return s.fin(color, motion or None)

    def pin(s, n, a, dia, z0, z1, color=DARK, motion=None, head=0):
        """穿過各層的插銷；head 為頭部直徑（位於高層側）"""
        x, y = (round(c, 4) for c in s.at(a))
        d = s.d
        d.fuse(n, d.cyl(n + "桿", dia, z1 - z0, [x, y, z0]), d.cyl(n + "頭", head, 2, [x, y, z1 - .01])) if head else d.cyl(n, dia, z1 - z0, s.W(x, y, z0), s.R())
        if not head: return d.last(**P(color), **({"motion": motion or s.mv(a)} if motion is not False and isinstance(a, str) else {}))
        return s.fin(color, (motion or s.mv(a)) if motion is not False and isinstance(a, str) else None)


def P(color, material="pla", **k): return {"color": color, "material": material, **k}


def width(t, size):
    """文字寬度估計（mm），用來決定牌面長度。"""
    return size * sum(1.36 if ord(c) > 255 else .92 if c.isupper() or c in "@%&" else .45 if c in " .:-!ilI1" else .8 for c in t)
