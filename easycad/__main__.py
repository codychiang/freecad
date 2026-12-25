"""啟動 EasyCAD。預設開啟桌面視窗；--browser 改用瀏覽器；--server 只啟動服務。"""
import argparse
import ctypes
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser


def free_port(want):
    for p in [*range(want, want + 20), 0]:
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", p))
                return s.getsockname()[1]
            except OSError:
                continue
    raise SystemExit("找不到可用的連接埠")


def main():
    ap = argparse.ArgumentParser(prog="easycad")
    ap.add_argument("--browser", action="store_true", help="用預設瀏覽器開啟")
    ap.add_argument("--server", action="store_true", help="只啟動服務，不開視窗")
    ap.add_argument("file", nargs="?", help="要開啟的 .ecad 專案")
    ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args()
    for name in ("stdout", "stderr"):  # 視窗版沒有主控台
        if getattr(sys, name) is None:
            from .paths import CACHE
            setattr(sys, name, open(CACHE / "easycad.log", "a", encoding="utf-8", buffering=1))

    import uvicorn
    port = free_port(a.port)
    url = f"http://127.0.0.1:{port}/"
    from .server import app
    if a.file:
        app.state.open_file = os.path.abspath(a.file)
        url += "?file"
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    print(f"EasyCAD：{url}（Ctrl+C 結束）", flush=True)
    if a.server:
        return server.run()
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(100):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/api/info", timeout=1)
            break
        except OSError:
            time.sleep(0.1)
    if not a.browser:
        try:
            import webview

            from .paths import CACHE, STATIC
            # 讓工作列使用自己的圖示與群組，而不是 python.exe 的
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("EasyCAD.Desktop")
            webview.settings["ALLOW_DOWNLOADS"] = True
            webview.create_window("EasyCAD", url, width=1440, height=900, min_size=(1024, 640), background_color="#16181c", maximized=True)
            webview.start(private_mode=False, storage_path=str(CACHE / "webview"), icon=str(STATIC / "icons" / "app.ico"))
            return None
        except Exception as e:  # 缺少 WebView2 時改用瀏覽器
            print(f"無法開啟桌面視窗（{e}），改用瀏覽器。", flush=True)
    webbrowser.open(url)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        return None


if __name__ == "__main__":
    main()
