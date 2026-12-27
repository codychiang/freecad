"""產生 examples/ 4 號以後的範例：列印機配件與可動玩具。用法：make_more.py [編號…]"""
import sys

from _doc import Doc, Z, wanted

ACC, TOY = "列印機配件", "可動玩具"
X90, XN90, Y90, YN90 = [90, 0, 0], [-90, 0, 0], [0, 90, 0], [0, -90, 0]  # +Z 轉到 -Y、+Y、+X、-X
ORANGE, GREY, DARK, TEAL, RED, YELLOW, BLUE, GREEN, WHITE = "#ee7b30", "#9aa7b8", "#2b3038", "#2a9d9a", "#d2453c", "#e8b93a", "#2f6fdb", "#4f9d69", "#f2efe8"


class D(Doc):
    """加上常用特徵的簡寫；名稱以外的關鍵字會直接寫入節點。"""

    def cyl(s, n, d, h, pos=(0, 0, 0), rot=(0, 0, 0), **k): return s.add("cylinder", n, {"d": d, "h": h, "angle": 360}, pos=list(pos), rot=list(rot), **k)
    def tube(s, n, do, di, h, pos=(0, 0, 0), rot=(0, 0, 0), **k): return s.add("tube", n, {"do": do, "di": di, "h": h}, pos=list(pos), rot=list(rot), **k)
    def box(s, n, l, w, h, pos=(0, 0, 0), rot=(0, 0, 0), **k): return s.add("box", n, {"l": l, "w": w, "h": h}, pos=list(pos), rot=list(rot), **k)
    def cone(s, n, a, b, h, pos=(0, 0, 0), rot=(0, 0, 0), **k): return s.add("cone", n, {"d1": a, "d2": b, "h": h}, pos=list(pos), rot=list(rot), **k)
    def ball(s, n, d, pos=(0, 0, 0), **k): return s.add("sphere", n, {"d": d}, pos=list(pos), **k)
    def hexa(s, n, d, h, pos=(0, 0, 0), rot=(0, 0, 0), **k): return s.add("prism", n, {"n": 6, "d": d, "h": h}, pos=list(pos), rot=list(rot), **k)
    def text(s, n, t, size, h, pos, rot=(0, 0, 0), **k): return s.add("text", n, {"text": t, "size": size, "h": h, "font": "Arial"}, pos=list(pos), rot=list(rot), **k)
    def lib(s, title, part, pos=(0, 0, 0), rot=(0, 0, 0), color=None, material=None, motion=None, make=None, **p):
        return s.add("part", title, {"part": part, **p}, pos=list(pos), rot=list(rot), **{k: v for k, v in dict(color=color, material=material, motion=motion, make=make).items() if v})
    def fuse(s, n, *i, **k): return s.add("fuse", n, {}, i, **k)
    def cut(s, n, *i, **k): return s.add("cut", n, {}, i, **k)
    def group(s, n, *i, **k): return s.add("group", n, {}, i, **k)
    def lin(s, n, i, x=(1, 0), y=(1, 0), z=(1, 0), center=False, merge=False, **k):
        return s.add("linear", n, {"nx": x[0], "dx": x[1], "ny": y[0], "dy": y[1], "nz": z[0], "dz": z[1], "center": center, "merge": merge}, [i], **k)
    def polar(s, n, i, count, axis="z", cx=0, cy=0, cz=0, **k):
        return s.add("polar", n, {"count": count, "angle": 360, "axis": axis, "cx": cx, "cy": cy, "cz": cz, "merge": False}, [i], **k)
    def mir(s, n, i, plane="XZ", **k): return s.add("mirror", n, {"plane": plane, "offset": 0, "copy": True}, [i], **k)
    def fil(s, n, i, r, edges="vertical", **k): return s.add("fillet", n, {"r": r, "edges": edges}, [i], **k)
    def cham(s, n, i, dist, edges="ends", **k): return s.add("chamfer", n, {"dist": dist, "edges": edges}, [i], **k)


def turn(axis="z", ratio=1, c=(0, 0, 0)): return {"kind": "rotate", "axis": axis, "cx": c[0], "cy": c[1], "cz": c[2], "ratio": ratio}
def slide(axis, stroke, phase=0, ratio=1): return {"kind": "slide", "axis": axis, "cx": 0, "cy": 0, "cz": 0, "ratio": ratio, "stroke": stroke, "phase": phase}
def swing(axis, angle, c, phase=0, ratio=1): return {"kind": "swing", "axis": axis, "cx": c[0], "cy": c[1], "cz": c[2], "ratio": ratio, "angle": angle, "phase": phase}


# ================= 列印機配件 =================
def e4():
    d = D("料盤滾輪架", "桌上型料盤架，4 顆 608 軸承讓料盤順暢轉動。\n改「料盤外徑、料盤寬」即可配合不同品牌。需另購 608 軸承 ×4。", ACC,
          料盤外徑=200, 料盤寬=68, 支撐角=32, 軸高=20, 軸心半徑="料盤外徑/2 + 11", 輪距="軸心半徑*sin(支撐角)", 盤心高="軸高 + 軸心半徑*cos(支撐角)", 輪面="料盤寬/2 - 3", 軸孔=8.3)
    base = d.fil("底板", d.box("底板毛坯", "2*輪距 + 44", "料盤寬 + 30", 4), 8)
    post = d.fuse("立柱毛坯", d.box("立柱下段", 16, 5, "軸高 - 3", ["-輪距", "輪面 - 7", 3]), d.cyl("立柱圓頭", 16, 5, ["-輪距", "輪面 - 4.5", "軸高"], X90))
    posts = d.mir("立柱 ×8", d.lin("立柱 ×4", post, (2, "2*輪距"), (2, 14)))
    hole = d.lin("軸孔 ×2", d.cyl("軸孔", "軸孔", "料盤寬 + 60", ["-輪距", "料盤寬/2 + 30", "軸高"], X90), (2, "2*輪距"))
    win = d.lin("減料孔 ×2", d.fil("減料孔圓角", d.box("減料孔", "輪距 - 14", "料盤寬 - 34", 10, ["-輪距/2 + 2", 0, -2]), 5), (2, "輪距 - 4"))
    d.cut("滾輪座", d.fuse("座體", base, posts), hole, win, color=ORANGE, material="petg")
    d.lib("608 軸承", "bearing", ["-輪距", "輪面 + 3.5", "軸高"], X90, size="608", seal="鐵蓋 ZZ")
    brg = d.d["nodes"][-1]["id"]
    d.mir("軸承 ×4", d.lin("軸承 ×2", brg, (2, "2*輪距")), motion={"kind": "planet", "axis": "y", "cx": 0, "cy": 0, "cz": 0, "ratio": 0, "spin": "-料盤外徑/22"})
    pin = d.fuse("軸銷毛坯", d.cyl("軸銷桿", 7.9, 19.5, ["-輪距", "輪面 + 9.8", "軸高"], X90), d.cyl("軸銷頭", 13, 2.5, ["-輪距", "輪面 + 12.3", "軸高"], X90))
    d.mir("軸銷 ×4", d.lin("軸銷 ×2", pin, (2, "2*輪距")), color=DARK, material="petg")
    at = ["盤心高"]
    sp = d.fuse("料盤毛坯", d.cyl("料盤輪緣 A", "料盤外徑", 4, [0, "料盤寬/2", *at], X90), d.cyl("料盤輪緣 B", "料盤外徑", 4, [0, "-料盤寬/2 + 4", *at], X90), d.cyl("耗材", "料盤外徑 - 30", "料盤寬 - 2", [0, "料盤寬/2 - 1", *at], X90))
    d.cut("料盤（示意）", sp, d.cyl("料盤中孔", 52, "料盤寬 + 10", [0, "料盤寬/2 + 5", *at], X90), color=TEAL, make="buy", motion=turn("y", 1, (0, 0, "盤心高")))
    d.save("4-料盤滾輪架")


def e5():
    d = D("料盤乾燥劑筒", "塞進料盤中孔的乾燥劑筒，放在密封箱或料盤旁一起防潮。\n「中孔」請量自己的料盤；常見約 52～55 mm。放 2 mm 以上的顆粒。", ACC,
          中孔=52, 高=58, 壁厚=1.8, 縫寬=1.4, 配合間隙=0.15, 筒徑="中孔 - 1.5", 內徑="筒徑 - 2*壁厚")
    body = d.fuse("筒身毛坯", d.tube("筒壁", "筒徑", "內徑", "高"), d.cyl("筒底", "筒徑", 2), d.tube("止擋環", "筒徑 + 7", "筒徑 - 1", 2))
    slot = d.box("透氣縫", "壁厚*4", "縫寬", "(高 - 22)/2", ["筒徑/2", 0, 5])
    slots = d.lin("透氣縫 ×2 層", d.polar("透氣縫環", slot, 24), z=(2, "(高 - 22)/2 + 4"))
    d.cut("筒身", body, slots, color=WHITE, material="petg")
    lid = d.fuse("筒蓋毛坯", d.cyl("蓋板", "筒徑", 2.4, [0, 0, "高"]), d.tube("插接環", "內徑 - 2*配合間隙", "內徑 - 5", 6.2, [0, 0, "高 - 6"]))
    d.cut("筒蓋", lid, d.polar("蓋面透氣縫", d.box("蓋面縫", 11, "縫寬", 6, ["筒徑/4", 0, "高 - 1"]), 10), d.lin("指孔 ×2", d.cyl("指孔", 5, 1.2, [-4.5, 0, "高 + 1.3"]), (2, 9)) , color=ORANGE, material="petg")
    d.save("5-料盤乾燥劑筒")


def e6():
    d = D("列印板收納架", "直立收納 257 mm 級列印板，隨手抽換。\n改「格數」就能增減收納片數。", ACC,
          格數=5, 槽寬=8, 隔板厚=4, 深=150, 隔板高=85, 節距="槽寬 + 隔板厚", 全長="格數*節距 + 隔板厚")
    base = d.fil("底座", d.box("底座毛坯", "全長 + 24", "深", 6), 8)
    fin = d.cut("隔板毛坯", d.box("隔板", "隔板厚", "深 - 20", "隔板高", ["-全長/2 + 隔板厚/2", 0, 5]), d.cyl("隔板圓窗", "隔板高*0.62", "隔板厚 + 4", ["-全長/2 - 2", 0, "隔板高*0.55"], Y90),
                d.cyl("取板缺口", "深*0.5", "隔板厚 + 4", ["-全長/2 - 2", 0, "隔板高 + 5 + 深*0.13"], Y90))
    d.fuse("收納架", base, d.lin("隔板 ×N", fin, ("格數 + 1", "節距")), color=GREY, material="petg")
    d.lin("列印板（示意）", d.box("列印板", 1, 257, 257, ["-全長/2 + 節距/2 + 隔板厚/2", 0, 6.2]), ("格數", "節距"), color=YELLOW, make="buy")
    d.save("6-列印板收納架")


def e7():
    d = D("廢料收集盒", "放在出料口下方或桌邊的廢料盒，內裝可抽換。\n各機型出料口位置不同，請先量好擺放空間再改長寬高。", ACC, 長=150, 寬=110, 高=100, 壁厚=2, 圓角=12)
    b = d.fil("盒體圓角", d.box("盒體毛坯", "長", "寬", "高"), "圓角")
    b = d.add("shell", "盒體薄殼", {"thickness": "壁厚", "refs": d.refs(b, "face", Z(1))}, [b])
    b = d.fuse("盒體加緣", b, d.cut("加強緣", d.cham("緣底斜面", d.fil("緣外圓角", d.box("緣外", "長 + 5.8", "寬 + 5.8", 5, [0, 0, "高 - 5"]), "圓角 + 2.9"), 2.9, "bottom"), d.fil("緣內圓角", d.box("緣內", "長 - 2*壁厚", "寬 - 2*壁厚", 9, [0, 0, "高 - 7"]), "圓角 - 壁厚")))
    b = d.cham("盒底倒角", b, 1.2, "bottom")
    grip = d.fil("提把孔圓角", d.box("提把孔", 60, "寬 + 20", 18, [0, 0, "高 - 32"]), 0.5)
    b = d.cut("提把開孔", b, grip)
    d.fuse("廢料盒", b, d.text("字樣", "PURGE", 18, 1, [0, "-寬/2 + 0.2", "高*0.32"], X90), color=DARK, material="petg")
    d.save("7-廢料收集盒")


def e8():
    d = D("噴嘴與工具座", "一次放好噴嘴、六角扳手、鑷子與斜口鉗。\nP3C 最多可裝 7 支工具頭，噴嘴孔預設 7 格；孔徑請依實物修改。", ACC, 噴嘴孔徑=14, 噴嘴格數=7, 長=170, 前高=24, 後高=44, 間距="(長 - 16)/噴嘴格數")
    b = d.fil("座體圓角", d.fuse("座體毛坯", d.box("前階", "長", 70, "前高"), d.box("後階", "長", 36, "後高", [0, 17, 0])), 3)
    noz = d.lin("噴嘴孔 ×N", d.cyl("噴嘴孔", "噴嘴孔徑", 40, ["-(長 - 16)/2 + 間距/2", -18, 6]), ("噴嘴格數", "間距"))
    hexs = [d.cyl(f"扳手孔 {q} mm", q * 1.16 + .5, 60, [f"-長/2 + {14 + i * 13}", 8, 5]) for i, q in enumerate((1.5, 2, 2.5, 3, 4, 5))]
    pen = d.lin("筆孔 ×3", d.cyl("筆孔", 12.5, 60, ["-長/2 + 16", 25, 5]), (3, 24))
    twz = d.lin("鑷子槽 ×2", d.box("鑷子槽", 16, 6, 60, ["長/2 - 62", 10, 5]), (2, 26))
    cutr = d.box("斜口鉗槽", 48, 12, 60, ["長/2 - 32", 25, 5])
    b = d.cut("工具孔", b, noz, *hexs, pen, twz, cutr)
    d.fuse("工具座", b, d.text("字樣", "TOOLS", 12, .8, [0, -34.8, "前高/2"], X90), color=TEAL, material="pla")
    d.save("8-噴嘴與工具座")


def e9():
    d = D("耗材端夾", "夾在料盤邊緣固定線頭，避免鬆脫打結。\n「線徑」可改 1.75 或 2.85；「盤緣厚」請量料盤邊。", ACC, 線徑=1.75, 盤緣厚=2.6, 數量=6, 線孔="線徑 + 0.25", 厚="盤緣厚 + 5")
    b = d.fil("夾體圓角", d.box("夾體毛坯", 18, "厚 + 線孔 + 3", 10, [0, "(線孔 + 3)/2", 0]), 2)
    b = d.cut("端夾", b, d.box("盤緣槽", 14, "盤緣厚", 20, [4, 0, -5]), d.cyl("線孔", "線孔", 30, [-15, "厚/2 + 線孔/2 + 0.4", 5], Y90), d.box("線槽開口", 30, 8, "線徑*0.82", [0, "厚/2 + 線孔/2 + 4.4", "5 - 線徑*0.41"]))
    d.lin("端夾 ×N", b, ("數量", 24), center=True, color=YELLOW, material="petg")
    d.save("9-耗材端夾")


def e10():
    d = D("公差測試板", "新機必印：整片一次印完，看哪一顆銷能轉動，就知道自己機器的活動間隙。\n結果可直接填到其他範例的間隙變數。", ACC, 起始間隙=0.1, 級距=0.1, 厚=8, 銷徑=12, 節距=20)
    b = d.fil("板圓角", d.box("板毛坯", "節距*6 + 6", 34, "厚"), 5)
    hs, ps, ts = [], [], []
    for i in range(6):
        x, g = f"節距*({i} - 2.5)", f"起始間隙 + {i}*級距"
        hs += [d.cone(f"孔 {i + 1} 下", f"銷徑 + 2*({g})", f"銷徑 - 4 + 2*({g})", "厚/2", [x, 5, 0]), d.cone(f"孔 {i + 1} 上", f"銷徑 - 4 + 2*({g})", f"銷徑 + 2*({g})", "厚/2", [x, 5, "厚/2"])]
        p = d.fuse(f"銷 {i + 1} 毛坯", d.cone(f"銷 {i + 1} 下", "銷徑", "銷徑 - 4", "厚/2", [x, 5, 0]), d.cone(f"銷 {i + 1} 上", "銷徑 - 4", "銷徑", "厚/2", [x, 5, "厚/2"]))
        ps.append(d.cut(f"銷 {i + 1}", p, d.box(f"起子槽 {i + 1}", 8, 1.6, 4, [x, 5, "厚 - 2.5"]), color=ORANGE))
        ts.append(d.text(f"標示 {i + 1}", f"{.1 + i * .1:.1f}", 6, .8, [x, -9, "厚 - 0.2"]))
    plate = d.fuse("測試板", d.cut("測試板開孔", b, *hs), *ts, color=GREY)
    d.group("公差測試板（整組）", plate, *ps, lay="whole", material="pla")
    d.save("10-公差測試板")


def e11():
    d = D("桌上抽屜盒", "放噴嘴、螺絲與小零件的雙層抽屜，可疊放。\n改長寬高與「間隙」即可調整大小和鬆緊。", ACC, 寬=130, 深=110, 抽屜高=36, 壁厚=2.4, 間隙=0.5, 層高="抽屜高 + 壁厚 + 2*間隙", 全高="2*層高 + 壁厚", 內寬="寬 - 2*壁厚")
    case = d.fil("櫃體圓角", d.box("櫃體毛坯", "寬", "深", "全高"), 5)
    bay = d.lin("抽屜空間 ×2", d.box("抽屜空間", "內寬", "深", "抽屜高 + 2*間隙", [0, "-壁厚", "壁厚"]), z=(2, "層高"))
    d.cut("櫃體", case, bay, color=DARK, material="pla")
    for i, (n, c) in enumerate((("下抽屜", ORANGE), ("上抽屜", YELLOW))):
        z = f"壁厚 + 間隙 + {i}*層高"
        bx = d.cut(f"{n}盒", d.box(f"{n}毛坯", "內寬 - 2*間隙", "深 - 壁厚 - 間隙", "抽屜高", [0, "-壁厚/2 - 間隙/2", z]), d.fil(f"{n}內圓角", d.box(f"{n}內腔", "內寬 - 2*間隙 - 4", "深 - 壁厚 - 間隙 - 4", "抽屜高", [0, "-壁厚/2 - 間隙/2", f"{z} + 1.6"]), 6))
        knob = d.box(f"{n}把手", 40, 12, 5, [0, "-深/2 - 5.5", z])
        d.fuse(n, bx, d.fil(f"{n}把手圓角", knob, 2.5), color=c, material="pla", motion=slide("y", "-深*0.6", ratio=1 - i / 2))
    d.save("11-桌上抽屜盒")


# ================= 可動玩具 =================
def e12():
    d = D("波浪機", "轉動把手，六顆偏心凸輪讓浪花球依序起伏。\n凸輪全部相同，靠六角軸每次轉 60° 錯開。「偏心」決定浪高。", TOY, 偏心=5, 凸輪半徑=12, 節距=18, 軸高=42, 間隙=0.4, 長="節距*6 + 10", 導板高="軸高 + 34")
    base = d.fil("底座圓角", d.box("底座毛坯", "長 + 24", 50, 5), 6)
    wall = d.fuse("側牆毛坯", d.box("側牆", 6, 34, "導板高 - 4", ["-長/2 - 3", 0, 4]), d.box("側牆榫", 6, 14, 5, ["-長/2 - 3", 0, "導板高 - 1"]))
    d.cut("機座", d.fuse("機座毛坯", base, d.lin("側牆 ×2", wall, (2, "長 + 6"))), d.cyl("軸承孔", 8.6, "長 + 40", ["-長/2 - 20", 0, "軸高"], Y90), color=DARK, material="pla")
    hole = d.lin("導孔 ×6", d.box("導孔", "6 + 2*間隙", "6 + 2*間隙", 20, ["-節距*2.5", 0, "導板高 - 5"]), (6, "節距"))
    slot = d.lin("榫孔 ×2", d.box("榫孔", "6 + 2*間隙", "14 + 2*間隙", 20, ["-長/2 - 3", 0, "導板高 - 5"]), (2, "長 + 6"))
    d.cut("導板", d.fil("導板圓角", d.box("導板毛坯", "長 + 20", 34, 5, [0, 0, "導板高"]), 4), hole, slot, color=DARK, material="pla")
    ax = (0, 0, "軸高")
    d.hexa("六角軸", 8, "長 + 32", ["-長/2 - 8", 0, "軸高"], Y90, color=GREY, material="petg", motion=turn("x", 1, ax))
    arm = d.fuse("把手毛坯", d.cyl("把手轂", 18, 7, ["長/2 + 9", 0, "軸高"], Y90), d.box("把手臂", 7, 10, 28, ["長/2 + 12.5", 0, "軸高"]), d.cyl("把手端", 10, 7, ["長/2 + 9", 0, "軸高 + 28"], Y90), d.cyl("握柄", 9, 22, ["長/2 + 15", 0, "軸高 + 28"], Y90))
    d.cut("把手", arm, d.hexa("把手六角孔", 8.5, 60, ["長/2 - 20", 0, "軸高"], Y90), color=ORANGE, material="pla", motion=turn("x", 1, ax))
    cams, foll, balls = [], [], []
    for i in range(6):
        x, a = f"節距*({i} - 2.5)", 60 * i
        cam = d.fuse(f"凸輪 {i + 1} 毛坯", d.cyl(f"偏心輪 {i + 1}", "2*凸輪半徑", 8, [f"{x} - 4", f"偏心*sin({a})", f"軸高 - 偏心*cos({a})"], Y90), d.cyl(f"間隔環 {i + 1}", 12.5, "節距 - 0.4", [f"{x} - 節距/2 + 0.2", 0, "軸高"], Y90))
        cams.append(d.cut(f"凸輪 {i + 1}", cam, d.hexa(f"凸輪孔 {i + 1}", 8.4, 40, [f"{x} - 20", 0, "軸高"], Y90)))
        z = f"軸高 + 凸輪半徑 - 偏心*cos({a})"
        d.fuse(f"推桿 {i + 1}", d.cyl(f"推桿底 {i + 1}", 15, 4, [x, 0, z]), d.box(f"推桿桿 {i + 1}", 6, 6, 41, [x, 0, f"{z} + 1"]), color=WHITE, material="pla", motion=slide("z", "2*偏心", round(i / 6, 6)))
        b = d.cut(f"浪花球 {i + 1}", d.ball(f"球 {i + 1}", 16, [x, 0, f"{z} + 40"]), d.box(f"球底 {i + 1}", 20, 20, 10, [x, 0, f"{z} + 24.5"]), d.box(f"球孔 {i + 1}", 6.2, 6.2, 12, [x, 0, f"{z} + 30.2"]),
                  color=(BLUE, "#3f8fe0", TEAL)[i % 3], material="pla", motion=slide("z", "2*偏心", round(i / 6, 6)))
    d.group("凸輪組", *cams, color=YELLOW, material="pla", motion=turn("x", 1, ax))
    d.save("12-波浪機")


def e13():
    d = D("關節毛毛蟲", "一次印完、免組裝，拿起來就能左右扭動的關節玩具。\n球頭卡在下一節裡；太緊就加大「間隙」，太長就改「節數」。", TOY, 節數=8, 間隙=0.4, 節距=20, 體徑=18, 體高=11, 球徑=9, 球高=4, 臂長=15)
    def seg(n, x, dia, socket, ball, off=0):
        b = d.cham(f"{n}倒角", d.cyl(f"{n}體", dia, "體高", [f"{x} + {off}", 0, 0]), 1.6, "top")
        if socket:
            s = f"{x} - 5"
            b = d.cut(f"{n}球窩", b, d.ball(f"{n}窩", "球徑 + 2*間隙", [s, 0, "球高"]), d.cone(f"{n}開口", 5, 12.5, 9, [s, 0, "球高"], YN90))
        if ball:
            j = d.fuse(f"{n}關節毛坯", d.cyl(f"{n}臂", 4, "臂長 - 5", [f"{x} + 5", 0, "球高"], Y90), d.ball(f"{n}球", "球徑", [f"{x} + 臂長", 0, "球高"]))
            b = d.fuse(f"{n}合併", b, d.cut(f"{n}關節", j, d.box(f"{n}切平", 60, 30, 20, [x, 0, -20])))
        return b
    tail = seg("尾", "0", "體徑 - 2", False, True)
    mid = seg("身", "節距", "體徑", True, True)
    mids = d.lin("身節", mid, ("節數 - 2", "節距"), color=GREEN)
    hx = "節距*(節數 - 1)"
    head = seg("頭", hx, "體徑 + 4", True, False, 2)
    head = d.fuse("頭部", head, d.lin("觸角 ×2", d.fuse("觸角", d.cyl("觸角桿", 3, 6, [f"{hx} + 1", -5, "體高 - 1"]), d.ball("觸角球", 5, [f"{hx} + 1", -5, "體高 + 6"])), y=(2, 10)),
                  d.lin("眼睛 ×2", d.ball("眼睛", 5, [f"{hx} + 11.3", -4.5, 7]), y=(2, 9)), color=RED)
    d.group("毛毛蟲", tail, mids, head, lay="whole", material="pla")
    d.d["nodes"][int(tail[1:]) - 1]["color"] = GREEN
    d.save("13-關節毛毛蟲")


def e14():
    d = D("指尖陀螺", "中心與三臂各裝一顆 608 軸承的指尖陀螺。\n軸承太緊或太鬆就調「配合間隙」。需另購 608 軸承 ×4。", TOY, 配合間隙=0.05, 臂長=30, 外圈=29, 厚=7, 孔徑="22 + 2*配合間隙")
    ring = d.cyl("臂端", "外圈", "厚", ["臂長", 0, 0])
    b = d.fuse("本體毛坯", d.cyl("中心盤", "外圈 + 2", "厚"), d.polar("臂端 ×3", ring, 3), d.polar("連接臂 ×3", d.box("連接臂", "臂長", 17, "厚", ["臂長/2", 0, 0]), 3))
    b = d.cham("本體倒角", b, .8)
    d.cut("陀螺本體", b, d.cyl("中心孔", "孔徑", 20, [0, 0, -5]), d.polar("配重孔 ×3", d.cyl("配重孔", "孔徑", 20, ["臂長", 0, -5]), 3), color=ORANGE, material="pla", motion=turn("z", 1))
    d.lib("中心軸承 608", "bearing", size="608", seal="鐵蓋 ZZ")
    w = d.lib("配重軸承 608", "bearing", ["臂長", 0, 0], size="608", seal="橡膠 2RS")
    d.polar("配重軸承 ×3", w, 3, motion=turn("z", 1))
    for n, z, r in (("上指蓋", "厚", [0, 0, 0]), ("下指蓋", 0, [180, 0, 0])):
        d.fuse(n, d.cham(f"{n}面倒角", d.cyl(f"{n}面", 24, 3, [0, 0, .8]), .8, "top"), d.cyl(f"{n}墊圈", 11, 1.2), d.cyl(f"{n}插銷", 7.95, 4, [0, 0, -3.2]), pos=[0, 0, z], rot=r, color=DARK, material="pla")
    d.save("14-指尖陀螺")


def e15():
    d = D("手搖齒輪板", "搖動橘色齒輪，大小齒輪一起轉，轉速和方向都不同。\n適合陪小朋友認識齒輪比。轉不順就加大「背隙」。", TOY, 模數=2.5, 背隙=0.25, 齒寬=9, 板厚=5, 銷徑=8, 齒A=24, 齒B=12, 齒C=18, 齒D=30, 齒E=16)
    G = {"A": ("0", "0", "0", "1", None), }
    def link(n, m, ang):  # n 由 m 帶動，位於 m 的 ang 度方向
        x, y, a, w, _ = G[m]
        r = f"模數*(齒{m} + 齒{n})/2"
        G[n] = (f"{x} + {r}*cos({ang})", f"{y} + {r}*sin({ang})", f"{ang} + 180 - 360/齒{n}*(0.5 - ({ang} - ({a}))*齒{m}/360)", f"-({w})*齒{m}/齒{n}", m)
    link("B", "A", 20); link("C", "B", -35); link("D", "C", 60); link("E", "A", 115)
    pins, pads = [], []
    for n, (x, y, *_ ) in G.items():
        pads.append(d.cyl(f"底盤 {n}", f"模數*齒{n} + 14", "板厚", [x, y, 0])); pins.append(d.fuse(f"軸銷 {n}", d.cyl(f"銷 {n}", "銷徑", "齒寬 + 3", [x, y, "板厚 - 1"]), d.cyl(f"墊 {n}", "銷徑 + 5", 1.6, [x, y, "板厚 - 1"])))
    d.fuse("底板", *pads, *pins, color=DARK, material="pla")
    for n, c in zip(G, (ORANGE, YELLOW, TEAL, BLUE, RED)):
        x, y, a, w, _ = G[n]
        g = dict(m="模數", z=f"齒{n}", h="齒寬", bore="銷徑 + 0.5", hub_d=0, hub_h=0, key=False, back="背隙", pa="20")
        mo = turn("z", w, (x, y, 0))
        if n == "A":
            q = d.lib("驅動齒輪毛坯", "spur", [x, y, "板厚 + 0.8"], [0, 0, a], **g)
            d.fuse("驅動齒輪", q, d.cyl("搖柄", 9, 24, ["模數*齒A/2 - 9", 0, "板厚 + 齒寬"]), color=c, material="pla", motion=mo)
        else:
            d.lib(f"齒輪 {n}", "spur", [x, y, "板厚 + 0.8"], [0, 0, a], color=c, material="pla", motion=mo, **g)
    d.save("15-手搖齒輪板")


def e16():
    d = D("蘇格蘭軛活塞", "轉動旋鈕，曲柄銷在滑槽裡把旋轉變成活塞往復。\n蒸汽機與壓縮機都用過的機構，行程 = 2 × 曲柄半徑。", TOY, 曲柄半徑=14, 間隙=0.4, 活塞寬=26, 軌高=14.2, 軛底="軌高 + 0.4", 軛厚=7)
    base = d.fil("底座圓角", d.box("底座毛坯", 134, 60, 6, [30, 0, 0]), 8)
    b = d.fuse("機座毛坯", base, d.cyl("中心台", 26, 7.6), d.cyl("中心銷", 10, 13.6), d.fil("導軌圓角", d.box("導軌座", 58, "活塞寬 + 14", "軌高 + 11", [62, 0, 0]), 3))
    d.cut("機座", b, d.box("導軌槽", 80, "活塞寬 + 2*間隙", 20, [62, 0, "軌高"]), color=DARK, material="pla")
    disc = d.fuse("曲柄盤毛坯", d.cham("曲柄盤倒角", d.cyl("曲柄盤體", "2*曲柄半徑 + 12", 6, [0, 0, 8]), .6), d.cyl("曲柄銷", 8, 12, ["-曲柄半徑", 0, 13]))
    d.cut("曲柄盤", disc, d.cyl("曲柄盤軸孔", "10 + 2*間隙", 20, [0, 0, 0]), color=ORANGE, material="pla", motion=turn("z", 1))
    knob = d.cham("旋鈕倒角", d.cyl("旋鈕毛坯", 16, 12, ["-曲柄半徑", 0, "軛底 + 軛厚 + 0.6"]), 1.2, "top")
    d.cut("旋鈕", knob, d.cyl("旋鈕孔", 8.1, 3.6, ["-曲柄半徑", 0, "軛底 + 軛厚 + 0.5"]), color=YELLOW, material="pla", motion=turn("z", 1))
    yoke = d.cut("滑槽框", d.fil("框圓角", d.box("框毛坯", 20, "2*曲柄半徑 + 22", "軛厚", ["-曲柄半徑", 0, "軛底"]), 4), d.box("滑槽", "8 + 2*間隙", "2*曲柄半徑 + 9", 20, ["-曲柄半徑", 0, 10]))
    d.fuse("活塞與軛", yoke, d.box("連桿", 44, 9, "軛厚", ["-曲柄半徑 + 30", 0, "軛底"]), d.fil("活塞圓角", d.box("活塞毛坯", 20, "活塞寬", 9, ["-曲柄半徑 + 61", 0, "軛底"]), 2), color=TEAL, material="pla", motion=slide("x", "2*曲柄半徑"))
    d.save("16-蘇格蘭軛活塞")


def e17():
    d = D("鱷魚開合嘴", "會張嘴咬合的鱷魚，可當便條夾或桌上小玩具。\n上下顎、插銷與眼睛分開印，插上即可活動。", TOY, 嘴長=90, 嘴寬=28, 間隙=0.4, 銷徑=6, 張口角=38, 軸x="-嘴長/2 - 8", 軸z=10.3)
    def teeth(n, x0, k, z, up):
        return d.lin(n, d.cone(f"{n}單顆", 6, 1, 10.5, [x0, -7, z], [0 if up else 180, 0, 0]), (k, 12), (2, 14))
    low = d.cut("下顎空腔", d.fil("下顎圓角", d.box("下顎毛坯", "嘴長", "嘴寬", 10), 8), d.fil("下腔圓角", d.box("下腔", "嘴長 - 8", "嘴寬 - 7", 10, [0, 0, 3]), 5))
    lug = d.fuse("下耳毛坯", d.cyl("下耳圓", 14, 5, ["軸x", "-嘴寬/2 + 5", "軸z"], X90), d.box("下耳座", 22, 5, "軸z", ["軸x + 4", "-嘴寬/2 + 2.5", 0]))
    d.cut("下顎", d.fuse("下顎合併", low, d.lin("下耳 ×2", lug, y=(2, "嘴寬 - 5")), teeth("下排牙", -30, 6, 2.5, True)), d.cyl("下銷孔", "銷徑 + 0.1", 60, ["軸x", 30, "軸z"], X90), color=GREEN, material="pla")
    mo = swing("y", "-張口角", ("軸x", 0, "軸z"))
    up = d.cut("上顎空腔", d.fil("上顎圓角", d.box("上顎毛坯", "嘴長", "嘴寬", 10, [0, 0, 10.6]), 8), d.fil("上腔圓角", d.box("上腔", "嘴長 - 8", "嘴寬 - 7", 10, [0, 0, 7.6]), 5))
    ear = d.fuse("上耳", d.cyl("上耳圓", 14, "嘴寬 - 10 - 2*間隙", ["軸x", "嘴寬/2 - 5 - 間隙", "軸z"], X90), d.box("上耳座", 22, "嘴寬 - 10 - 2*間隙", 10.3, ["軸x + 4", 0, 10.3]))
    d.cut("上顎", d.fuse("上顎合併", up, ear, teeth("上排牙", -24, 6, 18.1, False)), d.cyl("上銷孔", "銷徑 + 2*間隙", 60, ["軸x", 30, "軸z"], X90), d.lin("眼孔 ×2", d.cyl("眼孔", 5.2, 4, ["-嘴長/2 + 13", -6.5, 18.1]), y=(2, 13)),
          d.lin("鼻孔 ×2", d.ball("鼻孔", 4, ["嘴長/2 - 8", -4, 20.6]), y=(2, 8)), color=GREEN, material="pla", motion=mo)
    eye = d.fuse("眼睛毛坯", d.ball("眼球", 10, ["-嘴長/2 + 13", -6.5, 23.6]), d.cyl("眼插銷", 5, 6, ["-嘴長/2 + 13", -6.5, 18.4]))
    eye = d.cut("眼睛切平", eye, d.cut("眼底切除", d.cyl("眼底外", 14, 6, ["-嘴長/2 + 13", -6.5, 14.7]), d.cyl("眼底內", 5, 10, ["-嘴長/2 + 13", -6.5, 13])))
    d.lin("眼睛 ×2", eye, y=(2, 13), color=YELLOW, material="pla", motion=mo)
    d.fuse("插銷", d.cyl("插銷桿", "銷徑", "嘴寬 + 1", ["軸x", "嘴寬/2 + 1", "軸z"], X90), d.cyl("插銷頭", 10, 2.4, ["軸x", "-嘴寬/2", "軸z"], X90), color=DARK, material="pla")
    d.save("17-鱷魚開合嘴")


def e18():
    d = D("手轉陀螺", "三分鐘印好的手轉陀螺，配重集中在外圈，轉得更久。\n改「直徑」或「孔數」做出自己的版本。", TOY, 直徑=50, 錐高=24, 圈高=7, 孔數=6)
    b = d.fuse("陀螺毛坯", d.ball("尖端", 5, [0, 0, 2.5]), d.cone("錐體", 4.6, "直徑", "錐高", [0, 0, 1.6]), d.cyl("配重圈", "直徑", "圈高", [0, 0, "錐高 + 1.6"]))
    b = d.cut("陀螺本體", b, d.polar("減重孔 ×N", d.cyl("減重孔", "直徑*0.17", 60, ["直徑*0.31", 0, 0]), "孔數"), d.cyl("柄孔", 7.1, 12, [0, 0, "錐高 + 圈高 - 8.4"]), color=RED, material="pla", motion=turn("z", 1))
    d.fuse("轉柄", d.cyl("柄插銷", 7, 9.6, [0, 0, "錐高 + 圈高 - 8"]), d.cone("柄座", 18, 7, 5, [0, 0, "錐高 + 圈高 + 1.6"]), d.cyl("柄桿", 7, 22, [0, 0, "錐高 + 圈高 + 1.6"]), color=YELLOW, material="pla", motion=turn("z", 1))
    d.save("18-手轉陀螺")


if __name__ == "__main__":
    for k in [n for n in range(4, 19) if wanted(n, sys.argv[1:]) and (not sys.argv[1:] or str(n) in sys.argv[1:])]:
        globals()[f"e{k}"]()
