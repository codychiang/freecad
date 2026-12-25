"""三角網格：顯示資料、STL/3MF/OBJ/GLB/BLEND 輸出與網格匯入。"""
import base64
import io
import json
import math
import re
import struct
import zipfile
from xml.etree import ElementTree
from xml.sax.saxutils import escape, quoteattr

import build123d as bd
import numpy as np
from nanocct.BRep import BRep_Tool
from nanocct.BRepAdaptor import BRepAdaptor_Curve
from nanocct.BRepMesh import BRepMesh_IncrementalMesh
from nanocct.BRepTools import BRepTools
from nanocct.Bnd import Bnd_Box
from nanocct.BRepBndLib import BRepBndLib
from nanocct.GCPnts import GCPnts_TangentialDeflection
from nanocct.TopAbs import TopAbs_Orientation
from nanocct.TopLoc import TopLoc_Location

QUALITY = {"draft": (0.004, 0.6), "normal": (0.001, 0.3), "fine": (0.0004, 0.15), "ultra": (0.00015, 0.08)}


def bounds(shape):
    """包圍盒 (min, max)。面數多時改用網格計算，精確算法對自由曲面太慢。"""
    if len(shape.faces()) <= 60:
        b = shape.bounding_box()
        return (b.min.X, b.min.Y, b.min.Z), (b.max.X, b.max.Y, b.max.Z)
    b = Bnd_Box()
    BRepBndLib.Add_s(shape.wrapped, b, False)
    if not BRepTools.Triangulation_s(shape.wrapped, 1e9):
        lo, hi = b.CornerMin(), b.CornerMax()
        BRepMesh_IncrementalMesh(shape.wrapped, max(lo.Distance(hi) * 0.001, 0.002), False, 0.3, True)
    pts = np.concatenate([v for v, _ in face_meshes(shape)])
    return tuple(pts.min(0).tolist()), tuple(pts.max(0).tolist())


def face_meshes(shape):
    """讀出既有三角網格 [(頂點, 三角形)]，順序與 shape.faces() 相同。"""
    out = []
    for f in shape.faces():
        loc = TopLoc_Location()
        poly = BRep_Tool.Triangulation_s(f.wrapped, loc)
        if poly is None:
            out.append((np.zeros((0, 3)), np.zeros((0, 3), int)))
            continue
        tr = loc.Transformation()
        nodes = (poly.Node(i).Transformed(tr) for i in range(1, poly.NbNodes() + 1))
        v = np.array([(n.X(), n.Y(), n.Z()) for n in nodes])
        t = np.array(poly.InternalTriangles(), dtype=np.int64).reshape(-1, 3) - 1
        if f.wrapped.Orientation() == TopAbs_Orientation.TopAbs_REVERSED:
            t = t[:, [0, 2, 1]]
        out.append((v, t))
    return out


def triangulate(shape, quality="normal"):
    """逐面三角化。回傳 [(頂點 Nx3, 三角形 Mx3)]，順序與 shape.faces() 相同。"""
    rel, ang = QUALITY[quality]
    tol = min(max(math.dist(*bounds(shape)) * rel, 0.002), 0.5)
    if quality != "normal":
        BRepTools.Clean_s(shape.wrapped)
    BRepMesh_IncrementalMesh(shape.wrapped, tol, False, ang, True)
    out = face_meshes(shape)
    if quality != "normal":  # 不影響畫面用的網格
        BRepTools.Clean_s(shape.wrapped)
    return out


def vertex_normals(v, t):
    n = np.zeros_like(v)
    if len(t):
        fn = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]])
        for k in range(3):
            np.add.at(n, t[:, k], fn)
    ln = np.linalg.norm(n, axis=1, keepdims=True)
    return n / np.where(ln < 1e-15, 1, ln)


def edge_polyline(e, ang=0.15, tol=0.05):
    if e.geom_type.name == "LINE":
        return [[*(e @ 0)], [*(e @ 1)]]
    d = GCPnts_TangentialDeflection(BRepAdaptor_Curve(e.wrapped), ang, tol)
    return [[p.X(), p.Y(), p.Z()] for p in (d.Value(i) for i in range(1, d.NbPoints() + 1))]


def _b64(a, dtype):
    return base64.b64encode(np.asarray(a, dtype).tobytes()).decode()


def display_mesh(shape):
    """瀏覽器用的網格：含每個面/邊的範圍與描述，供點選與量測。"""
    from .engine import describe_edge, describe_face
    pos, nor, idx, faces, off = [], [], [], [], 0
    sfaces = shape.faces()
    if sfaces:
        for f, (v, t) in zip(sfaces, triangulate(shape)):
            faces.append({"n": int(len(t)) * 3, **describe_face(f, (v, t))})
            pos.append(v)
            nor.append(vertex_normals(v, t))
            idx.append(t + off)
            off += len(v)
    epos, edges = [], []
    for e in shape.edges():
        try:
            pl = edge_polyline(e)
        except Exception:
            continue
        info = describe_edge(e)
        if BRep_Tool.Degenerated_s(e.wrapped) or len(pl) < 2:
            pl = []
        edges.append({"n": len(pl), **info})
        epos += pl
    box = bounds(shape)
    if len(sfaces) > 60:  # 複雜曲面的精確積分很慢，改由網格計算
        props = mesh_props(np.concatenate(pos), np.concatenate(idx))
    elif sfaces:
        props = shape.volume, shape.area, [*shape.center(bd.CenterOf.MASS)]
    else:
        props = 0, 0, [0, 0, 0]
    cat = lambda a: np.concatenate(a) if a else np.zeros((0, 3))
    return {
        "pos": _b64(cat(pos), "<f4"), "nor": _b64(cat(nor), "<f4"), "idx": _b64(cat(idx), "<u4"),
        "epos": _b64(np.array(epos).reshape(-1, 3), "<f4"), "faces": faces, "edges": edges,
        "bbox": box,
        "volume": props[0], "area": props[1], "center": props[2],
    }


def mesh_props(v, t):
    """封閉網格的體積、表面積、質心。"""
    a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
    n = np.cross(b - a, c - a)
    vol = np.einsum("ij,ij->i", a, n) / 6
    total = float(vol.sum())
    ctr = ((a + b + c) / 4 * vol[:, None]).sum(0) / (total or 1)
    return total, float(np.linalg.norm(n, axis=1).sum() / 2), ctr.tolist()


def weld(v, t, extra=None, decimals=5):
    """合併重複頂點並移除退化三角形，得到封閉網格。"""
    q = np.round(v, decimals)
    uniq, first, inv = np.unique(q, axis=0, return_index=True, return_inverse=True)
    t = inv.reshape(-1)[t]
    ok = (t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])
    return uniq, t[ok], ok


def solid_mesh(shape, quality):
    """輸出用：封閉網格 (頂點, 三角形, 每角法向)。"""
    vs, ts, ns, off = [], [], [], 0
    for v, t in triangulate(shape, quality):
        vs.append(v)
        ts.append(t + off)
        ns.append(vertex_normals(v, t))
        off += len(v)
    v, t, n = np.concatenate(vs), np.concatenate(ts), np.concatenate(ns)
    wv, wt, ok = weld(v, t)
    return wv, wt, n[t[ok]]


def hex_rgb(c):
    c = (c or "#9aa7b8").lstrip("#")
    return tuple(int(c[i:i + 2], 16) / 255 for i in (0, 2, 4))


# ---------- 寫檔 ----------
def write_stl(meshes, path):
    tris = np.concatenate([m["v"][m["t"]] for m in meshes]).astype("<f4")
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-20)
    rec = np.zeros(len(tris), dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    rec["n"], rec["v"] = n, tris
    with open(path, "wb") as f:
        f.write(b"EasyCAD binary STL (mm)".ljust(80, b" ") + struct.pack("<I", len(tris)) + rec.tobytes())


def write_obj(meshes, path):
    mtl = path.with_suffix(".mtl")
    with open(path, "w", encoding="utf-8") as f, open(mtl, "w", encoding="utf-8") as g:
        f.write(f"# EasyCAD (mm)\nmtllib {mtl.name}\n")
        off = 1
        for i, m in enumerate(meshes):
            r, gg, b = hex_rgb(m["color"])
            g.write(f"newmtl m{i}\nKd {r:.4f} {gg:.4f} {b:.4f}\n")
            f.write(f"o {re.sub(r'\\s+', '_', m['name'])}\nusemtl m{i}\n")
            f.writelines("v %.5f %.5f %.5f\n" % tuple(v) for v in m["v"])
            f.writelines("f %d %d %d\n" % tuple(t + off) for t in m["t"])
            off += len(m["v"])


def write_3mf(meshes, path, title="EasyCAD"):
    """3MF core spec：每個零件一個物件，含名稱與顏色，單位 mm。"""
    colors = list(dict.fromkeys((m["color"] or "#9aa7b8").upper() for m in meshes))
    x = io.StringIO()
    x.write('<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="zh-TW" '
            'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">\n'
            f'<metadata name="Title">{escape(title)}</metadata>\n<metadata name="Application">EasyCAD</metadata>\n'
            '<resources>\n<basematerials id="1">\n')
    for c in colors:
        x.write(f'<base name="{c}" displaycolor="{c}FF"/>\n')
    x.write("</basematerials>\n")
    for i, m in enumerate(meshes):
        ci = colors.index((m["color"] or "#9aa7b8").upper())
        x.write(f'<object id="{i + 2}" type="model" name={quoteattr(m["name"])} pid="1" pindex="{ci}"><mesh><vertices>\n')
        x.writelines('<vertex x="%.5f" y="%.5f" z="%.5f"/>\n' % tuple(v) for v in m["v"])
        x.write("</vertices><triangles>\n")
        x.writelines('<triangle v1="%d" v2="%d" v3="%d"/>\n' % tuple(t) for t in m["t"])
        x.write("</triangles></mesh></object>\n")
    x.write("</resources>\n<build>\n")
    x.writelines(f'<item objectid="{i + 2}"/>\n' for i in range(len(meshes)))
    x.write("</build>\n</model>\n")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')
        z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
        z.writestr("3D/3dmodel.model", x.getvalue())


def write_glb(meshes, path):
    """glTF 2.0 二進位（公尺、Y 軸向上）。"""
    blob, views, acc, gm, mats, nodes = bytearray(), [], [], [], [], []

    def push(a, target, ctype, typ, minmax=False):
        while len(blob) % 4:
            blob.append(0)
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": a.nbytes, "target": target})
        blob.extend(a.tobytes())
        d = {"bufferView": len(views) - 1, "componentType": ctype, "count": len(a) if typ == "VEC3" else a.size, "type": typ}
        if minmax:
            d |= {"min": a.min(0).tolist(), "max": a.max(0).tolist()}
        acc.append(d)
        return len(acc) - 1

    yup = lambda a: np.stack([a[:, 0], a[:, 2], -a[:, 1]], 1).astype("<f4")
    for i, m in enumerate(meshes):
        p = push(yup(m["v"][m["t"]].reshape(-1, 3) / 1000), 34962, 5126, "VEC3", True)
        n = push(yup(m["n"].reshape(-1, 3)), 34962, 5126, "VEC3")
        rgb = [((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92 for c in hex_rgb(m["color"])]
        mats.append({"pbrMetallicRoughness": {"baseColorFactor": [*rgb, 1], "metallicFactor": 0.1, "roughnessFactor": 0.5}})
        gm.append({"name": m["name"], "primitives": [{"attributes": {"POSITION": p, "NORMAL": n}, "material": i}]})
        nodes.append({"mesh": i, "name": m["name"]})
    while len(blob) % 4:
        blob.append(0)
    js = json.dumps({"asset": {"version": "2.0", "generator": "EasyCAD"}, "scene": 0,
                     "scenes": [{"nodes": list(range(len(nodes)))}], "nodes": nodes, "meshes": gm, "materials": mats,
                     "accessors": acc, "bufferViews": views, "buffers": [{"byteLength": len(blob)}]}, ensure_ascii=False).encode()
    js += b" " * (-len(js) % 4)
    with open(path, "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, 28 + len(js) + len(blob)))
        f.write(struct.pack("<I4s", len(js), b"JSON") + js + struct.pack("<I4s", len(blob), b"BIN\0") + blob)


# ---------- 讀網格 ----------
def read_mesh(data, fmt):
    if fmt == "stl":
        n = struct.unpack("<I", data[80:84])[0] if len(data) >= 84 else 0
        if len(data) == 84 + 50 * n and n:
            rec = np.frombuffer(data[84:], dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
            v = rec["v"].reshape(-1, 3).astype(float)
        else:
            nums = re.findall(rb"vertex\s+(\S+)\s+(\S+)\s+(\S+)", data)
            v = np.array(nums, dtype=float).reshape(-1, 3)
        t = np.arange(len(v)).reshape(-1, 3)
    elif fmt == "obj":
        vs, ts = [], []
        for line in data.decode("utf-8", "replace").splitlines():
            w = line.split()
            if w[:1] == ["v"]:
                vs.append([float(c) for c in w[1:4]])
            elif w[:1] == ["f"]:
                i = [int(c.split("/")[0]) for c in w[1:]]
                i = [k - 1 if k > 0 else len(vs) + k for k in i]
                ts += [[i[0], i[k], i[k + 1]] for k in range(1, len(i) - 1)]
        v, t = np.array(vs, float).reshape(-1, 3), np.array(ts, int).reshape(-1, 3)
    elif fmt == "3mf":
        v, t = _read_3mf(data)
    else:
        raise ValueError(f"不支援的格式：{fmt}")
    if not len(t):
        raise ValueError("檔案內沒有網格資料")
    v, t, _ = weld(v, t, decimals=4)
    return v, t


def _read_3mf(data):
    ns = "{http://schemas.microsoft.com/3dmanufacturing/core/2015/02}"
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = [n for n in z.namelist() if n.lower().endswith(".model")]
        if sum(z.getinfo(n).file_size for n in names) > 400_000_000:
            raise ValueError("3MF 檔案過大")
        roots = []
        for n in names:
            raw = z.read(n)
            if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
                raise ValueError("3MF 內容不合規")
            roots.append(ElementTree.fromstring(raw))
    if not roots:
        raise ValueError("3MF 檔案沒有模型")
    unit = {"micron": .001, "millimeter": 1, "centimeter": 10, "inch": 25.4, "foot": 304.8, "meter": 1000}
    objs = {o.get("id"): o for r in roots for o in r.iter(ns + "object")}
    main = next((r for r in roots if r.find(f"{ns}build/{ns}item") is not None), roots[0])
    V, T, off = [], [], 0

    def matrix(s):
        m = np.eye(4)
        if s:
            m[:, :3] = np.array(s.split(), float).reshape(4, 3)
        return m

    def visit(oid, m, depth=0):
        nonlocal off
        o = objs.get(oid)
        if o is None or depth > 16:
            return
        mesh = o.find(ns + "mesh")
        if mesh is not None:
            v = np.array([[float(q.get(k)) for k in "xyz"] for q in mesh.iter(ns + "vertex")]).reshape(-1, 3)
            t = np.array([[int(q.get(k)) for k in ("v1", "v2", "v3")] for q in mesh.iter(ns + "triangle")], int).reshape(-1, 3)
            V.append((np.c_[v, np.ones(len(v))] @ m)[:, :3])
            T.append(t + off)
            off += len(v)
        for c in o.iter(ns + "component"):
            visit(c.get("objectid"), matrix(c.get("transform")) @ m, depth + 1)

    for it in main.iter(ns + "item"):
        visit(it.get("objectid"), matrix(it.get("transform")))
    if not V:
        raise ValueError("3MF 檔案沒有網格")
    return np.concatenate(V) * unit.get(main.get("unit", "millimeter"), 1), np.concatenate(T)


def mesh_to_solid(v, t, limit=60000):
    """網格縫合成 B-Rep 實體，才能做布林與倒角。"""
    from nanocct.BRepBuilderAPI import BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeFace, BRepBuilderAPI_Sewing
    from nanocct.gp import gp_Pnt
    if len(t) > limit:
        raise ValueError(f"網格有 {len(t):,} 個三角形，超過上限 {limit:,}，請先簡化")
    size = float(np.linalg.norm(v.max(0) - v.min(0)))
    sew = BRepBuilderAPI_Sewing(max(size * 1e-6, 1e-5))
    pts = [gp_Pnt(*map(float, p)) for p in v]
    for a, b, c in t.tolist():
        if np.linalg.norm(np.cross(v[b] - v[a], v[c] - v[a])) < 1e-10:
            continue
        w = BRepBuilderAPI_MakePolygon(pts[a], pts[b], pts[c], True).Wire()
        sew.Add(BRepBuilderAPI_MakeFace(w, True).Face())
    sew.Perform()
    shells = bd.Shape.cast(sew.SewedShape()).shells()
    solids = []
    for s in shells:
        if not s.is_manifold:
            raise ValueError("網格不是封閉的，無法轉成實體")
        q = bd.Solid(s)
        solids.append(q if q.volume > 0 else bd.Solid(-s))
    if not solids:
        raise ValueError("網格無法轉成實體")
    if len(solids) > 1:
        return bd.Compound(solids)
    s = solids[0]
    return s.clean() if len(t) < 8000 else s
