"""FastAPI 後端：重建、草圖求解、零件庫、專案檔與匯出入。只供本機使用。"""
import base64
import hashlib
import json
import os
import re
import threading
import time
from urllib.parse import quote, urlparse

import numpy as np
from fastapi import FastAPI, File, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import __version__, ai, ai_agy, ai_claude, assembly, automate, bambu, exporter, joints, library, meshio, motion, sketch
from .engine import BLOBS, LOCK, LRU, PROGRESS, Evaluator, FeatureError, describe_edge, describe_face, load_blob, match_ref
from .expr import ExprError, resolve_params
from .paths import DATA, EXAMPLES, EXPORTS, GENERATED, PROJECTS, STATIC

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
    return {"version": __version__, "formats": exporter.FORMATS, "exports": str(EXPORTS), "projects": str(PROJECTS), "studio": bool(bambu.profiles()), "skin": bambu.SKIN, "filaments": bambu.CMYKW}


@app.post("/api/rebuild")
def rebuild(body: dict):
    t0 = time.perf_counter()
    doc, show = body["doc"], set(body.get("show") or [])
    with LOCK:
        ev = Evaluator(doc).run()
        out, asm = {}, {}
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
                for (h, s, loc, color, name), leaf in zip(ev.parts(nid), assembly.leaves(ev, nid)):
                    SHAPES.put(h, s)
                    r["parts"].append({"h": h, "m": matrix(loc), "c": color, "u": leaf})
                    if leaf not in asm:
                        asm[leaf] = assembly.info(ev, leaf)
        motions, errs, turns = motion.collect(ev)
        for nid, e in errs.items():
            out[nid]["motionError"] = e
    return {"nodes": out, "asm": asm, "motion": motions, "turns": turns, "params": ev.env, "paramErrors": ev.param_errors, "ms": round((time.perf_counter() - t0) * 1000)}


@app.post("/api/interference")
def interference(body: dict):
    """顯示中的零件兩兩是否重疊（組裝狀態）。"""
    with LOCK:
        ev = Evaluator(body["doc"]).run()
        used, items = ev.consumed(), []
        for nid, n in ev.nodes.items():
            if nid in used or nid in ev.errors or n["type"] == "sketch" or not n.get("visible", True):
                continue
            for leaf, (_, s, loc, _, name) in zip(assembly.leaves(ev, nid), ev.parts(nid)):
                q = s.moved(loc)
                b = q.bounding_box()
                src = ev.nodes[assembly.source(ev, leaf)]
                cat = library.PARTS.get((src.get("p") or {}).get("part"), {}).get("cat") if src["type"] == "part" else None
                items.append((nid, ev.nodes[leaf].get("name", name), q, [*b.min], [*b.max], cat in ("螺絲", "螺帽")))
        out = []
        for i, (a, an, s, lo, hi, f) in enumerate(items):
            PROGRESS.update(step="檢查干涉", name=an, i=i, n=len(items))
            for b, bn, q, lo2, hi2, g in items[:i]:
                if any(min(hi[k], hi2[k]) - max(lo[k], lo2[k]) < .01 for k in range(3)):
                    continue
                c = s.intersect(q)
                v = sum(x.volume for x in c) if isinstance(c, (list, tuple)) else c.volume if c else 0
                if v > .01:
                    out.append({"a": b, "b": a, "an": bn, "bn": an, "v": round(v, 3), "thread": bool(f or g) and v < .2 * min(s.volume, q.volume)})
    return {"count": len(items), "pairs": sorted(out, key=lambda r: (r["thread"], -r["v"]))[:200]}


@app.post("/api/automate")
def automate_plan(body: dict):
    """自動組裝建議：只計算，不存檔。"""
    automate.JOB[0] += 1
    job = automate.JOB[0]  # 排隊前就記下，之後有新要求時這次的模擬才會提早結束
    with LOCK:
        return automate.plan(body["doc"], body.get("ids"), body.get("opts"), job)


@app.post("/api/automate/stop")
async def automate_stop():
    automate.JOB[0] += 1
    return {"ok": True}


@app.post("/api/snap")
def automate_snap(body: dict):
    """拖曳中的物件附近可吸附的位置。"""
    with LOCK:
        m = np.array(body["m"], float).reshape(4, 4).T
        return automate.snap(body["doc"], body["id"], m, body.get("r", 3), body.get("skip") or (), body.get("only"))


@app.post("/api/joints/check")
def joints_check(body: dict):
    """接合狀況；內部逐對取鎖，不會卡住編輯。"""
    joints.JOB[0] += 1
    return joints.check(body["doc"], body.get("bed") or (256, 256), joints.JOB[0])


@app.post("/api/joints/stop")
async def joints_stop():
    joints.JOB[0] += 1
    return {"ok": True}


@app.post("/api/joints/fix")
def joints_fix(body: dict):
    joints.JOB[0] += 1
    with LOCK:
        bed = body.get("bed") or (256, 256)
        return joints.fix_all(body["doc"], body["items"], bed) if "items" in body else joints.fix(body["doc"], body["item"], body["how"], bed)


@app.post("/api/joints/mate")
def joints_mate(body: dict):
    joints.JOB[0] += 1
    with LOCK:
        return joints.mate(body["doc"], body["a"], body["b"], body.get("opts"))


@app.post("/api/joints/attach")
def joints_attach(body: dict):
    with LOCK:
        return joints.attach(body["doc"], body["id"], body["b"], body.get("view"), bool(body.get("keep")), body.get("face"))


@app.post("/api/joints/apart")
def joints_apart(body: dict):
    with LOCK:
        return {"apart": joints.apart(body["doc"], body["ids"])}


@app.post("/api/joints/solve")
def joints_solve(body: dict):
    joints.JOB[0] += 1
    with LOCK:
        return joints.solve(body["doc"], body["moved"], hold=body.get("hold") or ())


@app.post("/api/print")
def print_layout(body: dict):
    """列印排版：各零件在列印床上的位置與外購清單。"""
    with LOCK:
        ev = Evaluator(body["doc"]).run()
        us, buy, plates, bed = assembly.layout(ev, body.get("bed") or (220, 220), tower=bambu.TOWER if body.get("tower") else None)
        us_list = assembly.units(ev)[0] if ev.doc.get("whole") else us
        items = []
        for u in us:
            for h, s, m, c in u["parts"]:
                SHAPES.put(h, s)
                items.append({"id": u["id"], "h": h, "m": (u["T"] @ m).T.ravel().tolist(), "c": c, "mat": ev.nodes[u["id"]].get("material"), "plate": u["plate"]})
    return {"items": items, "plates": plates, "bed": bed, "buy": buy, "list": assembly.choices(ev, us_list, buy), "whole": bool(ev.doc.get("whole")),
            "units": [{"id": u["id"], "name": u["name"], "size": u["size"].round(2).tolist(), "plate": u["plate"], "support": bool(u["support"]), "over": u["over"], "tight": u["tight"]} for u in us]}


@app.get("/api/progress")
async def progress():
    """目前計算到哪一步；不取鎖，計算中也能回應。"""
    return PROGRESS


@app.get("/api/mesh/{h}")
def mesh(h: str):
    with LOCK:
        m = MESHES.hit(h)
        if m is None:
            s = SHAPES.hit(h)
            if s is None:
                return JSONResponse({"error": "網格已過期"}, 404)
            PROGRESS.update(step="產生畫面", name="網格", i=0, n=0)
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
    with WRITE:  # 兩個請求同時寫會搶同一個暫存檔
        tmp = path.with_suffix(".tmp")
        tmp.write_text(text, encoding="utf-8")
        for k in range(6):
            try:
                return os.replace(tmp, path)
            except PermissionError:  # Windows：檔案正被讀取或防毒掃描，稍後再試
                if k == 5:
                    raise
                time.sleep(.05 * (k + 1))


ENTRIES = {}
WRITE = threading.Lock()
USAGE = DATA / "usage.json"


def usage():
    try:
        u = json.loads(USAGE.read_text(encoding="utf-8"))
        return {"recent": [q for q in u["recent"] if isinstance(q, dict)][:30], "cats": {str(k): int(v) for k, v in u["cats"].items()}}
    except (OSError, ValueError, KeyError, AttributeError, TypeError):
        return {"recent": [], "cats": {}}


@app.post("/api/usage")
def usage_add(body: dict):
    """記錄開啟過的範例／專案與類別次數，只存在本機。body 可含 name、example、cat、clear。"""
    u = {"recent": [], "cats": {}} if body.get("clear") else usage()
    if body.get("name"):
        q = {"name": str(body["name"])[:200], "example": bool(body.get("example"))}
        u["recent"] = [q, *(r for r in u["recent"] if r != q)][:30]
    if body.get("cat"):
        k = str(body["cat"])[:60]
        u["cats"][k] = u["cats"].get(k, 0) + 1
    write_atomic(USAGE, json.dumps(u, ensure_ascii=False))
    return u


def entry(p, example=False, gen=False):
    """專案清單的一列；內容依修改時間快取，縮圖另由 /api/thumb 提供。"""
    mt = p.stat().st_mtime
    if ENTRIES.get(p, (0,))[0] != mt:
        d = json.loads(p.read_text(encoding="utf-8"))
        ENTRIES[p] = (mt, {"name": p.stem, "title": d.get("name", p.stem), "desc": d.get("desc", ""), "cat": d.get("cat", ""), "count": len(d.get("nodes", [])), "mtime": mt,
                           "thumb": f"api/thumb/{quote(p.stem)}?example={str(example).lower()}&gen={str(gen).lower()}&v={int(mt * 1000)}" if d.get("thumb") else None,
                           **({"ai": d.get("ai") or {}} if gen else {})})
    return ENTRIES[p][1]


@app.get("/api/projects")
def projects():
    def scan(folder, example=False, gen=False):
        out = []
        for p in folder.glob("*.ecad"):
            try:
                out.append(entry(p, example, gen))
            except (ValueError, OSError):
                continue
        return out
    return {"usage": usage(), "projects": sorted(scan(PROJECTS), key=lambda e: -e["mtime"]),
            "generated": sorted(scan(GENERATED, gen=True), key=lambda e: e["name"], reverse=True),
            "examples": sorted(scan(EXAMPLES, True), key=lambda e: (int(e["name"].split("-")[0]) if e["name"].split("-")[0].isdigit() else 9999, 1 if "一體列印" in e["name"] else 0, e["name"]))}


@app.get("/api/thumb/{name}")
def thumb(name: str, example: bool = False, gen: bool = False):
    p = (GENERATED if gen else EXAMPLES if example else PROJECTS) / (exporter.safe_name(name) + ".ecad")
    m = re.fullmatch(r"data:(image/(?:png|webp|jpeg));base64,(.+)", (json.loads(p.read_text(encoding="utf-8")).get("thumb") or "") if p.exists() else "", re.S)
    if not m:
        return JSONResponse({"error": "沒有縮圖"}, 404)
    return Response(base64.b64decode(m[2]), media_type=m[1], headers={"Cache-Control": "max-age=31536000, immutable"})


@app.get("/api/projects/{name}")
def project_open(name: str, example: bool = False, gen: bool = False):
    p = (GENERATED if gen else EXAMPLES if example else PROJECTS) / (exporter.safe_name(name) + ".ecad")
    if not p.exists():
        return JSONResponse({"error": "找不到專案"}, 404)
    return unpack(json.loads(p.read_text(encoding="utf-8")))


@app.put("/api/projects/{name}")
def project_save(name: str, doc: dict, overwrite: bool = True):
    p = project_path(name)
    if p.exists() and not overwrite:
        return JSONResponse({"error": "同名專案已存在", "exists": True}, 409)
    if p.exists():  # 保留前一版，最多 20 份
        old = PROJECTS / ".history" / p.stem
        old.mkdir(parents=True, exist_ok=True)
        os.replace(p, old / f"{int(time.time() * 1000)}.ecad")
        for q in sorted(old.glob("*.ecad"))[:-20]:
            q.unlink()
    write_atomic(p, json.dumps(pack(doc), ensure_ascii=False))
    return {"name": p.stem}


@app.get("/api/history/{name}")
def history(name: str, v: str = ""):
    """專案的舊版本清單；指定 v 時回傳該版內容。"""
    old = PROJECTS / ".history" / exporter.safe_name(name)
    if v:
        p = old / f"{v}.ecad"
        if not re.fullmatch(r"\d+", v) or not p.exists():
            return JSONResponse({"error": "找不到這個版本"}, 404)
        return unpack(json.loads(p.read_text(encoding="utf-8")))
    return [{"id": p.stem, "t": int(p.stem) / 1000, "count": entry(p)["count"]} for p in sorted(old.glob("*.ecad"), reverse=True)]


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
    studio = body.get("studio") if fmt == "3mf" else None
    if studio is not None:
        skin = str(studio.get("skin") or bambu.SKIN)
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", skin):
            raise FeatureError("膚色格式不正確")
        studio = {"nozzle": str(studio.get("nozzle")), "skin": skin, "support": bool(studio.get("support", True))}
    with LOCK:
        ev = Evaluator(body["doc"]).run()
        if body.get("bed"):
            path = assembly.export_print(ev, fmt, EXPORTS / f"{title}.{fmt}", body["bed"], body.get("quality", "fine"), body.get("ids"), title, studio)
        else:
            path = exporter.export(ev, fmt, EXPORTS / f"{title}.{fmt}", body.get("ids"), body.get("quality", "fine"), title, studio=studio)
    return FileResponse(path, filename=path.name, media_type="application/octet-stream", headers={"X-Path": quote(str(path))})


@app.get("/api/ai/config")
def ai_get_config():
    return ai.public_config()


@app.put("/api/ai/config")
def ai_put_config(body: dict):
    return ai.save_config(
        body.get("api_key"),
        body.get("model"),
        body.get("provider"),
        body.get("ag_model"),
        body.get("claude_model"),
    )


@app.post("/api/ai/login")
def ai_login(body: dict | None = None):
    pv = (body or {}).get("provider") or ai.public_config()["provider"]
    if pv in ("agy", "antigravity"):
        ai_agy.login()
    else:
        ai_claude.login()
    return {"ok": True}


@app.post("/api/ai/install")
def ai_install():
    ai_agy.install()
    return {"ok": True}


@app.get("/api/ai/recheck")
def ai_recheck():
    ai_agy.status(fresh=True)
    ai_claude.status(fresh=True)
    return ai.public_config()


@app.post("/api/ai/cancel")
def ai_cancel(body: dict | None = None):
    pv = (body or {}).get("provider")
    if pv != "claude":
        ai_agy.cancel()
    if pv != "antigravity":
        ai_claude.cancel()
    return {"ok": True}


@app.get("/api/ai/jobs")
async def ai_jobs():
    """各來源背景生成目前的步驟；不取鎖"""
    return {k: {a: b for a, b in v.items() if a != "t0"} for k, v in list(ai_claude.JOBS.items())}


@app.post("/api/ai/generate")
def ai_generate(body: dict):  # 設計要數分鐘，不佔用計算鎖；驗證時才各自上鎖
    return ai.generate(
        cat=body.get("cat") or "random",
        prompt=body.get("prompt") or "",
        complexity=body.get("complexity") or "high",
        whole=bool(body.get("whole")),
        save_example=bool(body.get("save_example")),
        model=body.get("model"),
        provider=body.get("provider"),
    )


@app.post("/api/ai/modify")
def ai_modify(body: dict):
    return ai.modify(body["doc"], body.get("prompt") or "", model=body.get("model"))


@app.post("/api/ai/generate_dual")
def ai_generate_dual(body: dict):
    return ai.generate_dual(
        cat=body.get("cat") or "random",
        prompt=body.get("prompt") or "",
        complexity=body.get("complexity") or "high",
        whole=bool(body.get("whole")),
        ag_model=body.get("ag_model"),
        claude_model=body.get("claude_model"),
    )


@app.post("/api/ai/modify_dual")
def ai_modify_dual(body: dict):
    return ai.modify_dual(
        body["doc"],
        body.get("prompt") or "",
        ag_model=body.get("ag_model"),
        claude_model=body.get("claude_model"),
    )


@app.post("/api/ai/save_example")
def ai_save_example(body: dict):
    return {"saved": ai.save_as_example(body["doc"])}


def gen_path(name):
    p = GENERATED / (exporter.safe_name(name) + ".ecad")
    if not p.exists():
        raise FeatureError("找不到這個生成的模型，可能已列入範例或刪除")
    return p


@app.post("/api/ai/generated/{name}/keep")
def ai_gen_keep(name: str):
    """把未列入的新生成列入範例"""
    return {"saved": ai.keep_generated(gen_path(name))}


@app.put("/api/ai/generated/{name}/thumb")
def ai_gen_thumb(name: str, body: dict, example: bool = False):
    """由前端補上縮圖；example 表示生成時已直接列入範例，只補缺少的"""
    p = EXAMPLES / (exporter.safe_name(name) + ".ecad") if example else gen_path(name)
    if example and (not p.exists() or json.loads(p.read_text(encoding="utf-8")).get("thumb")):
        raise FeatureError("找不到範例，或範例已有縮圖")
    if not re.match(r"data:image/(png|webp|jpeg);base64,", str(body.get("thumb"))):
        raise FeatureError("縮圖格式不正確")
    mt = p.stat().st_mtime
    write_atomic(p, json.dumps({**json.loads(p.read_text(encoding="utf-8")), "thumb": body["thumb"]}, ensure_ascii=False))
    os.utime(p, (mt + 1, mt + 1))
    return {"ok": True}


@app.delete("/api/ai/generated/{name}")
def ai_gen_delete(name: str):
    trash = PROJECTS / ".trash"
    trash.mkdir(exist_ok=True)
    p = gen_path(name)
    os.replace(p, trash / f"{p.stem}-{int(time.time())}.ecad")
    return {"ok": True}


app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
