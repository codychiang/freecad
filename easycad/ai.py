"""Antigravity CLI（agy）/ Claude Code AI 整合：生成複雜參數化範例與修改既有模型，並由 OpenCascade 自動驗證。

預設透過本機 Antigravity CLI（agy -p，見 ai_agy.py，免 API Key，可獨立執行）；
亦可切換使用本機已登入的 Claude Code（見 ai_claude.py，免 API Key）。
"""
from concurrent.futures import ThreadPoolExecutor
import json
import os
import random
import re
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from . import ai_agy, ai_claude, motion
from .engine import LOCK, Evaluator, FeatureError, PROGRESS
from .paths import CACHE, EXAMPLES, GENERATED, RES

CFG_PATH = CACHE / "ai_config.json"
DEFAULT_AG_MODEL = ai_agy.DEFAULT_MODEL
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
AG_MODELS = [
    ("flash", "Antigravity Flash（快速、平衡）"),
    ("pro", "Antigravity Pro（高複雜度機構推薦）"),
    ("flash_lite", "Antigravity Flash Lite（輕量高速）"),
    ("Gemini Neon (High)", "Gemini Neon High（旗艦深度推理）"),
    ("Gemini Neon (Medium)", "Gemini Neon Medium（旗艦平衡）"),
    ("Gemini Helium (High)", "Gemini Helium High（高速開發）"),
    ("Gemini Carbon (High)", "Gemini Carbon High（前沿模型）"),
    ("Orchestrator (Neon)", "Orchestrator Neon（規劃＋執行）"),
]
GEMINI_MODELS = [
    ("gemini-2.5-flash", "Gemini 2.5 Flash（快速、平衡）"),
    ("gemini-2.5-pro", "Gemini 2.5 Pro（高複雜度機構推薦）"),
    ("gemini-2.0-flash", "Gemini 2.0 Flash（輕量）"),
]
CATS = {
    "收納整理": 100, "居家桌面": 200, "工具治具": 300, "電子創客": 400,
    "機械零件": 500, "齒輪機構": 600, "可動玩具": 700, "教學模型": 800,
    "建築造型": 900, "節慶裝飾": 1000, "列印機配件": 1100,
}
SEEDS = {
    "齒輪機構": ["雙級行星減速展示機", "差速齒輪箱附雙輸出指標", "偏心凸輪三連推桿機構", "人字齒輪雙軸減速機", "棘輪單向間歇驅動器"],
    "可動玩具": ["多關節機械手爪玩具", "曲柄連桿擺尾機械魚", "齒輪連動旋轉木馬", "雙翼拍動機械蝴蝶", "齒條彈射迷你投石車"],
    "電子創客": ["帶散熱鰭片與旋鈕的桌上控台外殼", "雙軸伺服雲台支架", "模組化開發板測試治具座", "可調角度感測器支架"],
    "教學模型": ["單缸透明剖面活塞引擎模型", "三連滑輪省力實驗架", "曲柄滑塊與角度刻度教具", "阿基米德螺旋提水機模型"],
    "工具治具": ["螺旋微調精密夾具", "雙導桿平行平口鉗", "可調角度焊接輔助夾座", "多規格鑽孔定位導規"],
    "列印機配件": ["雙軸承低阻力料盤滾輪架", "模組化噴嘴與六角扳手旋轉收納塔", "多段懸空與橋接綜合校準板"],
    "機械零件": ["帶防脫限位的精密鳩尾滑台", "雙向止推法蘭聯軸器", "附手柄的六輻手輪與鎖緊轂"],
    "建築造型": ["五層飛簷八角涼亭模型", "旋轉扭轉現代摩天塔", "帶拱門與城垛的歐式鐘樓"],
    "節慶裝飾": ["雙層反向旋轉雪花音樂盒造型", "鏤空六角宮燈附頂蓋掛環", "立體螺旋幾何聖誕樹"],
    "居家桌面": ["可旋轉多格文具與手機整合座", "雙層瀝水斜槽肥皂與海綿盤", "齒輪造型名片與筆筒座"],
    "收納整理": ["附鉸鏈掀蓋與內部分隔的零件寶箱", "旋轉分格螺絲整理轉盤", "三層階梯式工具與元件收納架"],
}
COMPLEXITY = {
    "medium": ("中級", "至少 12～20 個節點、3～5 個獨立零件、至少 3 個設計變數，含布林聯集／差集與倒角或圓角。"),
    "high": ("高級", "至少 20～35 個節點、4～8 個獨立零件、至少 4 個設計變數、規劃 2～4 個圖層（layers），包含精密布林運算、陣列與連動運動動畫（motion）。"),
    "expert": ("專家級", "至少 30～50 個節點、5～10 個獨立零件、完整參數化算式與圖層（layers），設計具真實機械結構的多零件可動機構（齒輪嚙合、連桿、防脫關節或精密組裝）並附準確的運動動畫（motion）。"),
}

SCHEMA_DOC = """你是 EasyCAD 的專業參數化 3D CAD 機構設計師。請只輸出合法的 JSON（一個 EasyCAD `.ecad` 文件），不要輸出任何額外說明文字或 Markdown 標記。

## EasyCAD `.ecad` JSON 格式規範
```json
{
  "name": "模型名稱（繁體中文）",
  "desc": "兩行以內的設計說明（繁體中文）",
  "cat": "類別名稱",
  "whole": false,
  "params": [{"name": "變數名", "expr": 10}],
  "layers": [{"id": "L1", "name": "圖層名", "color": "#ee7b30", "visible": true, "locked": false}],
  "nodes": [
    {"id": "n1", "type": "box", "name": "名稱", "visible": true, "pos": [0, 0, 0], "rot": [0, 0, 0], "p": {...}, "in": [], "color": "#ee7b30", "material": "pla", "layer": "L1"}
  ]
}
```

## 支援的節點類型與參數 `p`（所有尺寸單位 mm，數值欄可用數字或含變數的四則/三角算式如 `"寬/2 + 5"`、`cos(30)*r`，三角函數為角度制）
1. 基本體（底面中心在 `z=0` 往上長；`sphere` 中心在原點；`torus` 中心在原點）：
   - `box`: `{"l": 長X, "w": 寬Y, "h": 高Z}`
   - `cylinder`: `{"d": 直徑, "h": 高Z, "angle": 360}`
   - `tube`: `{"do": 外徑, "di": 內徑, "h": 高Z}`（必須 `do > di > 0`）
   - `cone`: `{"d1": 底直徑, "d2": 頂直徑, "h": 高Z}`
   - `sphere`: `{"d": 直徑}`
   - `torus`: `{"d1": 主直徑, "d2": 管徑}`（必須 `d1 > d2 > 0`）
   - `prism`: `{"n": 邊數(>=3), "d": 外接直徑, "h": 高Z}`
   - `wedge`: `{"l": 底長, "t": 頂長(>=0), "w": 寬Y, "h": 高Z}`
   - `text`: `{"text": "文字", "size": 字高, "h": 厚度, "font": "Arial"}`
2. 標準零件 `part`（`p` 含 `"part"` 與對應參數）：
   - 正齒輪 `"part": "spur"`: `{"part": "spur", "m": 模數(>=0.5), "z": 齒數(6..120), "h": 齒寬, "bore": 軸孔(< m*z - 2.6*m), "hub_d": 0, "hub_h": 0, "key": false, "back": 0.2, "pa": "20"}`
   - 內齒環 `"part": "ringgear"`: `{"part": "ringgear", "m": 模數, "z": 齒數(16..120), "h": 齒寬, "wall": 環壁厚, "back": 0.2}`
   - 齒條 `"part": "rack"`: `{"part": "rack", "m": 模數, "z": 齒數, "h": 齒寬, "base": 基底厚}`
   - 傘齒輪 `"part": "bevel"`: `{"part": "bevel", "m": 模數, "z": 齒數, "z2": 配對齒數, "b": 齒寬, "bore": 軸孔}`
   - 培林 `"part": "bearing"`: `{"part": "bearing", "size": "608"}`（屬於外購件）
3. 陣列與鏡射（`in` 放 1 個來源節點 id）：
   - `linear`: `{"nx": X數, "dx": X距, "ny": Y數, "dy": Y距, "nz": Z數, "dz": Z距, "center": false, "merge": false}`
   - `polar`: `{"count": 數量, "angle": 360, "axis": "z", "cx": 0, "cy": 0, "cz": 0, "merge": false}`
   - `mirror`: `{"plane": "XZ"|"YZ"|"XY", "offset": 0, "copy": true}`
4. 布林與修飾（被列入 `in` 的子節點會被消耗，只有未被消耗的頂層節點會顯示）：
   - `fuse`: `p: {}`, `in: [id1, id2, ...]`（至少 2 個且須彼此相交或重疊至少 0.1 mm 才能融合成單一實體）
   - `cut`: `p: {}`, `in: [主體id, 刀具id1, ...]`（第一個減去其餘；刀具不可把主體完全切光）
   - `common`: `p: {}`, `in: [id1, id2]`
   - `fillet`: `{"r": 半徑, "edges": "vertical"|"top"|"bottom"|"ends"|"all"}`, `in: [id]`（半徑須小於邊長的一半，避免失敗）
   - `chamfer`: `{"dist": 距離, "edges": "ends"|"vertical"|"top"|"bottom"|"all"}`, `in: [id]`
5. 運動動畫（可加在頂層實體的 `"motion"` 欄位）：
   - 旋轉：`{"kind": "rotate", "axis": "x"|"y"|"z", "cx": 0, "cy": 0, "cz": 0, "ratio": 1}`（齒輪對從動輪填 `"-主動齒/從動齒"`）
   - 往復滑動：`{"kind": "slide", "axis": "x"|"y"|"z", "cx": 0, "cy": 0, "cz": 0, "ratio": 1, "stroke": 20, "phase": 0}`
   - 來回擺動：`{"kind": "swing", "axis": "x"|"y"|"z", "cx": 0, "cy": 0, "cz": 0, "ratio": 1, "angle": 30, "phase": 0}`
   - 行星公自轉：`{"kind": "planet", "axis": "z", "cx": 0, "cy": 0, "cz": 0, "ratio": "s/(s+r)", "spin": "..."}`

## 嚴格設計要求
- 所有 `id` 唯一（`n1`, `n2`, ...），`in` 只能引用前面已定義的節點 id。
- 整體尺寸請控制在 220 × 220 × 180 mm 以內，確保能放進 256 × 256 mm 列印床。
- 不同獨立零件之間在組裝位置必須留出合理的列印間隙（拆件 `0.2~0.3 mm`，一體原位列印 `0.35 mm`），不可互相穿透。
- 善用配色（如 `#2b3038` 深灰、`#ee7b30` 橘、`#2a9d9a` 青綠、`#e8b93a` 黃、`#2f6fdb` 藍、`#d2453c` 紅、`#9aa7b8` 銀灰）並替頂層物件指定 `layer` 與 `color`。
"""


def ag_env():
    """檢查是否由 Antigravity 對話啟動（免 API Key）。"""
    addr = (os.environ.get("ANTIGRAVITY_LS_ADDRESS") or "").strip()
    csrf = (os.environ.get("ANTIGRAVITY_CSRF_TOKEN") or "").strip()
    proj = (os.environ.get("ANTIGRAVITY_PROJECT_ID") or "").strip()
    return {"ready": bool(addr and csrf), "addr": addr, "csrf": csrf, "project_id": proj}


def load_config():
    cfg = {}
    if CFG_PATH.is_file():
        try:
            cfg = json.loads(CFG_PATH.read_text(encoding="utf-8"))
        except Exception:
            cfg = {}
    ag = ag_env()
    agy = ai_agy.status()
    env_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
    key = (cfg.get("api_key") or env_key).strip()
    ag_model = (cfg.get("ag_model") or DEFAULT_AG_MODEL).strip()
    gem_model = (cfg.get("model") or DEFAULT_GEMINI_MODEL).strip()
    cl = ai_claude.status()
    ok = {"antigravity": agy["installed"] and agy["logged_in"], "claude": cl["installed"] and cl["logged_in"], "apikey": bool(key)}
    pick = cfg.get("provider")
    if pick not in ("antigravity", "claude"):  # 預設一律使用 Antigravity CLI（agy），未安裝時於介面提醒安裝
        pick = "antigravity"
    return {
        "provider": pick,
        "ok": ok,
        "agy": agy,
        "claude": cl,
        "claude_model": cfg.get("claude_model") or "opus",
        "ag": ag,
        "ag_model": ag_model,
        "api_key": key,
        "from_env": bool(env_key and not cfg.get("api_key")),
        "model": gem_model,
    }


def public_config():
    c = load_config()
    pv = c["provider"]
    model = {"claude": c["claude_model"], "antigravity": c["ag_model"], "apikey": c["model"]}[pv]
    models = {"claude": ai_claude.MODELS, "antigravity": ai_agy.MODELS, "apikey": GEMINI_MODELS}
    k = c["api_key"]
    hint = f"{k[:4]}…{k[-4:]}" if len(k) >= 10 else ("已設定" if k else "")
    return {
        "ready": c["ok"][pv],
        "provider": pv,
        "ok": c["ok"],
        "agy": c["agy"],
        "claude": c["claude"],
        "ag_ready": c["ok"]["antigravity"],
        "has_key": bool(k),
        "key_hint": hint,
        "from_env": c["from_env"],
        "model": model,
        "models": [{"id": i, "label": l} for i, l in models[pv]],
        "all_models": {
            "antigravity": [{"id": i, "label": l} for i, l in ai_agy.MODELS],
            "claude": [{"id": i, "label": l} for i, l in ai_claude.MODELS],
        },
        "selected_models": {
            "antigravity": c["ag_model"],
            "claude": c["claude_model"],
        },
        "categories": list(CATS.keys()),
    }


def save_config(api_key=None, model=None, provider=None, ag_model=None, claude_model=None):
    cfg = {}
    if CFG_PATH.is_file():
        try:
            cfg = json.loads(CFG_PATH.read_text(encoding="utf-8"))
        except Exception:
            cfg = {}
    if provider in ("claude", "antigravity"):  # Gemini API Key 來源目前不開放選用
        cfg["provider"] = provider
    if ag_model is not None and str(ag_model).strip():
        cfg["ag_model"] = str(ag_model).strip()
    if claude_model is not None and str(claude_model).strip():
        cfg["claude_model"] = str(claude_model).strip()
    if api_key is not None:
        api_key = str(api_key).strip()
        if api_key:
            cfg["api_key"] = api_key
        else:
            cfg.pop("api_key", None)
    if model is not None and str(model).strip():
        m = str(model).strip()
        pv = cfg.get("provider") or public_config()["provider"]
        if pv == "claude" or m in {x[0] for x in ai_claude.MODELS}:
            cfg["claude_model"] = m
        elif pv == "antigravity" or m in {x[0] for x in ai_agy.MODELS}:
            cfg["ag_model"] = m
        else:
            cfg["model"] = m
    CFG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    return public_config()


# ---------- Antigravity ConversationService（免 API Key）----------
def _ag_rpc(method, body, ag):
    url = f"http://{ag['addr']}/product.v1.ConversationService/{method}"
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Connect-Protocol-Version": "1",
            "x-antigravity-csrf-token": ag["csrf"],
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        msg = e.read().decode("utf-8", errors="ignore")[:300]
        raise FeatureError(f"Antigravity 對話服務錯誤（{e.code}）：{msg}")
    except Exception as e:
        raise FeatureError(f"無法連線至 Antigravity 對話服務：{e}")


def _run_via_antigravity(title, task_prompt, ag, model, in_path=None):
    job_id = uuid.uuid4().hex[:8]
    out_path = CACHE / f"ai_out_{job_id}.ecad"
    py = RES / ".venv" / "Scripts" / "python.exe"
    py_cmd = str(py) if py.is_file() else "python"
    prompt = (
        f"{SCHEMA_DOC}\n\n"
        f"## 執行任務（請直接把結果寫入檔案並驗證，不必詢問使用者）\n"
        f"{task_prompt}\n"
        f"1. 將最終完整的 EasyCAD `.ecad` JSON 寫入：`{out_path}`\n"
        f"2. 執行以下指令以 OpenCascade 驗證無任何幾何或算式錯誤，若失敗請直接修正並重測直到通過：\n"
        f"   `{py_cmd} -X utf8 -c \"import json, pathlib; from easycad.ai import validate_doc; e = validate_doc(json.loads(pathlib.Path(r'{out_path}').read_text(encoding='utf-8'))); assert not e, e; print('VALID OK')\"`\n"
        f"3. 驗證通過後即可結束回覆。"
    )
    body = {
        "title": f"EasyCAD AI：{title}",
        "model": (model or DEFAULT_AG_MODEL).strip() or DEFAULT_AG_MODEL,
        "tags": ["easycad-ai"],
        "prompt": [{"text": prompt}],
    }
    if ag["project_id"]:
        body["projectId"] = ag["project_id"]
    PROGRESS.update(step="已開啟 Antigravity 對話，設計中", name=title, i=0, n=0)
    created = _ag_rpc("CreateConversation", body, ag)
    cid = (created.get("conversation") or {}).get("id")
    if not cid:
        raise FeatureError("Antigravity 未回傳對話 ID")
    t0 = time.monotonic()
    try:
        while time.monotonic() - t0 < 360:
            time.sleep(2.0)
            elapsed = int(time.monotonic() - t0)
            PROGRESS.update(step=f"Antigravity 對話設計與驗證中（{elapsed}s）", name=title, i=0, n=0)
            info = _ag_rpc("GetConversation", {"conversationId": cid}, ag)
            state = (info.get("state") or {}).get("runState", "")
            if state == "RUN_STATE_IDLE":
                break
        else:
            raise FeatureError("Antigravity 對話逾時（超過 6 分鐘），請在 Antigravity 視窗檢視進度")
        if not out_path.is_file():
            raise FeatureError("Antigravity 對話已結束，但未產生模型檔，請在 Antigravity 視窗查看對話紀錄")
        doc = _extract_json(out_path.read_text(encoding="utf-8"))
        errs = validate_doc(doc)
        if errs:
            raise FeatureError("模型驗證未通過：" + "；".join(errs[:5]))
        return doc, 1, cid
    finally:
        out_path.unlink(missing_ok=True)
        if in_path and Path(in_path).is_file():
            Path(in_path).unlink(missing_ok=True)


# ---------- Gemini REST API（備援）----------
def _call_gemini(messages, api_key, model):
    if not api_key:
        raise FeatureError("未偵測到 Antigravity 對話連線，且尚未設定 Gemini API Key。請由 Antigravity 對話啟動 start.bat，或在「AI 模型設定」填入 API Key")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    payload = {
        "system_instruction": {"parts": [{"text": SCHEMA_DOC}]},
        "contents": messages,
        "generationConfig": {"temperature": 0.7, "responseMimeType": "application/json", "maxOutputTokens": 16384},
    }
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="ignore")
        try:
            msg = json.loads(body).get("error", {}).get("message", body[:300])
        except Exception:
            msg = body[:300]
        raise FeatureError(f"Gemini API 錯誤（{e.code}）：{msg}")
    except Exception as e:
        raise FeatureError(f"無法連線到 Gemini API：{e}")
    cands = data.get("candidates") or []
    if not cands:
        raise FeatureError("Gemini 未回傳內容，請稍後再試或更換提示詞")
    text = "".join(p.get("text", "") for p in (cands[0].get("content", {}).get("parts") or [])).strip()
    if not text:
        raise FeatureError("Gemini 回傳空白內容")
    return text


def _extract_json(text):
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if m:
        text = m.group(1)
    try:
        d = json.loads(text)
    except json.JSONDecodeError as e:
        raise ValueError(f"JSON 格式錯誤：{e}")
    if not isinstance(d, dict) or not isinstance(d.get("nodes"), list) or not d["nodes"]:
        raise ValueError("回傳的 JSON 缺少有效的 nodes 陣列")
    d.setdefault("name", "AI 生成模型")
    d.setdefault("desc", "")
    d.setdefault("params", [])
    d.setdefault("layers", [])
    return d


def validate_doc(doc):
    """用 EasyCAD OpenCascade 核心驗證文件，回傳錯誤訊息清單（空清單表示通過）。"""
    with LOCK:
        return _validate(doc)


def _validate(doc):
    errs = []
    ev = Evaluator(doc).run()
    for k, v in ev.param_errors.items():
        errs.append(f"變數「{k}」錯誤：{v}")
    for nid, v in ev.errors.items():
        nm = ev.nodes.get(nid, {}).get("name", nid)
        errs.append(f"節點 {nid}（{nm}）錯誤：{v}")
    if errs:
        return errs
    used = ev.consumed()
    roots = [nid for nid, n in ev.nodes.items() if nid not in used and n.get("type") != "sketch"]
    if not roots:
        errs.append("沒有任何可見的頂層實體節點")
        return errs
    for nid in roots:
        ps = ev.parts(nid)
        if not ps:
            errs.append(f"頂層節點 {nid} 未產生幾何")
            continue
        for _, s, *_ in ps:
            if not s.is_valid or s.volume <= 0:
                errs.append(f"頂層節點 {nid}（{ev.nodes[nid].get('name', nid)}）幾何無效或體積為 0")
    _, merr, _ = motion.collect(ev)
    for nid, v in merr.items():
        errs.append(f"節點 {nid} 運動錯誤：{v}")
    return errs


def _run_with_repair(user_prompt, api_key, model, max_tries=3):
    messages = [{"role": "user", "parts": [{"text": user_prompt}]}]
    last_err = ""
    for attempt in range(1, max_tries + 1):
        PROGRESS.update(step="AI 生成模型" if attempt == 1 else f"AI 自動修正幾何（第 {attempt}/{max_tries} 次）", name=model, i=attempt - 1, n=max_tries)
        raw = _call_gemini(messages, api_key, model)
        try:
            doc = _extract_json(raw)
            errs = validate_doc(doc)
        except Exception as e:
            errs = [str(e)]
            doc = None
        if not errs and doc is not None:
            return doc, attempt
        last_err = "；".join(errs[:6])
        messages.append({"role": "model", "parts": [{"text": raw}]})
        messages.append({"role": "user", "parts": [{"text": "你輸出的模型在 EasyCAD OpenCascade 驗證失敗，請修正以下錯誤並輸出完整的修正後 JSON：\n" + "\n".join(f"- {e}" for e in errs[:8])}]})
    raise FeatureError(f"AI 嘗試 {max_tries} 次仍無法通過幾何驗證：{last_err}")


def next_example_no(cat):
    base = CATS.get(cat, 1200)
    used = {int(p.name.split("-")[0]) for p in EXAMPLES.glob("*.ecad") if p.name.split("-")[0].isdigit()}
    no = base + 1
    while no in used:
        no += 1
    return no


def save_as_example(doc):
    cat = doc.get("cat") if doc.get("cat") in CATS else "機械零件"
    doc["cat"] = cat
    with LOCK:  # 兩個來源同時完成時，編號不可重複
        return _write_example(doc, cat)


def _write_example(doc, cat):
    no = next_example_no(cat)
    clean = re.sub(r'[\\/*?"<>|:]', "", doc.get("name", "AI模型")).strip() or "AI模型"
    stem = f"{no}-{clean}"
    path = EXAMPLES / f"{stem}.ecad"
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    return stem


def save_generated(doc, provider, warnings=()):
    """先存到「未列入範例的新生成」，避免關閉程式後遺失；回傳檔名（不含副檔名）"""
    clean = re.sub(r'[\\/*?"<>|:.]', "", doc.get("name", "")).strip()[:60] or "AI模型"
    stem = f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:4]}-{clean}"
    tmp = GENERATED / f"{stem}.tmp"
    tmp.write_text(json.dumps({**doc, "ai": {"by": provider, "warnings": list(warnings)}}, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, GENERATED / f"{stem}.ecad")
    return stem


def keep_generated(path):
    """把新生成的模型列入範例，並從「未列入」移走"""
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc.pop("ai", None)
    saved = save_as_example(doc)
    path.unlink()
    return saved


def generate(cat="random", prompt="", complexity="high", whole=False, save_example=False, model=None, provider=None):
    """provider 由前端指定：兩個來源可以同時各生成一個，不受之後切換來源影響"""
    cfg = load_config()
    if provider in ("claude", "antigravity"):
        cfg["provider"] = provider
    ai_claude.JOBS[cfg["provider"]] = ai_claude._job.d = {"t0": time.monotonic()}
    try:
        return _generate(cfg, cat, prompt, complexity, whole, save_example, model)
    finally:
        ai_claude._job.d = None


def _generate(cfg, cat, prompt, complexity, whole, save_example, model):
    if not cat or cat == "random" or cat not in CATS:
        cat = random.choice(list(CATS.keys()))
    seed = random.choice(SEEDS[cat])
    c_label, c_rule = COMPLEXITY.get(complexity, COMPLEXITY["high"])
    mode_rule = (
        "設計為「一體原位列印（whole: true）」：所有可動關節保留 0.35 mm 單邊間隙、防脫落結構，適合多頭印表機一次印出。"
        if whole else
        "設計為「拆件獨立排版（whole: false）」：各獨立零件可平放列印再組裝，組裝間隙 0.2～0.25 mm。"
    )
    user_req = prompt.strip() if prompt and prompt.strip() else f"請在「{cat}」類別中發揮創意，設計一個原創且具代表性的複雜模型（靈感參考：{seed}，可自由延伸細節）。"
    full_prompt = (
        f"任務：設計一個全新的 EasyCAD 參數化 3D 模型。\n"
        f"- 類別：{cat}\n"
        f"- 複雜度：{c_label} — {c_rule}\n"
        f"- 列印方式：{mode_rule}\n"
        f"- 設計需求：{user_req}\n"
        f"- 請在 desc 開頭標註「{'【多頭一體列印・免組裝可動】' if whole else '【拆件列印・手動組裝】'}」，並將 whole 設為 {'true' if whole else 'false'}。\n"
    )
    conv_id, warnings = None, []
    if cfg["provider"] == "claude":
        doc, attempts, warnings = ai_claude.generate(SCHEMA_DOC, full_prompt, cat, complexity, whole, model or cfg["claude_model"])
    elif cfg["provider"] == "antigravity":
        doc, attempts, warnings = ai_agy.generate(SCHEMA_DOC, full_prompt, cat, complexity, whole, model or cfg["ag_model"])
    else:
        doc, attempts = _run_with_repair(full_prompt + "請直接輸出完整合法的 EasyCAD `.ecad` JSON。", cfg["api_key"], model or cfg["model"])
    doc["cat"] = cat
    if whole:
        doc["whole"] = True
    saved = save_as_example(doc) if save_example and not warnings else None
    gen = None if saved else save_generated(doc, cfg["provider"], warnings)
    return {"doc": doc, "attempts": attempts, "cat": cat, "saved": saved, "gen": gen, "warnings": warnings, "conversation_id": conv_id}


def modify(doc, prompt, model=None):
    if not prompt or not str(prompt).strip():
        raise FeatureError("請輸入要修改的內容說明")
    cfg = load_config()
    slim = {k: v for k, v in doc.items() if k != "thumb"}
    conv_id, warnings = None, []
    if cfg["provider"] == "claude":
        new_doc, attempts, warnings = ai_claude.modify(SCHEMA_DOC, slim, prompt, model or cfg["claude_model"])
    elif cfg["provider"] == "antigravity":
        new_doc, attempts, warnings = ai_agy.modify(SCHEMA_DOC, slim, prompt, model or cfg["ag_model"])
    else:
        full_prompt = (
            f"任務：修改以下現有的 EasyCAD `.ecad` 參數化 3D 模型。\n"
            f"使用者修改需求：{prompt.strip()}\n"
            f"請保留原本良好的結構、變數與圖層（除非需求要求更動），確實完成指定修改，並輸出完整合法的新 `.ecad` JSON。\n\n"
            f"原始模型 JSON：\n{json.dumps(slim, ensure_ascii=False)}"
        )
        new_doc, attempts = _run_with_repair(full_prompt, cfg["api_key"], model or cfg["model"])
    if doc.get("cat") and not new_doc.get("cat"):
        new_doc["cat"] = doc["cat"]
    return {"doc": new_doc, "attempts": attempts, "warnings": warnings, "conversation_id": conv_id}


def _dual_run(tasks):
    """同時執行 Antigravity (agy) 與 Claude；即使其中一方失敗，仍保留另一方的成果。"""
    results = []
    with ThreadPoolExecutor(max_workers=2) as pool:
        futs = [(pv, label, mdl, pool.submit(fn)) for pv, label, mdl, fn in tasks]
        for pv, label, mdl, fut in futs:
            try:
                doc, attempts, warnings = fut.result()
                results.append({
                    "provider": pv, "label": label, "model": mdl,
                    "doc": doc, "attempts": attempts, "warnings": warnings, "error": None,
                })
            except Exception as e:
                results.append({
                    "provider": pv, "label": label, "model": mdl,
                    "doc": None, "attempts": 0, "warnings": [], "error": str(e),
                })
    if not any(r["doc"] for r in results):
        msg = "；".join(f"{r['label']}：{r['error']}" for r in results)
        raise FeatureError(f"雙 AI 並排生成皆失敗：{msg}")
    return results


def generate_dual(cat="random", prompt="", complexity="high", whole=False, ag_model=None, claude_model=None):
    cfg = load_config()
    if not (cfg["ok"]["antigravity"] and cfg["ok"]["claude"]):
        raise FeatureError("「雙 AI 並排」需要 Antigravity (agy) 與 Claude 皆已就緒")
    if not cat or cat == "random" or cat not in CATS:
        cat = random.choice(list(CATS.keys()))
    seed = random.choice(SEEDS[cat])
    c_label, c_rule = COMPLEXITY.get(complexity, COMPLEXITY["high"])
    mode_rule = (
        "設計為「一體原位列印（whole: true）」：所有可動關節保留 0.35 mm 單邊間隙、防脫落結構，適合多頭印表機一次印出。"
        if whole else
        "設計為「拆件獨立排版（whole: false）」：各獨立零件可平放列印再組裝，組裝間隙 0.2～0.25 mm。"
    )
    user_req = prompt.strip() if prompt and prompt.strip() else f"請在「{cat}」類別中發揮創意，設計一個原創且具代表性的複雜模型（靈感參考：{seed}，可自由延伸細節）。"
    full_prompt = (
        f"任務：設計一個全新的 EasyCAD 參數化 3D 模型。\n"
        f"- 類別：{cat}\n"
        f"- 複雜度：{c_label} — {c_rule}\n"
        f"- 列印方式：{mode_rule}\n"
        f"- 設計需求：{user_req}\n"
        f"- 請在 desc 開頭標註「{'【多頭一體列印・免組裝可動】' if whole else '【拆件列印・手動組裝】'}」，並將 whole 設為 {'true' if whole else 'false'}。\n"
    )
    am = (ag_model or cfg["ag_model"]).strip()
    cm = (claude_model or cfg["claude_model"]).strip()
    PROGRESS.update(step="雙 AI 並排設計中（Antigravity + Claude）", name=cat, i=0, n=0)
    results = _dual_run([
        ("antigravity", "Antigravity (agy)", am, lambda: ai_agy.generate(SCHEMA_DOC, full_prompt, cat, complexity, whole, am)),
        ("claude", "Claude", cm, lambda: ai_claude.generate(SCHEMA_DOC, full_prompt, cat, complexity, whole, cm)),
    ])
    for r in results:
        if r["doc"]:
            r["doc"]["cat"] = cat
            if whole:
                r["doc"]["whole"] = True
            r["gen"] = save_generated(r["doc"], r["provider"], r["warnings"])
    return {"cat": cat, "results": results}


def modify_dual(doc, prompt, ag_model=None, claude_model=None):
    if not prompt or not str(prompt).strip():
        raise FeatureError("請輸入要修改的內容說明")
    cfg = load_config()
    if not (cfg["ok"]["antigravity"] and cfg["ok"]["claude"]):
        raise FeatureError("「雙 AI 並排」需要 Antigravity (agy) 與 Claude 皆已就緒")
    slim = {k: v for k, v in doc.items() if k != "thumb"}
    am = (ag_model or cfg["ag_model"]).strip()
    cm = (claude_model or cfg["claude_model"]).strip()
    PROGRESS.update(step="雙 AI 並排修改中（Antigravity + Claude）", name=doc.get("name", ""), i=0, n=0)
    results = _dual_run([
        ("antigravity", "Antigravity (agy)", am, lambda: ai_agy.modify(SCHEMA_DOC, slim, prompt, am)),
        ("claude", "Claude", cm, lambda: ai_claude.modify(SCHEMA_DOC, slim, prompt, cm)),
    ])
    for r in results:
        if r["doc"] and doc.get("cat") and not r["doc"].get("cat"):
            r["doc"]["cat"] = doc["cat"]
    return {"cat": doc.get("cat", ""), "results": results}
