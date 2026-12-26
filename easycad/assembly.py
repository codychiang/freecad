"""組裝資訊與列印排版。

列印排版：只取要列印的零件，逐一選擇擺放面、貼到列印床並排開；外購件列成清單。
"""
import zipfile
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from . import bambu, library, meshio
from .engine import LRU, PROGRESS, FeatureError

BUY_CATS = {"電子", "螺帽", "馬達・致動", "軸承", "墊圈", "型材", "銷・鍵・扣環", "螺絲"}
BUY_PARTS = {"gt2", "shaft", "stepshaft", "leadscrew", "leadnut", "coupling", "spring", "tspring", "hinge", "caster", "levelfoot", "foot", "magnet"}
PATTERNS = {"polar", "linear", "mirror"}
GAP, MARGIN = 6.0, 5.0
FACES = {"x+": (1, 0, 0), "x-": (-1, 0, 0), "y+": (0, 1, 0), "y-": (0, -1, 0), "flip": (0, 0, 1), "keep": (0, 0, -1)}
PRINT_FORMATS = ("3mf", "stl", "obj")
_MESH, _LAY = LRU(400), LRU(800)


# ---------- 組成 ----------
def leaves(ev, nid):
    """與 ev.parts(nid) 同順序的來源節點，群組會展開；整組原位列印的視為一件。"""
    node = ev.nodes[nid]
    if node.get("lay") == "whole":
        return [nid] * len(ev.parts(nid))
    if node["type"] == "group" and nid in ev.vals:
        return [q for c in node.get("in", []) for q in leaves(ev, c)]
    return [nid] * len(ev.parts(nid))


def source(ev, nid):
    """陣列／鏡射的原始節點。"""
    while ev.nodes[nid]["type"] in PATTERNS and ev.nodes[nid].get("in"):
        nid = ev.nodes[nid]["in"][0]
    return nid


def info(ev, leaf):
    """{std: 是否為市售標準件, buy: 是否預設外購, dir: 螺絲抽出方向或 None}"""
    src = ev.nodes[source(ev, leaf)]
    p = src.get("p", {})
    spec = library.PARTS.get(p.get("part")) if src["type"] == "part" else None
    if not spec:
        return {"std": False, "buy": False, "dir": None}
    std = spec["cat"] in BUY_CATS or spec["id"] in BUY_PARTS
    buy = std and not p.get("thread")
    d = None
    if spec["cat"] == "螺絲":
        loc = ev.vals[leaf].loc
        nid = leaf
        while ev.nodes[nid]["type"] in PATTERNS:
            nid = ev.nodes[nid]["in"][0]
            loc = loc * ev.vals[nid].loc
        d = (mat(loc)[:3, 2].round(6) + 0.0).tolist()
    return {"std": std, "buy": buy, "dir": d}


def mat(loc):
    t = loc.wrapped.Transformation()
    return np.array([[t.Value(r, c) for c in range(1, 5)] for r in range(1, 4)] + [[0, 0, 0, 1.0]])


# ---------- 擺放方向 ----------
def tri_mesh(h, shape):
    m = _MESH.hit(h)
    if m is None:
        v, t, _ = meshio.solid_mesh(shape, "normal")
        _MESH.put(h, m := (v, t))
    return m


def down(d):
    """把方向 d 轉到 -Z 的旋轉矩陣。"""
    d = np.asarray(d, float) / np.linalg.norm(d)
    z = np.array([0, 0, -1.0])
    c = float(d @ z)
    if c > 1 - 1e-9:
        return np.eye(3)
    if c < -1 + 1e-9:
        return np.diag([1.0, -1.0, -1.0])
    k = np.cross(d, z)
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + K + K @ K / (1 + c)


def judge(v, t, R, stack=False):
    """回傳 (成本, 懸空投影面積)。支撐體積越少、貼床面積越大、越矮越好。"""
    p = (v @ R.T)[t]
    p[..., 2] -= p[..., 2].min()
    n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]) / 2
    a = np.linalg.norm(n, axis=1)
    face = -n[:, 2]  # 朝下的投影面積
    bed = (p[..., 2] < .05).all(1) & (face > 0)
    over = (face > .75 * a) & ~bed
    over[over] = _unbridged(p[over], t[over], len(v))
    if stack and over.any():
        over[over] = ~_rested(p[over].mean(1), p[n[:, 2] > .999 * a])
    contact, height = face[bed].sum(), p[..., 2].max()
    foot = np.prod(np.ptp(p[..., :2].reshape(-1, 2), axis=0))
    cost = (face[over] * p[over, :, 2].mean(1)).sum() + 5 * height - 2 * contact
    if contact < max(8, .02 * foot):  # 站不穩
        cost += .3 * foot * height
    return cost, float(face[over].sum())


def _rested(c, up):
    """懸空面是否直接貼在另一件的水平頂面上（多色疊合件）。c = 三角形中心，up = 朝上的三角形。"""
    out = np.zeros(len(c), bool)
    for i, q in enumerate(c):
        f = up[np.abs(up[:, 0, 2] - q[2]) < .05][..., :2]
        d = f - q[:2]
        s = [d[:, k, 0] * d[:, (k + 1) % 3, 1] - d[:, k, 1] * d[:, (k + 1) % 3, 0] for k in range(3)]
        out[i] = ((s[0] >= 0) & (s[1] >= 0) & (s[2] >= 0)).any()
    return out


def _unbridged(p, t, nv, span=10.0):
    """標出真正需要支撐的懸空面：短邊在 span 以內的區塊（小孔頂、螺牙）可直接橋接，不算。"""
    keep = np.zeros(len(t), bool)
    if not len(t):
        return keep
    ij = np.concatenate([t[:, [0, 1]], t[:, [1, 2]]])
    _, lab = connected_components(coo_matrix((np.ones(len(ij)), ij.T), (nv, nv)), directed=False)
    lab = lab[t[:, 0]]
    for k in np.unique(lab):
        q = lab == k
        if np.ptp(p[q][..., :2].reshape(-1, 2), axis=0).min() > span:
            keep |= q
    return keep


def orient(key, v, t, lay):
    hit = _LAY.hit(key)
    if hit is not None:
        return hit
    if lay in FACES or lay == "whole":
        R = down(FACES.get(lay, (0, 0, -1)))
        best = (R, judge(v, t, R, lay == "whole")[1])
    else:
        n = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]])
        a = np.linalg.norm(n, axis=1)
        u, idx = np.unique((n[a > 1e-12] / a[a > 1e-12, None]).round(3), axis=0, return_inverse=True)
        w = np.bincount(idx.ravel(), a[a > 1e-12])
        cand = [FACES["keep"], *(FACES[k] for k in ("flip", "x+", "x-", "y+", "y-")), *u[np.argsort(-w)[:14]]]
        scored = []
        for i, d in enumerate(cand):
            R = down(d)
            c, o = judge(v, t, R)
            scored.append((c - (1 if i == 0 else 0), i, R, o))  # 同分時維持原方向
        _, _, R, o = min(scored, key=lambda q: q[:2])
        best = (R, o)
    _LAY.put(key, best)
    return best


# ---------- 排版 ----------
def choices(ev, us, buy):
    """勾選清單：每種零件一列，依模型順序排列（勾選後位置不變）。"""
    rows = {}
    for u in us:
        r = rows.setdefault(u["src"], {"ids": [], "src": u["src"], "name": ev.nodes[u["src"]].get("name", u["src"]), "count": 0, "print": True})
        r["count"] += 1
        if u["leaf"] not in r["ids"]:
            r["ids"].append(u["leaf"])
    order, out = list(ev.nodes), [*rows.values(), *({**b, "print": False} for b in buy)]
    for r in out:
        r["std"] = info(ev, r["src"])["std"]
    return sorted(out, key=lambda r: order.index(r["src"]))


def units(ev, ids=None):
    """(要列印的單元, 外購清單)。單元 = {id, name, parts:[(h, shape, 4x4, 顏色)]}"""
    used, out, buy = ev.consumed(), [], {}
    hidden_layers = {l["id"] for l in ev.doc.get("layers", []) if l.get("visible") is False}
    for nid, node in ev.nodes.items():
        if node["type"] == "sketch" or (nid not in ids if ids else nid in used or not node.get("visible", True) or node.get("layer") in hidden_layers):
            continue
        if nid in ev.errors:
            raise FeatureError(f"「{node.get('name', nid)}」有錯誤，請先修正再排版")
        groups = {}
        for leaf, p in zip(leaves(ev, nid), ev.parts(nid)):
            groups.setdefault(leaf, []).append(p)
        for leaf, ps in groups.items():
            ln = ev.nodes[leaf]
            name = ln.get("name", leaf)
            make = ln.get("make") or node.get("make") or ("buy" if info(ev, leaf)["buy"] else "print")
            src = source(ev, leaf)
            if make == "buy":
                solids = lambda i: 1 if ev.nodes[i]["type"] == "group" else len(ev.vals[i].local.solids())
                b = buy.setdefault(src, {"ids": [], "src": src, "name": ev.nodes[src].get("name", src), "count": 0})
                b["ids"].append(leaf)
                b["count"] += max(1, round(solids(leaf) / max(solids(src), 1)))
                continue
            lay = node.get("lay") or ln.get("lay") or "auto"
            if lay == "whole" or ev.vals[leaf].parts:  # 原位列印與多色零件是一整件
                out.append({"id": nid, "leaf": leaf, "src": src, "name": name, "lay": lay, "parts": [(h, s, mat(loc), c) for h, s, loc, c, _ in ps]})
                continue
            many = [(h if len(ss) == 1 else f"{h}-p{i}", s, mat(loc), c) for h, sh, loc, c, _ in ps for ss in [sh.solids()] for i, s in enumerate(ss)]
            for i, q in enumerate(many):
                out.append({"id": nid, "leaf": leaf, "src": src, "name": f"{name} {i + 1}" if len(many) > 1 else name, "lay": lay, "parts": [q]})
    return out, list(buy.values())


def layout(ev, bed=(220, 220), ids=None, tower=None):
    """每個單元加上 T（世界→列印床，各盤中心為原點）、plate、size、support、over。
    tower=(寬, 深)：在右後角為換料塔留空；放不下的大件單獨不留（tight）。文件含 whole=True 時整組維持組裝位置原位列印。"""
    bw, bd_ = (min(max(float(x), 50), 2000) for x in bed)
    us, buy = units(ev, ids)
    if ev.doc.get("whole") and len(us) > 1:
        us = [{"id": us[0]["id"], "leaf": us[0]["leaf"], "src": us[0]["src"], "name": ev.doc.get("name") or us[0]["name"],
               "lay": "whole", "parts": [p for u in us for p in u["parts"]]}]
    for i, u in enumerate(us):
        PROGRESS.update(step="排列零件", name=u["name"], i=i, n=len(us))
        vs, ts, off = [], [], 0
        for h, s, m, _ in u["parts"]:
            v, t = tri_mesh(h, s)
            vs.append(v @ m[:3, :3].T + m[:3, 3])
            ts.append(t + off)
            off += len(v)
        v, t = np.concatenate(vs), np.concatenate(ts)
        R, over = orient((tuple(p[0] for p in u["parts"]), u["parts"][0][2][:3, :3].round(6).tobytes(), u["lay"]), v, t, u["lay"])
        w = np.ptp(v @ R.T, axis=0)
        W, D = bw - 2 * MARGIN, bd_ - 2 * MARGIN
        for ang in ((90, 0) if w[1] > w[0] + .01 else (0, 90)) + (45, 135):  # 橫放；太長再試斜放
            c, s = np.cos(np.radians(ang)), np.sin(np.radians(ang))
            Q = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]]).round(12) @ R
            p = v @ Q.T
            size = np.ptp(p, axis=0)
            if size[0] <= W + 1e-6 and size[1] <= D + 1e-6:
                u["over"] = False
                break
        else:
            Q, u["over"] = R, True
            p = v @ Q.T
            size = np.ptp(p, axis=0)
        u |= {"R": Q, "lo": p.min(0), "size": size, "support": over > 40}
    plates = []
    for u in sorted(us, key=lambda q: (-q["size"][1], -q["size"][0])):  # 層架式排列
        w, d = u["size"][:2]
        room = lambda pl, y: W - tower[0] if pl["tower"] and y + d > D - tower[1] else W  # 該列可用寬度
        for k, pl in enumerate([] if u["over"] else plates):
            if pl["solo"]:
                continue
            row = next((r for r in pl["rows"] if r["x"] + w <= r["w"] + 1e-6 and d <= r["d"] + 1e-6), None)
            if not row and pl["y"] + d <= D + 1e-6 and w <= room(pl, pl["y"]) + 1e-6:
                row = {"x": 0.0, "y": pl["y"], "d": d, "w": room(pl, pl["y"])}
                pl["rows"].append(row)
                pl["y"] += d + GAP
            if row:
                break
        else:
            pl = {"tower": bool(tower), "solo": u["over"]}
            pl["tower"] = pl["tower"] and w <= room(pl, 0) + 1e-6
            row = {"x": 0.0, "y": 0.0, "d": d, "w": room(pl, 0)}
            plates.append(pl | {"rows": [row], "y": d + GAP})
            k = len(plates) - 1
        u["plate"], u["at"] = k, (row["x"], row["y"])
        row["x"] += w + GAP
    for k in range(len(plates)):  # 每盤內容置中
        mine = [u for u in us if u["plate"] == k]
        cx = max(u["at"][0] + u["size"][0] for u in mine) / 2
        cy = max(u["at"][1] + u["size"][1] for u in mine) / 2
        if plates[k]["tower"]:  # 避開換料塔：內容不深時在塔前方置中，否則靠左前
            deep = 2 * cy > D - tower[1]
            cx, cy = (W / 2, D / 2) if deep else (cx, cy + tower[1] / 2)
        for u in mine:
            u["T"], u["tight"] = np.eye(4), bool(tower) and not plates[k]["tower"]
            u["T"][:3, :3] = u["R"]
            u["T"][:3, 3] = [u["at"][0] - cx - u["lo"][0], u["at"][1] - cy - u["lo"][1], -u["lo"][2]]
    return us, buy, len(plates), (bw, bd_)


def export_print(ev, fmt, path: Path, bed, quality="fine", ids=None, title="EasyCAD", studio=None):
    """輸出列印排版；多盤時每盤一個檔案，包成 zip（studio：Bambu Studio 專案，各盤都在同一個檔案）。座標以列印床左前角為原點。"""
    if fmt not in PRINT_FORMATS:
        raise FeatureError("列印排版只支援 3MF、STL、OBJ")
    us, _, n, (bw, bd_) = layout(ev, bambu.BED if studio else bed, ids, bambu.TOWER if studio else None)
    if not us:
        raise FeatureError("沒有要列印的零件，請在「製作」把零件設為列印")
    big = [u["name"] for u in us if u["over"]]
    if big:
        raise FeatureError(f"超出列印床：{'、'.join(big[:3])}。請換較大的列印床或分割零件")
    if quality not in meshio.QUALITY:
        quality = "fine"
    write = {"3mf": lambda m, p: meshio.write_3mf(m, p, title), "stl": meshio.write_stl, "obj": meshio.write_obj}[fmt]
    files, plates = [], []
    for k in range(n):
        ms, groups = [], []
        for u in (u for u in us if u["plate"] == k):
            zs, grp = [], []
            for h, s, m, c in u["parts"]:
                v, t, nn = meshio.solid_mesh(s, quality)
                M = u["T"] @ m
                v = v @ M[:3, :3].T + M[:3, 3] + [bw / 2, bd_ / 2, 0]
                zs.append(v[:, 2].min())
                grp.append({"v": v, "t": t, "n": nn @ M[:3, :3].T, "name": u["name"], "color": (c or "#9aa7b8").lower(), "material": ""})
            for m in grp:
                m["v"][:, 2] -= min(zs)  # 精度不同時仍貼齊床面
            ms.extend(grp)
            groups.append(grp)
        if studio:
            plates.append(groups)
            continue
        p = path if n == 1 else path.with_name(f"{path.stem}-第{k + 1}盤.{fmt}")
        write(ms, p)
        files.append(p)
        if fmt == "obj" and n > 1:
            files.append(p.with_suffix(".mtl"))
    if studio:
        return bambu.write(plates, path, title, **studio)
    if n == 1:
        return path
    z = path.with_suffix(".zip")
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as f:
        for p in files:
            f.write(p, p.name)
            p.unlink()
    return z
