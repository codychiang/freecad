"""參數化建模引擎：文件(JSON) → 特徵圖 → OpenCascade 實體。

文件節點：{id, type, name, visible, color, material, pos, rot, p:{參數}, in:[輸入節點id], sk:{草圖}}
"""
import hashlib
import json
import math
import tempfile
import threading
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path

import build123d as bd
import numpy as np

from . import library, sketch
from .expr import ExprError, evaluate, resolve_params
from .paths import CACHE

LOCK = threading.RLock()  # OCC 物件不可跨執行緒同時操作
BLOBS = CACHE / "blobs"
BLOBS.mkdir(parents=True, exist_ok=True)
SOLID_TYPES = (bd.Solid, bd.Compound)


class FeatureError(ValueError):
    """可直接顯示給使用者的錯誤。"""


@dataclass
class Val:
    kind: str                      # solid | sketch
    local: object                  # 未套用位置的形狀
    hash: str
    loc: object = field(default_factory=bd.Location)
    parts: list = None             # 多色零件：[(shape, color)]
    plane: object = None           # 草圖平面
    geo: list = None
    place: str = ""               # 位置的精確快取鍵
    _shape: object = None

    @property
    def shape(self):
        if self._shape is None:
            self._shape = self.local.moved(self.loc)
        return self._shape


class LRU(OrderedDict):
    def __init__(self, cap):
        super().__init__()
        self.cap = cap

    def hit(self, key):
        if key in self:
            self.move_to_end(key)
            return self[key]
        return None

    def put(self, key, value):
        self[key] = value
        self.move_to_end(key)
        while len(self) > self.cap:
            self.popitem(last=False)


CACHE_VAL = LRU(600)


def digest(*items):
    return hashlib.sha1(json.dumps(items, sort_keys=True, default=str).encode()).hexdigest()[:20]


def as_solid(x, what="結果"):
    """把各種布林運算輸出整理成單一 Solid 或 Compound。"""
    if x is None:
        raise FeatureError(f"{what}沒有實體")
    items = list(x) if isinstance(x, (list, tuple)) else [x]
    solids = [s for i in items for s in i.solids()]
    if 1 < len(solids) < 50:  # 去除布林運算殘留的零體積碎片
        solids = [s for s in solids if s.volume > 1e-9]
    if not solids:
        raise FeatureError(f"{what}是空的，請檢查物件是否相交")
    return solids[0] if len(solids) == 1 else bd.Compound(solids)


def fuse_all(shapes):
    shapes = list(shapes)
    if len(shapes) == 1:
        return shapes[0]
    # 陣列的成員可能互相重疊，拆成單一實體再合併，否則 OCC 會漏掉零件
    ss = [q for s in shapes for q in s.solids()]
    low = max(q.volume for q in ss) * .999
    ok = lambda r: r.is_valid and r.volume >= low
    try:
        out = as_solid(ss[0].fuse(*ss[1:]))
        if ok(out):
            return out
    except FeatureError:
        out = None
    step = ss[0]  # 一次合併失敗時改為逐一合併
    for q in ss[1:]:
        step = as_solid(step.fuse(q))
    if ok(step) or out is None:
        return step
    return out


def cut_all(a, tools):
    ts = [q for s in tools for q in s.solids()]
    out = as_solid(a.cut(*ts), "切除後")
    if out.is_valid and out.volume <= a.volume * 1.001:
        return out
    step = a
    for q in ts:
        step = as_solid(step.cut(q), "切除後")
    return step


# ---------- 幾何參照（面/邊的特徵比對，尺寸改變後仍能找回） ----------
def _bbox(shape):
    from .meshio import bounds
    return bounds(shape)


def _norm(c, bb):
    lo, hi = bb
    return [(c[i] - lo[i]) / (hi[i] - lo[i]) if hi[i] - lo[i] > 1e-9 else 0.5 for i in range(3)]


def describe_edge(e):
    t = e.geom_type.name
    if t == "CIRCLE":
        c = e.arc_center
        d = e.normal()
        return {"t": t, "c": [*c], "d": [*d], "s": e.length, "r": e.radius}
    m = e.position_at(0.5)
    d = e.tangent_at(0.5)
    return {"t": t, "c": [*m], "d": [*d], "s": e.length}


def describe_face(f, mesh=None):
    """mesh=(頂點, 三角形) 時自由曲面以網格估算，避免緩慢的精確積分。"""
    t = f.geom_type.name
    if mesh and t not in ("PLANE", "CYLINDER", "CONE", "SPHERE", "TORUS") and len(mesh[1]):
        v, tri = mesh
        n = f.normal_at()
        cr = np.cross(v[tri[:, 1]] - v[tri[:, 0]], v[tri[:, 2]] - v[tri[:, 0]])
        return {"t": t, "c": ((v.min(0) + v.max(0)) / 2).tolist(), "d": [*n], "s": float(np.linalg.norm(cr, axis=1).sum() / 2)}
    c = f.center(bd.CenterOf.BOUNDING_BOX) if t != "PLANE" else f.center()
    n = f.normal_at()
    out = {"t": t, "c": [*c], "d": [*n], "s": f.area}
    if t in ("CYLINDER", "SPHERE"):
        out["r"] = f.radius
    return out


def match_ref(shape, ref, kind):
    """以類型、位置、方向、大小找出最接近的面或邊。"""
    items = shape.faces() if kind == "face" else shape.edges()
    fn = describe_face if kind == "face" else describe_edge
    bb = _bbox(shape)
    old_bb = ref.get("bb") or bb
    rn = _norm(ref["c"], old_bb)
    diag = math.dist(*bb) or 1
    best, score = None, 1e9
    for it in items:
        if it.geom_type.name != ref["t"]:
            continue
        d = fn(it)
        dot = sum(a * b for a, b in zip(d["d"], ref["d"]))
        align = (1 - dot) if kind == "face" else (1 - abs(dot))
        pos = min(math.dist(_norm(d["c"], bb), rn), math.dist(d["c"], ref["c"]) / diag)
        size = abs(d["s"] - ref["s"]) / max(d["s"], ref["s"], 1e-9)
        s = pos + 0.6 * align + 0.12 * size
        if s < score:
            best, score = it, s
    if best is None or score > 0.45:
        raise FeatureError("找不到原本選取的" + ("面" if kind == "face" else "邊線") + "，請重新選取")
    return best


def select_edges(shape, p):
    mode = p.get("edges", "pick")
    edges = shape.edges()
    if mode == "pick":
        refs = p.get("refs") or []
        if not refs:
            raise FeatureError("尚未選取邊線")
        out = []
        for r in refs:
            e = match_ref(shape, r, "edge")
            if not any(e.is_same(o) for o in out):
                out.append(e)
        return out
    lo, hi = _bbox(shape)
    tol = 1e-4 * (math.dist(lo, hi) or 1)

    def flat_at(e, z):
        # 不用包圍盒：OCC 對圓弧的包圍盒偶有誤差，會漏選
        return all(abs((e @ (k / 8)).Z - z) < tol for k in range(9))

    tests = {
        "all": lambda e: True,
        "top": lambda e: flat_at(e, hi[2]),
        "bottom": lambda e: flat_at(e, lo[2]),
        "ends": lambda e: flat_at(e, hi[2]) or flat_at(e, lo[2]),
        "vertical": lambda e: e.geom_type.name == "LINE" and abs((e % 0.5).Z) > 0.999,
        "circle": lambda e: e.geom_type.name == "CIRCLE",
    }
    if mode not in tests:
        raise FeatureError("未知的邊線選取方式")
    out = [e for e in edges if tests[mode](e)]
    if not out:
        raise FeatureError("沒有符合條件的邊線")
    return out


def face_plane(f):
    if f.geom_type.name != "PLANE":
        raise FeatureError("請選取平面")
    n, c = f.normal_at(), f.center()
    if abs(n.Z) > 0.999:
        x = bd.Vector(1, 0, 0)
    else:
        x = bd.Vector(0, 0, 1).cross(n).normalized()
    return bd.Plane(origin=c, x_dir=x, z_dir=n)


# ---------- 標準孔尺寸：通孔(中等)、沉頭孔徑/深、錐孔徑、攻牙底孔 ----------
HOLES = {
    "M2": (2.4, 4.4, 2.2, 4.4, 1.6), "M2.5": (2.9, 5.5, 2.7, 5.5, 2.05), "M3": (3.4, 6.5, 3.3, 6.5, 2.5),
    "M4": (4.5, 8, 4.4, 9, 3.3), "M5": (5.5, 10, 5.4, 11, 4.2), "M6": (6.6, 11, 6.5, 13, 5.0),
    "M8": (9, 15, 8.6, 17, 6.8), "M10": (11, 18, 10.8, 21, 8.5), "M12": (13.5, 20, 13, 25, 10.2),
    "M16": (17.5, 26, 17.5, 32, 14.0), "M20": (22, 33, 21.5, 39, 17.5),
}


class Evaluator:
    def __init__(self, doc):
        self.doc = doc
        self.nodes = {n["id"]: n for n in doc.get("nodes", [])}
        self.env, self.param_errors = resolve_params(doc.get("params", []))
        self.vals, self.errors, self.stack = {}, {}, []

    # --- 參數 ---
    def num(self, p, key, default=None, min=None, gt=None):
        v = p.get(key, default)
        if v is None or v == "":
            v = default
        if v is None:
            raise FeatureError(f"缺少參數 {key}")
        r = float(evaluate(v, self.env))
        if gt is not None and r <= gt:
            raise FeatureError(f"「{LABELS.get(key, key)}」必須大於 {gt:g}（目前 {r:g}）")
        if min is not None and r < min:
            raise FeatureError(f"「{LABELS.get(key, key)}」不可小於 {min:g}（目前 {r:g}）")
        return r

    def count(self, p, key, default=1, cap=500):
        n = int(round(self.num(p, key, default, min=1)))
        if n > cap:
            raise FeatureError(f"數量過多（上限 {cap}）")
        return n

    def resolved(self, node):
        """把所有參數求值，作為快取鍵。"""
        def walk(v, key=""):
            if isinstance(v, dict):
                return {k: walk(x, k) for k, x in v.items()}
            if isinstance(v, list):
                return [walk(x, key) for x in v]
            if isinstance(v, str) and key not in TEXT_KEYS:
                try:
                    return evaluate(v, self.env)
                except ExprError:
                    return v
            return v
        return walk(node.get("p", {}))

    # --- 求值 ---
    def get(self, nid):
        if nid in self.vals:
            return self.vals[nid]
        if nid not in self.nodes:
            raise FeatureError("來源物件已被刪除")
        name = self.nodes[nid].get("name", nid)
        if nid in self.errors:
            raise FeatureError(f"上游「{name}」有錯誤")
        if nid in self.stack:
            raise FeatureError("特徵循環引用")
        self.stack.append(nid)
        try:
            v = self._eval(self.nodes[nid])
            self.vals[nid] = v
            return v
        except (FeatureError, ExprError, library.PartError) as e:
            self.errors[nid] = str(e)
        except Exception as e:  # OCC 核心的各種例外
            self.errors[nid] = friendly(self.nodes[nid]["type"], e)
        finally:
            self.stack.pop()
        raise FeatureError(f"上游「{name}」有錯誤")

    def location(self, node):
        pos = [float(evaluate(v, self.env)) for v in node.get("pos") or (0, 0, 0)]
        rot = [float(evaluate(v, self.env)) for v in node.get("rot") or (0, 0, 0)]
        return pos, rot

    def _eval(self, node):
        t = node["type"]
        if t not in BUILDERS:
            raise FeatureError(f"未知的特徵類型：{t}")
        ins = [self.get(i) for i in node.get("in", [])]
        p = node.get("p", {})
        if node.get("off"):  # 停用的特徵：直接沿用主體
            base = next((v for v in ins if v.local is not None and v.kind != "sketch"), None)
            if base is None:
                raise FeatureError("此特徵沒有主體，無法停用")
            return base
        ref_node = (p.get("ref") or {}).get("node") if t == "sketch" else None
        ref_hash = None
        if ref_node and p.get("plane") == "face":
            r = self.get(ref_node)
            ref_hash = [r.hash, r.place]
        sk = None
        if t == "sketch":
            sk = json.loads(json.dumps(node.get("sk") or {}))
            for c in sk.get("constraints", []):
                if c.get("value") is not None:
                    c["value"] = evaluate(c["value"], self.env)
        key = digest(t, self.resolved(node), [[i.hash, i.place] for i in ins], ref_hash, sk)
        pos, rot = ([0, 0, 0], [0, 0, 0]) if t == "sketch" else self.location(node)
        loc = bd.Location(tuple(pos), tuple(rot))

        base = CACHE_VAL.hit(key)
        if base is None:
            PROGRESS["name"] = node.get("name", "")
            out = BUILDERS[t](self, node, p, ins)
            if isinstance(out, Val):
                base = out
                base.hash = key
            elif isinstance(out, list):  # 多色零件
                shape = out[0][0] if len(out) == 1 else bd.Compound([s for s, _ in out])
                base = Val("solid", shape, key, parts=out)
            else:
                base = Val("solid", out, key)
            CACHE_VAL.put(key, base)
        return Val(base.kind, base.local, key, loc, base.parts, base.plane, base.geo, repr((pos, rot)))

    def run(self):
        for i, nid in enumerate(self.nodes):
            PROGRESS.update(step="計算特徵", i=i, n=len(self.nodes))
            try:
                self.get(nid)
            except FeatureError:
                pass
        return self

    # --- 顯示／輸出用的零件清單 ---
    def parts(self, nid, parent=None, color=None):
        """展開群組與多色零件：[(hash, 未定位形狀, Location, color, 名稱)]"""
        node = self.nodes[nid]
        v = self.vals.get(nid)
        if v is None:
            return []
        loc = parent * v.loc if parent else v.loc
        color = color or node.get("color")
        if node["type"] == "group":
            return [q for c in node.get("in", []) for q in self.parts(c, loc, color)]
        if (node.get("motion") or {}).get("kind") == "planet" and not v.parts:  # 每個實體各自自轉，需分開
            solids = v.local.solids()
            if len(solids) > 1:
                return [(f"{v.hash}-s{i}", s, loc, color, f"{node.get('name', nid)} {i + 1}") for i, s in enumerate(solids)]
        if v.parts:
            name = node.get("name", nid)
            return [(f"{v.hash}-{i}", s, loc, color or c, f"{name} {i + 1}" if len(v.parts) > 1 else name)
                    for i, (s, c) in enumerate(v.parts)]
        return [(v.hash, v.local, loc, color, node.get("name", nid))]

    def consumed(self):
        return {i for n in self.nodes.values() for i in n.get("in", [])}


PROGRESS = {}  # 目前進度，供 /api/progress 顯示
TEXT_KEYS = {"text", "font", "part", "blob", "format", "filename", "plane", "op", "edges", "size", "kind",
             "extent", "axis", "line", "node", "t", "keep"}
LABELS = {"l": "長度", "w": "寬度", "h": "高度", "d": "直徑", "d1": "底部直徑", "d2": "頂部直徑", "r": "半徑",
          "n": "邊數", "t": "厚度", "height": "高度", "angle": "角度", "factor": "比例", "count": "數量",
          "do": "外徑", "di": "內徑", "thickness": "厚度", "size": "大小", "dist": "距離", "depth": "深度"}


def friendly(t, e):
    tips = {
        "fillet": "圓角失敗：半徑可能過大，或選到不適用的邊線",
        "chamfer": "倒角失敗：距離可能過大，或選到不適用的邊線",
        "shell": "薄殼失敗：厚度可能過大，請減少厚度或改選開口面",
        "sweep": "掃掠失敗：路徑轉彎過急或輪廓自我相交",
        "loft": "放樣失敗：請確認各草圖位於不同平面",
        "revolve": "旋轉失敗：輪廓不可跨越旋轉軸",
    }
    msg = str(e).strip()
    if isinstance(e, ValueError) and any("\u4e00" <= c <= "\u9fff" for c in msg):
        return msg
    return tips.get(t) or f"運算失敗：{msg.splitlines()[0][:120] if msg else type(e).__name__}"


# ================= 各類特徵 =================
BUILDERS = {}


def builder(name):
    def deco(fn):
        BUILDERS[name] = fn
        return fn
    return deco


def solid_in(ins, i=0):
    if len(ins) <= i or ins[i].kind != "solid":
        raise FeatureError("請指定實體作為來源")
    return ins[i].shape


def sketch_in(ins, i=0):
    if len(ins) <= i or ins[i].kind != "sketch":
        raise FeatureError("請指定草圖作為來源")
    return ins[i]


@builder("box")
def _box(ev, node, p, ins):
    l, w, h = (ev.num(p, k, 20, gt=0) for k in "lwh")
    return bd.Solid.make_box(l, w, h, bd.Plane((-l / 2, -w / 2, 0)))


@builder("cylinder")
def _cyl(ev, node, p, ins):
    a = ev.num(p, "angle", 360, gt=0)
    return bd.Solid.make_cylinder(ev.num(p, "d", 20, gt=0) / 2, ev.num(p, "h", 20, gt=0), angle=min(a, 360))


@builder("tube")
def _tube(ev, node, p, ins):
    do, di, h = ev.num(p, "do", 20, gt=0), ev.num(p, "di", 14, gt=0), ev.num(p, "h", 20, gt=0)
    if di >= do:
        raise FeatureError("內徑必須小於外徑")
    return library.tube(do, di, h)


@builder("cone")
def _cone(ev, node, p, ins):
    a, b, h = ev.num(p, "d1", 20, min=0), ev.num(p, "d2", 10, min=0), ev.num(p, "h", 20, gt=0)
    if abs(a - b) < 1e-9:
        return bd.Solid.make_cylinder(a / 2, h)
    return bd.Solid.make_cone(a / 2, b / 2, h)


@builder("sphere")
def _sphere(ev, node, p, ins):
    return bd.Solid.make_sphere(ev.num(p, "d", 20, gt=0) / 2)


@builder("torus")
def _torus(ev, node, p, ins):
    a, b = ev.num(p, "d1", 40, gt=0), ev.num(p, "d2", 8, gt=0)
    if b >= a:
        raise FeatureError("管徑必須小於環徑")
    return bd.Solid.make_torus(a / 2, b / 2)


@builder("prism")
def _prism(ev, node, p, ins):
    n = ev.count(p, "n", 6, 200)
    if n < 3:
        raise FeatureError("邊數至少為 3")
    return library.prism(library.ngon(n, ev.num(p, "d", 20, gt=0) / 2), ev.num(p, "h", 10, gt=0))


@builder("wedge")
def _wedge(ev, node, p, ins):
    l, w, h, t = ev.num(p, "l", 30, gt=0), ev.num(p, "w", 20, gt=0), ev.num(p, "h", 20, gt=0), ev.num(p, "t", 0, min=0)
    if t > l:
        raise FeatureError("頂部長度不可大於底部長度")
    pts = [(0, 0), (l, 0), (t, h), (0, h)] if t > 0 else [(0, 0), (l, 0), (0, h)]
    f = library.poly_face([(x - l / 2, 0, z) for x, z in pts])
    return bd.Solid.extrude(f, (0, w, 0)).moved(bd.Location((0, -w / 2, 0)))


@builder("text")
def _text(ev, node, p, ins):
    text = str(p.get("text") or "").strip()
    if not text:
        raise FeatureError("請輸入文字")
    if len(text) > 200:
        raise FeatureError("文字過長（上限 200 字）")
    c = bd.Compound.make_text(text, ev.num(p, "size", 10, gt=0), font=p.get("font") or "Microsoft JhengHei",
                              align=(bd.Align.CENTER, bd.Align.CENTER))
    h = ev.num(p, "h", 2, gt=0)
    return as_solid([bd.Solid.extrude(f, (0, 0, h)) for f in c.faces()], "文字")


@builder("part")
def _part(ev, node, p, ins):
    values = {}
    spec = library.PARTS.get(p.get("part"))
    if not spec:
        raise FeatureError(f"零件庫沒有「{p.get('part')}」")
    for q in spec["params"]:
        v = p.get(q["key"], q["default"])
        values[q["key"]] = float(evaluate(v, ev.env)) if q["type"] == "num" else v
    return library.build(p["part"], values)


@builder("import")
def _import(ev, node, p, ins):
    return load_blob(p["blob"], p["format"])


def load_blob(blob, fmt):
    path = BLOBS / Path(blob).name
    if not path.exists():
        raise FeatureError("匯入的檔案資料遺失，請重新匯入")
    if fmt in ("step", "stp"):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "in.step"
            f.write_bytes(path.read_bytes())
            return as_solid(bd.import_step(str(f)), "STEP 檔案")
    from .meshio import mesh_to_solid, read_mesh
    return mesh_to_solid(*read_mesh(path.read_bytes(), fmt))


# ---------- 草圖 ----------
def sketch_plane(ev, p):
    kind = p.get("plane", "XY")
    if kind == "face":
        ref = p.get("ref") or {}
        if not ref.get("node"):
            raise FeatureError("草圖尚未指定平面")
        pl = face_plane(match_ref(ev.get(ref["node"]).shape, ref, "face"))
    else:
        pl = {"XY": bd.Plane.XY, "XZ": bd.Plane.XZ, "YZ": bd.Plane.YZ}[kind]
    return pl.offset(ev.num(p, "offset", 0))


@builder("sketch")
def _sketch(ev, node, p, ins):
    pl = sketch_plane(ev, p)
    sk = node.get("sk") or {}
    if not sk.get("entities"):
        return Val("sketch", None, "", plane=pl, geo=[])
    geo = sketch.solved_geometry(sk, ev.env)
    edges = sketch.make_edges(geo)
    shape = bd.Compound([pl.from_local_coords(e) for e in edges]) if edges else None
    return Val("sketch", shape, "", plane=pl, geo=geo)


def profile_faces(s):
    if not s.geo:
        raise FeatureError("草圖是空的，請先繪製輪廓")
    return [s.plane.from_local_coords(f) for f in sketch.make_faces(s.geo)]


def apply_op(p, tool, ins):
    """新實體／接合／切除／交集。"""
    op = p.get("op", "new")
    if op == "new":
        return tool
    if len(ins) < 2:
        raise FeatureError("此操作需要目標實體")
    target = solid_in(ins, len(ins) - 1)
    if op == "join":
        return as_solid(target.fuse(tool))
    if op == "cut":
        return as_solid(target.cut(tool), "切除後")
    return as_solid(target.intersect(tool), "交集")


@builder("extrude")
def _extrude(ev, node, p, ins):
    s = sketch_in(ins)
    faces = profile_faces(s)
    n = s.plane.z_dir * (-1 if p.get("reverse") else 1)
    if p.get("extent") == "through" and p.get("op", "new") != "new":
        target = solid_in(ins, len(ins) - 1)
        lo, hi = _bbox(target)
        o = s.plane.origin
        h = 2 * math.dist(lo, hi) + max(math.dist((o.X, o.Y, o.Z), lo), math.dist((o.X, o.Y, o.Z), hi))
    else:
        h = ev.num(p, "height", 10, gt=0)
    taper = ev.num(p, "taper", 0)
    if abs(taper) >= 80:
        raise FeatureError("拔模角必須介於 -80 與 80 度之間")
    out = []
    for f in faces:
        if p.get("both"):
            f = f.moved(bd.Location(n * (-h / 2)))
        out.append(bd.Solid.extrude_taper(f, n * h, taper) if taper else bd.Solid.extrude(f, n * h))
    return apply_op(p, fuse_all(out), ins)


@builder("revolve")
def _revolve(ev, node, p, ins):
    s = sketch_in(ins)
    pl = s.plane
    kind = p.get("axis", "y")
    if kind == "line":
        sk = ev.nodes[node["in"][0]]["sk"]
        e = next((e for e in sk["entities"] if e["id"] == p.get("line") and e["type"] == "line"), None)
        if not e:
            raise FeatureError("請選擇草圖中的線作為旋轉軸")
        pts = sketch.solve(sk, ev.env)["points"]
        a, b = (pl.from_local_coords(bd.Vector(*pts[i], 0)) for i in e["p"])
        axis = bd.Axis(a, b - a)
    else:
        axis = bd.Axis(pl.origin, pl.x_dir if kind == "x" else pl.y_dir)
    ang = ev.num(p, "angle", 360, gt=0)
    tool = fuse_all([bd.Solid.revolve(f, min(ang, 360), axis) for f in profile_faces(s)])
    if tool.volume < 0:
        raise FeatureError("旋轉失敗：輪廓不可跨越旋轉軸")
    return apply_op(p, tool, ins)


@builder("loft")
def _loft(ev, node, p, ins):
    if len(ins) < 2:
        raise FeatureError("放樣至少需要兩個草圖")
    wires = []
    for i in range(len(ins)):
        wires.append(profile_faces(sketch_in(ins, i))[0].outer_wire())
    return as_solid(bd.Solid.make_loft(wires, bool(p.get("ruled"))))


@builder("sweep")
def _sweep(ev, node, p, ins):
    prof, path = sketch_in(ins, 0), sketch_in(ins, 1)
    wires = sketch.make_wires(path.geo)
    if len(wires) != 1:
        raise FeatureError("路徑必須是一條連續的線")
    wire = path.plane.from_local_coords(wires[0])
    if p.get("align", True):
        o, t = wire @ 0, wire % 0
        up = bd.Vector(0, 0, 1) if abs(t.Z) < 0.99 else bd.Vector(0, 1, 0)
        pl = bd.Plane(origin=o, x_dir=up.cross(t).normalized(), z_dir=t)
        faces = [pl.from_local_coords(f) for f in sketch.make_faces(prof.geo)]
    else:
        faces = profile_faces(prof)
    return fuse_all([as_solid(bd.Solid.sweep(f, wire, transition=bd.Transition.ROUND)) for f in faces])


# ---------- 修改 ----------
@builder("fillet")
def _fillet(ev, node, p, ins):
    s = solid_in(ins)
    return as_solid(s.fillet(ev.num(p, "r", 2, gt=0), select_edges(s, p)))


@builder("chamfer")
def _chamfer(ev, node, p, ins):
    s = solid_in(ins)
    return as_solid(s.chamfer(ev.num(p, "dist", 1, gt=0), None, select_edges(s, p)))


@builder("shell")
def _shell(ev, node, p, ins):
    s = solid_in(ins)
    t = ev.num(p, "thickness", 2, gt=0)
    faces = [match_ref(s, r, "face") for r in p.get("refs") or []]
    if len(s.solids()) != 1:
        raise FeatureError("薄殼只支援單一實體")
    s = s.solids()[0]
    if not faces:  # 無開口：挖空內部
        inner = s.offset_3d(None, -t, kind=bd.Kind.INTERSECTION)
        return as_solid(s.cut(inner))
    out = as_solid(s.hollow(faces, t if p.get("outward") else -t, kind=bd.Kind.INTERSECTION))
    if not out.is_valid:
        raise FeatureError("薄殼失敗：厚度可能過大")
    return out


@builder("hole")
def _hole(ev, node, p, ins):
    s = solid_in(ins)
    if not p.get("ref"):
        raise FeatureError("請點選要鑽孔的平面")
    pl = face_plane(match_ref(s, p["ref"], "face"))
    pts = p.get("points") or [[0, 0]]
    lo, hi = _bbox(s)
    kind, size = p.get("kind", "simple"), p.get("size", "M5")
    through = p.get("extent", "through") == "through"
    depth = 2 * math.dist(lo, hi) if through else ev.num(p, "depth", 10, gt=0)
    if size in HOLES:
        clear, cbd, cbh, csd, tap = HOLES[size]
    else:
        clear = tap = ev.num(p, "d", 5, gt=0)
        cbd, cbh, csd = clear * 1.8, clear, clear * 2
    d = tap if kind == "tapped" else clear
    tools = []
    for q in pts:
        x, y = (float(evaluate(v, ev.env)) for v in q)
        at = bd.Plane(pl.from_local_coords(bd.Vector(x, y, 0)), x_dir=pl.x_dir, z_dir=pl.z_dir * -1)
        t = bd.Solid.make_cylinder(d / 2, depth)
        if not through:  # 鑽尖 118 度
            t = t.fuse(bd.Solid.make_cone(d / 2, 0, d / 2 / math.tan(math.radians(59)), bd.Plane((0, 0, depth))))
        if kind == "cbore":
            t = t.fuse(bd.Solid.make_cylinder(cbd / 2, cbh))
        elif kind == "csink":
            t = t.fuse(bd.Solid.make_cone(csd / 2, d / 2, (csd - d) / 2))
        # 起點稍微高出表面，避免共面
        t = t.fuse(bd.Solid.make_cylinder({"cbore": cbd, "csink": csd}.get(kind, d) / 2, 0.01, bd.Plane((0, 0, -0.01))))
        tools.append(at.from_local_coords(as_solid(t)))
    return as_solid(s.cut(*tools), "鑽孔後")


@builder("scale")
def _scale(ev, node, p, ins):
    f = tuple(ev.num(p, k, 1, gt=0) for k in ("sx", "sy", "sz"))
    return as_solid(solid_in(ins).scale(f[0] if f[0] == f[1] == f[2] else f, about=(0, 0, 0)))


PLANES = {"XY": bd.Plane.XY, "XZ": bd.Plane.XZ, "YZ": bd.Plane.YZ}


def main_plane(ev, p, default="YZ"):
    pl = PLANES[p.get("plane", default)]
    o = ev.num(p, "offset", 0)
    return bd.Plane(origin={"XY": (0, 0, o), "XZ": (0, o, 0), "YZ": (o, 0, 0)}[p.get("plane", default)],
                    x_dir=pl.x_dir, z_dir=pl.z_dir)


@builder("mirror")
def _mirror(ev, node, p, ins):
    s = solid_in(ins)
    m = as_solid(s.mirror(main_plane(ev, p)))
    return as_solid(s.fuse(m)) if p.get("copy", True) else m


@builder("split")
def _split(ev, node, p, ins):
    s = solid_in(ins)
    pl = main_plane(ev, p, "XY")
    want_pos = p.get("keep", "pos") == "pos"
    # Plane.XZ 法向為 -Y，統一成「正向＝座標軸正方向」
    top = want_pos != (p.get("plane", "XY") == "XZ")
    return as_solid(s.split(pl, bd.Keep.TOP if top else bd.Keep.BOTTOM), "分割後")


def patterned(s, locs, merge):
    copies = [s.moved(l) for l in locs]
    if merge and len(copies) > 1:
        return fuse_all(copies)
    return as_solid(copies)


@builder("linear")
def _linear(ev, node, p, ins):
    ns = [ev.count(p, k, 1) for k in ("nx", "ny", "nz")]
    if math.prod(ns) > 500:
        raise FeatureError("陣列總數上限為 500")
    d = [ev.num(p, k, 20) for k in ("dx", "dy", "dz")]
    c = p.get("center")
    locs = [bd.Location(tuple((i - (n - 1) / 2 if c else i) * q for i, n, q in zip(ijk, ns, d)))
            for ijk in ((i, j, k) for i in range(ns[0]) for j in range(ns[1]) for k in range(ns[2]))]
    return patterned(solid_in(ins), locs, p.get("merge", True))


@builder("polar")
def _polar(ev, node, p, ins):
    n = ev.count(p, "count", 6)
    ang = ev.num(p, "angle", 360)
    step = ang / n if abs(abs(ang) - 360) < 1e-9 else ang / max(n - 1, 1)
    axis = {"x": (1, 0, 0), "y": (0, 1, 0), "z": (0, 0, 1)}[p.get("axis", "z")]
    c = bd.Vector(*(ev.num(p, k, 0) for k in ("cx", "cy", "cz")))
    to, back = bd.Location(c), bd.Location(c * -1)
    locs = [to * bd.Location((0, 0, 0), axis, i * step) * back for i in range(n)]
    return patterned(solid_in(ins), locs, p.get("merge", True))


# ---------- 布林與群組 ----------
def two(ins):
    if len(ins) < 2:
        raise FeatureError("布林運算至少需要兩個實體")
    return [solid_in(ins, i) for i in range(len(ins))]


@builder("fuse")
def _fuse(ev, node, p, ins):
    return fuse_all(two(ins))


@builder("cut")
def _cut(ev, node, p, ins):
    a, *b = two(ins)
    return cut_all(a, b)


@builder("common")
def _common(ev, node, p, ins):
    a, *b = two(ins)
    for x in b:
        a = as_solid(a.intersect(x), "交集")
    return a


@builder("group")
def _group(ev, node, p, ins):
    if not ins:
        raise FeatureError("群組是空的")
    return bd.Compound([solid_in(ins, i) for i in range(len(ins))])
