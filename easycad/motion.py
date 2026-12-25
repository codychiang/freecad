"""運動設定：把節點的 motion 欄位求值，供畫面播放與 Blender 動畫共用。

ratio 為驅動件每轉 1 圈時的圈數（負數反向）。
rotate：繞指定軸心旋轉。planet：各實體繞軸心公轉 ratio 圈，同時自轉 spin 圈（對靜止座標）。
slide：沿軸向往復，行程 stroke，每圈 ratio 次。
"""
from .expr import ExprError

AXES = {"x": (1.0, 0.0, 0.0), "y": (0.0, 1.0, 0.0), "z": (0.0, 0.0, 1.0)}
KINDS = ("rotate", "planet", "slide")
MAX_TURNS = 60


def kind_of(node):
    k = (node.get("motion") or {}).get("kind")
    return k if k in KINDS else None


def _pivot(shape, loc, axis):
    """自轉中心：形狀原點落在外形內就用原點（齒輪等），否則用外框中心。"""
    b, o = shape.moved(loc).bounding_box(), (loc * shape.location).position
    lo, hi, o = [*b.min], [*b.max], [*o]
    inside = all(lo[i] <= o[i] <= hi[i] for i in range(3) if "xyz"[i] != axis)
    return o if inside else [(p + q) / 2 for p, q in zip(lo, hi)]


def resolve(ev, nid, parts):
    """回傳 {kind, axis, c, ratio, spin?, pivots?, stroke?}；未設定則 None。"""
    m = ev.nodes[nid].get("motion")
    kind = kind_of(ev.nodes[nid])
    if not kind:
        return None
    axis = m.get("axis") if m.get("axis") in AXES else "z"
    out = {"kind": kind, "axis": axis, "c": [ev.num(m, k, 0) for k in ("cx", "cy", "cz")], "ratio": ev.num(m, "ratio", 1)}
    if kind == "planet":
        out["spin"] = ev.num(m, "spin", 1)
        out["pivots"] = [_pivot(s, loc, axis) for _, s, loc, *_ in parts]
    if kind == "slide":
        out["stroke"] = ev.num(m, "stroke", 20)
    return out


def period(motions):
    """所有零件同時回到起點所需的驅動圈數；太長或無法整除時回傳 None。"""
    r = [m[k] for m in motions for k in ("ratio", "spin") if k in m]
    for n in range(1, MAX_TURNS + 1):
        if all(abs(x * n - round(x * n)) < 1e-6 for x in r):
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
