"""透過本機 Antigravity CLI（agy）設計與修改模型：使用者的 Google / Antigravity 帳號，免 API Key，可獨立執行。"""
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from . import ai_claude
from .engine import LOCK, FeatureError

INSTALL_CMD_WIN = "irm https://antigravity.google/cli/install.ps1 | iex"
INSTALL_CMD_UNIX = "curl -fsSL https://antigravity.google/cli/install.sh | bash"
INSTALL_CMD = INSTALL_CMD_WIN if os.name == "nt" else INSTALL_CMD_UNIX
DEFAULT_MODEL = "gemini-4-neon-medium"
MODELS = [
    ("gemini-4-neon-medium", "Gemini Neon Medium（平衡推薦）"),
    ("gemini-4-neon-high", "Gemini Neon High（旗艦深度推理）"),
    ("gemini-4-carbon-high", "Gemini Carbon High（前沿模型）"),
    ("gemini-helium-high", "Gemini Helium High（高速開發）"),
    ("gemini-helium-medium", "Gemini Helium Medium（快速輕量）"),
    ("gemini-4-hydrogen-high", "Gemini Hydrogen High"),
    ("claude-opus-5-5-high", "Claude Opus 5.5 High"),
    ("claude-sonnet-5-5-high", "Claude Sonnet 5.5 High"),
]
_LEGACY_MODEL_MAP = {
    "flash": "gemini-helium-medium",
    "flash_lite": "gemini-helium-low",
    "pro": "gemini-4-neon-high",
}
EFFORT = {"medium": "low", "high": "medium", "expert": "high"}
TIMEOUT = 900
TRIES = 3
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_state = {"t": 0.0, "v": None, "proc": None, "cancel": False}
_busy = threading.Lock()


def find():
    c = shutil.which("agy")
    if c and Path(c).suffix.lower() != ".ps1":
        return c
    home = Path.home()
    name = "agy.exe" if os.name == "nt" else "agy"
    cands = []
    if os.environ.get("LOCALAPPDATA"):
        la = Path(os.environ["LOCALAPPDATA"])
        cands += [
            la / "agy" / "bin" / name,
            la / "Antigravity" / "bin" / name,
            la / "Programs" / "Antigravity" / name,
        ]
    cands += [
        home / ".gemini" / "bin" / name,
        home / ".local" / "bin" / name,
        home / ".antigravity" / "bin" / name,
        home / ".gemini" / "antigravity-cli" / "bin" / name,
    ]
    for p in cands:
        if p.is_file():
            return str(p)
    return None


def status(fresh=False):
    """{installed, logged_in, exe, install_cmd}；結果保留 30 秒。"""
    if not fresh and _state["v"] and time.monotonic() - _state["t"] < 30:
        return _state["v"]
    exe = find()
    v = {"installed": bool(exe), "logged_in": False, "exe": exe or "", "install_cmd": INSTALL_CMD}
    if exe:
        try:  # 已登入時結束碼為 0；輸出可能含帳號資料，不讀取
            r = subprocess.run([exe, "login", "--status"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20, creationflags=NOWIN)
            v["logged_in"] = r.returncode == 0
        except (OSError, subprocess.SubprocessError):
            pass
    _state.update(t=time.monotonic(), v=v)
    return v


def install():
    """開啟終端機視窗執行官方 Antigravity CLI（agy）安裝腳本。"""
    if os.name == "nt":
        subprocess.Popen(
            ["powershell", "-NoExit", "-ExecutionPolicy", "Bypass", "-Command", INSTALL_CMD_WIN],
            creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
        )
    else:
        raise FeatureError(f"請在終端機執行安裝指令：{INSTALL_CMD_UNIX}")
    _state["v"] = None


def login():
    """開啟主控台視窗執行 agy login，由使用者在瀏覽器完成 Google 帳號登入。"""
    exe = find()
    if not exe:
        raise FeatureError(f"尚未安裝 Antigravity CLI（agy），請先執行：{INSTALL_CMD}")
    subprocess.Popen([exe, "login"], creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))
    _state["v"] = None


def cancel():
    _state["cancel"] = True
    p = _state["proc"]
    if p and p.poll() is None:
        p.kill()


# agy 預設會自動執行指令與讀取其他資料夾；這裡只需要它回覆文字，因此單次工作階段內全部禁止（不改使用者自己的設定）
RULES = {
    "agentMode": "", "toolPermission": "strict", "allowNonWorkspaceAccess": False,
    "permissions": {"allow": [], "deny": [f"{a}(*)" for a in ("command", "read_file", "write_file", "read_url", "execute_url", "download_url", "mcp")]},
}


def _result(out):
    """stream-json 輸出中最後一個 result 事件：(文字, 錯誤)"""
    r = {}
    for line in out.splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if isinstance(d, dict) and d.get("event") == "result":
            r = d.get("result") or {}
    return str(r.get("response") or "").strip(), str(r.get("error") or "")


def delta(d):
    """agy 串流事件中的文字片段"""
    s = d.get("step_update") or {}
    return s.get("text_delta") or "" if s.get("step_type") == "agent_response" else ""


def ask(system, prompt, model, effort, label, k=1):
    exe = find()
    if not exe:
        raise FeatureError(f"尚未安裝 Antigravity CLI（agy），請先在 PowerShell 執行：{INSTALL_CMD}")
    with tempfile.TemporaryDirectory(prefix="easycad_agy_", ignore_cleanup_errors=True) as tmp:
        t = Path(tmp)
        # 提示由 stdin 送入：沒有命令列長度限制，也不必開放讀檔
        msg = {"event": "user", "message": {"content": f"{system}\n\n{prompt}"}}
        (t / "in.txt").write_text(json.dumps(msg) + "\n", encoding="utf-8")
        cmd = [exe, "--no-server", "--input-format", "stream-json", "--output-format", "stream-json", "--disable-slash-commands", "--settings", json.dumps(RULES)]
        if model:
            m = _LEGACY_MODEL_MAP.get(str(model).strip(), str(model).strip())
            cmd += ["--model", m]
        # agy 的模型名稱已包含思考深度（-low/-medium/-high），不額外加 --effort 以免衝突
        t0 = time.monotonic()
        with open(t / "in.txt", "rb") as fi, open(t / "out.txt", "wb") as fo, open(t / "err.txt", "wb") as fe:
            p = _state["proc"] = subprocess.Popen(cmd, stdin=fi, stdout=fo, stderr=fe, cwd=tmp, creationflags=NOWIN)
            w = ai_claude.Watch(t / "out.txt", delta, label, k)
            try:
                while p.poll() is None:
                    if _state["cancel"]:
                        raise FeatureError("已停止 AI 設計")
                    s = int(time.monotonic() - t0)
                    if s > TIMEOUT:
                        raise FeatureError(f"Antigravity CLI（agy）超過 {TIMEOUT // 60} 分鐘沒有完成，請降低複雜度或換較快的模型")
                    w.poll()
                    time.sleep(0.3)
            finally:
                if p.poll() is None:
                    p.kill()
                p.wait()
                _state["proc"] = None
                w.f.close()
        if _state["cancel"]:
            raise FeatureError("已停止 AI 設計")
        out, err = ((t / f).read_text(encoding="utf-8", errors="replace").strip() for f in ("out.txt", "err.txt"))
        rc = p.returncode
    text, msg = _result(out)
    if not text:
        _state["v"] = None  # 可能是登入失效，下次重新檢查
        raise FeatureError("Antigravity CLI（agy）沒有正常回覆：" + (msg or err or f"結束碼 {rc}")[:300])
    return text


def _loop(system, prompt, model, effort, name, build, check):
    """設計→驗證→修正；與 ai_claude 相同的 3 次 OpenCascade 驗證修復流程。"""
    if not _busy.acquire(blocking=False):
        raise FeatureError("另一個 AI 設計正在進行")
    _state["cancel"] = False
    ai_claude._job.stop = lambda: _state["cancel"]
    best, msg, errs = None, prompt, []
    try:
        for k in range(1, TRIES + 1):
            ai_claude.note("送出需求，AI 構思中" if k == 1 else f"第 {k} 次：請 AI 修正")
            raw = ask(system, msg, model, effort, "Antigravity 設計中" if k == 1 else f"Antigravity 修正中（第 {k}/{TRIES} 次）", k)
            try:
                doc = build(ai_claude.parse(raw))
                hard, soft = check(doc)
                ai_claude.halt()
            except FeatureError:
                raise
            except Exception as e:
                hard, soft, doc = [f"{type(e).__name__}: {e}"[:300]], [], None
            if not hard:
                if not soft:
                    return doc, k, []
                if best is None or len(soft) < len(best[1]):
                    best = (doc, soft)
            errs = hard + soft
            ai_claude.found(errs)
            msg = (
                f"{prompt}\n\n## 你上一次的輸出\n{raw}\n\n"
                "## EasyCAD 檢查出的問題，請全部修正後，依相同格式重新輸出完整 JSON\n"
                + "\n".join(f"- {e}" for e in errs[:12])
            )
        if best:
            return best[0], TRIES, best[1]
        raise FeatureError(f"Antigravity CLI（agy）試了 {TRIES} 次仍無法通過幾何驗證：" + "；".join(errs[:4]))
    finally:
        ai_claude._job.stop = None
        _busy.release()


def generate(system, prompt, cat, complexity, whole, model):
    from .ai import _extract_json
    names, ref = ai_claude._reference(cat)
    if names:
        prompt += "\n- 下列題材已經有了，請做不同的東西：" + "、".join(names[:80]) + "\n"
    if ref:
        prompt += f"\n## 寫法參考（只參考格式與間隙處理，不可照抄題材）\n{ref}\n"
    moving = complexity != "medium" and cat in ("齒輪機構", "可動玩具", "教學模型", "機械零件")

    def build(d):
        d = _extract_json(json.dumps(d, ensure_ascii=False))
        d["cat"] = cat
        if whole:
            d["whole"] = True
        else:
            d.pop("whole", None)
        return d

    return _loop(
        system + ai_claude.EXTRA,
        prompt + "\n只輸出一個完整的 `.ecad` JSON。",
        model,
        EFFORT.get(complexity, "medium"),
        cat,
        build,
        lambda d: ai_claude.review(d, ai_claude.MIN_NODES.get(complexity, 0), moving),
    )


def modify(system, doc, prompt, model):
    slim = {k: v for k, v in doc.items() if k != "thumb"}
    with LOCK:
        known = set(ai_claude.clashes(slim, 30))
    fmt = """
## 本次輸出格式（取代上文的完整文件）
只輸出有變動的部分：
{"nodes": [新增或修改過的節點，每個都要寫完整內容；修改時沿用原 id，新增時用沒用過的 id], "remove": [要刪除的節點 id], "name"/"desc"/"params"/"layers"/"whole": 有改才寫，且寫完整新值}
沒有變動的節點不要重複輸出。"""
    p = f"任務：依需求修改這個 EasyCAD 模型，其他部分維持原樣。\n使用者需求：{prompt.strip()}\n\n原始模型：\n{json.dumps(slim, ensure_ascii=False, separators=(',', ':'))}"

    def build(d):
        new = ai_claude.merge(slim, d)
        if new == slim:
            raise ValueError("沒有任何變動")
        return new

    return _loop(system + ai_claude.EXTRA + fmt, p, model, "medium", doc.get("name", ""), build, lambda d: ai_claude.review(d, known=known))
