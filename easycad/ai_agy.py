"""透過本機 Antigravity CLI（agy -p）設計與修改模型：使用者的 Google / Antigravity 帳號，免 API Key，可獨立執行。"""
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from . import ai_claude
from .engine import LOCK, PROGRESS, FeatureError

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
    """{installed, exe, install_cmd}；結果保留 30 秒。"""
    if not fresh and _state["v"] and time.monotonic() - _state["t"] < 30:
        return _state["v"]
    exe = find()
    v = {"installed": bool(exe), "exe": exe or "", "install_cmd": INSTALL_CMD}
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


def ask(system, prompt, model, effort, label, name):
    exe = find()
    if not exe:
        raise FeatureError(f"尚未安裝 Antigravity CLI（agy），請先在 PowerShell 執行：{INSTALL_CMD}")
    with tempfile.TemporaryDirectory(prefix="easycad_agy_") as tmp:
        t = Path(tmp)
        full_in = f"{system}\n\n{prompt}"
        (t / "in.txt").write_text(full_in, encoding="utf-8")
        cmd = [exe, "--output-format", "text", "--disable-slash-commands"]
        if model:
            m = _LEGACY_MODEL_MAP.get(str(model).strip(), str(model).strip())
            cmd += ["--model", m]
        # agy 的模型名稱已包含思考深度（-low/-medium/-high），不額外加 --effort 以免衝突
        if len(full_in) <= 24000:
            cmd += ["-p", full_in]
        else:
            cmd += ["-p", "請讀取目前目錄的 in.txt 並完全依照其中的規則與任務執行，最後只輸出完整的 JSON，不要加其他說明。"]
        t0 = time.monotonic()
        with open(t / "out.txt", "wb") as fo, open(t / "err.txt", "wb") as fe:
            p = _state["proc"] = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=fo, stderr=fe, cwd=tmp, creationflags=NOWIN)
            try:
                while p.poll() is None:
                    if _state["cancel"]:
                        raise FeatureError("已取消 AI 設計")
                    s = int(time.monotonic() - t0)
                    if s > TIMEOUT:
                        raise FeatureError(f"Antigravity CLI（agy）超過 {TIMEOUT // 60} 分鐘沒有完成，請降低複雜度或換較快的模型")
                    PROGRESS.update(step=f"{label}（{s}s）", name=name, i=0, n=0)
                    time.sleep(0.3)
            finally:
                if p.poll() is None:
                    p.kill()
                p.wait()
                _state["proc"] = None
        if _state["cancel"]:
            raise FeatureError("已取消 AI 設計")
        out, err = ((t / f).read_text(encoding="utf-8", errors="replace").strip() for f in ("out.txt", "err.txt"))
        rc = p.returncode
    if rc != 0 and not out:
        raise FeatureError("Antigravity CLI（agy）執行失敗：" + (err or f"結束碼 {rc}")[:300])
    if not out:
        raise FeatureError("Antigravity CLI（agy）未回傳內容：" + err[:300])
    return out


def _loop(system, prompt, model, effort, name, build, check):
    """設計→驗證→修正；與 ai_claude 相同的 3 次 OpenCascade 驗證修復流程。"""
    if not _busy.acquire(blocking=False):
        raise FeatureError("另一個 AI 設計正在進行")
    _state["cancel"] = False
    best, msg, errs = None, prompt, []
    try:
        for k in range(1, TRIES + 1):
            raw = ask(system, msg, model, effort, "agy 設計中" if k == 1 else f"agy 修正中（第 {k}/{TRIES} 次）", name)
            try:
                doc = build(ai_claude.parse(raw))
                hard, soft = check(doc)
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
            msg = (
                f"{prompt}\n\n## 你上一次的輸出\n{raw}\n\n"
                "## EasyCAD 檢查出的問題，請全部修正後，依相同格式重新輸出完整 JSON\n"
                + "\n".join(f"- {e}" for e in errs[:12])
            )
        if best:
            return best[0], TRIES, best[1]
        raise FeatureError(f"Antigravity CLI（agy）試了 {TRIES} 次仍無法通過幾何驗證：" + "；".join(errs[:4]))
    finally:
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
