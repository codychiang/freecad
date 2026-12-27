"""由程式產生 md/ 的規格表、原始碼與 README。用法：make_docs.py [--check]"""
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from restore_from_md import files  # noqa: E402

MD = ROOT / "md"
GROUPS = {
    "01-安裝與設定": ["*.bat", "*.ps1", "requirements*.txt", "README.md", ".gitignore", ".gitattributes", "*.code-workspace"],
    "02-後端核心": ["easycad/__*.py", "easycad/paths.py", "easycad/expr.py", "easycad/engine.py", "easycad/sketch.py", "easycad/motion.py", "easycad/automate.py", "easycad/joints.py", "easycad/server.py"],
    "03-零件庫": ["easycad/library.py"],
    "04-網格與輸出": ["easycad/meshio.py", "easycad/exporter.py", "easycad/assembly.py", "easycad/bambu.py", "easycad/colormix.py", "easycad/blender_worker.py", "easycad/ai.py", "easycad/ai_agy.py", "easycad/ai_claude.py"],
    "05-前端": ["static/*.*", "static/css/*.css", "static/js/*.js", "static/icons/*.svg"],
    "06-腳本": ["scripts/*.py", "scripts/*.ps1"],
    "07-範例目錄": ["scripts/catalog/*.py"],
    "08-測試": ["tests/*.py"],
}
LANG = {".py": "python", ".js": "javascript", ".css": "css", ".html": "html", ".bat": "bat", ".ps1": "powershell", ".svg": "xml", ".md": "markdown"}
AUTO = "<!-- 由 scripts/make_docs.py 產生，請勿手動修改 -->\n"
cell = lambda s: str(s).replace("|", "\\|").replace("\n", " ")


def table(head, rows):
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head), *("| " + " | ".join(map(cell, r)) + " |" for r in rows)]) + "\n"


def source_docs():
    for name, pats in GROUPS.items():
        paths = list(dict.fromkeys(p for q in pats for p in sorted(ROOT.glob(q)) if p.is_file()))
        out = [AUTO, f"# 原始碼：{name[3:]}\n"]
        for p in paths:
            raw = p.read_bytes()
            text = raw.decode("utf-8-sig")
            if 0 < text.count("\r\n") < text.count("\n"):
                raise SystemExit(f"{p.relative_to(ROOT)} 混用 CRLF 與 LF，請先統一換行")
            nl = "crlf" if "\r\n" in text else "lf"
            t = text.replace("\r\n", "\n")
            flags = [nl] + ["bom"] * raw.startswith(b"\xef\xbb\xbf") + ["noeol"] * (not t.endswith("\n"))
            fence = "`" * (max([3, *(len(m) for m in re.findall(r"`{3,}", t))]) + 1)
            rel = p.relative_to(ROOT).as_posix()
            out.append(f"## {rel}\n\n<!-- file: {rel} | {' '.join(flags)} | {hashlib.sha256(raw).hexdigest()} -->\n{fence}{LANG.get(p.suffix, 'text')}\n{t if t.endswith(chr(10)) else t + chr(10)}{fence}\n")
        yield f"原始碼/{name}.md", "\n".join(out)


def library_doc():
    from easycad import library
    c = library.catalog()
    out = [AUTO, f"# 參考：零件庫\n\n共 {len(c['parts'])} 種。單位 mm。幾何做法見 `原始碼\\03-零件庫.md`。\n"]
    for cat in c["categories"]:
        out.append(f"## {cat}\n")
        for p in (p for p in c["parts"] if p["cat"] == cat):
            out.append(f"### {p['name']}（`{p['id']}`{'，' + p['std'] if p['std'] else ''}）\n")
            rng = lambda q: f"{q['min']:g}～{q['max']:g}" if q["type"] == "num" else "、".join(map(str, q["options"])) if q["type"] == "sel" else "是／否"
            out.append(table(("鍵", "名稱", "預設", "範圍或選項"), [(f"`{q['key']}`", q["label"], q["default"] if q["type"] != "bool" else "是" if q["default"] else "否", rng(q)) for q in p["params"]]))
    return "\n".join(out)


def api_doc():
    s = (ROOT / "easycad" / "server.py").read_text(encoding="utf-8")
    rows = []
    for m in re.finditer(r'@app\.(get|post|put|delete)\("(/api/[^"]*)"\)\n(?:async )?def (\w+)\((.*?)\):\n(?:    """(.*?)""")?', s, re.S):
        rows.append((m[1].upper(), f"`{m[2]}`", f"`{m[3]}`", f"`{' '.join(m[4].split())}`" if m[4] else "", (m[5] or "").strip()))
    js = (ROOT / "static" / "js" / "schema.js").read_text(encoding="utf-8")
    from easycad import engine, expr
    return "\n".join([AUTO, "# 參考：API 與特徵\n", "## API\n\n請求與回應都是 JSON。錯誤回應為 `{\"error\": \"訊息\"}`，狀態碼 400 為使用者可修正的錯誤。\n",
                      table(("方法", "路徑", "函式", "參數", "說明"), rows),
                      "## 特徵類型\n\n後端支援的類型：" + "、".join(f"`{t}`" for t in engine.BUILDERS) + "。\n\n欄位、預設值與顯示條件（`schema.js`）：\n", "```javascript\n" + js + "```\n",
                      "## 螺絲孔尺寸\n", table(("規格", "通孔", "沉頭孔徑", "沉頭孔深", "皿頭孔徑", "攻牙底孔"), [(k, *v) for k, v in engine.HOLES.items()]),
                      "## 算式函式\n\n" + "、".join(f"`{f}`" for f in expr.FUNCS) + "，常數 `pi`。三角函數使用角度。\n"])


def example_doc():
    ex = sorted((ROOT / "examples").glob("*.ecad"), key=lambda p: int(p.name.split("-")[0]))
    cats = {}
    for f in ex:
        d = json.loads(f.read_text(encoding="utf-8"))
        cats.setdefault(d.get("cat") or "其他", []).append((f.name.split("-")[0], d["name"], "、".join(f"{p['name']}={p['expr']}" for p in d["params"]), len(d["nodes"])))
    out = [AUTO, f"# 參考：範例目錄\n\n共 {len(ex)} 個。變數可在程式左下角修改。\n"]
    for c, rows in cats.items():
        out += [f"## {c}（{len(rows)}）\n", table(("編號", "名稱", "變數", "特徵數"), rows)]
    return "\n".join(out)


def readme():
    boot = (ROOT / "scripts" / "restore_from_md.py").read_text(encoding="utf-8")
    return AUTO + f'''
# EasyCAD 文件

| 文件 | 內容 |
|---|---|
| [設計手冊](設計手冊.md) | 架構、資料格式、演算法、介面、測試、打包 |
| [P3C 輸出與混色](<P3C 輸出與混色.md>) | Bambu Studio 專案格式、耗材順序、混色配方 |
| [精靈與方便工具指南](精靈與方便工具指南.md) | 32 大互動精靈、22 種一鍵方便工具、240 種標準件、BOM 清單與全功能引導總覽 |
| [一體列印挖土機教學](一體列印挖土機教學.md) | 多頭一體原位列印可動挖土機完整建模教學 |
| [開發紀錄](開發紀錄.md) | 需求與決定、不可改動的事、踩過的坑、限制 |
| [參考：API 與特徵](參考-API與特徵.md) | 每支 API、每種特徵的欄位 |
| [參考：零件庫](參考-零件庫.md) | 每個標準件的參數 |
| [參考：範例目錄](參考-範例目錄.md) | 所有範例與變數 |
| `原始碼\\` | 所有程式檔的完整內容，可還原 |

想了解或改寫程式，從設計手冊開始看。參考文件、原始碼與本頁由 `scripts\\make_docs.py` 產生。

## 只靠這個資料夾還原程式

需要 Windows 10/11、網路，以及任一版 Python 3.10 以上（只用來執行第 1 步）。

1. 把本頁最後的程式存成 `restore.py`，與 `md` 放在一起，執行：

   ```
   python restore.py md EasyCAD
   ```

   每個檔案都會核對 SHA-256。再把 `md` 資料夾複製進 `EasyCAD`，之後才能繼續更新文件。

2. 在 `EasyCAD` 資料夾執行 `setup.ps1`，安裝 Python、套件與 three.js：

   ```
   powershell -ExecutionPolicy Bypass -File setup.ps1
   ```

3. 重建不是文字檔的內容。縮圖需要 Chrome 與 playwright；沒有縮圖時程式仍可使用。

   ```
   mkdir examples
   .venv\\Scripts\\python -X utf8 scripts\\make_examples.py
   .venv\\Scripts\\python -X utf8 scripts\\make_more.py
   .venv\\Scripts\\python -X utf8 scripts\\make_catalog.py
   .tools\\uv.exe pip install --python .venv\\Scripts\\python.exe -r requirements-dev.txt
   .venv\\Scripts\\python -X utf8 scripts\\make_icons.py
   .venv\\Scripts\\python -X utf8 scripts\\make_thumbs.py
   .venv\\Scripts\\python -X utf8 scripts\\make_thumbs.py examples
   ```

4. 執行 `start.bat`。要打包則執行 `pack.bat`。

使用者自己的專案（`projects\\`）不在還原範圍，請另外備份。

## restore.py

```python
{boot}```
'''


def build():
    return {"README.md": readme(), "參考-API與特徵.md": api_doc(), "參考-零件庫.md": library_doc(), "參考-範例目錄.md": example_doc(), **dict(source_docs())}


if __name__ == "__main__":
    docs = build()
    old = [n for n, s in docs.items() if not (MD / n).exists() or (MD / n).read_text(encoding="utf-8") != s]
    if "--check" in sys.argv:
        sys.exit(f"文件不是最新，請執行 make_docs.py：{'、'.join(old)}" if old else 0)
    (MD / "原始碼").mkdir(parents=True, exist_ok=True)
    for n in old:
        (MD / n).write_text(docs[n], encoding="utf-8", newline="\n")
    n = 0
    for path, raw in files(MD):  # 立即驗證可還原
        assert (ROOT / path).read_bytes() == raw, path
        n += 1
    print(f"更新 {len(old)} 份文件，{n} 個程式檔可逐位元還原")
