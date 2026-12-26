"""把文件輸出成各種 CAD / 網格格式。"""
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import build123d as bd
import numpy as np

from . import bambu, meshio, motion
from .engine import FeatureError
from .paths import FROZEN, RES

FORMATS = {"step": "STEP", "stl": "STL", "3mf": "3MF", "blend": "Blender", "glb": "glTF", "obj": "OBJ", "brep": "BREP"}
METALS = {"steel", "stainless", "aluminum", "brass", "copper", "titanium"}


def safe_name(name):
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", str(name or "")).strip(" .")[:80]
    if re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)", name):
        name = "_" + name
    return name or "未命名"


def collect(ev, ids=None):
    """要輸出的零件：指定節點，或所有可見的頂層實體。"""
    used = ev.consumed()
    if not ids:
        ids = [n for n, d in ev.nodes.items() if n not in used and d.get("visible", True)]
    out, (motions, _, _) = [], motion.collect(ev)
    for nid in ids:
        if nid not in ev.nodes or ev.nodes[nid]["type"] == "sketch":
            continue
        if nid in ev.errors:
            raise FeatureError(f"「{ev.nodes[nid].get('name', nid)}」有錯誤，請先修正再輸出")
        mat = ev.nodes[nid].get("material") or ""
        mo = motions.get(nid)
        for k, (h, s, loc, color, name) in enumerate(ev.parts(nid)):
            out.append({"shape": s.moved(loc), "name": name, "color": (color or "#9aa7b8").lower(), "material": mat,
                        "motion": mo and {**{q: v for q, v in mo.items() if q != "pivots"}, "pivot": mo["pivots"][k] if "pivots" in mo else mo["c"]}})
    if not out:
        raise FeatureError("沒有可輸出的實體")
    seen = {}
    for p in out:  # 名稱不重複
        n = seen[p["name"]] = seen.get(p["name"], 0) + 1
        if n > 1:
            p["name"] += f".{n:03d}"
    return out


def export(ev, fmt, path: Path, ids=None, quality="fine", title="EasyCAD", render=None, studio=None):
    if fmt not in FORMATS:
        raise FeatureError(f"不支援的格式：{fmt}")
    if quality not in meshio.QUALITY:
        quality = "fine"
    parts = collect(ev, ids)
    if fmt in ("step", "brep"):
        if fmt == "brep":
            bd.export_brep(bd.Compound([p["shape"] for p in parts]), str(path))
            return path
        shapes = []
        for p in parts:
            s = p["shape"]
            s.label = p["name"]
            s.color = bd.Color(*meshio.hex_rgb(p["color"]))
            shapes.append(s)
        root = shapes[0] if len(shapes) == 1 else bd.Compound(children=shapes, label=title)
        if not bd.export_step(root, str(path)):
            raise FeatureError("STEP 寫入失敗")
        return path
    meshes = []
    for p in parts:
        v, t, n = meshio.solid_mesh(p["shape"], quality)
        meshes.append({"v": v, "t": t, "n": n, "name": p["name"], "color": p["color"], "material": p["material"], "motion": p["motion"]})
    if fmt == "stl":
        meshio.write_stl(meshes, path)
    elif fmt == "obj":
        meshio.write_obj(meshes, path)
    elif fmt == "3mf" and studio:  # 組裝狀態整組置中、貼齊床面
        lo, hi = np.min([m["v"].min(0) for m in meshes], 0), np.max([m["v"].max(0) for m in meshes], 0)
        for m in meshes:
            m["v"] = m["v"] + [bambu.BED[0] / 2 - (lo[0] + hi[0]) / 2, bambu.BED[1] / 2 - (lo[1] + hi[1]) / 2, -lo[2]]
        bambu.write([meshes], path, title, **studio)
    elif fmt == "3mf":
        meshio.write_3mf(meshes, path, title)
    elif fmt == "glb":
        meshio.write_glb(meshes, path)
    else:
        write_blend(meshes, path, title, render)
    return path


def write_blend(meshes, path, title, render=None):
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        arrays = {f"{k}{i}": m[k] for i, m in enumerate(meshes) for k in "vtn"}
        np.savez(d / "mesh.npz", **arrays)
        out = d / "out.blend"
        job = {"npz": str(d / "mesh.npz"), "out": str(out), "title": title, "render": str(render) if render else None,
               "turns": motion.period([m["motion"] for m in meshes if m["motion"]]) or 10,
               "meshes": [{"name": m["name"], "motion": m["motion"], "color": m["color"], "alpha": 1.0,
                           "metal": m["material"] in METALS or (not m["material"] and _greyish(m["color"])),
                           "material": f"{m['material'] or 'mat'} {m['color']}"} for m in meshes]}
        (d / "job.json").write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
        if FROZEN:
            home = Path(sys.executable).parent / "blender"
            cmd = [str(home / "python.exe"), "-I", "-X", "utf8", str(home / "blender_worker.py"), str(d / "job.json")]
        else:
            cmd = [sys.executable, "-X", "utf8", "-m", "easycad.blender_worker", str(d / "job.json")]
        r = subprocess.run(cmd, cwd=None if FROZEN else RES, capture_output=True, timeout=300,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode or not out.exists():
            msg = (r.stderr or r.stdout).decode("utf-8", "replace").strip().splitlines()
            raise FeatureError("Blender 輸出失敗：" + (msg[-1][:200] if msg else f"代碼 {r.returncode}"))
        path.write_bytes(out.read_bytes())


def _greyish(c):
    r = meshio.hex_rgb(c)
    return max(r) - min(r) < .09 and .6 < max(r) < .9
