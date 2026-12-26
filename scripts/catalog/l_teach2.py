from . import *

C = "教學模型"


def fourstroke(d):
    """單缸頂置凸輪軸引擎剖面；曲軸 2 圈、凸輪軸 1 圈"""
    m = Mech(d, turns=2)
    m.crank("A", (0, 0), 18, 90)
    m.sl("B", "A", 62, x=0)
    walls = [d.box(f"缸壁 {s}", 6, 72, 20, [s * 27.4, 74, 0]) for s in (1, -1)]
    head = d.cut("缸頭", d.box("缸頭毛坯", 60.8, 22, 20, [0, 121, 0]), *[d.box(f"氣門導槽 {s}", 6.6, 40, 6.6, [s * 16, 121, 10.7]) for s in (1, -1)], *[d.box(f"氣門座 {s}", 14, 5, 14, [s * 16, 112, 6.2]) for s in (1, -1)])
    frame = d.fuse("機體毛坯", d.box("背板", 72, 150, 5, [0, 97, 0]), d.cyl("曲軸箱背板", 84, 5), d.cyl("凸輪軸板", 40, 5, [16, 160, 0]), d.cyl("凸輪軸板 2", 40, 5, [-16, 160, 0]), *walls, head, d.box("底座", 100, 8, 34, [0, -44, -10]))
    d.cut("機體剖面", frame, d.cyl("曲軸孔", "8 + 2*間隙", 30, [0, 0, -5]), *[d.cyl(f"凸輪軸孔 {s}", "6 + 2*間隙", 30, [s * 16, 162, -5]) for s in (1, -1)])
    m.fin(GREY)
    d.fuse("曲軸", d.cyl("配重盤", 54, 5, [0, 0, 5.6]), d.cyl("曲軸頸", 8, 34, [0, 0, -26]), d.cyl("曲柄銷", 8, 13, [0, 18, 10]))
    m.fin(RED, m.turn())
    m.bar("連桿", "A", "B", 14, 5, 11.2, BLUE, hole=("8 + 2*間隙", 6.4), ends=(18, 14))
    top = d.cut("活塞", d.box("活塞體", 48, 30, 15, [0, 87, 5.6]), d.box("連桿槽", 22, 30, 6, [0, 82, 10.7]), d.cyl("活塞銷孔", 6.1, 30, [0, 80, 0]), *[d.box(f"活塞環槽 {i}", 60, 1.2, 1.2, [0, 95 + 3 * i, 19.6]) for i in range(2)])
    m.fin(WHITE, m.mv("B"))
    m.pin("活塞銷", "B", 6, 6, 20.4)
    W, L, R0 = 150, 4, 10
    for s, cen, col, nm in ((1, 110, TEAL, "進氣"), (-1, 610, ORANGE, "排氣")):
        def lift(x):  # x：距凸輪峰值的凸輪角
            x = (x + 180) % 360 - 180
            w = 360 / W
            return (0, 0) if abs(x) >= W / 2 else (L / 2 * (1 + math.cos(math.radians(w * x))), -L / 2 * w * math.sin(math.radians(w * x)))
        pts = []
        for i in range(90):
            f = i * 4
            S, D = lift(f)
            a = math.radians(-90 + s * cen / 2 * 1 + s * 0 + f * 1)  # 凸輪以 -s 方向轉，峰值在 cen 時朝下
            pts.append(((R0 + S) * math.cos(a) - D * math.sin(a), (R0 + S) * math.sin(a) + D * math.cos(a)))
        d.fuse(f"{nm}凸輪軸", d.prof(f"{nm}凸輪", pts, 7, [s * 16, 162, 10.5]), d.cyl(f"{nm}凸輪軸桿", 6, 44, [s * 16, 162, -26]))
        m.fin(col, m.turn((s * 16, 162), -s / 2))
        x = s * 16
        m.let("X" + "ab"[s > 0], f"abs(((q - {cen}) % 720 + 360) % 720 - 360)/2")
        v = "X" + "ab"[s > 0]
        m.pt("V" + "ab"[s > 0], x, f"-{L}/2*(1 + cos({360 / W}*min({v}, {W / 2})))")
        y0 = m.at("V" + "ab"[s > 0])[1]
        d.fuse(f"{nm}氣門", d.box(f"{nm}桿", 6, 36, 6, [x, 130 + y0, 11]), d.box(f"{nm}頭", 13, 3, 13, [x, 111.5 + y0, 6.6]), d.box(f"{nm}挺桿", 12, 4, 7, [x, 149.9 + y0, 10.5]))
        m.fin(col, m.mv("V" + "ab"[s > 0]))
        d.lib(f"{nm}同步齒輪", "spur", m.W(x, 162, -6.6), m.R(0 if s > 0 else 180 / 32), m=1, z=32, h=6, bore=6, back=.15, motion=m.turn((x, 162), -s / 2), **P(YELLOW))
    d.lib("曲軸帶輪 20T", "gt2", m.W(0, 0, -25), m.R(), z=20, w=6, bore=8, motion=m.turn())
    d.lib("凸輪帶輪 40T", "gt2", m.W(16, 162, -25), m.R(), z=40, w=6, bore=6, motion=m.turn((16, 162), .5))


R(C, "四行程引擎剖面", "曲軸轉兩圈完成進氣、壓縮、爆發、排氣；兩支凸輪依正時推開氣門。\n實物以 GT2 皮帶連接上下帶輪（2:1），氣門另加細彈簧回位。", fourstroke, dict(間隙=.2))


def radial(d):
    m = Mech(d)
    n, r, L = 5, 16, 62
    m.crank("A", (0, 0), r, 90)
    hs, cyls = [], []
    for i in range(n):
        a = 90 + 72 * i
        ca, sa = round(math.cos(math.radians(a)), 6), round(math.sin(math.radians(a)), 6)
        m.let(f"S{i}", f"Ax*{ca}+Ay*{sa}+sqrt({L}^2-(Ay*{ca}-Ax*{sa})^2)")
        m.pt(f"B{i}", f"S{i}*{ca}", f"S{i}*{sa}")
        c = lambda n_, l, w, h, dist, z: d.box(n_, l, w, h, [round(dist * ca, 3), round(dist * sa, 3), z], [0, 0, a])
        cyls.append((c(f"缸體 {i}", 48, 36, 31, 76, 0), *[c(f"散熱片 {i}-{k}", 2.4, 44, 31, 62 + 7 * k, 0) for k in range(5)], c(f"缸膛 {i}", 60, 26.6, 40, 66, 5)))
        hs.append(a)
    d.cut("機匣", d.fuse("機匣毛坯", d.cyl("機匣盤", 122, 5), d.tube("機匣環", 122, 112, 9), *[x for q in cyls for x in q[:-1]]), *[q[-1] for q in cyls], d.cyl("主軸孔", "8 + 2*間隙", 20, [0, 0, -5]))
    m.fin(GREY)
    d.fuse("曲軸", d.cyl("曲軸盤", 48, 4, [0, 0, 5.6]), d.cyl("曲軸頸", 8, 24, [0, 0, -18]), d.cyl("曲柄銷", 9, 23, [0, r, 9]))
    m.fin(RED, m.turn())
    for i in range(n):
        z = round(10 + 4.1 * i, 2)
        m.bar(f"連桿 {i + 1}", "A", f"B{i}", 8, 3.6, z, (YELLOW, TEAL, BLUE, PURPLE, ORANGE)[i], hole=("9 + 2*間隙", 5.4), ends=(15, 10))
        x, y = m.at(f"B{i}")
        a = 90 + 72 * i
        ca, sa = math.cos(math.radians(a)), math.sin(math.radians(a))
        d.cut(f"活塞 {i + 1}", d.box(f"活塞體 {i}", 20, 26, 24, [round(x + 2 * ca, 4), round(y + 2 * sa, 4), 5.6], [0, 0, a]), d.box(f"桿槽 {i}", 18, 14, 4.2, [round(x - 2 * ca, 4), round(y - 2 * sa, 4), z - .3], [0, 0, a]), d.cyl(f"銷孔 {i}", 5.1, 40, [round(x, 4), round(y, 4), 0]))
        m.fin(WHITE, m.mv(f"B{i}"))
        m.pin(f"活塞銷 {i + 1}", f"B{i}", 5, 6, 29)
    d.fuse("螺旋槳", d.polar("槳葉", d.box("單槳葉", 96, 14, 4, [50, 0, -22.6]), 2), d.cyl("槳轂", 24, 8, [0, 0, -23]))
    d.cut("螺旋槳成品", d.last(), d.cyl("槳軸孔", 8.05, 6, [0, 0, -18]))
    m.fin(DARK, m.turn())


R(C, "五缸星形引擎", "五支連桿共用一個曲柄銷，各層錯開，活塞輪流到達頂點。\n老式飛機常用的配置；轉動螺旋槳就能看到動作順序。", radial, dict(間隙=.2))


def wankel(d):
    """外旋輪線缸體：中心距 e、轉子半徑 R"""
    e, R_ = 7, 50
    out = [(e * math.cos(3 * a) + (R_ + .5) * math.cos(a), e * math.sin(3 * a) + (R_ + .5) * math.sin(a)) for a in (math.tau * i / 120 for i in range(120))]
    d.cut("缸體", d.fuse("缸體毛坯", d.rbox("缸體方塊", 134, 112, 26, 16), d.box("座腳", 150, 22, 6, [0, 50, 0])), d.prof("缸膛", out, 30, [0, 0, 5]), d.cyl("主軸孔", "14 + 2*間隙", 20, [0, 0, -5]),
          d.cyl("進氣口", 13, 60, [-30, -30, 15], X90), d.cyl("排氣口", 13, 60, [30, -30, 15], X90), d.cyl("火星塞孔", 9, 60, [0, 30, 15], XN90), **P(GREY))
    # 轉子：三個尖點，弧面半徑取略小於包絡線
    pts = []
    for k in range(3):
        A, B = (np_(R_, 120 * k), np_(R_, 120 * k + 120))
        mx, my = (A[0] + B[0]) / 2, (A[1] + B[1]) / 2
        q = math.hypot(mx, my)
        sag = R_ - 2 * e - .8 - q
        for i in range(16):
            f = i / 16
            b = 4 * f * (1 - f) * sag
            pts.append((A[0] + (B[0] - A[0]) * f + mx / q * b, A[1] + (B[1] - A[1]) * f + my / q * b))
    mo = {"kind": "planet", "axis": "z", "cx": 0, "cy": 0, "cz": 0, "ratio": 3, "spin": 1}
    d.lib("內齒毛坯", "ringgear", m=1.75, z=24, h=8, wall=3, back=.2)
    ring = d.last()
    d.fuse("轉子", d.cut("轉子體", d.prof("轉子輪廓", pts, 20, [0, 0, 5.6]), d.cyl("偏心孔", "28 + 2*間隙", 40), d.cyl("齒圈座", 47.9, 20, [0, 0, 17.6]), *[d.cyl(f"轉子記號 {k}", 5, 4, [*np_(38, 120 * k), 24]) for k in range(1)]), d.lib("轉子內齒", "ringgear", [0, 0, 17.6], m=1.75, z=24, h=8, wall=1.31, back=.2), **P(ORANGE), motion=mo)
    d.last(pos=[e, 0, 0])
    d.d["nodes"] = [n for n in d.d["nodes"] if n["id"] != ring]
    d.fuse("偏心軸", d.cyl("主軸", 14, 15, [0, 0, -10]), d.cyl("偏心盤", 28, 12, [e, 0, 5.4]), d.cyl("前軸", 13, 26, [0, 0, 17]), **P(RED), motion=turn("z", 3))
    cover = d.cut("前蓋", d.fuse("前蓋毛坯", d.cut("前蓋板", d.rbox("前蓋方塊", 134, 100, 4, 16, [0, 0, 26.4]), d.cyl("視窗", 86, 10, [0, 0, 24])), *[d.box(f"蓋臂 {a}", 134, 10, 4, [0, 0, 26.4], [0, 0, a]) for a in (0,)], d.cyl("固定齒座", 34, 4, [0, 0, 26.4])), d.cyl("前軸孔", "13 + 2*間隙", 40), **P(TEAL))
    d.d["nodes"][-1]["name"] = "前蓋毛坯 2"
    d.fuse("前蓋（含固定齒）", cover, d.lib("固定齒輪", "spur", [0, 0, 18], m=1.75, z=16, h=8.6, bore=13.6, back=.2), **P(TEAL))


def np_(r, a): return (r * math.cos(math.radians(a)), r * math.sin(math.radians(a)))


R(C, "汪克爾轉子引擎", "三角轉子沿花生形缸體滑行，轉子 1 圈、輸出軸 3 圈，由 16:24 齒輪維持相位。\n先放偏心軸與轉子，再蓋上附固定齒的前蓋。", wankel, dict(間隙=.2))


def steam(d):
    m = Mech(d)
    m.crank("A", (0, 0), 16, 0)
    m.sl("B", "A", 68, y=0, side=-1)
    m.crank("E", (0, 0), 6, 100)
    m.sl("F", "E", 91, y=34, side=-1)
    fr = d.fuse("機架毛坯", d.box("底板", 236, 96, 5, [-58, 8, 0]), d.cyl("主軸承", 24, 14), d.box("汽缸外", 62, 40, 30, [-132, 0, 0]), d.box("滑閥箱外", 62, 20, 30, [-132, 30, 0]), d.box("十字頭導軌上", 44, 5, 20, [-68, 12.6, 0]), d.box("十字頭導軌下", 44, 5, 20, [-68, -12.6, 0]))
    d.cut("機架", fr, d.cyl("主軸孔", "10 + 2*間隙", 40, [0, 0, -5]), d.box("汽缸膛", 50, 28, 40, [-132, 0, 8]), d.box("閥箱膛", 50, 12, 40, [-132, 32, 8]), d.box("活塞桿孔", 20, 6.6, 6.6, [-100, 0, 14.7]), d.box("閥桿孔", 20, 5.6, 5.6, [-100, 34, 15.2]), *[d.box(f"汽道 {s}", 5, 14, 5, [-132 + s * 20, 20, 20]) for s in (1, -1)], *[d.cyl(f"安裝孔 {i}", 5, 20, [x, y, -5]) for i, (x, y) in enumerate(((-168, 48), (52, 48), (52, -32), (-168, -32)))])
    m.fin(DARK)
    x = m.at("B")[0]
    d.cut("活塞與十字頭", d.fuse("活塞毛坯", d.box("活塞", 10, 27.4, 20, [x - 64, 0, 8.4]), d.box("活塞桿", 62, 6, 6, [x - 32, 0, 15]), d.box("十字頭", 20, 19.4, 12, [x, 0, 8])), d.cyl("十字頭孔", 6.1, 60, [x, 0, 0]))
    m.fin(WHITE, m.mv("B"))
    m.pin("十字頭銷", "B", 6, 8.4, 28.2, head=9)
    m.bar("主連桿", "A", "B", 9, 5, 22, BLUE, hole=("8 + 2*間隙", 6.4), ends=(16, 13))
    f = m.at("F")[0]
    d.cut("滑閥", d.fuse("滑閥毛坯", d.box("閥體", 28, 11.4, 14, [f - 46, 32, 8.4]), d.box("閥桿", 50, 5, 5, [f - 23, 34, 15.5]), d.box("閥桿頭", 12, 12, 12.5, [f, 34, 12])), d.cyl("閥銷孔", 4.1, 60, [f, 34, 0]))
    m.fin(TEAL, m.mv("F"))
    m.pin("閥桿銷", "F", 4, 13, 34.2, head=7)
    fly = d.cut("飛輪", d.fuse("飛輪毛坯", d.tube("輪緣", 78, 62, 7, [0, 0, 14.4]), d.polar("輪輻", d.box("單輻", 34, 6, 5, [17, 0, 14.4]), 6), d.cyl("輪轂", 48, 5, [0, 0, 14.4]), d.cyl("主軸", 10, 19, [0, 0, -4])), d.cyl("柄孔", 6, 30, [16, 0, 10]), d.box("鍵孔", 5, 5, 20, [0, 0, 12]))
    m.fin(RED, m.turn())
    ex, ey = np_(6, 100)
    d.fuse("曲柄銷與偏心臂", d.cyl("曲柄銷插榫", 5.9, 6, [16, 0, 15]), d.cyl("曲柄銷", 8, 7, [16, 0, 20.4]), d.cyl("偏心臂盤", 44, 0.1 + 1.6, [0, 0, 27.3]), d.cyl("偏心銷", 5, 7, [ex, ey, 28.9]))
    m.fin(YELLOW, m.turn())
    m.bar("閥連桿", "E", "F", 7, 4, 29.4, ORANGE, hole=("5 + 2*間隙", 4.4), ends=(12, 10))


R(C, "雙作用蒸汽機", "滑閥比活塞提前約 90°，讓蒸汽輪流推動活塞兩面，飛輪帶過死點。\n十字頭、滑閥箱與偏心銷的關係一看就懂。", steam, dict(間隙=.2))


def gearpump(d):
    d.cut("泵體", d.fuse("泵體毛坯", d.rbox("泵體塊", 108, 74, 22, 10), d.cyl("入口接頭", 20, 14, [0, 36, 11], XN90), d.cyl("出口接頭", 20, 14, [0, -36, 11], X90)),
          *[d.cyl(f"齒輪腔 {s}", "48 + 2*徑向間隙", 30, [s * 20, 0, 5]) for s in (1, -1)], *[d.cyl(f"軸孔 {s}", 8.4, 20, [s * 20, 0, -5]) for s in (1, -1)], d.cyl("流道", 10, 120, [0, 60, 12], X90),
          d.bolts4("螺絲底孔", 2.6, 20, 96, 64, [0, 0, 8]), **P(GREY))
    for s, nm, c in ((-1, "主動", ORANGE), (1, "從動", TEAL)):
        d.fuse(f"{nm}齒輪", d.lib(f"{nm}齒", "spur", [s * 20, 0, 5.3], [0, 0, 0 if s < 0 else 180 / 10 * 0 + 0], m=4, z=10, h=16.2, bore=7, back=.25), d.cyl(f"{nm}軸", 8, 28 if s > 0 else 50, [s * 20, 0, -2]), **P(c), motion=turn("z", -s, (s * 20, 0, 0)))
        if s > 0: d.d["nodes"][-3]["rot"] = [0, 0, 18]
    d.cut("透明上蓋", d.rbox("上蓋板", 108, 74, 5, 10, [0, 0, 22.2]), *[d.cyl(f"蓋軸孔 {s}", 8.4, 20, [s * 20, 0, 15]) for s in (1, -1)], *[d.prof(f"觀察窗 {s}", [(s * 26, -17), (s * 38, -10), (s * 38, 10), (s * 26, 17)], 20, [0, 0, 15]) for s in (1, -1)], d.box("嚙合窗", 14, 24, 20, [0, 0, 15]), d.bolts4("蓋螺絲孔", 3.4, 20, 96, 64, [0, 0, 15]), color="#a9d5e5", material="petg")
    d.cut("手柄", d.fuse("手柄毛坯", d.rbox("手柄臂", 50, 14, 7, 6, [-1, 0, 36]), d.cyl("握把", 12, 24, [17, 0, 42.9])), d.cyl("手柄孔", 8.1, 20, [-20, 0, 30]), **P(RED), motion=turn("z", 1, (-20, 0, 0)))
    d.lin("上蓋螺絲 ×4", d.lib("上蓋螺絲", "shcs", [0, 0, 27.2], size="M3", L=16), (2, 96), (2, 64), center=True)


R(C, "齒輪泵教具", "兩個嚙合齒輪把液體沿外圈帶到出口，齒間嚙合處則擋住回流。\n從觀察窗可看到齒槽帶油；真的要抽水請在接合面加墊片。", gearpump, dict(徑向間隙=.25))


def vanepump(d):
    m = Mech(d, up=False)
    e, Rr, Rs = 6, 24, 31
    d.cut("定子", d.fuse("定子毛坯", d.cyl("定子圓", 84, 22), d.box("定子座", 96, 24, 22, [0, -34, 0])), d.cyl("偏心膛", 2 * Rs, 30, [0, e, 5]), d.cyl("軸孔", 10.4, 20, [0, 0, -5]), d.box("進口", 40, 10, 12, [-38, e, 8]), d.box("出口", 40, 10, 12, [38, e, 8]), d.polar("鎖孔", d.cyl("單鎖孔", 2.6, 20, [37, 0, 8]), 1), **P(GREY))
    rot = d.cut("轉子", d.fuse("轉子毛坯", d.cyl("轉子體", 2 * Rr, 16.4, [0, 0, 5.4]), d.cyl("轉子軸", 10, 46, [0, 0, -4])), d.polar("葉片槽", d.box("單槽", 17, 3.4, 30, [16.5, 0, 5]), 6), **P(ORANGE), motion=turn())
    for i in range(6):
        m.let(f"r{i}", f"{e}*sin(q+{60 * i})+sqrt({Rs - .35}^2-({e}*cos(q+{60 * i}))^2)")
        m.pt(f"V{i}", f"r{i}*cos(q+{60 * i})", f"r{i}*sin(q+{60 * i})")
        r = m.env[f"r{i}"]
        x, y = np_(r - 7, 60 * i)
        d.box(f"葉片 {i + 1}", 14, 3, 16, [round(x, 4), round(y, 4), 5.6], [0, 0, 60 * i], **P(TEAL), motion=m._mv(m.at(f"V{i}"), f"V{i}x", f"V{i}y", f"q+{60 * i}"))
    d.cut("觀察蓋", d.cyl("觀察蓋板", 84, 4, [0, 0, 22.2]), d.cut("觀察環窗", d.cyl("窗外", 66, 20, [0, 0, 15]), d.cyl("窗內", 20, 30, [0, 0, 10]), *[d.box(f"窗肋 {a}", 90, 7, 40, [0, 0, 5], [0, 0, a]) for a in (45, 135)]), d.cyl("蓋軸孔", 10.4, 20, [0, 0, 15]), color="#a9d5e5", material="petg")
    d.cut("旋鈕", d.fuse("旋鈕毛坯", d.cyl("旋鈕盤", 24, 8, [0, 0, 32]), d.polar("旋鈕花瓣", d.cyl("單瓣", 7, 8, [11, 0, 32]), 8)), d.cyl("旋鈕孔", 10.1, 20, [0, 0, 25]), **P(RED), motion=turn())


R(C, "葉片泵教具", "轉子偏心安裝，六片葉片貼著內壁伸縮，左側容積變大吸入、右側變小排出。\n葉片是活動件，放進槽裡應能自由滑動。", vanepump)


def peristaltic(d):
    d.cut("泵殼", d.fuse("泵殼毛坯", d.cyl("殼體", 92, 24), d.box("管口座", 92, 40, 24, [0, 26, 0]), d.box("安裝耳", 116, 14, 5, [0, 39, 0])), d.cyl("滾輪腔", 72, 30, [0, 0, 5]), d.box("管道 L", 9, 60, 30, [-31.5, 30, 5]), d.box("管道 R", 9, 60, 30, [31.5, 30, 5]), d.cyl("軸孔", 24, 20, [0, 0, -5]), d.bolts4("馬達孔", 3.4, 20, 31, 31, [0, 0, -5]), d.lin("耳孔", d.cyl("單耳孔", 4.5, 20, [-52, 39, -5]), (2, 104)), **P(BLUE))
    tube = d.fuse("矽膠管", d.cut("管彎段", d.torus("管環", 64, 7.6, [0, 0, 14]), d.box("管彎切除", 100, 50, 40, [0, 25, 0])), *[d.cyl(f"管直段 {s}", 7.6, 58, [s * 32, 0, 14], XN90) for s in (1, -1)], color=WHITE, material="tpu", make="buy")
    d.d["nodes"][-1].pop("make")
    pins = d.polar("滾輪銷", d.cyl("單銷", 5, 15.5, [19, 0, 8]), 3)
    d.cut("轉子架", d.fuse("轉子架毛坯", d.cyl("架底", 50, 3, [0, 0, 5.5]), d.cyl("架心", 16, 16, [0, 0, 5.5]), pins), d.cyl("馬達軸孔", 5.2, 40), d.cyl("止付螺絲孔", 2.6, 12, [0, 0, 18], X90), **P(ORANGE), motion=turn())
    d.polar("滾輪 ×3", d.tube("滾輪", 17, 5.4, 11, [19, 0, 8.8]), 3, **P(TEAL), motion={"kind": "planet", "axis": "z", "cx": 0, "cy": 0, "cz": 0, "ratio": 1, "spin": -3})
    d.cut("壓蓋", d.fuse("壓蓋毛坯", d.cyl("蓋圓", 92, 4, [0, 0, 24.2]), d.box("蓋方", 92, 40, 4, [0, 26, 24.2])), d.cyl("蓋視窗", 66, 10, [0, 0, 20]), **P(DARK))
    d.lib("步進馬達", "nema", [0, 0, 0], size="NEMA 17", L=34, sl=20)


R(C, "蠕動泵", "三顆滾輪輪流壓扁軟管，把液體往前擠；液體只接觸管子，清潔容易。\n配 NEMA 17 與外徑 8 mm 矽膠管，適合澆花與配液。", peristaltic)


def earth(d):
    R_ = "地球半徑"
    for n, a, b, c in (("地殼與上地函", 1, .8, BLUE), ("下地函", .79, .56, ORANGE), ("外核", .55, .3, YELLOW)):
        d.cut(n, d.ball(f"{n}外", f"2*{R_}*{a}"), d.ball(f"{n}內", f"2*{R_}*{b}"), d.box(f"{n}缺口", 200, 200, 200, [100, -100, 0]), d.box(f"{n}底切", 300, 300, 200, [0, 0, f"-{R_}*0.86 - 200"]), **P(c))
    d.ball("內核", f"2*{R_}*0.29", **P(RED))
    d.cut("展示座", d.cone("座體", 90, 70, 22, [0, 0, f"-{R_} - 12"]), d.ball("座窩", f"2*{R_} + 0.6"), **P(DARK))
    for i, (t, r) in enumerate((("地殼・上地函", .9), ("下地函", .67), ("外核", .42))):
        pass
    d.lin("說明牌", d.fuse("說明牌單", d.rbox("牌底", 112, 20, 3, 4, [0, -78, f"-{R_} - 12"]), d.txt("牌字", "地殼 地函 外核 內核", 7, 1, [0, -78, f"-{R_} - 9.1"])), **P(WHITE))


R(C, "地球內部剖面", "地殼、地函、外核、內核各自成件，缺口露出每一層，可拆開比較厚度。\n各層分開印再套合，厚度依實際比例近似。", earth, dict(地球半徑=50))


def tackle(d):
    m = Mech(d)
    d.cut("支架", d.fuse("支架毛坯", d.box("立柱 L", 10, 220, 10, [-70, 110, -5]), d.box("立柱 R", 10, 220, 10, [70, 110, -5]), d.cut("橫梁", d.box("橫梁毛坯", 150, 14, 10, [0, 220, -5]), d.box("吊環槽", 20, 30, 6.2, [0, 220, -3.1])), d.box("底梁", 150, 12, 60, [0, 4, -30])), *[d.cyl(f"掛孔 {x}", 5, 40, [x, 220, -20]) for x in (-40, 0, 14)])
    m.fin(WOOD)
    m.pt("L", 0, "15*(1 - cos(q))")
    def sheave(n, x, y, z, col, mo): d.rev(n, [(2.7, -3.5), (13, -3.5), (13, -2.6), (10.5, -.8), (10.5, .8), (13, 2.6), (13, 3.5), (2.7, 3.5)], m.W(x, y, z), m.R(), **P(col), motion=mo)
    def block(n, y, up, mo):
        s = 1 if up else -1
        plates = [d.prof(f"{n}夾板 {z}", [(-10, -34), (10, -34), (15, 0), (10, 34), (-10, 34), (-15, 0)], 2.5, [0, y, z]) for z in (-6.6, 4.1)]
        d.cut(n, d.fuse(n + "毛坯", *plates, d.box(n + "連接", 16, 6, 13.2, [0, y + s * 34, -6.6]), d.tube(n + "環", 16, 8, 5, [0, y + s * 44, -2.5])), *[d.cyl(f"{n}孔 {k}", 5.1, 40, [0, y + k, -20]) for k in (-15, 15)])
        m.fin(DARK, mo)
        for k in (-15, 15): d.cyl(f"{n}軸 {k}", 5, 14, m.W(0, y + k, -7), m.R(), **P(GREY), **({"motion": mo} if mo else {}))
    block("定滑輪組", 176, True, None)
    block("動滑輪組", 70, False, m.mv("L"))
    for k, r in ((-15, 1), (15, 3)):
        sheave(f"定滑輪 {k}", 0, 176 + k, 0, ORANGE, m.rot((0, 176 + k), f"-Ly*{r}*57.3/11"))
        sheave(f"動滑輪 {k}", 0, 70 + k, 0, TEAL, m._mv((0, 70 + k), "0", "Ly", f"Ly*{r + 1}*57.3/11"))
    d.fuse("砝碼", d.cyl("砝碼體", 34, 20, m.W(0, 0, 0)), d.cyl("砝碼頸", 8, 8, [0, 0, 19.9]))
    d.last(pos=[45, 0, 11], **P(RED))
    d.cyl("掛桿", 4.8, 34, m.W(0, 220, -17), m.R(), **P(DARK))


R(C, "滑輪組實驗架", "定、動滑輪各兩個，四段繩分擔重量：拉 12 公分，重物只升 3 公分。\n綁上釣魚線與砝碼就能實測省力倍數。", tackle)


def vernier(d):
    L = 170
    ticks = [d.lin("主尺刻度", d.box("主尺單刻", .4, 5, .6, [0, -5.4, 3.9]), (151, 1)), d.lin("主尺 5 刻", d.box("主尺 5 單刻", .4, 7.5, .6, [0, -4.2, 3.9]), (31, 5)), d.lin("主尺 10 刻", d.box("主尺 10 單刻", .4, 10, .6, [0, -3, 3.9]), (16, 10))]
    nums = [d.text(f"數字 {i}", str(i), 4, .6, [i * 10, 5, 3.9]) for i in range(0, 16, 1)]
    jaw = d.fuse("固定爪", d.prof("固定下爪", [(-30, 8), (0, 8), (0, -48), (-6, -48), (-30, -14)], 4), d.prof("固定上爪", [(-30, 7), (-6, 7), (-10, 28), (-13, 28), (-24, 10)], 4))
    d.fuse("主尺", d.box("尺身", L, 16, 4, [L / 2 - 1, 0, 0]), jaw, *ticks, *nums, **P(WHITE))
    mo = slide("x", 60)
    g = "滑動間隙"
    cur = d.cut("游標框", d.box("游標框體", 46, "27 + 2*滑動間隙", 10, [27, 0, -3]), d.box("尺槽", 80, f"16 + 2*{g}", f"4.7 + 2*{g}", [27, 0, f"-{g}"]), d.box("視窗", 36, 11, 20, [28, 2.5, 3]))
    cur = d.fuse("游標加爪", cur, d.prof("活動下爪", [(4.05, -13), (30, -13), (6, -48), (.05, -48), (.05, -13)], 10, [0, 0, -3]), d.lin("游標刻度", d.box("游標單刻", .4, 4.2, .6, [6, -11, 6.9]), (11, 1.9)), d.txt("游標零", "0", 3.4, .6, [6, -13.2 + .4, 6.9], font="Arial"))
    d.cut("游標", cur, d.box("讓位", 60, 1, 60, [-30 + .05, 0, -30]), **P(ORANGE), motion=mo)


R(C, "游標卡尺教學模型", "放大的卡尺，游標 10 格 = 19 mm，每格差 0.1 mm，練習讀數最清楚。\n先套上游標再裝檔塊；印製件只供教學，不可當量具。", vernier, dict(滑動間隙=.25))


def conics(d):
    """圓錐以四種平面切開，切面分別為圓、橢圓、拋物線、雙曲線"""
    D, H = 100, 110
    k = math.degrees(math.atan(H / (D / 2)))
    base = d.cone("圓錐", D, 0.01, H)
    def slab(n, x, z, tilt): return d.box(n, 400, 400, 200, [x, 0, z], [0, tilt, 0])
    parts = (("雙曲線件", 30, 0, 90, RED), ("拋物線件", 12, 0, k, YELLOW), ("橢圓件", 0, 52, 22, TEAL), ("頂錐（圓）", 0, 82, 0, BLUE))
    prev = []
    gap = 14
    cuts = []
    # 依序切離：每件是圓錐與半空間的交集，再扣除先前切走的部分
    defs = [("雙曲線件", dict(pos=[34 + 200, 0, -10], rot=[0, 0, 0]), RED, [26, 0, 0]), ("頂錐（圓）", dict(pos=[0, 0, 82], rot=[0, 0, 0]), BLUE, [0, 0, 36]), ("橢圓件", dict(pos=[0, 0, 56], rot=[0, 22, 0]), TEAL, [0, 0, 18])]
    for n, q, col, mv in defs:
        tool = lambda i, q=q: d.box(f"{n}切塊 {i}", 400, 400, 300, q["pos"], q["rot"])
        d.cut(n, d.add("common", f"{n}毛坯", {}, [base, tool(1)]), *cuts, **P(col)) if cuts else d.add("common", n, {}, [base, tool(1)], **P(col))
        d.last(pos=mv)
        cuts.append(tool(2))
    par = lambda i: d.box(f"拋物線切塊 {i}", 400, 400, 300, [-8, 0, 0], [0, -(180 - k) + 0, 0])
    d.cut("拋物線件", d.add("common", "拋物線件毛坯", {}, [base, par(1)]), *cuts, **P(YELLOW), pos=[-26, 0, 0])
    d.cut("錐座", base, *cuts, par(2), **P(WHITE))


R(C, "圓錐曲線切割模型", "同一個圓錐用四種角度切開，切面分別是圓、橢圓、拋物線和雙曲線。\n各件可拼回完整圓錐，適合數學課示範。", conics)


def cradle(d):
    m = Mech(d)
    n, dia, L = 5, 22, 90
    m.let("w", "min(0, cos(q))")
    m.let("z", "max(0, cos(q))")
    for s in (1, -1):
        d.fuse(f"側架 {s}", *[d.box(f"側柱 {s}{x}", 8, 6, 122, [x * 72, s * 36, 5]) for x in (1, -1)], d.box(f"上梁 {s}", 152, 6, 8, [0, s * 36, 119]))
    a, b = d.d["nodes"][-5]["id"], d.last()
    beams = [q["id"] for q in d.d["nodes"] if q["name"].startswith("側架")]
    d.fuse("擺架", d.rbox("底座", 170, 92, 6, 10), *beams, **P(DARK))
    for i in range(n):
        x = (i - 2) * dia
        a0 = {0: 1, 4: -1}.get(i, 0)
        # t=0 時左球拉高，右球靜止
        th = f"-28*z" if i == 0 else f"-28*w" if i == 4 else None
        rot0 = 28 if i == 0 else 0
        z0 = 121 - L
        ball = d.fuse(f"擺球毛坯 {i + 1}", d.ball(f"球 {i + 1}", dia - .1, [x, 0, z0]), *[d.box(f"V 臂 {i}{s}", 2.4, 2.4, round(math.hypot(L, 30), 3) - 3, [x, 0, z0], [-s * math.degrees(math.atan2(30, L)), 0, 0]) for s in (1, -1)], d.cyl(f"吊軸 {i + 1}", 5, 64, [x, 32, 121], X90))
        d.cut(f"擺球 {i + 1}", ball, d.cyl(f"配重孔 {i + 1}", 6, 14, [x, 0, z0 - 12]), **P((RED, YELLOW, GREEN, BLUE, PURPLE)[i]))
        if th:
            c = (x, 121)
            r = math.radians(rot0)
            # 起始姿態繞吊軸轉 rot0（左球往左上）
            px, pz = x - (x * math.cos(r) + 121 * math.sin(r)), 121 - (-x * math.sin(r) + 121 * math.cos(r))
            d.last(motion=m.rot(c, th), **({"rot": [0, rot0, 0], "pos": [round(px, 4), 0, round(pz, 4)]} if rot0 else {}))


R(C, "牛頓擺", "放開左邊的球，能量穿過中間三顆，只有右邊那顆彈起。\n球內有配重孔，塞入鋼珠或螺帽並用細線懸吊，效果最好。", cradle)


def dna(d):
    n, r, h = 21, 24, 7
    cs = (RED, BLUE, YELLOW, GREEN)
    d.cut("底座", d.fuse("底座毛坯", d.cyl("座盤", 90, 8), d.cyl("座頸", 20, 6, [0, 0, 7.9])), d.cyl("中心桿孔", 6.1, 40, [0, 0, 3]), **P(DARK))
    d.cyl("中心桿", 6, n * h + 18, [0, 0, 3.2], **P(GREY))
    for k in range(4):
        idx = [i for i in range(n) if (i * 7 + i // 3) % 4 == k]
        parts = []
        for i in idx:
            a = 360 / 10.5 * i
            z = 14.2 + i * h
            half = d.fuse(f"鹼基 {i}", d.box(f"梯板 {i}", 2 * r, 6, h - .2, [0, 0, z], [0, 0, a]), d.cyl(f"心 {i}", 13, h - .2, [0, 0, z]), *[d.cyl(f"骨架 {i}{s}", 11, h - .2, [round(s * r * math.cos(math.radians(a)), 4), round(s * r * math.sin(math.radians(a)), 4), z]) for s in (1, -1)])
            parts.append(d.cut(f"鹼基對 {i + 1}", half, d.cyl(f"穿孔 {i}", 6.4, 20, [0, 0, z - 5])))
        d.group(f"鹼基對・{'ATGC'[k]}", *parts, **P(cs[k]))


R(C, "DNA 雙股螺旋", "21 片鹼基對穿在中心桿上，每片轉 34.3°，兩圈正好呈現雙螺旋。\n四種顏色代表 A、T、G、C，可自己排序再穿起來。", dna)


def fourbar(d):
    m = Mech(d, up=False)
    m.crank("A", (0, 0), 22, 60)
    m.pt("O", 80, 0)
    m.dyad("B", "A", 74, "O", 52)
    m.let("cq", "atan2(By-Ay, Bx-Ax)")
    m.on("K", "A", 60, "cq", 42)
    path = []
    from easycad.expr import evaluate as ev
    for i in range(72):
        e = {"t": i / 72, "q": 5 * i}
        for s in m.lets:
            k, x = s.split("=", 1); e[k] = ev(x, e)
        path.append((e["Kx"], e["Ky"]))
    dots = [d.cyl(f"軌跡點 {i}", 2.6, 2, [round(x, 3), round(y, 3), 2.8]) for i, (x, y) in enumerate(path[::2])]
    d.fuse("示範板", d.rbox("板", 170, 150, 4, 8, [42, 34, 0]), d.cyl("柱 O1", 8, 9.6), d.cyl("柱 O2", 8, 9.6, [80, 0, 0]), d.cyl("軸 O1", 5, 14.4), d.cyl("軸 O2", 5, 14.4, [80, 0, 0]), d.txt("標題", "曲柄搖桿機構", 8, 1, [42, -30, 3.9]))
    d.cut("示範板（刻有軌跡）", d.last(), *dots, **P(WHITE))
    m.bar("曲柄（22）", (0, 0), "A", 12, 4, 10, ORANGE, hole=(5.4, 0), motion=m.turn(), add=[d.cyl("曲柄銷", 5, 9, [*[round(c, 4) for c in m.at("A")], 13.9])])
    k = m.at("K")
    tri = d.prof("耦桿板", [m.at("A"), m.at("B"), k], 4, [0, 0, 14.6])
    m.bar("耦桿（74）", "A", "B", 12, 4, 14.6, TEAL, hole=(5.4, 5.4), add=[tri, d.cyl("描點座", 12, 4, [*[round(c, 4) for c in k], 14.6])], sub=[d.cyl("筆孔", 5, 20, [*[round(c, 4) for c in k], 10])])
    m.bar("搖桿（52）", "O", "B", 12, 4, 10, BLUE, hole=(5.4, 0), motion=m.rot("O", "atan2(By-Oy, Bx-Ox)"), add=[d.cyl("搖桿銷", 5, 9, [*[round(c, 4) for c in m.at("B")], 13.9])])


R(C, "曲柄搖桿與耦桿曲線", "曲柄整圈轉，搖桿只來回擺；耦桿上的點畫出板面標示的封閉曲線。\n筆孔可插 5 mm 筆芯實際描圖，是所有連桿機構的基礎。", fourbar)
