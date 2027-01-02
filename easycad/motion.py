"""運動設定：把節點的 motion 欄位求值，供畫面播放與 Blender 動畫共用。

ratio 為驅動件每轉 1 圈時的圈數（負數反向）。
rotate：繞指定軸心旋轉。planet：各實體繞軸心公轉 ratio 圈，同時自轉 spin 圈（對靜止座標）。
slide：沿軸向往復，行程 stroke，每圈 ratio 次。swing：繞軸心來回擺動 angle 度，每圈 ratio 次。
path（公式運動）：以圈數 t、角度 q=360*t 寫出位置 x、y、z 與轉角 a（度），let 可先定義中間變數，
每 turns 圈重複；畫面上的位置為 t=0。用於連桿、間歇機構等非正弦運動。
slide 與 swing 的位移為 (1 - cos)/2，phase 為起始相位（圈），畫面上的位置即該相位的位置。
"""
import math

import numpy as np

from .expr import ExprError, evaluate

AXES = {"x": (1.0, 0.0, 0.0), "y": (0.0, 1.0, 0.0), "z": (0.0, 0.0, 1.0)}
KINDS = ("rotate", "planet", "slide", "swing", "path")
MAX_TURNS = 60
STEPS = 120  # 公式運動每圈取樣數；播放與 Blender 都在樣本間線性內插
_TABLE = {}


def kind_of(node):
    k = (node.get("motion") or {}).get("kind")
    return k if k in KINDS else None


def _pivot(shape, loc, axis):
    """自轉中心：形狀原點落在外形內就用原點（齒輪等），否則用外框中心。"""
    b, o = shape.moved(loc).bounding_box(), (loc * shape.location).position
    lo, hi, o = [*b.min], [*b.max], [*o]
    inside = all(lo[i] <= o[i] <= hi[i] for i in range(3) if "xyz"[i] != axis)
    return o if inside else [(p + q) / 2 for p, q in zip(lo, hi)]


def _sample(let, exprs, turns, env):
    """公式運動的樣本表 [[dx, dy, dz, 度], …]，相對於 t=0，共 turns*STEPS+1 列。"""
    key = (let, exprs, turns, tuple(sorted(env.items())))
    if key in _TABLE:
        return _TABLE[key]
    ek = (let, turns, key[3])
    if ek not in _TABLE:
        rows = []
        lines = [s.split("=", 1) for s in let.replace("\n", ";").split(";") if s.strip()]
        if any(len(q) != 2 or not q[0].strip().isidentifier() for q in lines):
            raise ExprError("中間變數請寫成「名稱=算式」，以分號隔開")
        for i in range(turns * STEPS + 1):
            e = {**env, "t": i / STEPS, "q": 360 * i / STEPS}
            for n, x in lines:
                e[n.strip()] = evaluate(x, e)
            rows.append(e)
        _TABLE[ek] = rows
    v = np.array([[evaluate(x, e) for x in exprs] for e in _TABLE[ek]], float)
    for col in range(3, v.shape[1]):
        v[:, col] = np.unwrap(v[:, col], period=360)
    v -= v[0]
    if np.abs(v[-1, :3]).max() > 1e-3 or any(abs(math.remainder(v[-1, col], 360)) > 1e-3 for col in range(3, v.shape[1])):
        raise ExprError(f"第 {turns} 圈沒有回到起點，請調整「幾圈重複」")
    while len(_TABLE) > 400:
        _TABLE.pop(next(iter(_TABLE)))
    _TABLE[key] = out = v.round(5).tolist()
    return out


def sample_at(m, t):
    x = (t % m["turns"]) * STEPS
    i = min(int(x), len(m["s"]) - 2)
    return [a + (b - a) * (x - i) for a, b in zip(m["s"][i], m["s"][i + 1])]


def resolve(ev, nid, parts):
    """回傳 {kind, axis, c, ratio, spin?, pivots?, stroke?}；未設定則 None。"""
    m = ev.nodes[nid].get("motion")
    kind = kind_of(ev.nodes[nid])
    if not kind:
        return None
    axis = m.get("axis") if m.get("axis") in AXES else "z"
    if kind == "path":
        turns = max(1, min(MAX_TURNS, round(ev.num(m, "turns", 1))))
        has2 = m.get("axis2") in AXES and m.get("a2") not in (None, "")
        cols = ("x", "y", "z", "a", "a2") if has2 else ("x", "y", "z", "a")
        exprs = tuple(str(m.get(k) if m.get(k) not in (None, "") else 0) for k in cols)
        out = {"kind": kind, "axis": axis, "c": [ev.num(m, k, 0) for k in ("cx", "cy", "cz")], "turns": turns, "s": _sample(str(m.get("let") or ""), exprs, turns, ev.env)}
        if has2:
            out["axis2"] = m["axis2"]
        return out
    out = {"kind": kind, "axis": axis, "c": [ev.num(m, k, 0) for k in ("cx", "cy", "cz")], "ratio": ev.num(m, "ratio", 1)}
    if kind == "planet":
        out["spin"] = ev.num(m, "spin", 1)
        out["pivots"] = [_pivot(s, loc, axis) for _, s, loc, *_ in parts]
    if kind == "slide":
        out["stroke"] = ev.num(m, "stroke", 20)
    if kind == "swing":
        out["angle"] = ev.num(m, "angle", 30)
    if kind in ("slide", "swing"):
        out["phase"] = ev.num(m, "phase", 0)
    return out


def wave(m, t):
    """往復量（相對於起始位置，滿行程為 1）"""
    f = lambda x: (1 - math.cos(math.tau * x)) / 2
    return f(m["ratio"] * t + m["phase"]) - f(m["phase"])


def pose(m, k, t):
    """零件 k 在主動件 t 圈時的世界變換 4x4；與 static/js/motion.js 的 poseAt 相同。"""
    i = "xyz".index(m["axis"])

    def about(c, turns, ax=i):
        a, b, q = (ax + 1) % 3, (ax + 2) % 3, turns * math.tau
        M = np.eye(4)
        M[a, a] = M[b, b] = math.cos(q)
        M[b, a], M[a, b] = math.sin(q), -math.sin(q)
        M[:3, 3] = np.array(c) - M[:3, :3] @ c
        return M
    if m["kind"] == "path":
        dx, dy, dz, a, *rest = sample_at(m, t)
        M = about(m["c"], a / 360)
        if rest and "axis2" in m:
            M = M @ about(m["c"], rest[0] / 360, "xyz".index(m["axis2"]))
        M[:3, 3] += (dx, dy, dz)
        return M
    if m["kind"] == "slide":
        M = np.eye(4)
        M[i, 3] = m["stroke"] * wave(m, t)
        return M
    if m["kind"] == "swing":
        return about(m["c"], m["angle"] / 360 * wave(m, t))
    if m["kind"] == "rotate":
        return about(m["c"], m["ratio"] * t)
    p = np.array(m["pivots"][k])
    q = (about(m["c"], m["ratio"] * t) @ [*p, 1])[:3]
    M = about(p, m["spin"] * t)
    M[:3, 3] += q - p
    return M


def period(motions):
    """所有零件同時回到起點所需的驅動圈數；太長或無法整除時回傳 None。"""
    motions = list(motions)
    r = [m[k] for m in motions for k in ("ratio", "spin") if k in m]
    for n in range(1, MAX_TURNS + 1):
        if all(abs(x * n - round(x * n)) < 1e-6 for x in r) and all(n % m["turns"] == 0 for m in motions if "turns" in m):
            return n
    return None


def collect(ev):
    """所有可見頂層實體的運動。回傳 ({id: 運動}, {id: 錯誤}, 週期)"""
    used, out, errors = ev.consumed(), {}, {}
    for nid, node in ev.nodes.items():
        if nid in used or nid in ev.errors or node["type"] == "sketch" or not kind_of(node):
            continue
        try:
            out[nid] = resolve(ev, nid, ev.parts(nid))
        except (ExprError, ValueError) as e:
            errors[nid] = f"運動設定：{e}"
    return out, errors, period(out.values())
