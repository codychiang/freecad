"""開發用：啟動獨立資料夾的測試服務並以 Chrome/Edge 操作。"""
import contextlib, os, socket, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent


@contextlib.contextmanager
def app(width=1500, height=900):
    from playwright.sync_api import sync_playwright
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as data:
        srv = subprocess.Popen([sys.executable, "-X", "utf8", "-m", "easycad", "--server", "--port", str(port)], cwd=ROOT, env={**os.environ, "EASYCAD_DATA": data})
        url = f"http://127.0.0.1:{port}/"
        try:
            for _ in range(150):
                try: urllib.request.urlopen(url + "api/info", timeout=1); break
                except OSError: time.sleep(.1)
            with sync_playwright() as p:
                b = p.chromium.launch(channel="chrome", args=["--use-angle=d3d11", "--ignore-gpu-blocklist"])
                pg = b.new_page(viewport={"width": width, "height": height})
                pg.errors = []
                pg.on("pageerror", lambda e: pg.errors.append(str(e)))
                pg.on("console", lambda m: pg.errors.append(m.text) if m.type == "error" else None)
                yield pg, url, Path(data)
                b.close()
        finally:
            srv.terminate(); srv.wait(10)


def settle(pg, t=20000):
    """等待重建完成。"""
    pg.wait_for_timeout(350)
    pg.wait_for_function("!window.EasyCAD?.building() && document.querySelector('#busy').hidden", timeout=t)
    pg.wait_for_timeout(150)
