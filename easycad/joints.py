"""接合：檢查零件有沒有裝好、一鍵修正、點兩下接合，以及接合後跟著動。

所有函式都不存檔。check 每比對一對零件就放開一次 LOCK，編輯時不會被背景檢查卡住。
"""
import json
import math
import time

import numpy as np

from . import assembly, automate, library, meshio
from .automate import Planner, _world, center, features, mesh_angle, r4
from .engine import LOCK, LRU, FeatureError, describe_edge, describe_face, match_ref

JOB = [0]  # 有新的檢查時，讓進行中的檢查提早結束
NEAR = 3.0  # 幾 mm 內算「差一點」
TOUCH, FIT = .03, .5
THREAD = {"螺絲", "螺帽"}
_VOL, _DIST, _BOX, _FRAME = LRU(4000), LRU(4000), LRU(3000), LRU(500)


class Item:
    """一個獨立零件：root 為頂層物件，leaf 為來源節點"""

    def __init__(self, ev, root, leaf, k, part):
        h, s, loc, _, _ = part
        self.root, self.leaf, self.k, self.h, self.local = root, leaf, k, h, s
        self.shape, self.M, self.name = s.moved(loc), assembly.mat(loc), ev.nodes[leaf].get("name", leaf)
        self.one = root, leaf  # 多色零件的各色塊屬於同一件
        src = ev.nodes[assembly.source(ev, leaf)]
        self.src, self.pid = src, (src.get("p") or {}).get("part") if src["type"] == "part" else None
        self.std, self.cat = assembly.info(ev, leaf)["std"], library.PARTS.get(self.pid, {}).get("cat")
        key = (h, self.M.round(4).tobytes())
        if not (b := _BOX.hit(key)):
            q = self.shape.bounding_box()
            _BOX.put(key, b := (np.array([*q.min]), np.array([*q.max]), s.volume))
        self.lo, self.hi, self.vol = b
        self._f = None

    @property
    def feat(self):
        if self._f is None:
            self._f = _world(features(self.h, self.local), self.M)
        return self._f


def items(P):
    out = []
    for n in P.roots():
        for k, (leaf, q) in enumerate(zip(assembly.leaves(P.ev, n["id"]), P.ev.parts(n["id"]))):
            if q[1].solids():
                out.append(Item(P.ev, n["id"], leaf, k, q))
    return out


def _key(a, b):
    return a.h, b.h, (np.linalg.inv(a.M) @ b.M).round(4).tobytes()


def _volume(x, y):
    r = x.intersect(y) or []
    return sum(q.volume for q in r) if isinstance(r, (list, tuple)) else r.volume


def volume(a, b):
    if (np.minimum(a.hi, b.hi) - np.maximum(a.lo, b.lo) < .01).any():
        return 0.0
    k = _key(a, b)
    if (v := _VOL.hit(k)) is None:
        _VOL.put(k, v := _volume(a.shape, b.shape))
    return v


def distance(a, b):
    k = _key(a, b)
    if (v := _DIST.hit(k)) is None:
        simple = len(a.local.faces()) * len(b.local.faces()) < 1500  # 齒輪等複雜形狀的精確距離可能要十幾秒，改用網格估算
        _DIST.put(k, v := a.shape.distance_to(b.shape) if simple else min(_gap(a, b), _gap(b, a)))
    return v


def _gap(a, b, r=FIT + .3):
    """a 的網格頂點到 b 表面的最短距離；超過 r 就不細算"""
    (v, _), (w, t) = assembly.tri_mesh(a.h, a.local), assembly.tri_mesh(b.h, b.local)
    v, w = v @ a.M[:3, :3].T + a.M[:3, 3], w @ b.M[:3, :3].T + b.M[:3, 3]
    v = v[((v > b.lo - r) & (v < b.hi + r)).all(1)]
    T = w[t]
    T = T[((T.max(1) > a.lo - r) & (T.min(1) < a.hi + r)).all(1)]
    if not len(v) or not len(T):
        return 1e9
    lo, hi, best = T.min(1), T.max(1), 1e9
    for i in range(0, len(v), 64):
        p = v[i:i + 64]
        lim = min(best, r)
        near = ((p[:, None] > lo - lim) & (p[:, None] < hi + lim)).all(2)
        i0, i1 = np.nonzero(near)
        if len(i0):
            best = min(best, float(_point_tri(p[i0], T[i1]).min()))
    return best


def _point_tri(p, T):
    """點到三角形的距離（成對）"""
    a, e0, e1 = T[:, 0], T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]
    n = np.cross(e0, e1)
    nn = np.maximum((n * n).sum(1), 1e-18)
    w = p - a
    v = (np.cross(w, e1) * n).sum(1) / nn
    u = (np.cross(e0, w) * n).sum(1) / nn
    flat = np.where((v >= 0) & (u >= 0) & (u + v <= 1), np.abs((w * n).sum(1)) / np.sqrt(nn), np.inf)
    for k in range(3):
        q, d = T[:, k], T[:, (k + 1) % 3] - T[:, k]
        s = np.clip(((p - q) * d).sum(1) / np.maximum((d * d).sum(1), 1e-18), 0, 1)
        flat = np.minimum(flat, np.linalg.norm(p - q - s[:, None] * d, axis=1))
    return flat


def shifted(s, v):
    import build123d as bd
    return s.moved(bd.Location(tuple(float(q) for q in v)))


def coax(a, b):
    """同軸且互相套入的一對圓柱：(孔, 軸, 直徑間隙, 插入長度, 需要長度, 位置, a 是否為軸)"""
    best = None
    for x in a.feat[0]:
        for y in b.feat[0]:
            if x["out"] == y["out"] or abs(x["d"] @ y["d"]) < .9998:
                continue
            hole, rod = (y, x) if x["out"] else (x, y)
            c, d = 2 * (hole["r"] - rod["r"]), hole["d"]
            w = rod["p"] - hole["p"]
            if not -3 < c <= 1.2 or np.linalg.norm(w - d * (w @ d)) > max(c, 0) / 2 + .06:
                continue
            h, r = sorted(((hole[k] - hole["p"]) @ d for k in "ab")), sorted(((rod[k] - hole["p"]) @ d for k in "ab"))
            lo, hi = max(h[0], r[0]), min(h[1], r[1])
            if hi - lo < .05:
                continue
            q = (hole, rod, c, hi - lo, min(h[1] - h[0], r[1] - r[0]), hole["p"] + d * (lo + hi) / 2, rod is x)
            if best is None or (abs(c), -q[3]) < (abs(best[2]), -best[3]):
                best = q
    return best


def faces(a, b, r):
    """最靠近的一對面對面平面：(把 a 移過去的向量, 位置)"""
    best = None
    for x in a.feat[1]:
        for y in b.feat[1]:
            if x["n"] @ y["n"] > -.9998:
                continue
            s, k = float((y["c"] - x["c"]) @ y["n"]), int(np.argmax(np.abs(y["n"])))
            lo, hi = np.maximum(x["lo"], y["lo"]), np.minimum(x["hi"], y["hi"])
            # x 在 y 的外側時 s 為負（往 y 靠近）；正值代表已經穿進去
            if -r <= s <= TOUCH and (np.delete(hi - lo, k) > .2).all() and (best is None or abs(s) < best[0] - 1e-6):
                best = (abs(s), y["n"] * s, (lo + hi) / 2)
    return best and best[1:]


def seat(a, b, d):
    """沿軸向 d 移動 a，讓它插到底；碰不到底面時把端面切齊。回傳向量或 None"""
    c0 = coax(a, b)

    def depth(s):
        ends = lambda q, o: sorted((q[k] - c0[0]["p"]) @ d + o for k in "ab")
        rod_is_a = c0[6]
        h, r = ends(c0[0], 0 if rod_is_a else s), ends(c0[1], s if rod_is_a else 0)
        return min(h[1], r[1]) - max(h[0], r[0]), min(h[1] - h[0], r[1] - r[0])
    if not c0:
        return None
    touch, flush = [], []
    for x in a.feat[1]:
        for y in b.feat[1]:
            t = x["n"] @ y["n"]
            if abs(t) < .9998 or abs(y["n"] @ d) < .9998:
                continue
            s = float((y["c"] - x["c"]) @ d)
            dp, need = depth(s)
            if dp > .3 * need:
                (touch if t < 0 else flush).append((round(-dp / need, 2), abs(s), s))
    room = max(0, c0[1]["r"] ** 2 - c0[0]["r"] ** 2) * math.pi * c0[4] * 1.3 + .5  # 緊配合本來就會重疊一點
    for _, _, s in sorted(touch)[:8]:
        if _volume(shifted(a.shape, d * s), b.shape) <= room:
            return d * s
    good = [q for q in flush if q[0] <= min(flush)[0] + .05] if flush else []
    return d * min(good, key=lambda q: q[1])[2] if good else None


# ---------- 檢查 ----------
def _mover(a, b):
    """要移動哪一件：優先動較小的"""
    return (a, b) if a.vol <= b.vol else (b, a)


def _gears(P, a, b, meshes):
    """兩個頂層物件間的齒輪咬合：(中心距差, 位置)"""
    for g, h in meshes.get((a.root, b.root), []) + meshes.get((b.root, a.root), []):
        d = float(np.hypot(*(g.c - h.c)))
        big = h if g.internal else g
        small = g if big is h else h
        v = (small.c - big.c) / (d or 1)
        p = np.zeros(3)
        p[g.u], p[g.v] = big.c + v * big.m * big.z / 2
        p[g.ax] = (max(g.lo, h.lo) + min(g.hi, h.hi)) / 2
        return d - center(g, h), p, g.m
    return None


def mesh_pairs(P):
    P.scan()
    out = {}
    for i, g in enumerate(P.gears):
        for h in P.gears[:i]:
            if g.root == h.root or not (g.square and h.square) or g.ax != h.ax or abs(g.m - h.m) > 1e-6 or not automate.mates(g, h) or min(g.hi, h.hi) - max(g.lo, h.lo) < .3:
                continue
            if abs(np.hypot(*(g.c - h.c)) - center(g, h)) < NEAR and center(g, h) > 1:
                out.setdefault((g.root, h.root), []).append((g, h))
    return out


def relate(P, a, b, meshes):
    """一對零件的關係；沒有關係時回傳 None"""
    if (np.minimum(a.hi, b.hi) - np.maximum(a.lo, b.lo) < -NEAR).any():
        return None
    same = a.root == b.root
    if a.one == b.one and P.node(a.leaf)["type"] == "part":
        return None
    mid = (np.maximum(a.lo, b.lo) + np.minimum(a.hi, b.hi)) / 2
    move = [] if same else None
    g = None if same else _gears(P, a, b, meshes)
    v = volume(a, b)
    least = min(a.vol, b.vol)
    if g:
        e, p, m = g
        fix = [{"how": "mesh", "label": "對齊齒輪"}]
        if v > .5 + .002 * least:
            return "hit", "mesh", f"齒互相插入，重疊 {v:.3g} mm³", p, fix
        if abs(e) > max(.05, .1 * m):
            return "near", "mesh", f"咬合距離還差 {abs(e):.2g} mm", p, fix
        return "ok", "mesh", "齒輪已咬合", p, []
    c = None if a.root in P.planets and b.root in P.planets else coax(a, b)
    if v > .5 and (a.cat in THREAD or b.cat in THREAD) and v < .2 * least:
        return "ok", "thread", "螺紋已咬合", c[5] if c else mid, []
    tight = c and c[2] < -.25 and v > .5
    if tight or v > (.1 * least if a.std or b.std else .5):
        fix = move if same else [{"how": "away", "label": "退開到不重疊"}]
        if c and c[2] < -.02:
            fix = [{"how": "bore", "label": f"把孔放大到 {2 * c[1]['r'] + .3:.4g} mm"}] + fix
            return "hit", "bore", f"軸比孔粗 {-c[2]:.2g} mm，裝不進去", c[5], fix
        return "hit", "clash", f"重疊 {v:.3g} mm³", mid, fix
    if same:
        return None
    if c:
        if c[3] < .5 * c[4] and c[3] < min(2 * c[1]["r"], 10) and not THREAD & {a.cat, b.cat}:
            return "near", "depth", f"只插入 {c[3]:.3g} mm", c[5], [{"how": "seat", "label": "插到底"}]
        return "ok", "coax", "已套入" + ("，緊配合" if c[2] < -.02 else f"，間隙 {max(c[2], 0):.2g} mm"), c[5], []
    f = faces(a, b, NEAR)
    if not f and (np.maximum(a.lo, b.lo) - np.minimum(a.hi, b.hi)).max() > FIT:  # 外框就離得夠遠，不必算精確距離
        return None
    dist = 0.0 if v > .01 else distance(a, b)
    if dist < TOUCH:
        return ("ok", "face", "已貼平", f[1], []) if f and np.linalg.norm(f[0]) < TOUCH else ("ok", "touch", "已接觸", mid, [])
    if {a.root, b.root} & set(P.planets) and dist < .6 and (P.of(a.root) or P.of(b.root)):
        return "ok", "mesh", "齒輪已咬合", mid, []
    if dist <= FIT:  # 滑動配合與列印間隙通常是刻意留的
        return "ok", "clear", f"相鄰，間隙 {dist:.2g} mm", f[1] if f else mid, []
    if f and TOUCH <= np.linalg.norm(f[0]) < dist + .1:
        return "near", "gap", f"還差 {np.linalg.norm(f[0]):.2g} mm 沒貼平", f[1], [{"how": "flush", "label": "貼平"}]
    return None


def _pack(st, kind, a, b, text, p, fixes, **k):
    ids = [f"{q.leaf}.{q.k}" for q in (a, b) if q]
    return {"key": f"{kind}:{'|'.join(ids)}", "st": st, "kind": kind, "a": a.root, "b": b.root if b else None, "ia": ids[0], "ib": ids[1] if b else None,
            "an": a.name, "bn": b.name if b else None, "text": text, "p": [round(float(v), 3) for v in p], "fixes": fixes, **k}


def poke(a, partners):
    """軸端凸出：(下端位置, 上端位置, 文字) 或 None"""
    if a.pid != "shaft" or not partners:
        return None
    d, o = a.M[:3, 2], a.M[:3, 3]
    span = lambda q: sorted((np.array([[x, y, z] for x in (q.lo[0], q.hi[0]) for y in (q.lo[1], q.hi[1]) for z in (q.lo[2], q.hi[2])]) - o) @ d)
    me, them = span(a), [span(q) for q in partners]
    lo, hi = min(q[0] for q in them), max(q[-1] for q in them)
    r = max((c["r"] for c in a.feat[0]), default=4)
    lim = max(15, 4 * r)
    e0, e1 = lo - me[0], me[-1] - hi
    if max(e0, e1) <= lim or not automate.is_num(a.src["p"].get("L", 0)):
        return None
    return (lo - 2 if e0 > lim else me[0], hi + 2 if e1 > lim else me[-1]), max(e0, e1), o + d * (me[-1] if e1 >= e0 else me[0])


def over_bed(P, its, bed):
    """放不進列印床的零件"""
    W, D = (min(max(float(x), 50), 2000) - 2 * assembly.MARGIN for x in bed)
    big, out = {}, []
    for q in its:
        if q.std and not (q.src.get("make") == "print" or P.node(q.leaf).get("make") == "print"):
            continue
        if (q.hi - q.lo).max() > min(W, D):
            big.setdefault(q.root, []).append(q)
    if P.ev.doc.get("whole") and its:
        size = np.max([q.hi for q in its], axis=0) - np.min([q.lo for q in its], axis=0)
        big = {its[0].root: its} if size[:2].max() > min(W, D) else {}
    for root, qs in big.items():
        us, *_ = assembly.layout(P.ev, bed, None if P.ev.doc.get("whole") else {root})
        for u in us:
            if u["over"]:
                e = sorted(u["size"][:2])[::-1] - np.array(sorted((W, D))[::-1])
                q = next((x for x in qs if x.leaf == u["leaf"]), qs[0])
                name = "整組" if P.ev.doc.get("whole") else u["name"]
                far = max((float(v), t) for v, t in zip(e, ("長邊", "短邊")))
                fx = [] if P.ev.doc.get("whole") or len({x.leaf for x in qs}) > 1 else [{"how": "bed", "label": "換擺向或切成兩半"}]
                out.append(_pack("over", "bed", q, None, f"{far[1]}超出列印床 {far[0]:.3g} mm（四周已留 {assembly.MARGIN:g} mm）", (q.lo + q.hi) / 2, fx) | {"an": name})
    return out


def check(doc, bed=(256, 256), job=None, limit=60):
    """整份檢查。每一對之間放開 LOCK"""
    job, t0, out, done = JOB[0] if job is None else job, time.monotonic(), [], True
    stop = lambda: JOB[0] != job or time.monotonic() - t0 > limit
    with LOCK:
        P = Planner(doc, None, {})
        meshes, its = mesh_pairs(P), []
        errors = [P.name(i) for i in P.ev.errors]
    for n in P.roots():
        if stop():
            return {"items": [], "loose": [], "done": False, "count": 0, "errors": errors}
        with LOCK:
            for k, (leaf, q) in enumerate(zip(assembly.leaves(P.ev, n["id"]), P.ev.parts(n["id"]))):
                if q[1].solids():
                    its.append(Item(P.ev, n["id"], leaf, k, q))
    ok, near, seen = {}, [], set()
    for i, a in enumerate(its):
        for b in its[:i]:
            if (np.minimum(a.hi, b.hi) - np.maximum(a.lo, b.lo) < -NEAR).any():
                continue
            if stop():
                done = False
                break
            with LOCK:
                r = relate(P, a, b, meshes)
            time.sleep(.0005)  # 讓等待中的編輯先拿到鎖
            if not r:
                continue
            st, kind, text, p, fx = r
            q = _pack(st, kind, a, b, text, p, fx)
            if kind == "gap":
                near.append((q, a, b))
                continue
            out.append(q)
            seen |= {a.root, b.root}
            if st == "ok":
                ok.setdefault(a.one, []).append((b, kind))
                ok.setdefault(b.one, []).append((a, kind))
        if not done:
            break
    # 已經裝在別處的零件之間留的間隙多半是刻意的；只提醒還沒接上任何東西的零件
    whole = doc.get("whole")
    used, fixed = set(), {i for _, i, k in _alive(P, doc) for i in (i, k)}  # 記住接合的零件，間距是使用者決定的
    for q, a, b in sorted(near, key=lambda t: float(t[0]["text"].split()[1])):
        lone = [x for x in (a, b) if x.one not in ok and x.one not in used and x.root not in fixed]
        if whole or not lone or "whole" in (P.node(a.root).get("lay"), P.node(b.root).get("lay")):
            seen |= {a.root, b.root}
            continue
        used |= {x.one for x in lone}
        seen |= {a.root, b.root}
        out.append(q)
    if done:
        with LOCK:
            for a in {q.one: q for q in its}.values():
                e = poke(a, [b for b, k in ok.get(a.one, []) if k == "coax"])
                if e:
                    out.append(_pack("near", "poke", a, None, f"軸端凸出 {e[1]:.3g} mm", e[2], [{"how": "trim", "label": "裁到適當長度"}], span=[float(v) for v in e[0]]))
            try:
                out += over_bed(P, its, bed)
            except FeatureError:
                pass
            out += broken(P, doc)
    roots = list(dict.fromkeys(q.root for q in its))
    skip = set(doc.get("ignore") or [])
    for q in out:
        q["skip"] = q["key"] in skip and q["st"] != "ok"
    rank = {"hit": 0, "over": 1, "near": 2, "ok": 3}
    return {"items": sorted(out, key=lambda q: (q["skip"], rank[q["st"]])), "loose": [{"id": i, "name": P.name(i)} for i in roots if i not in seen] if done and len(roots) > 1 else [],
            "done": done, "count": len(its), "errors": errors}


# ---------- 修正 ----------
def _find(P, key):
    leaf, k = key.rsplit(".", 1)
    q = next((x for x in items(P) if x.leaf == leaf and x.k == int(k)), None)
    if not q:
        raise FeatureError("零件已變更，請重新檢查")
    return q


def _wrap(P, root, typ, name, p, ins):
    """在頂層物件外再包一個特徵，外觀、運動、黏合等屬性移到新的頂層"""
    n = P.raw_node(root)
    keep = {k: n.pop(k) for k in ("motion", "make", "lay", "layer", "glue") if k in n}
    keep |= {k: n[k] for k in ("color", "material") if n.get(k)}
    return P.new(typ, name, p, ins=[root, *ins], **keep)


def fix(doc, item, how, bed=(256, 256)):
    """回傳 {moves: [{id, m}]} 或 {nodes}；m 為要套用的世界變換"""
    P = Planner(doc, None, {})
    a = _find(P, item["ia"])
    b = _find(P, item["ib"]) if item.get("ib") else None

    def move(q, v, text):
        D = np.eye(4)
        D[:3, 3] = v
        return {"moves": [{"id": q.root, "m": D.T.ravel().tolist()}], "text": text}
    if how == "flush":
        x, y = _mover(a, b)
        f = faces(x, y, NEAR + 1)
        if not f:
            raise FeatureError("找不到可以貼平的面")
        return move(x, f[0], f"「{x.name}」已貼平「{y.name}」")
    if how == "seat":
        c = coax(a, b)
        x, y = (a, b) if c and c[6] == (a.vol <= b.vol) or a.vol <= b.vol else (b, a)
        v = c and seat(x, y, c[0]["d"])
        if v is None:
            raise FeatureError("找不到可以頂到的端面，請用「接合」自行指定")
        return move(x, v, f"「{x.name}」已插到底")
    if how == "mesh":
        x, y = _mover(a, b)
        r = automate.snap(doc, x.root, assembly.mat(P.ev.vals[x.root].loc), 15, only=y.root)
        if not r["m"]:
            raise FeatureError(r.get("warn") or "這兩顆齒輪無法咬合")
        D = np.array(r["m"]).reshape(4, 4).T @ np.linalg.inv(assembly.mat(P.ev.vals[x.root].loc))
        return {"moves": [{"id": x.root, "m": D.T.ravel().tolist(), "motion": r.get("motion")}], "text": r["text"]}
    if how == "away":
        x, y = _mover(a, b)
        cand = [np.eye(3)[k] * s for k in range(3) for s in (y.hi[k] - x.lo[k], y.lo[k] - x.hi[k])]
        for u in x.feat[1]:
            for w in y.feat[1]:
                if u["n"] @ w["n"] < -.9998:
                    s = float((w["c"] - u["c"]) @ w["n"])
                    s > 1e-3 and cand.append(w["n"] * s)
        t0 = time.monotonic()
        for v in sorted(cand, key=np.linalg.norm):
            if _volume(shifted(x.shape, v), y.shape) < .01 or time.monotonic() - t0 > 20:
                return move(x, v, f"「{x.name}」已退開 {np.linalg.norm(v):.3g} mm")
        raise FeatureError("找不到不重疊的位置，請手動移動")
    if how == "bore":
        c = coax(a, b)
        if not c:
            raise FeatureError("零件已變更，請重新檢查")
        q, d0, d1 = b if c[6] else a, 2 * c[0]["r"], r4(2 * c[1]["r"] + .3)
        n = P.raw_node(q.src["id"])
        if n["type"] in ("part", "tube"):  # 先找得到孔徑參數就直接改
            for k in ("bore", "di", "d", "id", "hole"):
                v = n["p"].get(k)
                if v is None or not automate.is_num(v) or abs(float(v) - d0) > .6:
                    continue
                n["p"][k] = r4(float(v) + d1 - d0)
                P.eval()
                if q.root in P.ev.vals and P.ev.vals[q.root].hash != q.h and not P.ev.errors.keys() & {q.root, n["id"]}:
                    now = coax(_find(P, item["ia"]), _find(P, item["ib"]))
                    if now and now[2] > 0:
                        return {"nodes": P.doc["nodes"], "text": f"「{q.name}」的孔已改成 {d1:g} mm"}
                n["p"][k] = v
                P.eval()
        if q.root != q.leaf and P.node(q.root)["type"] == "group":
            raise FeatureError("群組內的零件請先選取它再改孔徑")
        ax, h = c[0]["d"], c[0]
        import build123d as bd
        rot = [r4(v) for v in bd.Plane(origin=(0, 0, 0), z_dir=tuple(ax)).location.orientation]
        s = sorted((h[k] - h["p"]) @ ax for k in "ab")
        cyl = P.new("cylinder", "擴孔", {"d": d1, "h": r4(s[1] - s[0]), "angle": 360}, h["p"] + ax * s[0], rot)
        _wrap(P, q.root, "cut", f"{P.name(q.root)} 擴孔", {}, [cyl])
        return {"nodes": P.doc["nodes"], "text": f"「{q.name}」的孔已放大到 {d1:g} mm"}
    if how == "trim":
        n = P.raw_node(a.src["id"])
        lo, hi = item["span"]
        n["p"]["L"] = r4(hi - lo)
        for k in range(3):
            n["pos"][k] = automate.add_to(n["pos"][k], float(a.M[k, 2] * lo))
        return {"nodes": P.doc["nodes"], "text": f"「{a.name}」已裁到 {hi - lo:.4g} mm"}
    if how == "bed":
        n = P.raw_node(a.root)
        for lay in ("keep", "x+", "y+", "x-", "y-", "flip"):
            n["lay"] = lay
            P.eval()
            if not any(u["over"] or u["size"][2] > max(bed) for u in assembly.layout(P.ev, bed, {a.root})[0]):  # 列印高度以床的邊長估計
                return {"nodes": P.doc["nodes"], "text": f"「{a.name}」換個方向擺就放得下了"}
        n.pop("lay")
        P.eval()
        k = int(np.argmax(a.hi - a.lo))
        plane, mid = ("YZ", "XZ", "XY")[k], r4((a.lo[k] + a.hi[k]) / 2)
        import copy
        tag = P.name(a.root)
        ids = _tree(P.doc, a.root)
        twin = {i: f"{i}h" for i in ids}
        while set(twin.values()) & {q["id"] for q in P.doc["nodes"]}:
            twin = {i: v + "h" for i, v in twin.items()}
        extra = []
        for q in [q for q in P.doc["nodes"] if q["id"] in ids]:
            q = copy.deepcopy(q)
            q["id"], q["in"] = twin[q["id"]], [twin[i] for i in q.get("in", [])]
            if (q.get("p", {}).get("ref") or {}).get("node") in twin:
                q["p"]["ref"]["node"] = twin[q["p"]["ref"]["node"]]
            extra.append(q)
        P.doc["nodes"] += extra
        P.eval()
        spec = lambda keep: {"plane": plane, "offset": mid, "keep": keep}
        one, two = _wrap(P, a.root, "split", f"{tag} 前半", spec("pos"), []), _wrap(P, twin[a.root], "split", f"{tag} 後半", spec("neg"), [])
        P.eval()
        if {one, two} & P.ev.errors.keys():
            raise FeatureError("這個零件無法從中間切開，請用「分割」自行指定位置")
        left = any(u["over"] for u in assembly.layout(P.ev, bed, {one, two})[0])
        return {"nodes": P.doc["nodes"], "text": f"「{tag}」已切成兩半" + ("，但仍然太長，可以再切一次" if left else "") + "；沒有自動加接榫，請自行膠合或加定位銷"}
    if how == "rejoin":
        j = next((q for q in doc.get("joints") or [] if q["id"] == item.get("joint")), None)
        if not j:
            raise FeatureError("這個接合已經解除")
        ra, rb = P.top(j["a"]), P.top(j["b"])
        r = solve(doc, [rb], only=j["id"])
        return {"moves": [m for m in r["moves"] if m["id"] == ra], "edits": r["edits"], "text": "已恢復接合"}
    raise FeatureError("未知的修正方式")


def fix_all(doc, todo, bed=(256, 256)):
    """依序貼平與插到底；前一項可能已順便解決後一項，所以每次都重新確認"""
    doc, done, failed = {**doc, "nodes": json.loads(json.dumps(doc["nodes"]))}, [], []
    for q in todo:
        name = f"「{q['an']}」與「{q['bn']}」"
        try:
            r = fix(doc, q, q["fixes"][0]["how"], bed)
        except FeatureError as e:
            P = Planner(doc, None, {})
            x = relate(P, _find(P, q["ia"]), _find(P, q["ib"]), mesh_pairs(P))
            (done if x and x[0] == "ok" else failed).append(name if x and x[0] == "ok" else f"{name}：{e}")
            continue
        for m in r["moves"]:
            P, D = Planner(doc, None, {}), np.array(m["m"]).reshape(4, 4).T
            g = P.raw_node(m["id"]).get("glue")
            ids = [m["id"]] if not g else [n["id"] for n in P.roots() if n.get("glue") == g]
            other = q["b"] if m["id"] == q["a"] else q["a"]
            for i in [m["id"]] if other in ids else ids:
                P.apply(i, D)
                mo = P.raw_node(i).get("motion")
                if mo and mo.get("kind") != "slide":
                    for k in range(3):
                        mo["c" + "xyz"[k]] = automate.add_to(mo.get("c" + "xyz"[k], 0), float(D[k, 3]))
            doc["nodes"] = P.doc["nodes"]
        done.append(name)
    return {"nodes": doc["nodes"], "done": done, "failed": failed}


def _tree(doc, i):
    by = {n["id"]: n for n in doc["nodes"]}
    out, todo = set(), [i]
    while todo:
        i = todo.pop()
        if i in by and i not in out:
            out.add(i)
            todo += by[i].get("in", [])
    return out


# ---------- 點兩下接合 ----------
def frame(sub):
    """面或邊的接合基準：平面（中心、朝外法向）或軸線（中心、方向、半徑）"""
    t = sub.geom_type.name
    if t == "PLANE":
        return {"t": "plane", "p": [*sub.center()], "d": [*sub.normal_at()]}
    if t == "CYLINDER":
        ax = sub.axis_of_rotation
        p, d = np.array([*ax.position]), np.array([*ax.direction])
        w = [(np.array([*v]) - p) @ d for v in sub.vertices()] or [0]
        return {"t": "axis", "p": (p + d * (min(w) + max(w)) / 2).tolist(), "d": d.tolist(), "r": sub.radius}
    if t == "CIRCLE":
        return {"t": "axis", "p": [*sub.arc_center], "d": [*sub.normal()], "r": sub.radius, "ring": True}
    raise FeatureError("請點選平面、圓孔、圓柱面或圓形邊")


def world(P, i):
    """節點 i（可能已被其他特徵包住）的世界變換"""
    M = assembly.mat(P.ev.vals[i].loc)
    for _ in range(200):
        p = next((n["id"] for n in P.doc["nodes"] if i in n.get("in", [])), None)
        if not p:
            return M
        M, i = assembly.mat(P.ev.vals[p].loc) @ M, p
    return M


def _ref(P, q):
    nid, face = q["id"], q["kind"] == "face"
    ps = P.ev.parts(nid)
    if q["k"] >= len(ps):
        raise FeatureError("模型已變更，請重新選取")
    _, s, loc, _, _ = ps[q["k"]]
    v = P.ev.vals[nid]
    sub = (s.faces() if face else s.edges())[q["i"]].moved(v.loc.inverse() * loc)
    f = frame(sub)
    return {"kind": q["kind"], **(describe_face if face else describe_edge)(sub), "bb": meshio.bounds(v.local)}, f


def _local(P, i, ref):
    """參照 → 目前形狀上的基準（節點局部座標）"""
    if ref is None:
        return np.zeros(3), np.array([0, 0, 1.0])
    v = P.ev.vals[i]
    k = (v.hash, json.dumps(ref, sort_keys=True))
    if not (f := _FRAME.hit(k)):
        _FRAME.put(k, f := frame(match_ref(v.local, ref, ref["kind"])))
    return np.array(f["p"]), np.array(f["d"])


def turn_to(u, v):
    """把方向 u 轉到 v 的最小旋轉"""
    c, w = float(u @ v), np.cross(u, v)
    if c < -.999999:
        w = np.cross(u, [1, 0, 0] if abs(u[0]) < .9 else [0, 1, 0])
        w /= np.linalg.norm(w)
        return 2 * np.outer(w, w) - np.eye(3)
    K = np.array([[0, -w[2], w[1]], [w[2], 0, -w[0]], [-w[1], w[0], 0]])
    return np.eye(3) + K + K @ K / (1 + c)


# ---------- 自動選面 ----------
SIDES = {"上": (0, 0, 1), "下": (0, 0, -1), "左": (-1, 0, 0), "右": (1, 0, 0), "前": (0, -1, 0), "後": (0, 1, 0)}
FITS = -.5, 1.2  # 孔徑減軸徑，在這個範圍內才算相配


def _planes(its):
    return [(q.k, f) for q in its for f in q.feat[1]]


def _rounds(its):
    """整圈的圓柱；圓角之類的局部圓弧不算孔或軸"""
    return [(q.k, c) for q in its for c in q.feat[0] if c["area"] > math.pi * c["r"] * np.linalg.norm(c["b"] - c["a"])]


def _side(flat, d, least):
    """朝方向 d 的最外側平面；同方向裡面積太小的不算。least 為方向的最低相符程度"""
    s = [(k, f) for k, f in flat if f["n"] @ d > least]
    if not s:
        return None
    top = max(f["n"] @ d for _, f in s)
    s = [(k, f) for k, f in s if f["n"] @ d > top - 1e-4]
    big = max(f["area"] for _, f in s)
    return max((q for q in s if q[1]["area"] >= big * .04), key=lambda q: (round(float(q[1]["c"] @ q[1]["n"]), 3), q[1]["area"]))


def _as(i, q):
    return {"id": i, "k": q[0], "kind": "face", "i": q[1]["i"]}


def _match(rods, holes, line=None):
    """直徑最相配的一孔一軸；line 為目標軸向"""
    best = None
    for x in rods:
        for y in holes:
            c = 2 * (y[1]["r"] - x[1]["r"])
            if not FITS[0] <= c <= FITS[1]:
                continue
            cost = round(abs(c - .2), 1), round(1 - abs(float(x[1]["d"] @ y[1]["d"])), 3), -float(np.linalg.norm(x[1]["b"] - x[1]["a"]))
            if best is None or cost < best[0]:
                best = cost, x, y
    return best and best[1:]


def choose(P, a, b):
    """依 b 被點到的面，決定 a 用哪一面；a 可另外指定 side（SIDES 之一）"""
    its = items(P)
    A, B = ([q for q in its if q.root == i["id"]] for i in (a, b))
    if not A or not B:
        raise FeatureError("只有實體零件才能接合")
    fa, na = _planes(A), P.name(a["id"])
    s = P.ev.parts(b["id"])
    if b["k"] >= len(s):
        raise FeatureError("模型已變更，請重新選取")
    s = s[b["k"]]
    f, M = frame((s[1].faces() if b["kind"] == "face" else s[1].edges())[b["i"]]), assembly.mat(s[2])
    p, d = M[:3, :3] @ f["p"] + M[:3, 3], M[:3, :3] @ f["d"]
    if f["t"] == "plane":
        if a.get("side"):
            q = _side(fa, np.array(SIDES[a["side"]], float), .7)
            if not q:
                raise FeatureError(f"「{na}」的{a['side']}面沒有平面，請改選其他面")
        else:
            q = _side(fa, -d, -2)
        if not q:
            raise FeatureError(f"「{na}」沒有平面可以貼合，請改點孔或軸")
        return _as(a["id"], q)
    same = [(k, c) for k, c in _rounds(B) if k == b["k"] and abs(c["r"] - f["r"]) < .02 and abs(c["d"] @ d) > .9998 and np.linalg.norm(np.cross(p - c["p"], c["d"])) < .02]
    ra, got = _rounds(A), None
    for x in same:  # 孔口的圓邊可能同時屬於孔與外圓，兩種都試
        t = _match([q for q in ra if q[1]["out"]], [x]) if not x[1]["out"] else (_match([x], [q for q in ra if not q[1]["out"]]) or [None])[::-1]
        got = got or t and t[0]
    if not got:
        kind = "孔或軸" if not same else "孔" if same[0][1]["out"] else "軸"
        raise FeatureError(f"「{na}」沒有能配直徑 {2 * f['r']:g} mm 的{kind}。可改點平面，或關閉「自動選面」自己點")
    return _as(a["id"], got)


def options(P, a, b):
    """兩件都沒有指定面時，依合理程度列出可以試的組合"""
    its = items(P)
    A, B = ([q for q in its if q.root == i["id"]] for i in (a, b))
    if not A or not B:
        raise FeatureError("只有實體零件才能接合")
    out = []
    for x in _rounds(A):
        for y in _rounds(B):
            if x[1]["out"] == y[1]["out"]:
                continue
            rod, hole = (x[1], y[1]) if x[1]["out"] else (y[1], x[1])
            c, w = 2 * (hole["r"] - rod["r"]), rod["p"] - hole["p"]
            if FITS[0] <= c <= FITS[1]:
                off = float(np.linalg.norm(w - hole["d"] * (w @ hole["d"]))) if abs(rod["d"] @ hole["d"]) > .9998 else 1e3
                out.append(((c < -.05, off > .5, -round(rod["r"], 1), round(abs(c - .2), 1), off), x, y))  # 已經對齊的、直徑大的優先
    fa, fb, flat = _planes(A), _planes(B), []
    for y in {id(q[1]): q for _, f in fb if (q := _side(fb, f["n"], .9998))}.values():
        if not (x := _side(fa, -y[1]["n"], .9998)):
            continue
        f, g = x[1], y[1]
        s, k = float((g["c"] - f["c"]) @ g["n"]), int(np.argmax(np.abs(g["n"])))
        over = (np.delete(np.minimum(f["hi"], g["hi"]) - np.maximum(f["lo"], g["lo"]), k) > .2).all()
        flat.append(((s > TOUCH, not over, round(abs(s), 3), -min(f["area"], g["area"])), x, y))
    out, flat = (sorted(q, key=lambda q: q[0]) for q in (out, flat))
    size = lambda q: (round(q[1][1]["r"], 2), round(q[2][1]["r"], 2))
    out, flat = [q for i, q in enumerate(out) if sum(size(o) == size(q) for o in out[:i]) < 2][:4], flat[:3]  # 同尺寸的孔最多試兩個
    if out or flat:
        return [(_as(a["id"], x), _as(b["id"], y)) for _, x, y in out + flat]
    if not fa or not fb:
        raise FeatureError("這兩件沒有相配的孔軸，也沒有平面可以貼合")
    mid = np.mean([(q.lo + q.hi) / 2 for q in A], axis=0)
    y = max(fb, key=lambda q: ((mid - q[1]["c"]) @ q[1]["n"], q[1]["area"]))
    return [(_as(a["id"], _side(fa, -y[1]["n"], -2)), _as(b["id"], y))]


def clash(P, a, b):
    """兩個頂層零件互相穿入的體積；螺絲與孔的少量重疊視為正常"""
    its = items(P)
    return sum(w for p in its for q in its if p.root == a and q.root == b and (w := volume(p, q)) > (.2 * min(p.vol, q.vol) if {p.cat, q.cat} & THREAD else .5))


def attach(doc, a, b, view=None, keep=False, face=None):
    """把零件 a（id）貼到點選的平面或圓邊 b。保留 a 目前的方向，只轉到能貼合為止；會穿進去時改用其他擺法。
    view 為面向使用者的方向；keep 表示目前的位置沒有穿入就不動。
    face 為指定 a 要用哪一面 {k, i}，這時會轉到那一面貼合。回傳 {m: 世界變換, text, clash}"""
    P = Planner(doc, None, {})
    P.scan()
    if a == b["id"] or any(i not in P.ev.vals for i in (a, b["id"])):
        raise FeatureError("請點選另一個零件")
    M, Mb = (assembly.mat(P.ev.vals[i].loc) for i in (a, b["id"]))
    _, f = _ref(P, b)
    p, n = Mb[:3, :3] @ f["p"] + Mb[:3, 3], Mb[:3, :3] @ f["d"]
    mine = [q for q in items(P) if q.root == a]
    if not mine:
        raise FeatureError("只有實體零件才能貼附")
    if f["t"] == "axis" and (n @ np.array(view, float) if view is not None else 1) < 0:
        n = -n
    z, screw = M[:3, 2], any(q.cat in THREAD for q in mine)
    V = np.vstack([assembly.tri_mesh(q.h, q.local)[0] @ q.M[:3, :3].T + q.M[:3, 3] for q in mine])

    def turn(R, w):
        D = np.eye(4)
        D[:3, :3], D[:3, 3] = R, w
        return D

    def seat(d):  # 零件的原點放在 p，Z 軸轉到 d：螺絲頭坐在孔口、底面貼在平面
        R = turn_to(z, d)
        return turn(R, p - R @ M[:3, 3])

    def fit():
        return np.array(mate(doc, {"id": a}, b, {"center": True} if f["t"] == "plane" else {})["m"]).reshape(4, 4).T

    def outside():  # 整件放在面的外側
        if f["t"] == "plane":
            R = np.eye(3)
        else:
            i = int(np.argmax(np.abs(M[:3, :3].T @ n)))
            R = turn_to(M[:3, i] * (1 if M[:3, i] @ n > 0 else -1), n)
        W = V @ R.T
        c = (W.min(0) + W.max(0)) / 2
        w = p - c
        return turn(R, w - n * (w @ n) + n * (p @ n - (W @ n).min()))
    def by_face():  # 指定的面朝向目標、中心對中心
        q = _ref(P, {"id": a, "kind": "face", **face})[1]
        if q["t"] != "plane":
            raise FeatureError("要貼上去的面必須是平面")
        R = turn_to(M[:3, :3] @ q["d"], -n)
        return turn(R, p - R @ (M[:3, :3] @ q["p"] + M[:3, 3]))
    side = n if abs(z @ n) < .5 or z @ n > 0 else -n  # 已經上下翻過的就維持翻過的方向
    seats = [lambda: seat(side), lambda: seat(-side)]
    todo = ([lambda: np.eye(4)] if keep else []) + (seats[:1] + [fit, outside] if f["t"] == "plane" and screw else [fit, outside] if f["t"] == "plane" else seats + [fit, outside] if screw else [fit] + seats + [outside])
    if face:
        todo = [by_face]
    best = None
    for g in todo:
        try:
            D = g()
        except FeatureError:
            continue
        P = Planner(doc, None, {})
        P.apply(a, D)
        P.eval()
        v = clash(P, a, b["id"])
        if best is None or v < best[0] - .5:
            best = v, D
        if not v:
            break
    if not best:
        raise FeatureError("這個零件無法貼到這裡，請改點其他面")
    return {"m": best[1].T.ravel().tolist(), "clash": round(best[0], 1), "same": bool(np.allclose(best[1], np.eye(4), atol=1e-6))}


def best_pair(doc, a, b):
    """逐一試裝，取第一組不會互相穿入的；都會穿入時取重疊最少的"""
    P, best, t = Planner(doc, None, {}), None, time.time()
    P.scan()
    for x, y in options(P, a, b):
        try:
            m = mate(doc, x, y)["m"]
        except FeatureError:
            continue
        P = Planner(doc, None, {})
        P.apply(a["id"], np.array(m).reshape(4, 4).T)
        P.eval()
        v = clash(P, a["id"], b["id"])
        if best is None or v < best[0]:
            best = v, x, y
        if not v or time.time() - t > 5:
            break
    if not best:
        raise FeatureError("這兩件找不到適合的接合方式，請改用點選")
    return best[1:]


def apart(doc, ids):
    """兩個零件是否完全沒有碰到"""
    P = Planner(doc, None, {})
    P.eval()
    its = items(P)
    A, B = ([q for q in its if q.root == i] for i in ids)
    return bool(A and B) and all((np.maximum(x.lo, y.lo) - np.minimum(x.hi, y.hi) > TOUCH).any() or distance(x, y) > TOUCH for x in A for y in B)


def mate(doc, a, b, opts=None):
    """讓零件 a 移過去和 b 接合。a、b = {id, k, kind, i}（點選的面或邊），只給 {id} 時自動選面。回傳 {m: 世界變換, joint, text, a, b, sides}"""
    o, P = opts or {}, Planner(doc, None, {})
    if a["id"] == b["id"]:
        raise FeatureError("請點選另一個零件")
    for q in (a, b):
        if q["id"] not in P.ev.vals:
            raise FeatureError("零件有錯誤，請先修正")
    gap = float(o.get("gap") or 0)
    Ma, Mb = (assembly.mat(P.ev.vals[q["id"]].loc) for q in (a, b))
    P.scan()
    prior = [j["id"] for j in doc.get("joints") or [] if {j["a"], j["b"]} == {a["id"], b["id"]}]

    def tooth(q):
        gs = P.of(q["id"])
        if not gs or q["kind"] != "face":
            return False
        s = P.ev.parts(q["id"])[q["k"]][1].faces()[q["i"]]
        return s.geom_type.name not in ("PLANE", "CYLINDER") or s.geom_type.name == "CYLINDER" and all(abs(s.radius - g.bore / 2) > .05 for g in gs) and any(s.radius > g.m * (g.z - 3) / 2 for g in gs)
    auto = "i" not in a
    if auto and "i" not in b and P.of(a["id"]) and P.of(b["id"]):
        r = automate.snap(doc, a["id"], Ma, 15, only=b["id"])
        teeth = bool(r["m"])
    else:
        teeth = (bool(P.of(a["id"])) if auto else tooth(a)) and "i" in b and tooth(b)
        r = automate.snap(doc, a["id"], Ma, 15, only=b["id"]) if teeth else None
    if teeth:
        if not r["m"]:
            raise FeatureError(r.get("warn") or "這兩顆齒輪無法咬合：軸向要相同、模數要一致")
        D = np.array(r["m"]).reshape(4, 4).T @ np.linalg.inv(Ma)
        return {"m": D.T.ravel().tolist(), "text": r["text"], "motion": r.get("motion"), "kind": "mesh", "replaces": prior, "joint": link(P, "mesh", a["id"], b["id"], D @ Ma, Mb)}
    if auto:
        if "i" not in b:
            q, b = best_pair(doc, {"id": a["id"]}, b)
            a = {**q, **a}
        if a.get("side") or "i" not in a:
            a = {**a, **choose(P, a, b)}
    ra, fa = _ref(P, a)
    rb, fb = _ref(P, b)
    pa, da = Ma[:3, :3] @ fa["p"] + Ma[:3, 3], Ma[:3, :3] @ fa["d"]
    pb, db = Mb[:3, :3] @ fb["p"] + Mb[:3, 3], Mb[:3, :3] @ fb["d"]
    if fa["t"] != fb["t"]:
        raise FeatureError("平面要對平面、孔或軸要對孔或軸，請重新點選")
    D = np.eye(4)
    refs = [[ra, rb]]
    old = [j for j in doc.get("joints") or [] if {j["a"], j["b"]} == {a["id"], b["id"]} and j["kind"] == "face" and not a.get("side")]
    sides = {}
    if fa["t"] == "plane":
        flat = _planes([q for q in items(P) if q.root == a["id"]])
        sides = {n: {"k": q[0], "i": q[1]["i"]} for n, d in SIDES.items() if (q := _side(flat, np.array(d, float), .7))}
        to = db if o.get("flip") else -db
        if old and abs(da @ db) > .9998:  # 已有一個面接合時不再翻動零件，改成對齊或貼合
            to = da
        R = turn_to(da, to)
        D[:3, :3], D[:3, 3] = R, pa - R @ pa
        its = {i: [q for q in items(P) if q.root == i] for i in (a["id"], b["id"])}
        A = np.vstack([np.array([[x, y, z] for x in (q.lo[0], q.hi[0]) for y in (q.lo[1], q.hi[1]) for z in (q.lo[2], q.hi[2])]) @ R.T + D[:3, 3] for q in its[a["id"]]])
        k = int(np.argmax(np.abs(db)))
        lo, hi = np.min([q.lo for q in its[b["id"]]], axis=0), np.max([q.hi for q in its[b["id"]]], axis=0)
        apart = (np.delete(np.minimum(A.max(0), hi) - np.maximum(A.min(0), lo), k) < .5).any()
        mid = o["center"] if o.get("center") is not None else bool(apart) and not old
        spot = pb
        if mid and o.get("center") is None and b.get("at") is not None:  # 點哪裡就貼哪裡；點在中央附近才置中
            e = np.array(b["at"], float) - pb
            e -= db * (e @ db)
            if np.linalg.norm(e) > .2 * math.sqrt(rb["s"]):
                spot, mid = pb + e.round(0), False
        w, slide = spot + db * gap - pa, spot is not pb
        D[:3, 3] += w if mid or slide else db * (w @ db)
        text, kind = f"「{P.name(a['id'])}」已貼平「{P.name(b['id'])}」" + ("並置中" if mid else ""), "face"
        if o.get("flip") and not old and abs(db[k]) > .9998:  # 翻面後會陷進對方：改用另一側貼平
            P.apply(a["id"], D)
            P.eval()
            its = items(P)
            mine, them = ([q for q in its if q.root == i] for i in (a["id"], b["id"]))
            if any(volume(x, y) > .5 for x in mine for y in them):
                edge = min(q.lo[k] for q in mine) if db[k] > 0 else max(q.hi[k] for q in mine)
                D[k, 3] += (spot + db * gap)[k] - edge
            P = Planner(doc, None, {})
            P.eval()
        if old and not mid and np.abs(R - np.eye(3)).max() < 1e-6:  # 同一對零件的第二個面：保留第一個，只沿新的方向移動
            j = old[0]
            was = j["refs"] if j["a"] == a["id"] else [[y, x] for x, y in j["refs"]]
            keep = [q for q in was if abs(_dir(P, b["id"], q[1]) @ db) < .1]
            refs = (keep + refs)[-3:]
    else:
        to = db if da @ db >= 0 else -db
        if o.get("flip"):
            to = -to
        R = turn_to(da, to)
        D[:3, :3] = R
        w = pb - pa
        both = fa.get("ring") and fb.get("ring")
        D[:3, 3] = pa - R @ pa + (w if both else w - db * (w @ db))
        text, kind, mid = f"「{P.name(a['id'])}」已和「{P.name(b['id'])}」同心", "coax", False
        if not both:
            P.apply(a["id"], D)
            P.eval()
            D = assembly.mat(P.ev.vals[a["id"]].loc) @ np.linalg.inv(Ma)
            its = items(P)
            pair = [(x, y, c) for x in its if x.root == a["id"] for y in its if y.root == b["id"] for c in [coax(x, y)] if c]
            if not pair:  # 還沒插進去：先把軸線中點對齊，再找端面
                q = D[:3, :3] @ pa + D[:3, 3]
                D[:3, 3] += db * ((pb - q) @ db)
                P = Planner(doc, None, {})
                P.apply(a["id"], D)
                P.eval()
                its = items(P)
                pair = [(x, y, c) for x in its if x.root == a["id"] for y in its if y.root == b["id"] for c in [coax(x, y)] if c]
            if pair:
                x, y, c = max(pair, key=lambda q: q[2][3])
                s = seat(x, y, db)
                if s is not None:
                    D[:3, 3] += s
                    text += "並插到底" if s is not None else ""
        D[:3, 3] += db * gap
    return {"m": D.T.ravel().tolist(), "text": text + (f"，間距 {gap:g} mm" if gap else ""), "kind": kind, "center": mid, "sides": sides, "a": {k: a[k] for k in ("id", "k", "kind", "i")}, "replaces": prior, "joint": link(P, kind, a["id"], b["id"], D @ Ma, Mb, refs)}


def _dir(P, i, ref):
    return world(P, i)[:3, :3] @ _local(P, i, ref)[1]


# ---------- 接合後跟著動 ----------
def link(P, kind, a, b, Ma, Mb, refs=()):
    """記住 a 相對於 b 的位置。refs 的第一組定位全部方向，其餘只定位各自的法向"""
    j = {"id": f"j{abs(hash((kind, a, b, time.monotonic_ns()))) % 36 ** 6:x}", "kind": kind, "a": a, "b": b}
    if kind == "mesh":
        g, h = P.of(a), P.of(b)
        j["cd"] = next((r4(center(x, y)) for x in g for y in h if abs(np.hypot(*((Ma[:3, 3] - Mb[:3, 3])[[x.u, x.v]])) - center(x, y)) < .1), None) or r4(center(g[0], h[0]))
        return j
    if kind == "hole":
        j["ax"] = r4((Mb[:3, 3] - Ma[:3, 3]) @ Mb[:3, 2])
        return j
    j["refs"] = [list(q) for q in refs]
    return j | pin(P, j, Ma, Mb)


def pin(P, j, Ma, Mb):
    """a 相對於 b 的轉向，以及每組貼合處的位移"""
    Rb, off = Mb[:3, :3], []
    for ra, rb in j["refs"] or [(None, None)]:
        pa, pb = Ma[:3, :3] @ _local(P, j["a"], ra)[0] + Ma[:3, 3], Rb @ _local(P, j["b"], rb)[0] + Mb[:3, 3]
        off.append((Rb.T @ (pa - pb)).round(5).tolist())
    return {"rel": (Rb.T @ Ma[:3, :3]).round(8).tolist(), "off": off}


def target(P, j, Ma, Mb, move_a):
    """接合 j 要求的 a（或 b）世界變換"""
    refs = j["refs"] or [(None, None)]
    fa, fb = [_local(P, j["a"], q[0])[0] for q in refs], [_local(P, j["b"], q[1]) for q in refs]
    rel, M = np.array(j["rel"]), np.eye(4)
    if move_a:
        Rb = Mb[:3, :3]
        M[:3, :3] = Rb @ rel
        for k, (pa, (pb, d)) in enumerate(zip(fa, fb)):
            e = Rb @ (pb + j["off"][k]) + Mb[:3, 3] - (M[:3, :3] @ pa + M[:3, 3])
            n = Rb @ d
            M[:3, 3] += e if k == 0 else n * (e @ n)
    else:
        M[:3, :3] = Ma[:3, :3] @ rel.T
        for k, (pa, (pb, d)) in enumerate(zip(fa, fb)):
            e = Ma[:3, :3] @ pa + Ma[:3, 3] - (M[:3, :3] @ (pb + j["off"][k]) + M[:3, 3])
            n = M[:3, :3] @ d
            M[:3, 3] += e if k == 0 else n * (e @ n)
    return M


def _alive(P, doc):
    for j in doc.get("joints") or []:
        if j["a"] in P.ev.vals and j["b"] in P.ev.vals:
            ra, rb = P.top(j["a"]), P.top(j["b"])
            if ra != rb and ra in P.ev.vals and rb in P.ev.vals and P.ev.vals[ra].local is not None:
                yield j, ra, rb


def _off(A, B):
    """兩個變換差多少（mm，角度以 10 mm 半徑換算）"""
    return max(np.abs(A[:3, 3] - B[:3, 3]).max(), 10 * np.abs(A[:3, :3] - B[:3, :3]).max())


def broken(P, doc):
    """記住的接合裡，目前位置不符的"""
    out = []
    for j, ra, rb in _alive(P, doc):
        if j["kind"] in ("mesh", "hole"):
            continue
        Ma, Mb = world(P, j["a"]), world(P, j["b"])
        try:
            e = _off(target(P, j, Ma, Mb, True), Ma)
            text = f"記住的接合已移位 {e:.2g} mm"
        except FeatureError:
            e, text = 1, "記住的接合找不到原本的面，請重新接合"
        if e > .05:
            out.append({"key": f"joint:{j['id']}", "st": "near", "kind": "joint", "joint": j["id"], "a": ra, "b": rb, "ia": f"{ra}.0", "ib": f"{rb}.0", "an": P.name(ra), "bn": P.name(rb),
                        "text": text, "p": [round(float(v), 3) for v in (Ma[:3, 3] + Mb[:3, 3]) / 2], "fixes": ([{"how": "rejoin", "label": "恢復接合"}] if "移位" in text else []) + [{"how": "unjoin", "label": "解除接合"}]})
    return out


def solve(doc, moved, only=None, hold=()):
    """moved 的零件維持不動，其餘依記住的接合跟上。hold 是單獨微調的零件：和其他零件的接合改記目前位置，不拉動對方。
    回傳 {moves: [{id, m}], edits: [{id, pos?, p?, ratio?}]（都是增量）, joints, conflicts}"""
    P = Planner(doc, None, {})
    P.scan()
    js = []
    for q in _alive(P, doc):
        j, ra, rb = q
        if only and j["id"] != only:
            continue
        if (ra in hold) != (rb in hold) and j["kind"] != "hole":
            if j["kind"] != "mesh":
                try:
                    j.update(pin(P, j, world(P, j["a"]), world(P, j["b"])))
                except FeatureError:
                    pass  # 找不到原本的面，由組裝檢查提示
            continue
        js.append(q)
    D, by, why = {i: np.eye(4) for i in moved if i in P.ev.vals}, {}, []
    glue = {n["id"]: n["glue"] for n in P.doc["nodes"] if n.get("glue") and n["id"] not in P.used}
    held = {glue[i] for i in D if i in glue}
    edits, queue = [], list(D)
    still = lambda M: np.abs(M - np.eye(4)).max() < 1e-6

    def put(i, M, name):
        D[i], by[i] = M, name
        queue.append(i)
        for k, g in glue.items():
            if k != i and g == glue.get(i) and g not in held and k not in D and not only:
                D[k], by[k] = M, name
                queue.append(k)
    while queue:
        r = queue.pop(0)
        for j, ra, rb in js:
            if r not in (ra, rb):
                continue
            o = rb if r == ra else ra
            Ma, Mb = world(P, j["a"]), world(P, j["b"])
            na, nb = D.get(ra, np.eye(4)) @ Ma, D.get(rb, np.eye(4)) @ Mb
            label = f"「{P.name(ra)}」與「{P.name(rb)}」"
            if j["kind"] == "hole":
                if r == rb and o not in D and (rb not in hold or ra in hold) and (r in moved or not still(D[r])):
                    M = Ma.copy()
                    M[:3, 3] = nb[:3, 3] - nb[:3, 2] * j["ax"]
                    M[:3, :3] = nb[:3, :3] @ Mb[:3, :3].T @ Ma[:3, :3]
                    put(o, M @ np.linalg.inv(Ma), label)
                continue
            if j["kind"] == "mesh":
                gs = [(x, y) for x in P.of(r) for y in P.of(o) if x.ax == y.ax and abs(x.m - y.m) < 1e-6 and automate.mates(x, y)]
                if o in D or not gs:
                    continue
                x, y = min(gs, key=lambda q: abs(center(*q) - j["cd"]))
                cd = center(x, y)
                if abs(cd - j["cd"]) < .02:
                    continue
                old = x.M
                x.refresh(D[r] @ x.M)
                v = y.c - x.c
                phi = math.degrees(math.atan2(v[1], v[0])) if np.hypot(*v) > .05 else 0
                if abs(np.hypot(*v) - cd) > .01:
                    c = x.c + cd * np.array([math.cos(math.radians(phi)), math.sin(math.radians(phi))])
                    put(o, P.placed(y, c, mesh_angle(x, y, phi), y.mid)[0], label)
                x.refresh(old)
                j["cd"] = r4(cd)
                mx, my = P.node(r).get("motion") or {}, P.node(o).get("motion") or {}
                if mx.get("kind") == my.get("kind") == "rotate" and automate.is_num(mx.get("ratio", 1)):
                    edits.append({"id": o, "ratio": round(float(mx.get("ratio", 1)) * x.z / y.z * (1 if x.internal or y.internal else -1), 8)})
                continue
            try:
                M = target(P, j, na, nb, o == ra)
            except FeatureError:
                continue
            if o in D:
                now = na if o == ra else nb
                if _off(M, now) > .05:
                    why.append([label, by.get(o) or by.get(r) or "目前的位置"])
                continue
            T = M @ np.linalg.inv(Ma if o == ra else Mb)
            put(o, np.eye(4) if _off(M, Ma if o == ra else Mb) < 2e-3 else T, label)
    # 底座的孔跟著齒輪走
    grow = {}
    for j, ra, rb in js:
        if j["kind"] != "hole":
            continue
        Ma, Mb = D.get(ra, np.eye(4)) @ world(P, j["a"]), world(P, j["b"])
        Tb = D.get(rb, np.eye(4)) @ Mb
        z, w = Tb[:3, 2], Ma[:3, 3] - Tb[:3, 3]
        e = w - z * (w @ z)
        if np.abs(e).max() > .005:
            n = P.raw_node(j["b"])
            up = Tb @ np.linalg.inv(assembly.mat(P.ev.vals[j["b"]].loc))  # 父節點的世界變換
            edits.append({"id": j["b"], "pos": [r4(v) for v in up[:3, :3].T @ e]})
            grow.setdefault(rb, []).append((Tb[:3, 3] + e, P.ev.num(n["p"], "d", 5) / 2 + 5))
        j["ax"] = r4(-(w @ z))
    for rb, pts in grow.items():
        i = rb
        while P.node(i)["type"] != "box" and P.node(i).get("in"):
            i = P.node(i)["in"][0]
        n = P.node(i)
        if n["type"] != "box" or not all(automate.is_num(n["p"].get(k, 0)) for k in "lw"):
            continue
        M = D.get(rb, np.eye(4)) @ world(P, i)
        half = np.array([P.ev.num(n["p"], k, 20) / 2 for k in "lw"])
        q = [((np.linalg.inv(M) @ [*p, 1])[:2], r) for p, r in pts]
        lo, hi = np.min([-half, *(p - r for p, r in q)], axis=0), np.max([half, *(p + r for p, r in q)], axis=0)
        add, mid = hi - lo - 2 * half, (hi + lo) / 2
        if add.max() > .01:
            v = assembly.mat(P.ev.vals[i].loc)[:3, :3] @ [*mid, 0]
            edits.append({"id": i, "pos": [r4(t) for t in v], "p": {"l": r4(add[0]), "w": r4(add[1])}})
    return {"moves": [{"id": i, "m": M.T.ravel().tolist()} for i, M in D.items() if not still(M)], "edits": edits,
            "joints": [j for j in doc.get("joints") or []], "conflicts": [list(q) for q in {tuple(q) for q in why}]}
