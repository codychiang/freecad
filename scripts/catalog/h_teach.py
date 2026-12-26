from . import *

C = "教學模型"
CS = (RED, ORANGE, YELLOW, GREEN, TEAL, BLUE, PURPLE, PINK)


def solids(d, kind):
    if kind == "柱體":
        for i, n in enumerate((3, 4, 5, 6)): d.poly(f"正{'三四五六'[i]}角柱", n, "尺寸", "尺寸", [f"{i}*(尺寸 + 8)", 0, 0], **P(CS[i]))
        d.cyl("圓柱", "尺寸", "尺寸", ["4*(尺寸 + 8)", 0, 0], **P(CS[4]))
    else:
        g = "尺寸 + 8"
        d.cone("圓錐", "尺寸", 0, "尺寸", **P(RED)); d.cone("圓台", "尺寸", "尺寸*0.5", "尺寸*0.7", [g, 0, 0], **P(ORANGE))
        for i, (n, u) in enumerate((("上半球", 0), ("下半球", 1))):
            d.cut(n, d.ball(f"{n}毛坯", "尺寸", [f"{2 + i}*({g})", 0, 0]), d.box(f"{n}切除", "尺寸*2", "尺寸*2", "尺寸", [f"{2 + i}*({g})", 0, "-尺寸"]), d.cyl(f"{n}磁鐵孔", 6.2, 2.2, [f"{2 + i}*({g})", 0, -.1]), **P(CS[2 + i]))
        d.torus("圓環", "尺寸*0.75", "尺寸*0.25", [f"4*({g})", 0, "尺寸*0.125"], **P(BLUE))


for k, t in (("柱體", "三、四、五、六角柱與圓柱"), ("曲面體", "圓錐、圓台、兩個半球與圓環")):
    R(C, f"幾何{k}教具組", f"{t}，同高同寬方便比較。\n改「尺寸」一次縮放全部。" + ("半球底有 6×2 mm 磁鐵孔可吸合。" if k != "柱體" else ""), solids, dict(尺寸=30), kind=k)


def pyth(d, a, b, c):
    h = "厚"
    A, B, K = f"{a}*單位", f"{b}*單位", f"{c}*單位"
    th = math.degrees(math.atan2(b, a))
    def sq(n, L, x, y, r, t, col):
        v = d.box(f"{n}毛坯", f"{L} - 0.4", f"{L} - 0.4", h, [x, y, 0], [0, 0, r])
        d.fuse(n, v, d.txt(f"{n}字", t, 11, .8, [x, y, "厚 - 0.1"], [0, 0, r], font="Arial"), **P(col))
    d.wedge("直角三角形", A, 0, h, B, [f"{A}/2", 0, "厚/2"], X90, **P(YELLOW))
    # 直角在 (0, 0)，沿 +x 為 a、沿 -y 為 b
    sq("a 邊方塊", A, f"{A}/2", f"{A}/2 + 0.2", 0, f"{a}²", RED)
    sq("b 邊方塊", B, f"-{B}/2 - 0.2", f"-{B}/2", 0, f"{b}²", BLUE)
    nx, ny = b / c, -a / c
    sq("c 邊方塊", K, f"{A}/2 + ({K}/2 + 0.2)*{nx:.6f}", f"-{B}/2 + ({K}/2 + 0.2)*{ny:.6f}", round(math.degrees(math.atan2(b, a)), 5), f"{c}²", GREEN)


for a, b, c, u in ((3, 4, 5, 12), (5, 12, 13, 6), (8, 15, 17, 4.5)):
    R(C, f"畢氏定理 {a}-{b}-{c}", f"{a}² + {b}² = {c}²，三塊方形圍著直角三角形。\n把同厚度方塊秤重，兩小塊合起來等於大塊。", pyth, dict(單位=u, 厚=4), a=a, b=b, c=c)


def frac(d, n):
    d.cut("圓盤底座", d.cyl("底座外", "直徑 + 8", 9), d.cyl("底座內", "直徑 + 1", 10, [0, 0, 3]), **P(DARK))
    a = 360 / n
    for i in range(n):
        m = math.radians(a * (i + .5))
        q = d.pie(f"扇形 {i + 1}", "直徑 - 2", 7, a, [f"間隙*{math.cos(m) / math.sin(math.radians(a / 2)):.5f}/2", f"間隙*{math.sin(m) / math.sin(math.radians(a / 2)):.5f}/2", 3.2], [0, 0, a * i])
        k = {2: .3, 3: .27}.get(n, .33)
        d.fuse(f"1/{n} 片 {i + 1}", q, d.txt(f"字 {i + 1}", f"1/{n}", 9 if n < 9 else 7, .8, [f"直徑*{k * math.cos(m):.5f}", f"直徑*{k * math.sin(m):.5f}", 10.1], font="Arial"), **P(CS[i % 8]))


for n in (2, 3, 4, 6, 8, 12):
    R(C, f"分數圓盤 1/{n}", f"圓盤分成 {n} 等分，可拿起來比較與拼回。\n多做幾種分母就能玩通分。", frac, dict(直徑=100, 間隙=.5 if n != 3 else .7), n=n)

ATOM = {"H": (15, WHITE), "C": (22, DARK), "O": (21, RED), "N": (21, BLUE)}


def mol(d, atoms, bonds):
    ids = {}
    for i, j, k in bonds:
        (x1, y1), (x2, y2) = atoms[i][1:], atoms[j][1:]
        L, a = math.hypot(x2 - x1, y2 - y1), math.degrees(math.atan2(y2 - y1, x2 - x1))
        for q in range(k):
            o = (q - (k - 1) / 2) * 6.4
            ids.setdefault("b", []).append(d.cyl(f"鍵 {i}{j}{q}", 4.6, f"{L}*比例", [f"{x1}*比例 + {-o * math.sin(math.radians(a)):.4f}", f"{y1}*比例 + {o * math.cos(math.radians(a)):.4f}", 0], [rx(a), ry(a), 0]))
    for i, (e, x, y) in enumerate(atoms):
        r, c = ATOM[e]
        ids["b"].append(d.ball(f"{e} {i + 1}", f"{r}*比例", [f"{x}*比例", f"{y}*比例", 0]))
    d.cut("分子模型", d.fuse("分子毛坯", *ids["b"]), d.box("底面切平", 400, 400, 40, [0, 0, "-40 - 2*1"]), **P(RED if any(a[0] == "O" for a in atoms) else TEAL))


# 內旋 XYZ：先繞 x 轉 rx 再繞新 y 轉 ry，使 +Z 指向平面內角度 a
def rx(a): return -90 if math.sin(math.radians(a)) > 1e-9 else 90 if math.sin(math.radians(a)) < -1e-9 else 0
def ry(a): return round(math.degrees(math.atan2(math.cos(math.radians(a)), abs(math.sin(math.radians(a))))), 6)


def ring(n, r, off=0): return [(round(r * math.cos(math.radians(off + 360 / n * i)), 4), round(r * math.sin(math.radians(off + 360 / n * i)), 4)) for i in range(n)]


BZ = [("C", *p) for p in ring(6, 28)] + [("H", *p) for p in ring(6, 50)]
for name, at, bo, t in (("水分子 H₂O", [("O", 0, 0), ("H", 17.4, -13.5), ("H", -17.4, -13.5)], [(0, 1, 1), (0, 2, 1)], "鍵角約 104.5°"), ("二氧化碳 CO₂", [("C", 0, 0), ("O", 28, 0), ("O", -28, 0)], [(0, 1, 2), (2, 0, 2)], "直線形，兩個雙鍵"),
                        ("氧氣 O₂", [("O", 0, 0), ("O", 27, 0)], [(0, 1, 2)], "一個雙鍵"), ("氮氣 N₂", [("N", 0, 0), ("N", 26, 0)], [(0, 1, 3)], "一個參鍵"),
                        ("乙烯 C₂H₄", [("C", 0, 0), ("C", 28, 0), ("H", -11, 19), ("H", -11, -19), ("H", 39, 19), ("H", 39, -19)], [(0, 1, 2), (0, 2, 1), (0, 3, 1), (1, 4, 1), (1, 5, 1)], "平面分子，中間是雙鍵"),
                        ("苯環 C₆H₆", BZ, [(i, (i + 1) % 6, 1 + (i % 2 == 0)) for i in range(6)] + [(i, i + 6, 1) for i in range(6)], "六角平面結構，單雙鍵交替畫法")):
    R(C, f"分子模型・{name}", f"{t}。底部切平，直接貼床免支撐。\n球徑為示意比例，可用筆或多色列印區分原子。", mol, dict(比例=1), atoms=at, bonds=bo)


def bridge(d, kind):
    if kind == "拱橋":
        deck = d.box("橋面", "跨距 + 30", 40, 4, [0, 0, 30])
        side = lambda y: d.cut(f"拱 {y}", d.box(f"拱板 {y}", "跨距 + 30", 6, 30.1, [0, y, 0]), d.cyl(f"拱洞 {y}", "跨距", 20, [0, y + 10, "-跨距*0.5 + 25"], X90))
        d.fuse("拱橋", deck, side(17), side(-17), *[d.box(f"欄杆 {s}", "跨距 + 30", 2.4, 9, [0, s * 18.8, 33.5]) for s in (1, -1)], **P(GREY))
    elif kind == "桁架橋":
        def tr(y):
            n = 6
            p = f"跨距/{n}"
            return [d.box(f"下弦 {y}", "跨距", 5, 5, [0, y, 0]), d.box(f"上弦 {y}", f"跨距 - {p}*2 + 5", 5, 5, [0, y, 35]), *[d.box(f"豎桿 {y}{i}", 5, 5, 38, [f"-跨距/2 + {p}*{i}", y, 1]) for i in range(1, n)],
                    *[d.box(f"斜桿 {y}{i}", 5, 5, f"sqrt({p}*{p} + 35*35)", [f"-跨距/2 + {p}*{i + (0 if s > 0 else 1)}", y, 1], [0, f"{s}*{math.degrees(math.atan2(200 / 6, 35)):.5f}", 0]) for i, s in ((0, 1), (1, -1), (2, -1), (3, 1), (4, 1), (5, -1))]]
        d.fuse("桁架側片", *tr(0), pos=[0, 30, 2.5], rot=X90, **P(RED))
        d.d["nodes"][-1].update(pos=[0, 0, 0], rot=[0, 0, 0])
        d.d["nodes"][-1]["name"] = "桁架側片"
        d.lin("桁架 ×2", d.d["nodes"][-1]["id"], y=(2, 45.4), center=True, **P(RED))
        d.fuse("橋面板", d.box("路面", "跨距", 40, 3, [0, 0, 5.2]), d.lin("橫梁", d.box("單橫梁", 5, 40, 4, ["-跨距/2 + 5", 0, 2]), ("6", "(跨距 - 10)/5")), **P(GREY))
    else:
        tw = [d.box(f"塔柱 {s}", 8, 6, 100, [0, s * 23, 0]) for s in (1, -1)]
        cab = [d.box(f"拉索 {s}{y}{k}", 2.4, 2.4, f"{math.hypot(k, 62 * k / 90 + 2):.4f}", [s * k, y * 21, 30], [0, f"{-s * math.degrees(math.atan2(k, 62 * k / 90 + 2)):.5f}", 0]) for s in (1, -1) for y in (1, -1) for k in (30, 60, 90)]
        d.fuse("斜張橋", d.box("橋面", "跨距", 46, 4, [0, 0, 28]), *tw, d.box("塔橫梁", 8, 50, 6, [0, 0, 92]), d.rbox("塔基", 26, 60, 6, 4), *cab, *[d.box(f"橋墩 {s}", 8, 40, 29, [f"{s}*(跨距/2 - 8)", 0, 0]) for s in (1, -1)], **P(ORANGE))


for k, t in (("拱橋", "重量沿拱傳到兩端橋墩"), ("桁架橋", "三角形讓細桿也能承重"), ("斜張橋", "拉索把橋面重量傳到主塔")):
    R(C, f"橋梁模型・{k}", f"{t}。\n" + ("桁架側片可平躺列印，再與橋面黏合。" if k == "桁架橋" else "橋面下方懸空，建議開支撐或側躺列印。"), bridge, dict(跨距=200), kind=k)


def abacus(d, rows, n):
    w, h = n * 11 + 26, rows * 20 + 10
    d.fuse("框架", d.cut("外框", d.rbox("框外", w + 16, h + 10, 16, 5), d.box("框內", w, h - 4, 40, [0, 0, -5])), d.lin("橫桿", d.cyl("單桿", 4.6, w + 4, [-w / 2 - 2, -(rows - 1) * 10, 8], Y90), y=(rows, 20)), **P(WOOD))
    for r in range(rows):
        d.lin(f"珠列 {r + 1}", d.cut(f"珠 {r + 1}", d.fuse(f"珠毛坯 {r + 1}", d.cone(f"珠左 {r + 1}", 9, 14.4, 5, [-w / 2 + 1, -(rows - 1) * 10 + 20 * r, 8], Y90), d.cone(f"珠右 {r + 1}", 14.4, 9, 5, [-w / 2 + 6 - .001, -(rows - 1) * 10 + 20 * r, 8], Y90)), d.cyl(f"珠孔 {r + 1}", 5.6, 30, [-w / 2 - 5, -(rows - 1) * 10 + 20 * r, 8], Y90)), (n, 10.6), **P(CS[r % 8]))


for name, r, n in (("計數架 5×10", 5, 10), ("計數架 10×10", 10, 10)):
    R(C, name, f"{r} 列、每列 {n} 顆珠子，學加減與十進位。\n框與珠分開印時，橫桿可改用 4 mm 木棒穿過。", abacus, rows=r, n=n)


def ruler(d):
    b = d.box("直尺毛坯", "長 + 12", 28, 3)
    d.cut("直尺", b, d.lin("公分刻度", d.box("公分線", .5, 9, 2, ["-長/2", 9.6, 2.5]), ("長/10 + 1", 10)), d.lin("半公分刻度", d.box("半公分線", .5, 6.5, 2, ["-長/2 + 5", 10.9, 2.5]), ("長/10", 10)), d.cyl("掛孔", 5, 20, ["長/2 - 2", -7, -5]), **P(YELLOW))


for l in (100, 150, 200):
    R(C, f"直尺 {l // 10} 公分", "每 5 mm 一道刻線，附掛孔。\n列印件會有收縮，要精準請先用卡尺校正比例。", ruler, dict(長=l))


def tri(d, a):
    L = f"底*sin({a})/cos({a})"
    b = d.wedge("三角板毛坯", "底", 0, 3, L, ["底/2", 0, 1.5], X90)
    k = .42
    r = f"(底 + {L} - sqrt(底*底 + {L}*{L}))/2"
    d.cut("三角板", b, d.wedge("中空", f"底*{k}", 0, 20, f"{L}*{k}", [f"{r}*{1 - k} + 底*{k}/2", f"-{r}*{1 - k}", 5], X90), **P(TEAL))


for a, l in ((45, 100), (60, 75)):
    R(C, f"三角板 {'45-45-90' if a == 45 else '30-60-90'}", "中空省料，也方便拿取。\n改「底」縮放大小，角度不變。", tri, dict(底=l), a=a)


def protractor(d):
    b = d.fuse("量角器毛坯", d.pie("半圓", "直徑", 2.6, 180), d.box("底條", "直徑", 8, 2.6, [0, -3.9, 0]))
    t = d.add("polar", "十度刻度", {"count": 19, "angle": 180, "axis": "z", "cx": 0, "cy": 0, "cz": 0, "merge": False}, [d.box("單刻度", 7, .6, 2, ["直徑/2 - 4", 0, 2])], pos=[0, 0, 0], rot=[0, 0, 0])
    c = [d.cut("內空", d.pie("內半圓", "直徑*0.6", 20, 180, [0, 0, -5]), d.box("保留底", 200, 16, 60, [0, 0, -20])), d.cyl("中心點", 1.6, 20, [0, 0, -5])]
    b = d.cut("量角器開孔", b, t, *c)
    ls = [d.txt(f"字 {q}", str(q), 4.4, .6, [f"直徑*{.38 * math.cos(math.radians(q)):.5f}", f"直徑*{.38 * math.sin(math.radians(q)) + .012:.5f}", 2.5], [0, 0, q - 90], font="Arial") for q in range(30, 151, 30)]
    d.fuse("量角器", b, *ls, **P(ORANGE))


R(C, "量角器", "每 10° 一道刻度，標示 30° 到 150°。\n中心小孔可插針畫圓弧。", protractor, dict(直徑=110))


def balance(d):
    zc = 90
    d.fuse("支架", d.rbox("底板", 90, 60, 5, 8), d.box("立柱", 12, 8, zc + 4, [0, 12, 4]), d.cyl("橫軸", 5, 20, [0, 9, zc], X90), **P(DARK))
    bm = d.fuse("橫梁毛坯", d.box("梁", 190, 6, 10, [0, 0, zc - 5]), d.cyl("梁轂", 20, 6, [0, 3, zc], X90))
    d.cut("橫梁", bm, d.cyl("梁孔", 5.6, 40, [0, 20, zc], X90), d.fuse("掛鉤孔", *[d.cyl(f"掛孔 {s}{i}", 3.2, 30, [s * i * 15, 15, zc], X90) for s in (1, -1) for i in (2, 3, 4, 5, 6)]), **P(YELLOW), motion=swing("y", 16, (0, 0, zc)))


R(C, "槓桿平衡實驗架", "橫梁每 15 mm 一個掛孔，用迴紋針掛砝碼驗證力矩平衡。\n孔位距離 × 重量，左右相等就會平衡。", balance)


def letters(d, s):
    n = len(s)
    b = d.rbox("板毛坯", n * 34 + 10, 52, 6, 5)
    d.cut("描字板", b, *[d.txt(f"凹字 {c}", c, 30, 5, [(i - (n - 1) / 2) * 34, 0, 2.6], font="Arial") for i, c in enumerate(s)], **P(PINK))


for name, s in (("數字描字板 1～5", "12345"), ("數字描字板 6～0", "67890"), ("字母描字板 ABCDEF", "ABCDEF")):
    R(C, name, "用手指或筆沿著凹槽描寫，練習筆順。\n在「凹字」特徵改成其他字即可。", letters, s=s)
