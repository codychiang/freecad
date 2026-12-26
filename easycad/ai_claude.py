"""透過本機已登入的 Claude Code（claude -p）設計與修改模型：使用者自己的 Claude 帳號，不需要 API Key。

每次呼叫都是獨立、沒有任何工具權限的對話，只送出提示文字並收回 JSON；幾何驗證與修正都在 EasyCAD 進行。
"""
import json
import os
import random
import re
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from . import assembly, motion
from .engine import BUILDERS, LOCK, PROGRESS, Evaluator, FeatureError
from .paths import EXAMPLES

MODELS = [("opus", "Claude Opus（機構設計最好，推薦）"), ("sonnet", "Claude Sonnet（較快、較省額度）"), ("haiku", "Claude Haiku（最快，適合小修改）")]
EFFORT = {"medium": "low", "high": "medium", "expert": "high"}
MIN_NODES = {"medium": 12, "high": 20, "expert": 30}
TIMEOUT = 900
TRIES = 3
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_state = {"t": 0.0, "v": None, "proc": None, "cancel": False}
_busy = threading.Lock()
JOBS = {}  # 背景生成的進度 {來源: {step, name}}，供 /api/ai/jobs 顯示
_job = threading.local()


def prog(step, name, **info):
    """背景生成寫入自己的進度，不蓋掉畫面上其他計算的進度；其餘照舊寫入 PROGRESS"""
    d = getattr(_job, "d", None)
    if d is None: PROGRESS.update(step=step, name=name, i=0, n=0)
    else: d.update(step=step, name=name, **info)


def note(text):
    """進度內容：背景生成的逐步紀錄，附上開始後的秒數"""
    d = getattr(_job, "d", None)
    if d is not None: d["log"] = [*d.get("log", []), [int(time.monotonic() - d["t0"]), text]][-30:]


def delta(d):
    """claude 串流事件中的文字片段"""
    return ((d.get("event") or {}).get("delta") or {}).get("text") or "" if d.get("type") == "stream_event" else ""


class Watch:
    """邊寫邊讀命令列工具的串流輸出，回報已寫出幾個特徵與正在寫哪一個"""
    TYPE, NAME = re.compile(r'"type"\s*:\s*"(\w+)"'), re.compile(r'"name"\s*:\s*"([^"\\]+)"')

    def __init__(self, path, pick, label, k):
        self.f, self.pick, self.label, self.k, self.rest, self.text, self.n = open(path, "rb"), pick, label, k, b"", "", 0

    def poll(self):
        *lines, self.rest = (self.rest + self.f.read()).split(b"\n")
        new = ""
        for x in lines:
            try: d = json.loads(x)
            except ValueError: continue
            if isinstance(d, dict): new += self.pick(d)
        if new:
            if not self.text: note("構思完成，開始寫模型")
            self.text += new
            self.n = sum(t in BUILDERS for t in self.TYPE.findall(self.text))
        names = self.NAME.findall(self.text[max(self.text.find('"nodes"'), len(self.text) - 3000):]) if self.n else []
        info = f"已寫出 {self.n} 個特徵" + (f"，正在寫「{names[-1]}」" if names else "") if self.text else "正在構思"
        prog(self.label, info, stage="write" if self.text else "think", nodes=self.n, k=self.k, tries=TRIES)


EXTRA = """
## 補充規則（優先於上文）
- 公式運動（連桿、間歇、凸輪等無法用 rotate／slide／swing 表示時使用）：
  `{"kind": "path", "axis": "z", "cx": 0, "cy": 0, "cz": 0, "let": "變數=算式; 變數2=算式", "x": "位移X", "y": "位移Y", "z": "位移Z", "a": "繞 axis 的角度（度）", "turns": 1}`
  `t` 為主動件圈數、`q` = 360*t；x/y/z/a 會自動扣除 t=0 的值；經過 turns 圈後必須回到起點。
- rot 為依序繞自身 X、Y、Z 軸的角度。圓柱要沿 X 方向長出用 [0, 90, 0]，沿 -Y 方向長出用 [90, 0, 0]。
- 運動要在真實機構上成立：齒輪中心距 = 模數*(齒數和)/2 且齒相位要錯開，連桿長度固定，任何角度都不可互相穿透。
- 每個可列印零件必須是連成一體的實體；軸、銷、軸承座都要有真正的支撐，不可懸空。
- 標準件（馬達、螺絲、軸承等）請用 part，不要用方塊假裝。常用：shcs{size,L}、nut{size}、washer{size}、bearing{size}、shaft{d,L}、nema{size,L,sl}、servo{size}、spring{D,d,L,n}。
"""



# ---------- 找到程式與登入狀態 ----------
def find():
    c = shutil.which("claude")
    if c and Path(c).suffix.lower() != ".ps1": return c
    home = Path.home()
    p = home / ".local" / "bin" / ("claude.exe" if os.name == "nt" else "claude")
    if p.is_file(): return str(p)
    q = [*home.glob(".vscode/extensions/anthropic.claude-code-*/resources/native-binary/claude*")]
    return str(max(q, key=lambda x: x.stat().st_mtime)) if q else None


def _env():
    """移除外層工作階段與 API Key 變數，確保使用使用者自己的登入身分"""
    keep = {"CLAUDE_CONFIG_DIR", "CLAUDE_CODE_GIT_BASH_PATH"}
    return {k: v for k, v in os.environ.items() if k in keep or not k.startswith(("CLAUDE", "ANTHROPIC"))}


def status(fresh=False):
    """{installed, logged_in, plan}；結果保留 60 秒。不回傳信箱等個人資料"""
    if not fresh and _state["v"] and time.monotonic() - _state["t"] < 60: return _state["v"]
    exe, v = find(), {"installed": False, "logged_in": False, "plan": ""}
    if exe:
        v["installed"] = True
        try:
            r = subprocess.run([exe, "auth", "status"], capture_output=True, text=True, encoding="utf-8", timeout=20, env=_env(), creationflags=NOWIN)
            d = json.loads(r.stdout)
            v.update(logged_in=bool(d.get("loggedIn")), plan=str(d.get("subscriptionType") or ""))
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    _state.update(t=time.monotonic(), v=v)
    return v


def login():
    """開啟主控台視窗，由使用者自己在瀏覽器完成登入"""
    exe = find()
    if not exe: raise FeatureError("找不到 Claude Code，請先到 claude.com/claude-code 安裝")
    subprocess.Popen([exe, "auth", "login"], env=_env(), creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))
    _state["v"] = None


def cancel():
    _state["cancel"] = True
    p = _state["proc"]
    if p and p.poll() is None: p.kill()


# ---------- 呼叫 ----------
def ask(system, prompt, model, effort, label, k=1):
    exe = find()
    if not exe: raise FeatureError("找不到 Claude Code，請先到 claude.com/claude-code 安裝")
    with tempfile.TemporaryDirectory(prefix="easycad_ai_", ignore_cleanup_errors=True) as tmp:
        t = Path(tmp)
        (t / "system.txt").write_text(system, encoding="utf-8")
        (t / "in.txt").write_text(prompt, encoding="utf-8")
        cmd = [exe, "-p", "--output-format", "stream-json", "--verbose", "--include-partial-messages", "--model", model, "--effort", effort, "--tools", "", "--strict-mcp-config",
               "--setting-sources", "", "--no-session-persistence", "--system-prompt-file", str(t / "system.txt")]
        t0 = time.monotonic()
        with open(t / "in.txt", "rb") as fi, open(t / "out.txt", "wb") as fo, open(t / "err.txt", "wb") as fe:
            p = _state["proc"] = subprocess.Popen(cmd, stdin=fi, stdout=fo, stderr=fe, cwd=tmp, env=_env(), creationflags=NOWIN)
            w = Watch(t / "out.txt", delta, label, k)
            try:
                while p.poll() is None:
                    if _state["cancel"]: raise FeatureError("已停止 AI 設計")
                    s = int(time.monotonic() - t0)
                    if s > TIMEOUT: raise FeatureError(f"Claude 超過 {TIMEOUT // 60} 分鐘沒有完成，請降低複雜度或換較快的模型")
                    w.poll()
                    time.sleep(.3)
            finally:
                if p.poll() is None: p.kill()
                p.wait(); _state["proc"] = None; w.f.close()
        if _state["cancel"]: raise FeatureError("已停止 AI 設計")
        out, err = ((t / f).read_text(encoding="utf-8", errors="replace").strip() for f in ("out.txt", "err.txt"))
    r = None
    for x in out.splitlines():
        try: d = json.loads(x)
        except ValueError: continue
        if isinstance(d, dict) and d.get("type") == "result": r = d
    if r is None: raise FeatureError("Claude 沒有正常回覆：" + (err or out or "沒有輸出")[:300])
    text = str(r.get("result") or "").strip()
    if r.get("is_error") or not text:
        _state["v"] = None
        raise FeatureError("Claude 回報：" + (text or str(r.get("subtype") or "空白內容"))[:300])
    return text


def parse(text):
    a, b = text.find("{"), text.rfind("}")
    if a < 0 or b < a: raise ValueError("回覆中沒有 JSON")
    try: d = json.loads(text[a:b + 1])
    except json.JSONDecodeError as e: raise ValueError(f"JSON 格式錯誤：{e}")
    if not isinstance(d, dict): raise ValueError("JSON 必須是物件")
    return d


# ---------- 檢查 ----------
def _loc(M):
    import build123d as bd
    from nanocct.gp import gp_Trsf
    from nanocct.TopLoc import TopLoc_Location
    q = gp_Trsf(); q.SetValues(*M[:3].ravel().tolist())
    return bd.Location(TopLoc_Location(q))


def clashes(doc, limit=60):
    """各零件在組裝位置與運動中的互相穿透：{(A, B): (體積, 圈數)}；超過 limit 秒就先回傳已找到的"""
    ev = Evaluator(doc).run()
    used, (mo, _, _) = ev.consumed(), motion.collect(ev)
    items = [(q[4], nid, k, q[1], q[2]) for nid in ev.nodes if nid not in used and ev.nodes[nid].get("type") != "sketch" for k, q in enumerate(ev.parts(nid))]
    bad, t0 = {}, time.monotonic()
    std = {nid for nid, n in ev.nodes.items() if n.get("type") == "part"}
    for t in (0, .13, .37, .5, .71) if mo else (0,):
        P = [(n, nid, s.moved(_loc(motion.pose(mo[nid], k, t)) * l if nid in mo else l)) for n, nid, k, s, l in items]
        B = [p[2].bounding_box() for p in P]
        for i, (n, a, s) in enumerate(P):
            halt()
            for j in range(i):
                m, b, q = P[j]
                if a == b or t and a not in mo and b not in mo: continue
                if any(min(getattr(B[i].max, x), getattr(B[j].max, x)) - max(getattr(B[i].min, x), getattr(B[j].min, x)) < .02 for x in "XYZ"): continue
                if time.monotonic() - t0 > limit: return bad
                r = s.intersect(q) or []
                v = sum(x.volume for x in r) if isinstance(r, (list, tuple)) else r.volume
                if v < (.2 * min(s.volume, q.volume) if {a, b} & std else 1): continue  # 標準件的螺牙與緊配合可少量重疊
                key = (m, n)
                if v > bad.get(key, (0, 0))[0]: bad[key] = (round(v, 1), t)
    return bad


def review(doc, need=0, moving=False, known=()):
    """回傳 (必須修正的錯誤, 品質問題)"""
    from .ai import validate_doc
    with LOCK:
        prog("驗證幾何", doc.get("name", ""), stage="check"); note(f"收到「{doc.get('name', '')}」共 {len(doc['nodes'])} 個特徵，驗證幾何")
        hard = validate_doc(doc)
        if hard: return hard, []
        soft = []
        if need and len(doc["nodes"]) < need: soft.append(f"只有 {len(doc['nodes'])} 個節點，內容太簡單，至少需要 {need} 個有實際作用的節點")
        if moving and not any(n.get("motion") for n in doc["nodes"]): soft.append("沒有任何 motion，請加入符合機構原理的運動")
        prog("檢查零件互撞", doc.get("name", ""), stage="clash"); note("幾何正確，檢查互撞、斷開與列印尺寸")
        for (a, b), (v, t) in clashes(doc).items():
            if (a, b) not in known: soft.append(f"「{a}」與「{b}」在第 {t} 圈互相穿透 {v} mm³")
        ev = Evaluator(doc).run()
        used = ev.consumed()
        for nid, n in ev.nodes.items():
            if nid not in used and n.get("type") in ("cut", "fuse") and len(ev.vals[nid].shape.solids()) > 1: soft.append(f"「{n.get('name')}」分離成 {len(ev.vals[nid].shape.solids())} 塊，必須連成一體")
        for u in assembly.layout(ev, (256, 256))[0]:
            if u["over"]: soft.append(f"「{u['name']}」超出 256 × 256 mm 列印床")
        return [], soft


def merge(old, d):
    """把修改內容（只含變動的節點）合併回原文件，並依相依關係重新排序"""
    new = {k: v for k, v in old.items() if k != "thumb"}
    for k in ("name", "desc", "params", "layers", "whole"):
        if k in d: new[k] = d[k]
    drop, nodes = set(d.get("remove") or []), {n["id"]: n for n in old["nodes"]}
    for n in d.get("nodes") or []: nodes[n["id"]] = n
    nodes = {i: n for i, n in nodes.items() if i not in drop}
    out, seen = [], set()

    def put(i):
        if i in seen or i not in nodes: return
        seen.add(i)
        for j in nodes[i].get("in") or []: put(j)
        out.append(nodes[i])
    for i in nodes: put(i)
    miss = {j for n in out for j in n.get("in") or [] if j not in nodes}
    if miss: raise ValueError(f"仍有節點引用已不存在的 {', '.join(sorted(miss))}")
    new["nodes"] = out
    return new


def halt():
    """檢查途中也能停止；由各來源的 _loop 設定要看哪一個取消旗標"""
    f = getattr(_job, "stop", None)
    if f and f(): raise FeatureError("已停止 AI 設計")


def found(errs):
    """把檢查出的問題寫進進度內容"""
    note(f"發現 {len(errs)} 個問題：" + "；".join(errs[:3]) + ("…" if len(errs) > 3 else ""))


def _loop(system, prompt, model, effort, name, build, check):
    """設計→驗證→修正；全部重試後仍只剩品質問題時，連同問題一起交給使用者"""
    if not _busy.acquire(blocking=False): raise FeatureError("另一個 AI 設計正在進行")
    _state["cancel"] = False; _job.stop = lambda: _state["cancel"]
    best, msg, errs = None, prompt, []
    try:
        for k in range(1, TRIES + 1):
            note("送出需求，AI 構思中" if k == 1 else f"第 {k} 次：請 AI 修正")
            raw = ask(system, msg, model, effort, "Claude 設計中" if k == 1 else f"Claude 修正中（第 {k}/{TRIES} 次）", k)
            try:
                doc = build(parse(raw)); hard, soft = check(doc); halt()
            except FeatureError: raise
            except Exception as e: hard, soft, doc = [f"{type(e).__name__}: {e}"[:300]], [], None
            if not hard:
                if not soft: return doc, k, []
                if best is None or len(soft) < len(best[1]): best = (doc, soft)
            errs = hard + soft; found(errs)
            msg = f"{prompt}\n\n## 你上一次的輸出\n{raw}\n\n## EasyCAD 檢查出的問題，請全部修正後，依相同格式重新輸出完整 JSON\n" + "\n".join(f"- {e}" for e in errs[:12])
        if best: return best[0], TRIES, best[1]
        raise FeatureError(f"Claude 試了 {TRIES} 次仍無法通過幾何驗證：" + "；".join(errs[:4]))
    finally:
        _job.stop = None; _busy.release()


def _reference(cat):
    """同類別的現有名稱（避免重複）與一個大小適中的範例（示範寫法）"""
    names, pool = [], []
    for p in EXAMPLES.glob("*.ecad"):
        try: d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError): continue
        if d.get("cat") != cat: continue
        names.append(d.get("name", "")); d.pop("thumb", None)
        s = json.dumps(d, ensure_ascii=False, separators=(",", ":"))
        if 5000 < len(s) < 16000 and any(n.get("motion") for n in d["nodes"]): pool.append(s)
    return names, random.choice(pool) if pool else ""


def generate(system, prompt, cat, complexity, whole, model):
    from .ai import _extract_json
    names, ref = _reference(cat)
    if names: prompt += "\n- 下列題材已經有了，請做不同的東西：" + "、".join(names[:80]) + "\n"
    if ref: prompt += f"\n## 寫法參考（只參考格式與間隙處理，不可照抄題材）\n{ref}\n"
    moving = complexity != "medium" and cat in ("齒輪機構", "可動玩具", "教學模型", "機械零件")

    def build(d):
        d = _extract_json(json.dumps(d, ensure_ascii=False)); d["cat"] = cat
        if whole: d["whole"] = True
        else: d.pop("whole", None)
        return d
    return _loop(system + EXTRA, prompt + "\n只輸出一個完整的 `.ecad` JSON。", model, EFFORT.get(complexity, "medium"), cat, build, lambda d: review(d, MIN_NODES.get(complexity, 0), moving))


def modify(system, doc, prompt, model):
    slim = {k: v for k, v in doc.items() if k != "thumb"}
    with LOCK: known = set(clashes(slim, 30))
    fmt = """
## 本次輸出格式（取代上文的完整文件）
只輸出有變動的部分：
{"nodes": [新增或修改過的節點，每個都要寫完整內容；修改時沿用原 id，新增時用沒用過的 id], "remove": [要刪除的節點 id], "name"/"desc"/"params"/"layers"/"whole": 有改才寫，且寫完整新值}
沒有變動的節點不要重複輸出。"""
    p = f"任務：依需求修改這個 EasyCAD 模型，其他部分維持原樣。\n使用者需求：{prompt.strip()}\n\n原始模型：\n{json.dumps(slim, ensure_ascii=False, separators=(',', ':'))}"

    def build(d):
        new = merge(slim, d)
        if new == slim: raise ValueError("沒有任何變動")
        return new
    return _loop(system + EXTRA + fmt, p, model, "medium", doc.get("name", ""), build, lambda d: review(d, known=known))
