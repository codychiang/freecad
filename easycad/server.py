"""FastAPI 後端：重建、草圖求解、零件庫、專案檔與匯出入。只供本機使用。"""
import base64
import hashlib
import json
import os
import re
import time
from urllib.parse import quote, urlparse

from fastapi import FastAPI, File, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import __version__, exporter, library, meshio, motion, sketch
from .engine import BLOBS, LOCK, LRU, Evaluator, FeatureError, describe_edge, describe_face, load_blob, match_ref
from .expr import ExprError, resolve_params
from .paths import EXAMPLES, EXPORTS, PROJECTS, STATIC

app = FastAPI(title="EasyCAD", docs_url=None, redoc_url=None, openapi_url=None)
SHAPES, MESHES = LRU(1500), LRU(300)
LOCAL = {"127.0.0.1", "localhost"}


@app.middleware("http")
async def guard(request: Request, call_next):
    """只接受本機頁面的請求，避免其他網站操作本服務。"""
    host = (request.headers.get("host") or "").rsplit(":", 1)[0]
    origin = request.headers.get("origin")
    if host not in LOCAL or (origin and urlparse(origin).netloc != request.headers.get("host")):
        return JSONResponse({"error": "拒絕存取"}, 403)
    r = await call_next(request)
    if not request.url.path.startswith(("/api/mesh", "/vendor")):
        r.headers["Cache-Control"] = "no-cache"
    return r


@app.exception_handler(Exception)
async def on_error(request, exc):
    return JSONResponse({"error": f"伺服器錯誤：{exc}"}, 500)


@app.exception_handler(ValueError)
async def on_value_error(request, exc):  # 含 FeatureError / ExprError
    return JSONResponse({"error": str(exc)}, 400)


def matrix(loc):
    t = loc.wrapped.Transformation()
    return [t.Value(r, c) if r < 4 else (1.0 if c == 4 else 0.0) for c in range(1, 5) for r in range(1, 5)]


@app.get("/api/info")
def info():
    return {"version": __version__, "formats": exporter.FORMATS, "exports": str(EXPORTS), "projects": str(PROJECTS)}


@app.post("/api/rebuild")
def rebuild(body: dict):
    t0 = time.perf_counter()
    doc, show = body["doc"], set(body.get("show") or [])
    with LOCK:
        ev = Evaluator(doc).run()
        out = {}
        for nid, node in ev.nodes.items():
            r = out[nid] = {}
            if nid in ev.errors:
                r["error"] = ev.errors[nid]
                continue
            v = ev.vals[nid]
            r["kind"] = v.kind
            r["loc"] = matrix(v.loc)
            if v.plane is not None:
                r["plane"] = {"o": [*v.plane.origin], "x": [*v.plane.x_dir], "y": [*v.plane.y_dir], "z": [*v.plane.z_dir]}
            if nid in show and v.local is not None:
                r["parts"] = []
                for h, s, loc, color, name in ev.parts(nid):
                    SHAPES.put(h, s)
                    r["parts"].append({"h": h, "m": matrix(loc), "c": color})
        motions, errs, turns = motion.collect(ev)
        for nid, e in errs.items():
            out[nid]["motionError"] = e
    return {"nodes": out, "motion": motions, "turns": turns, "params": ev.env, "paramErrors": ev.param_errors, "ms": round((time.perf_counter() - t0) * 1000)}


@app.get("/api/mesh/{h}")
def mesh(h: str):
    with LOCK:
        m = MESHES.hit(h)
        if m is None:
            s = SHAPES.hit(h)
            if s is None:
                return JSONResponse({"error": "網格已過期"}, 404)
            m = meshio.display_mesh(s)
            MESHES.put(h, m)
    return JSONResponse(m, headers={"Cache-Control": "max-age=86400"})


@app.post("/api/sketch/solve")
def solve(body: dict):
    env, _ = resolve_params(body.get("params") or [])
    r = sketch.solve(body["sk"], env, body.get("drag"))
    return r


@app.post("/api/measure")
def measure(body: dict):
    import build123d as bd
    from nanocct.gp import gp_Trsf
    from nanocct.TopLoc import TopLoc_Location
    with LOCK:
        subs = []
        for k in ("a", "b"):
            q = body[k]
            s = SHAPES.hit(q["h"])
            if s is None:
                raise FeatureError("模型已變更，請重新選取")
            m = q["m"]
            t = gp_Trsf()
            t.SetValues(*(m[c * 4 + r] for r in range(3) for c in range(4)))
            item = (s.faces() if q["kind"] == "face" else s.edges())[q["i"]] if q["kind"] != "body" else s
            subs.append(item.moved(bd.Location(TopLoc_Location(t))))
        a, b = subs
        p, q = a.closest_points(b)
        out = {"dist": a.distance_to(b), "p": [*p], "q": [*q]}
        dirs = []
        for s, k in zip(subs, ("a", "b")):
            t = s.geom_type.name if body[k]["kind"] != "body" else ""
            dirs.append(s.normal_at() if t == "PLANE" else s % 0.5 if t == "LINE" else None)
        if all(dirs):
            ang = dirs[0].get_angle(dirs[1])
            ang = min(ang, 180 - ang)
            kinds = {body["a"]["kind"], body["b"]["kind"]}
            out["angle"] = 90 - ang if len(kinds) == 2 else ang
        cs = [s.arc_center if body[k]["kind"] == "edge" and s.geom_type.name == "CIRCLE" else None for s, k in zip(subs, ("a", "b"))]
        if all(c is not None for c in cs):
            out["centers"] = (cs[0] - cs[1]).length
    return out


@app.post("/api/ref")
def make_ref(body: dict):
    """把點選的面/邊轉成可在尺寸變更後重新找回的參照。"""
    with LOCK:
        ev = Evaluator(body["doc"]).run()
        nid, face = body["id"], body["kind"] == "face"
        _, s, loc, _, _ = ev.parts(nid)[body["k"]]
        sub = (s.faces() if face else s.edges())[body["i"]].moved(loc)
        return {"node": nid, **(describe_face if face else describe_edge)(sub), "bb": meshio.bounds(ev.vals[nid].shape)}


@app.post("/api/match")
def match(body: dict):
    """參照 → 目前的 (零件序, 面/邊序)，供畫面標示。"""
    out = []
    with LOCK:
        ev = Evaluator(body["doc"]).run()
        nid, face = body["id"], body["kind"] == "face"
        if nid not in ev.vals:
            return []
        get = lambda s: s.faces() if face else s.edges()
        whole = get(ev.vals[nid].shape)
        counts = [len(get(s)) for _, s, *_ in ev.parts(nid)]
        for ref in body["refs"]:
            try:
                q = match_ref(ev.vals[nid].shape, ref, body["kind"])
            except FeatureError:
                out.append(None)
                continue
            i, k = next(j for j, e in enumerate(whole) if e.is_same(q)), 0
            while i >= counts[k]:
                i -= counts[k]
                k += 1
            out.append({"k": k, "i": i})
    return out


@app.get("/api/library")
def lib():
    return library.catalog()


# ---------- 專案 ----------
def project_path(name):
    return PROJECTS / (exporter.safe_name(name) + ".ecad")


def pack(doc):
    """存檔時把匯入檔案內嵌，專案檔可單獨搬移。"""
    blobs = {}
    for n in doc.get("nodes", []):
        b = (n.get("p") or {}).get("blob") if n.get("type") == "import" else None
        if b and re.fullmatch(r"[0-9a-f]{40}", b) and (BLOBS / b).exists():
            blobs[b] = base64.b64encode((BLOBS / b).read_bytes()).decode()
    return {**doc, "app": "EasyCAD", "version": 1, "blobs": blobs}


def unpack(doc):
    if not isinstance(doc, dict) or not isinstance(doc.get("nodes"), list):
        raise FeatureError("這不是有效的 EasyCAD 專案檔")
    for data in (doc.pop("blobs", None) or {}).values():
        store_blob(base64.b64decode(data))
    return doc


def store_blob(data):
    h = hashlib.sha1(data).hexdigest()
    if not (BLOBS / h).exists():
        (BLOBS / h).write_bytes(data)
    return h


def write_atomic(path, text):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def entry(p):
    d = json.loads(p.read_text(encoding="utf-8"))
    return {"name": p.stem, "title": d.get("name", p.stem), "desc": d.get("desc", ""), "thumb": d.get("thumb"),
            "count": len(d.get("nodes", [])), "mtime": p.stat().st_mtime}


@app.get("/api/projects")
def projects():
    def scan(folder):
        out = []
        for p in folder.glob("*.ecad"):
            try:
                out.append(entry(p))
            except (ValueError, OSError):
                continue
        return out
    return {"projects": sorted(scan(PROJECTS), key=lambda e: -e["mtime"]), "examples": sorted(scan(EXAMPLES), key=lambda e: e["name"])}


@app.get("/api/projects/{name}")
def project_open(name: str, example: bool = False):
    p = (EXAMPLES if example else PROJECTS) / (exporter.safe_name(name) + ".ecad")
    if not p.exists():
        return JSONResponse({"error": "找不到專案"}, 404)
    return unpack(json.loads(p.read_text(encoding="utf-8")))


@app.put("/api/projects/{name}")
def project_save(name: str, doc: dict, overwrite: bool = True):
    p = project_path(name)
    if p.exists() and not overwrite:
        return JSONResponse({"error": "同名專案已存在", "exists": True}, 409)
    write_atomic(p, json.dumps(pack(doc), ensure_ascii=False))
    return {"name": p.stem}


@app.delete("/api/projects/{name}")
def project_delete(name: str):
    p = project_path(name)
    if p.exists():  # 移到回收區，避免誤刪
        trash = PROJECTS / ".trash"
        trash.mkdir(exist_ok=True)
        os.replace(p, trash / f"{p.stem}-{int(time.time())}.ecad")
    return {"ok": True}


@app.get("/api/startup-file")
def startup_file():
    """由檔案總管雙擊 .ecad 啟動時要開啟的專案。"""
    p = getattr(app.state, "open_file", None)
    if not p or not p.lower().endswith(".ecad"):
        raise FeatureError("沒有指定專案檔")
    try:
        with open(p, encoding="utf-8") as f:
            return unpack(json.load(f))
    except OSError:
        raise FeatureError(f"無法讀取 {p}")


@app.post("/api/pack")
def api_pack(doc: dict):
    return pack(doc)


@app.post("/api/unpack")
def api_unpack(doc: dict):
    return unpack(doc)


@app.get("/api/autosave")
def autosave_get():
    p = PROJECTS / ".autosave.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


@app.put("/api/autosave")
def autosave_put(doc: dict):
    write_atomic(PROJECTS / ".autosave.json", json.dumps(doc, ensure_ascii=False))
    return {"ok": True}


# ---------- 匯出入 ----------
@app.post("/api/import")
def import_file(file: UploadFile = File(...)):
    fmt = (file.filename or "").rsplit(".", 1)[-1].lower()
    if fmt not in ("step", "stp", "stl", "obj", "3mf"):
        raise FeatureError("支援匯入的格式：STEP、STL、OBJ、3MF")
    data = file.file.read(200_000_001)
    if len(data) > 200_000_000:
        raise FeatureError("檔案過大（上限 200 MB）")
    h = store_blob(data)
    try:
        with LOCK:
            load_blob(h, fmt)
    except FeatureError:
        raise
    except Exception as e:
        raise FeatureError(f"無法讀取檔案：{e}")
    return {"blob": h, "format": fmt, "filename": file.filename}


@app.post("/api/export")
def export(body: dict):
    fmt, title = body["format"], exporter.safe_name(body.get("name") or body["doc"].get("name"))
    if fmt not in exporter.FORMATS:
        raise FeatureError("不支援的格式")
    with LOCK:
        ev = Evaluator(body["doc"]).run()
        path = exporter.export(ev, fmt, EXPORTS / f"{title}.{fmt}", body.get("ids"), body.get("quality", "fine"), title)
    return FileResponse(path, filename=path.name, media_type="application/octet-stream", headers={"X-Path": quote(str(path))})


app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
