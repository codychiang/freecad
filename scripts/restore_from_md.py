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
