"""由向量圖產生全套圖示到 static/icons 與 static/logo.svg（開發用，需要 Chrome）。

app.ico        EXE、視窗、工作列、捷徑（16～256，小尺寸使用簡化圖形）
document.ico   .ecad 專案檔
favicon.ico / icon-*.png / maskable-512.png / apple-touch-icon.png   瀏覽器、PWA、手機
logo-mono.svg  單色（印刷、高對比）
"""
import io
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

STATIC = Path(__file__).resolve().parent.parent / "static"
OUT = STATIC / "icons"
TOP, LEFT, RIGHT, BORE, WALL = "#ffb25c", "#f08c2e", "#b9560f", "#7a3508", "#e37c22"


def cube(detail=True):
    """等角方塊零件：頂面有鏜孔，左前角切出階梯。48x48 座標。"""
    if not detail:  # ≤24px：三個面＋間隙，孔加大
        return (f'<path d="M24 2 44 12.500 24 23 4 12.500z" fill="{TOP}"/><path d="M3 15.500 22.500 25.700V46.500L3 36z" fill="{LEFT}"/>'
                f'<path d="M45 15.500 25.500 25.700V46.500L45 36z" fill="{RIGHT}"/><ellipse cx="24" cy="12.500" rx="8" ry="4.200" fill="{BORE}"/>')
    return (f'<path d="M24 2.500 43.500 13.500 24 24.500 4.500 13.500z" fill="{TOP}"/>'
            f'<path d="M4.500 13.500 24 24.500V46L4.500 35z" fill="{LEFT}"/><path d="M43.500 13.500 24 24.500V46L43.500 35z" fill="{RIGHT}"/>'
            f'<ellipse cx="24" cy="13.500" rx="9" ry="5.100" fill="{BORE}"/><path d="M15.300 14.800a9 5.100 0 0 0 17.400 0 9.500 5.600 0 0 0-17.400 0z" fill="{WALL}"/>'
            '<path d="M4.500 13.500 24 24.500 43.500 13.500M24 24.500V46" fill="none" stroke="#ffe0b8" stroke-width=".9" stroke-linejoin="round" opacity=".85"/>')


def svg(body, box=48, extra=""):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {box} {box}"{extra}>{body}</svg>\n'


def tile(scale, radius):
    o = 24 - 24 * scale
    return svg(f'<defs><linearGradient id="g" x2="0" y2="1"><stop stop-color="#343b45"/><stop offset="1" stop-color="#16181c"/></linearGradient></defs>'
               f'<rect width="48" height="48" rx="{radius}" fill="url(#g)"/><g transform="translate({o} {o}) scale({scale})">{cube()}</g>')


def document(detail=True):
    s, x, y = (.56, 10.6, 16) if detail else (.7, 7.2, 12.500)
    return svg('<path d="M8 1.500h22L41 12.500v32a2 2 0 0 1-2 2H9a2 2 0 0 1-2-2v-42a1 1 0 0 1 1-1z" fill="#f6f7f9" stroke="#7d8794" stroke-width="1.200"/>'
               f'<path d="M30 1.500V11a1.500 1.500 0 0 0 1.500 1.500H41z" fill="#cbd2da" stroke="#7d8794" stroke-width="1.200" stroke-linejoin="round"/><g transform="translate({x} {y}) scale({s})">{cube(detail)}</g>')


MONO = svg('<path fill="currentColor" fill-rule="evenodd" d="M24 2 44 12.500 24 23 4 12.500zM24 8.300a8 4.200 0 1 0 0 8.400 8 4.200 0 1 0 0-8.400zM3 15.500 22.500 25.700V46.500L3 36zM45 15.500 25.500 25.700V46.500L45 36z"/>')


def main():
    OUT.mkdir(exist_ok=True)
    (STATIC / "logo.svg").write_text(svg(cube()), encoding="utf-8")
    (OUT / "logo-mono.svg").write_text(MONO, encoding="utf-8")
    (OUT / "document.svg").write_text(document(), encoding="utf-8")
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        pg = b.new_page()

        def render(src, size):
            pg.set_viewport_size({"width": size, "height": size})
            pg.set_content(f"<style>*{{margin:0}}svg{{display:block;width:{size}px;height:{size}px}}</style>{src}")
            return Image.open(io.BytesIO(pg.screenshot(omit_background=True))).convert("RGBA")

        def ico(path, big, small, sizes=(16, 20, 24, 32, 40, 48, 64, 96, 128, 256)):
            ims = [render(small if s <= 24 else big, s) for s in sizes]
            ims[-1].save(path, format="ICO", sizes=[i.size for i in ims], append_images=ims[:-1])

        ico(OUT / "app.ico", svg(cube()), svg(cube(False)))
        ico(OUT / "document.ico", document(), document(False))
        ico(OUT / "favicon.ico", svg(cube()), svg(cube(False)), (16, 24, 32, 48))
        for s in (192, 512):
            render(tile(.7, 10.5), s).save(OUT / f"icon-{s}.png", optimize=True)
        render(tile(.56, 0), 512).save(OUT / "maskable-512.png", optimize=True)          # 安全區 80%
        render(tile(.66, 0), 180).convert("RGB").save(OUT / "apple-touch-icon.png", optimize=True)
        b.close()


if __name__ == "__main__":
    main()
