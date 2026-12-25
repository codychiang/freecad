"""2D 草圖：約束求解器與輪廓建立。

幾何格式：
  points:      {id: [x, y]}
  entities:    [{id, type: line|circle|arc, p:[點...], r, aux}]
               line p=[起,終]；circle p=[圓心] + r；arc p=[圓心,起,終]（逆時針）
  constraints: [{id, type, refs:[...], value}]
"""
import math

import numpy as np

from .expr import ExprError, evaluate


def _build_residuals(sk, env):
    """將約束轉成殘差函式清單 [(所屬約束id, 變數索引, 函式)]。"""
    pts, ents = sk["points"], {e["id"]: e for e in sk["entities"]}
    index, x0 = {}, []
    for pid, (x, y) in pts.items():
        index[pid] = len(x0)
        x0 += [float(x), float(y)]
    for e in ents.values():
        if e["type"] == "circle":
            index["r:" + e["id"]] = len(x0)
            x0.append(float(e["r"]))
    res = []

    def P(pid):
        i = index[pid]
        return [i, i + 1]

    def add(cid, idx, fn):
        res.append((cid, idx, fn))

    def line(eid):
        a, b = ents[eid]["p"]
        return P(a) + P(b)

    def dist(v, i=0):
        return math.hypot(v[i + 2] - v[i], v[i + 3] - v[i + 1])

    def radius_vars(eid):
        """回傳 (變數索引, 由變數算半徑的函式)。"""
        e = ents[eid]
        if e["type"] == "circle":
            return [index["r:" + eid]], lambda v: v[0]
        c, a, _ = e["p"]
        return P(c) + P(a), lambda v: math.hypot(v[2] - v[0], v[3] - v[1])

    for e in ents.values():  # 圓弧：起終點與圓心等距
        if e["type"] == "arc":
            c, a, b = e["p"]
            add(None, P(c) + P(a) + P(b),
                lambda v: math.hypot(v[2] - v[0], v[3] - v[1]) - math.hypot(v[4] - v[0], v[5] - v[1]))

    for c in sk.get("constraints", []):
        t, r, cid = c["type"], c["refs"], c["id"]
        try:
            val = evaluate(c["value"], env) if c.get("value") is not None else None
            if t == "coincident":
                idx = P(r[0]) + P(r[1])
                add(cid, idx, lambda v: v[0] - v[2])
                add(cid, idx, lambda v: v[1] - v[3])
            elif t == "horizontal":
                add(cid, line(r[0]), lambda v: v[1] - v[3])
            elif t == "vertical":
                add(cid, line(r[0]), lambda v: v[0] - v[2])
            elif t == "fix":
                x, y = c["at"]
                add(cid, P(r[0]), lambda v, x=x: v[0] - x)
                add(cid, P(r[0]), lambda v, y=y: v[1] - y)
            elif t == "length":
                add(cid, line(r[0]), lambda v, d=val: dist(v) - d)
            elif t == "distance":
                add(cid, P(r[0]) + P(r[1]), lambda v, d=val: dist(v) - d)
            elif t in ("dx", "dy"):
                k = 0 if t == "dx" else 1
                add(cid, P(r[0]) + P(r[1]), lambda v, d=val, k=k: v[2 + k] - v[k] - d)
            elif t == "radius":
                idx, f = radius_vars(r[0])
                add(cid, idx, lambda v, d=val, f=f: f(v) - d)
            elif t == "diameter":
                idx, f = radius_vars(r[0])
                add(cid, idx, lambda v, d=val, f=f: 2 * f(v) - d)
            elif t in ("parallel", "perpendicular", "equal", "angle"):
                if t == "equal" and ents[r[0]]["type"] != "line":
                    i1, f1 = radius_vars(r[0])
                    i2, f2 = radius_vars(r[1])
                    n = len(i1)
                    add(cid, i1 + i2, lambda v, f1=f1, f2=f2, n=n: f1(v[:n]) - f2(v[n:]))
                    continue
                idx = line(r[0]) + line(r[1])

                def rel(v, t=t, d=val):
                    ax, ay, bx, by = v[2] - v[0], v[3] - v[1], v[6] - v[4], v[7] - v[5]
                    la, lb = math.hypot(ax, ay) or 1e-9, math.hypot(bx, by) or 1e-9
                    if t == "equal":
                        return la - lb
                    s = math.sqrt(la * lb)
                    cross, dot = (ax * by - ay * bx) / (la * lb), (ax * bx + ay * by) / (la * lb)
                    if t == "parallel":
                        return cross * s
                    if t == "perpendicular":
                        return dot * s
                    # 兩線夾角不分方向
                    return s * (math.atan2(abs(cross), abs(dot) if d <= 90 else -abs(dot)) - math.radians(d))
                add(cid, idx, rel)
            elif t == "point_on":  # refs: 點, 線/圓/弧
                e = ents[r[1]]
                if e["type"] == "line":
                    def on_line(v):
                        dx, dy = v[4] - v[2], v[5] - v[3]
                        return ((v[0] - v[2]) * dy - (v[1] - v[3]) * dx) / (math.hypot(dx, dy) or 1e-9)
                    add(cid, P(r[0]) + line(r[1]), on_line)
                else:
                    idx, f = radius_vars(r[1])
                    add(cid, P(r[0]) + P(e["p"][0]) + idx,
                        lambda v, f=f: math.hypot(v[0] - v[2], v[1] - v[3]) - f(v[4:]))
            elif t == "midpoint":  # refs: 點, 線
                idx = P(r[0]) + line(r[1])
                add(cid, idx, lambda v: v[0] - (v[2] + v[4]) / 2)
                add(cid, idx, lambda v: v[1] - (v[3] + v[5]) / 2)
            elif t == "concentric":
                idx = P(ents[r[0]]["p"][0]) + P(ents[r[1]]["p"][0])
                add(cid, idx, lambda v: v[0] - v[2])
                add(cid, idx, lambda v: v[1] - v[3])
            elif t in ("pldist", "lldist"):  # 點到線、平行線間距
                p0 = r[0] if t == "pldist" else ents[r[0]]["p"][0]

                def pl(v, d=val):
                    dx, dy = v[4] - v[2], v[5] - v[3]
                    return abs((v[0] - v[2]) * dy - (v[1] - v[3]) * dx) / (math.hypot(dx, dy) or 1e-9) - d
                add(cid, P(p0) + line(r[1]), pl)
            elif t == "tangent":
                a, b = ents[r[0]], ents[r[1]]
                if a["type"] != "line":
                    a, b = b, a
                ends = lambda e: e["p"] if e["type"] == "line" else e["p"][1:]
                shared = set(ends(a)) & set(ends(b))
                if shared and b["type"] == "arc":  # 共用端點：以半徑方向判定，避免退化
                    q = P(shared.pop())
                    if a["type"] == "line":
                        add(cid, line(a["id"]) + q + P(b["p"][0]), lambda v: (
                            (v[2] - v[0]) * (v[4] - v[6]) + (v[3] - v[1]) * (v[5] - v[7])) / (math.hypot(v[2] - v[0], v[3] - v[1]) or 1e-9))
                    else:
                        add(cid, P(a["p"][0]) + q + P(b["p"][0]), lambda v: (
                            (v[2] - v[0]) * (v[3] - v[5]) - (v[3] - v[1]) * (v[2] - v[4])) / (math.hypot(v[2] - v[0], v[3] - v[1]) or 1e-9))
                    continue
                idx, f = radius_vars(b["id"])
                if a["type"] == "line":
                    def tan_line(v, f=f):
                        dx, dy = v[2] - v[0], v[3] - v[1]
                        d = ((v[4] - v[0]) * dy - (v[5] - v[1]) * dx) / (math.hypot(dx, dy) or 1e-9)
                        return abs(d) - f(v[6:])
                    add(cid, line(a["id"]) + P(b["p"][0]) + idx, tan_line)
                else:
                    ia, fa = radius_vars(a["id"])
                    n = len(ia)
                    pa, pb = [x0[i] for i in P(a["p"][0])], [x0[i] for i in P(b["p"][0])]
                    ra, rb = fa([x0[i] for i in ia]), f([x0[i] for i in idx])
                    d0 = math.hypot(pa[0] - pb[0], pa[1] - pb[1])
                    inner = abs(d0 - abs(ra - rb)) < abs(d0 - ra - rb)

                    def tan_circ(v, f=f, fa=fa, n=n, inner=inner):
                        d = math.hypot(v[0] - v[2], v[1] - v[3])
                        a_, b_ = fa(v[4:4 + n]), f(v[4 + n:])
                        return d - (abs(a_ - b_) if inner else a_ + b_)
                    add(cid, P(a["p"][0]) + P(b["p"][0]) + ia + idx, tan_circ)
            else:
                raise ExprError(f"未知約束：{t}")
        except (KeyError, IndexError):
            continue  # 參照的幾何已刪除
    return index, np.array(x0, float), res


def _jacobian(x, res):
    J = np.zeros((len(res), len(x)))
    for row, (_, idx, fn) in enumerate(res):
        v = [x[i] for i in idx]
        for k, i in enumerate(idx):
            h = 1e-6 * max(1.0, abs(v[k]))
            old = v[k]
            v[k] = old + h
            hi = fn(v)
            v[k] = old - h
            lo = fn(v)
            v[k] = old
            J[row, i] += (hi - lo) / (2 * h)
    return J


def solve(sk, env, drag=None, max_iter=60):
    """最小移動量求解。drag=(點id, x, y) 時盡量讓該點跟隨滑鼠。

    回傳 {points, radii, dof, ok, conflicts}
    """
    index, x, res = _build_residuals(sk, env)
    if drag and drag[0] in index:
        i = index[drag[0]]
        x[i], x[i + 1] = drag[1], drag[2]

    def F(z):
        return np.array([fn([z[i] for i in idx]) for _, idx, fn in res]) if res else np.zeros(0)

    f = F(x)
    # 拖曳時先提高該點權重（移動其他點來滿足約束）
    w = np.ones(len(x))
    if drag and drag[0] in index:
        w[index[drag[0]]:index[drag[0]] + 2] = 0.05
    for _ in range(max_iter):
        if not len(f) or np.abs(f).max() < 1e-9:
            break
        J = _jacobian(x, res)
        step = w * np.linalg.lstsq(J * w, -f, rcond=1e-9)[0]
        n0, scale = np.linalg.norm(f), 1.0
        while scale > 1e-3:
            nx = x + scale * step
            nf = F(nx)
            if np.linalg.norm(nf) < n0:
                break
            scale /= 2
        else:
            break
        x, f = nx, nf
    bad = {res[i][0] for i in range(len(res)) if abs(f[i]) > 1e-5} - {None}
    ok = not len(f) or bool(np.abs(f).max() < 1e-5)
    rank = np.linalg.matrix_rank(_jacobian(x, res), tol=1e-6) if res else 0
    return {
        "points": {p: [float(x[i]), float(x[i + 1])] for p, i in index.items() if not p.startswith("r:")},
        "radii": {p[2:]: float(x[i]) for p, i in index.items() if p.startswith("r:")},
        "dof": int(len(x) - rank), "ok": ok, "conflicts": sorted(bad),
        "redundant": bool(res) and int(rank) < len(res),
    }


def solved_geometry(sk, env):
    """求解後回傳純幾何清單（不含輔助線）。"""
    r = solve(sk, env)
    if not r["ok"]:
        raise ValueError("草圖約束互相衝突，無法求解")
    pts, out = r["points"], []
    for e in sk["entities"]:
        if e.get("aux"):
            continue
        p = [pts[i] for i in e["p"]]
        if e["type"] == "circle":
            out.append(("circle", p[0], r["radii"][e["id"]]))
        else:
            out.append((e["type"], *p))
    return out


def make_edges(geo, tol=1e-6):
    import build123d as bd
    edges = []
    for g in geo:
        if g[0] == "line":
            if math.dist(g[1], g[2]) > tol:
                edges.append(bd.Edge.make_line((*g[1], 0), (*g[2], 0)))
        elif g[0] == "circle":
            if g[2] <= tol:
                raise ValueError("圓的半徑必須大於 0")
            edges.append(bd.Edge.make_circle(g[2], bd.Plane((*g[1], 0))))
        else:
            c, a, b = g[1:]
            r = math.dist(c, a)
            t0 = math.atan2(a[1] - c[1], a[0] - c[0])
            t1 = math.atan2(b[1] - c[1], b[0] - c[0])
            while t1 <= t0 + 1e-9:
                t1 += 2 * math.pi
            tm = (t0 + t1) / 2
            mid = (c[0] + r * math.cos(tm), c[1] + r * math.sin(tm), 0)
            edges.append(bd.Edge.make_three_point_arc((*a, 0), mid, (*b, 0)))
    return edges


def make_wires(geo):
    import build123d as bd
    edges = make_edges(geo)
    if not edges:
        raise ValueError("草圖是空的")
    return list(bd.Wire.combine(edges, 1e-4))


def make_faces(geo):
    """封閉輪廓轉成面；內部輪廓自動成為孔。"""
    import build123d as bd
    wires = [w for w in make_wires(geo) if w.is_closed]
    if not wires:
        raise ValueError("草圖沒有封閉輪廓")
    faces = sorted((bd.Face(w) for w in wires), key=lambda f: -f.area)
    n = len(faces)
    parent, depth = [-1] * n, [0] * n
    for i in range(n):
        probe = faces[i].outer_wire().edges()[0] @ 0.37
        for j in range(i - 1, -1, -1):  # 由小到大找最近的外層
            if faces[j].is_inside(probe):
                parent[i], depth[i] = j, depth[j] + 1
                break
    out = []
    for i in range(n):
        if depth[i] % 2 == 0:
            holes = [faces[k].outer_wire() for k in range(n) if parent[k] == i]
            f = bd.Face(faces[i].outer_wire(), holes) if holes else faces[i]
            out.append(-f if f.normal_at().Z < 0 else f)
    if len(out) > 1:  # 重疊輪廓合併
        merged = out[0].fuse(*out[1:])
        out = list(merged.faces()) if hasattr(merged, "faces") else [f for s in merged for f in s.faces()]
    return out
