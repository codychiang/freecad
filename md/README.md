<!-- 由 scripts/make_docs.py 產生，請勿手動修改 -->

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
| `原始碼\` | 所有程式檔的完整內容，可還原 |

想了解或改寫程式，從設計手冊開始看。參考文件、原始碼與本頁由 `scripts\make_docs.py` 產生。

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
   .venv\Scripts\python -X utf8 scripts\make_examples.py
   .venv\Scripts\python -X utf8 scripts\make_more.py
   .venv\Scripts\python -X utf8 scripts\make_catalog.py
   .tools\uv.exe pip install --python .venv\Scripts\python.exe -r requirements-dev.txt
   .venv\Scripts\python -X utf8 scripts\make_icons.py
   .venv\Scripts\python -X utf8 scripts\make_thumbs.py
   .venv\Scripts\python -X utf8 scripts\make_thumbs.py examples
   ```

4. 執行 `start.bat`。要打包則執行 `pack.bat`。

使用者自己的專案（`projects\`）不在還原範圍，請另外備份。

## restore.py

```python
"""由 md/原始碼 還原程式檔。用法：restore_from_md.py <md 資料夾> <輸出資料夾>（只需要 Python 3.10 以上）"""
import hashlib
import re
import sys
from pathlib import Path


def files(md):
    """逐一讀出 (相對路徑, 內容 bytes)；雜湊不符時中止。"""
    head = re.compile(r"<!-- file: (.+?) \| (.*?) \| ([0-9a-f]{64}) -->\n(`{3,})[^\n]*\n")
    for f in sorted((Path(md) / "原始碼").glob("*.md")):
        s, at = f.read_text(encoding="utf-8"), 0
        while m := head.search(s, at):
            path, flags, sha, fence = m.groups()
            at = s.index("\n" + fence + "\n", m.end() - 1)
            text = s[m.end():at] if at >= m.end() else ""
            text += "" if "noeol" in flags else "\n"
            raw = (b"\xef\xbb\xbf" if "bom" in flags else b"") + text.replace("\n", "\r\n" if "crlf" in flags else "\n").encode("utf-8")
            if hashlib.sha256(raw).hexdigest() != sha:
                raise SystemExit(f"內容與雜湊不符：{path}（{f.name}）")
            yield path, raw


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    out, n = Path(sys.argv[2]).resolve(), 0
    for path, raw in files(sys.argv[1]):
        p = (out / path).resolve()
        if not p.is_relative_to(out):
            raise SystemExit(f"路徑不合規：{path}")
        if p.exists() and p.read_bytes() != raw:
            raise SystemExit(f"{p} 已存在且內容不同，請改用空的資料夾")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(raw)
        n += 1
    print(f"已還原 {n} 個檔案到 {out}")
```
