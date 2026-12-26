from . import *

C = "機械零件"


def pol(r, a): return (round(r * math.cos(math.radians(a)), 4), round(r * math.sin(math.radians(a)), 4))
def rd(p): return [round(c, 4) for c in p]


def ribbon(path, w):
    """折線加寬成帶狀多邊形"""
    L, R_ = [], []
    for i, p in enumerate(path):
        a, b = path[max(i - 1, 0)], path[min(i + 1, len(path) - 1)]
        n = math.dist(a, b)
        nx, ny = -(b[1] - a[1]) / n * w / 2, (b[0] - a[0]) / n * w / 2
        L.append((p[0] + nx, p[1] + ny)); R_.append((p[0] - nx, p[1] - ny))
    return L + R_[::-1]


def chuck(d):
    m = Mech(d, up=False)
    m.let("a", "72*(1-cos(q))")
    g = .25
    d.cut("夾頭背座", d.cyl("背座體", 104, 13), d.cyl("凸輪盤室", 85, 20, [0, 0, 6]), d.cyl("中心通孔", 18, 40, [0, 0, -5]), d.pie("撥桿窗", 130, 20, 166, [0, 0, 6], [0, 0, -23]), *[d.cyl(f"背座螺孔 {a}", 3.3, 20, [*pol(47, a), 2.5]) for a in (155, 205, 275, 325)], d.bolts4("背座安裝孔", 5.2, 20, 44, 44, [0, 0, -5]), **P(DARK))
    slots = []
    for i in range(3):
        c = [pol(14 + .12 * th, 120 * i + th) for th in range(0, 151, 6)]
        slots.append(d.fuse(f"螺旋槽 {i + 1}", d.prof(f"螺旋槽形 {i + 1}", ribbon(c, 6 + 2 * g), 20, [0, 0, 2]), *[d.cyl(f"螺旋槽端 {i + 1}{k}", 6 + 2 * g, 20, [*p, 2]) for k, p in enumerate((c[0], c[-1]))]))
    x, y = pol(53, 135)
    d.cut("螺旋凸輪盤", d.fuse("凸輪盤毛坯", d.cyl("凸輪盤體", 84, 6.4, [0, 0, 6.3]), d.box("撥桿", 44, 10, 6.4, [x, y, 6.3], [0, 0, 135]), d.cyl("撥桿球", 16, 6.4, [*pol(76, 135), 6.3])), d.cyl("凸輪盤中孔", 18, 40), *slots, **P(ORANGE), motion=m.rot((0, 0), "-a"))
    cuts = []
    for i in range(3):
        a = 120 * i
        cuts += [d.box(f"爪銷槽 {i + 1}", 30, 6.8, 20, [*pol(23, a), 8], [0, 0, a]), d.box(f"T 槽下 {i + 1}", 60, 18 + 2 * g, 4.3, [*pol(30, a), 19], [0, 0, a]), d.box(f"T 槽上 {i + 1}", 60, 14 + 2 * g, 20, [*pol(30, a), 20], [0, 0, a])]
    d.cut("夾頭面板", d.cham("面板倒角", d.cyl("面板毛坯", 104, 14, [0, 0, 13.1]), 1.5, "top"), d.cyl("面板中孔", 18, 40), *cuts, *[d.cyl(f"面板沉孔 {a}", 4.5, 40, [*pol(47, a), 5]) for a in (155, 205, 275, 325)], *[d.cyl(f"面板頭孔 {a}", 8.2, 10, [*pol(47, a), 23]) for a in (155, 205, 275, 325)], **P(TEAL))
    for a in (155, 205, 275, 325): d.lib(f"M4 螺絲 {a}", "shcs", [*pol(47, a), 23], size="M4", L=16)
    for i in range(3):
        a = 120 * i
        c, s = round(math.cos(math.radians(a)), 6), round(math.sin(math.radians(a)), 6)
        j = [(3, 0), (7.04, 7), (38, 7), (38, -7), (7.04, -7)]
        q = [(3, 0), (7.04, 7), (22, 7), (22, -7), (7.04, -7)]
        d.fuse(f"夾爪 {i + 1}", d.prof(f"爪身 {i + 1}", j, 14, [0, 0, 19.2], [0, 0, a]), d.box(f"爪翼 {i + 1}", 26, 18, 3.8, [*pol(25, a), 19.2], [0, 0, a]), d.prof(f"爪階 {i + 1}", q, 14, [0, 0, 33.1], [0, 0, a]), d.cyl(f"爪銷 {i + 1}", 6, 13, [*pol(14, a), 6.8]), **P(YELLOW), motion=m._mv((0, 0), f"{c}*0.12*a", f"{s}*0.12*a", "0"))


R(C, "三爪自定心夾頭", "撥動橘色凸輪盤，三條阿基米德螺旋槽讓三爪同步進退，夾持 6～40 mm 圓件。\n以四顆 M4 鎖合，背面有安裝孔；適合黏合、上漆與手動旋轉治具。", chuck)


def zstage(d):
    m = Mech(d, up=False, turns=8)
    m.let("s", "32*(1-cos(45*t))")
    up = {**m._mv((0, 0), "0", "0", "0"), "z": "s"}
    d.cut("馬達底座", d.fuse("馬達底座毛坯", d.rbox("底座塊", 116, 76, 50, 10), d.box("底座耳", 144, 40, 7)), d.box("馬達室", 43.4, 90, 41, [0, -22.5, -1]), d.cyl("馬達凸緣孔", 22.6, 60), d.bolts4("馬達鎖孔", 3.4, 60, 31, 31), *[d.cyl(f"底座桿孔 {s}", 8.1, 40, [s * 44, 0, 38]) for s in (1, -1)], *[d.cyl(f"底座固定孔 {s}", 5.5, 20, [s * 65, 0, -5]) for s in (1, -1)], **P(DARK))
    d.lib("NEMA 17 馬達", "nema", [0, 0, 40], size="NEMA 17", L=36, sl=20)
    spin = {**m._mv((0, 0), "0", "0", "-360*s/8")}
    d.lib("5-8 聯軸器", "coupling", [0, 0, 51], d1=5, d2=8, D=19, L=25, motion=spin)
    d.lib("T8 導螺桿", "leadscrew", [0, 0, 64], size="T8x8", L=154, motion=spin)
    for s in (1, -1):
        d.lib(f"8 mm 光軸 {s}", "shaft", [s * 44, 0, 38.2], d=8, L=178)
        d.lib(f"LM8UU {s}", "linear", [s * 44, 0, 104], size="LM8UU", motion=up)
    d.cut("頂座", d.rbox("頂座毛坯", 116, 40, 14, 10, [0, 0, 208]), *[d.cyl(f"頂座桿孔 {s}", 8.1, 9, [s * 44, 0, 207.5]) for s in (1, -1)], d.cyl("頂座螺桿孔", 8.6, 40, [0, 0, 200]), *[d.box(f"頂座夾縫 {s}", 20, 1.6, 40, [s * 54, 0, 200]) for s in (1, -1)], **P(DARK))
    d.cut("升降滑座", d.fuse("滑座毛坯", d.rbox("滑座塊", 116, 34, 24.9, 8, [0, 0, 93.1]), d.rbox("工作台", 116, 100, 8, 8, [0, -40, 110])), *[d.cyl(f"軸承孔 {s}", 15.2, 60, [s * 44, 0, 80]) for s in (1, -1)], d.cyl("螺母孔", 10.6, 60, [0, 0, 80]), d.polar("螺母鎖孔", d.cyl("單螺母鎖孔", 3.2, 60, [8, 0, 80]), 4), d.lin("工作台孔陣", d.cyl("單工作台孔", 4.3, 30, [-45, -80, 100]), (7, 15), (4, 15)), **P(ORANGE), motion=up)
    d.cut("T8 銅螺母", d.fuse("銅螺母毛坯", d.cyl("銅螺母柱", 10.2, 15, [0, 0, 88]), d.cyl("銅螺母法蘭", 22, 3.5, [0, 0, 89.4])), d.cyl("銅螺母孔", 8.3, 40, [0, 0, 80]), d.polar("銅螺母鎖孔", d.cyl("單銅螺母鎖孔", 3.4, 20, [8, 0, 85]), 4), color="#c9a24a", material="", make="buy", motion=up); d.last(make="buy")


R(C, "導螺桿 Z 軸升降台", "NEMA 17 經聯軸器帶動 T8×8 導螺桿，兩側 LM8UU 導引，行程 64 mm。\n工作台有 15 mm 孔陣，可當顯微鏡升降座、點膠台或 3D 掃描台。", zstage)


def ballvalve(d):
    g = .2
    mo = swing("z", -90, (0, 0, 0))
    b = d.fuse("閥體毛坯", d.cyl("閥體球室", 66, 58, [-29, 0, 0], Y90), *[d.cyl(f"管端 {s}", 40, 28, [s * 42 - 14, 0, 0], Y90) for s in (1, -1)], *[d.cyl(f"六角端 {s}", 48, 10, [s * 50 - 5, 0, 0], Y90) for s in (1, -1)], d.cyl("閥桿頸", 28, 46), d.poly("頸法蘭", 6, 40, 5, [0, 0, 41]))
    b = d.cut("閥體內腔", b, d.ball("球室", 46 + 2 * g), d.cyl("流道", 24, 140, [-70, 0, 0], Y90), d.cyl("閥桿孔", 12 + 2 * g, 60), d.cyl("密封槽", 17, 3, [0, 0, 34]), *[d.cyl(f"密封座槽 {s}", 38.4, 9, [18 if s > 0 else -27, 0, 0], Y90) for s in (1, -1)])
    d.cut("剖開閥體", b, d.box("剖面窗", 200, 60, 60, [0, -30, -60 + 8]), **P(BLUE))
    for s in (1, -1):
        d.cut(f"密封座 {s}", d.cyl(f"密封座體 {s}", 38, 8.7, [18.1 if s > 0 else -26.8, 0, 0], Y90), d.cyl(f"密封座孔 {s}", 24, 40, [s * 20 - 20, 0, 0], Y90), d.ball(f"密封球面 {s}", 46.2), d.box(f"密封座剖面 {s}", 200, 60, 60, [0, -30, -52]), color=WHITE, material="tpu")
    d.cut("球芯與閥桿", d.fuse("球芯毛坯", d.ball("球芯", 46), d.cyl("閥桿", 12, 54, [0, 0, 10]), d.box("閥桿方頭", 8, 8, 9, [0, 0, 63.9])), d.cyl("球芯流道", 24, 80, [-40, 0, 0], Y90), d.cyl("閥桿螺孔", 3.8, 12, [0, 0, 61.5]), **P(YELLOW), motion=mo)
    d.cut("閥門把手", d.fuse("把手毛坯", d.cyl("把手轂", 26, 9, [0, 0, 64]), d.rbox("把手臂", 104, 18, 6, 8, [50, 0, 67])), d.box("把手方孔", 8.3, 8.3, 30, [0, 0, 60]), d.cyl("把手掛孔", 7, 30, [92, 0, 60]), d.text("把手字", "OPEN", 8, 2, [48, 0, 72.2]), **P(RED), motion=mo)
    d.lib("把手螺絲 M4", "button", [0, 0, 73.1], size="M4", L=10, motion=mo)


R(C, "球閥剖面模型", "閥體切開一角，轉動把手 90° 就能看到球芯流道與管路接通或截止。\n密封座以 TPU 列印；適合教學展示與低壓用水，勿用於高壓或瓦斯。", ballvalve)


def blower(d):
    r = lambda a: 36 + 26 * a / 360
    inner = [pol(r(a), a) for a in range(12, 361, 8)] + [(62, 0), (62, 70), (36, 70)]
    outer = [pol(r(a) + 3, a) for a in range(38, 361, 7)] + [(65, 0), (65, 70), (33, 70)]
    lug = [pol(r(a) + 7, a) for a in (62, 150, 240, 325)]
    h = 28
    d.cut("蝸殼", d.fuse("蝸殼毛坯", d.prof("蝸殼外形", outer, h), *[d.cyl(f"蝸殼耳 {i}", 11, h, [*c, 0]) for i, c in enumerate(lug)], *[d.cone(f"支腳 {i}", 15, 11, 38, [*c, -37.9]) for i, c in enumerate(lug)], d.tube("馬達套", 31, 24.8, 24, [0, 0, -23.9]), d.rbox("出口法蘭", 50, 5, h, .5, [49, 67.5, 0])), d.prof("蝸殼內形", inner, 60, [0, 0, 3]), d.cyl("馬達軸孔", 7.6, 40, [0, 0, -5]), *[d.cyl(f"馬達鎖孔 {s}", 2.8, 20, [s * 8.5, 0, -5]) for s in (1, -1)], d.cyl("馬達空間", 24.8, 60, [0, 0, -60]), *[d.cyl(f"蝸殼螺孔 {i}", 2.6, 14, [*c, h - 12]) for i, c in enumerate(lug)], **P(DARK))
    d.lib("370 馬達", "dcmotor", [0, 0, -.1], size="370")
    blade = [pol(9 + 22 * k / 10, -52 * (k / 10) ** 1.2) for k in range(11)]
    d.cut("後傾葉輪", d.fuse("葉輪毛坯", d.cyl("葉輪底盤", 63, 2.2, [0, 0, 5]), d.cone("葉輪轂", 20, 9, 16, [0, 0, 5]), d.polar("葉片 ×9", d.prof("葉片", ribbon(blade, 1.8), 18, [0, 0, 6]), 9)), d.cyl("葉輪軸孔", 2.05, 40), **P(ORANGE), motion=turn("z", 4))
    d.cut("進風蓋", d.fuse("進風蓋毛坯", d.prof("蓋外形", outer, 3, [0, 0, h + .1]), *[d.cyl(f"蓋耳 {i}", 11, 3, [*c, h + .1]) for i, c in enumerate(lug)], d.tube("進風口", 46, 38, 9, [0, 0, h + .1])), d.cut("進風格柵", d.cyl("進風圓", 38, 40, [0, 0, 20]), *[d.box(f"格柵條 {k}", 60, 2, 3, [0, 0, h], [0, 0, 60 * k]) for k in range(3)], d.tube("格柵環", 22, 18, 3, [0, 0, h])), *[d.cyl(f"蓋孔 {i}", 3.4, 20, [*c, 20]) for i, c in enumerate(lug)], color="#a9d5e5", material="petg")
    for i, c in enumerate(lug): d.lib(f"M3 螺絲 {i + 1}", "button", [*c, h + 3.1], size="M3", L=10)


R(C, "蝸殼離心風機", "九片後傾葉片把中央吸入的空氣甩進漸開蝸殼，再從切線出口送出。\n配 370 直流馬達，可做吸塵、吹灰或散熱；運轉前務必鎖好上蓋。", blower)


def rollerbrg(d):
    m = Mech(d, up=False, turns=3)
    h, n = 16, 7
    d.cut("外環", d.cyl("外環體", 78, h), d.cyl("外環滾道", 64.2, h, [0, 0, 2.6]), d.cyl("外環開口", 57, 40, [0, 0, -5]), d.polar("外環安裝孔", d.cyl("單外環孔", 3.3, 40, [35.7, 0, -5]), 6), **P(DARK))
    d.cut("外環壓蓋", d.tube("壓蓋環", 78, 57, 2.6, [0, 0, h + .1]), d.polar("壓蓋孔", d.cyl("單壓蓋孔", 3.3, 40, [35.7, 0, 0]), 6), **P(DARK))
    d.cut("內環", d.fuse("內環毛坯", d.cyl("內環滾道", 31.8, h + 2.6), d.cyl("內環擋邊", 38, 2.5)), d.cyl("軸孔", 20.1, 60, [0, 0, -5]), d.box("鍵槽", 6.1, 6, 60, [0, 9.8, -5]), d.cyl("內環記號", 4, 2, [13, 0, h + 1.4]), **P(ORANGE), motion=m.rot((0, 0), "q"))
    cage = [pol(24, 360 / n * i) for i in range(n)]
    d.fuse("保持架", d.cut("保持架柱", d.tube("保持架環", 54, 42, 9.5, [0, 0, 5]), *[d.cyl(f"保持架孔 {i}", 16.6, 40, [*c, 0]) for i, c in enumerate(cage)]), d.tube("保持架圈", 52, 44, 1.6, [0, 0, 14.3]), **P(TEAL), motion=m.rot((0, 0), "q/3"))
    for i, c in enumerate(cage):
        a = 360 / n * i
        m2 = Mech(d, up=False, turns=3)
        m2.pt("P", 0, 0)
        mo = m2._mv(c, f"24*cos(q/3+{round(a, 5)})", f"24*sin(q/3+{round(a, 5)})", "-q")
        d.cut(f"滾子 {i + 1}", d.cham(f"滾子倒角 {i + 1}", d.cyl(f"滾子體 {i + 1}", 15.8, 11, [*c, 3]), .6), d.cyl(f"滾子記號 {i + 1}", 2.6, 2, [c[0] + 6, c[1], 13.2]), **P(YELLOW), motion=mo)


R(C, "圓柱滾子軸承", "外環、內環、保持架與七顆滾子全部可列印，滾子上的記號看得出自轉方向。\n內孔 20 mm 附 6 mm 鍵槽；適合轉盤與慢速輕載，加少許潤滑脂更順。", rollerbrg)


def jawrig(d):
    z, mo = 44, turn("x", 1, (0, 0, 44))
    side = lambda s, x: [x if s > 0 else -x, 0, z]
    stands = []
    for s in (1, -1):
        x = 52 if s > 0 else -64
        stands += [d.prof(f"軸承座 {s}", [(-28, 5), (28, 5), (17, z), (-17, z)], 12, [x, 0, 0], [0, 90, 90]), d.cyl(f"軸承座頭 {s}", 34, 12, [x, 0, z], Y90)]
    d.cut("試驗台座", d.fuse("台座毛坯", d.rbox("台座板", 170, 70, 6, 10), *stands), *[d.cyl(f"軸承孔 {s}", 22.1, 7.2, [59 if s > 0 else -66.2 + 0, 0, z], Y90) for s in (1, -1)], d.cyl("貫通孔", 17, 200, [-100, 0, z], Y90), d.bolts4("台座孔", 5.2, 20, 150, 50, [0, 0, -5]), **P(DARK))
    for s, x in ((1, 59.1), (-1, -66.1)): d.lib(f"608 軸承 {s}", "bearing", [x, 0, z], Y90, size="608")
    for s, nm, col in ((1, "從動", TEAL), (-1, "主動", ORANGE)):
        d.lib(f"{nm}軸", "shaft", [4 if s > 0 else -90, 0, z], Y90, d=8, L=86 if s < 0 else 76, motion=mo)
        hub = d.fuse(f"{nm}轂毛坯", d.cyl(f"{nm}轂", 42, 22, [9 if s > 0 else -31, 0, z], Y90), d.cyl(f"{nm}轂頸", 26, 14, [30.9 if s > 0 else -44.9, 0, z], Y90), d.polar(f"{nm}爪", d.cut(f"{nm}單爪", d.pie(f"{nm}爪扇", 41, 16.1, 44, [-7 if s > 0 else -9.1, 0, z], [0, 90, 0 if s > 0 else 60]), d.cyl(f"{nm}爪內圓", 18, 40, [-20, 0, z], Y90)), 3, axis="x", cz=z))
        d.cut(f"{nm}聯軸轂", hub, d.cyl(f"{nm}軸孔", 8.05, 100, [-50, 0, z], Y90), d.cyl(f"{nm}止付螺孔", 3.3, 30, [38 if s > 0 else -38, 0, z]), **P(col), motion=mo)
        d.lib(f"{nm}止付螺絲", "setscrew", [38 if s > 0 else -38, 0, z + 12], size="M4", L=8, motion=mo)
    d.cut("TPU 梅花墊", d.fuse("梅花墊毛坯", d.cyl("梅花心", 17, 14, [-7, 0, z], Y90), d.polar("梅花瓣", d.pie("單花瓣", 40, 14, 15, [-7, 0, z], [0, 90, 44.5]), 6, axis="x", cz=z)), d.cyl("梅花孔", 9.5, 40, [-20, 0, z], Y90), color=RED, material="tpu", motion=mo)
    d.cut("手搖把", d.fuse("手搖把毛坯", d.box("手搖臂", 8, 14, 30, [-84, 0, z - 30]), d.cyl("手搖轂", 22, 8, [-88, 0, z], Y90), d.cyl("手搖圓", 14, 8, [-88, 0, z - 30], Y90)), d.cyl("手搖軸孔", 8.02, 40, [-100, 0, z], Y90), d.cyl("手把銷孔", 5.1, 40, [-100, 0, z - 30], Y90), **P(YELLOW), motion=mo)
    d.fuse("手搖握柄", d.cyl("握柄銷", 5, 12, [-90, 0, z - 30], Y90), d.cyl("握柄體", 13, 24, [-112.2, 0, z - 30], Y90), **P(RED), motion=mo)


R(C, "梅花聯軸器試驗台", "兩組三爪聯軸轂夾住紅色 TPU 梅花墊，可吸收震動與些微偏心。\n搖動把手看動力傳到對面；使用兩顆 608 軸承與 8 mm 光軸。", jawrig)


def tangent(a, b):
    """兩圓（x, y, 有號半徑；正=逆時針繞）之間皮帶直線段的兩端點"""
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy)
    k = (a[2] - b[2]) / L
    n = math.atan2(dy, dx) - math.pi / 2 + math.asin(k)
    u = (math.cos(n), math.sin(n))
    return (a[0] + a[2] * u[0], a[1] + a[2] * u[1]), (b[0] + b[2] * u[0], b[1] + b[2] * u[1])


def beltloop(cs, off):
    """依序繞過各輪的封閉皮帶；off 為相對節線往外的偏移"""
    q = [(x, y, r + off if r > 0 else r + off) for x, y, r in cs]
    seg = [tangent(q[i], q[(i + 1) % len(q)]) for i in range(len(q))]
    out = []
    for i, c in enumerate(q):
        p, n = seg[i - 1][1], seg[i][0]
        a, b = math.atan2(p[1] - c[1], p[0] - c[0]), math.atan2(n[1] - c[1], n[0] - c[0])
        sw = (b - a) % math.tau if c[2] > 0 else -((a - b) % math.tau)
        k = max(2, int(abs(sw) / .16))
        out += [(c[0] + abs(c[2]) * math.cos(a + sw * j / k), c[1] + abs(c[2]) * math.sin(a + sw * j / k)) for j in range(k + 1)]
    return out


def beltred(d):
    A, B, I = (0, 0), (74, 0), (30, 17)
    r1, r2, ri = 40 / math.tau, 120 / math.tau, 8
    cs = [(*A, r1), (*B, r2), (*I, -(ri + .9))]
    d.cut("減速台底板", d.fuse("底板毛坯", d.rbox("底板", 160, 92, 8, 10, [42, 0, 0]), d.cyl("軸承柱", 34, 16, [*B, 0]), d.cyl("張緊柱", 14, 20, [-8, 36, 0])), d.box("馬達滑窗", 26, 22.6, 40, [*A, -5]), d.lin("馬達長孔", d.box("單馬達長孔", 10, 3.5, 40, [-15.5, -15.5, -5]), (2, 31), (2, 31)), d.cyl("軸承孔上", 22.1, 7.1, [*B, 9]), d.cyl("軸承孔下", 22.1, 7.1, [*B, -.1]), d.cyl("軸承通孔", 18, 60, [*B, -5]), d.cyl("張緊螺孔", 4.2, 30, [-8, 36, 3]), d.cyl("彈簧柱孔", 3, 6, [-26, 14, 4]), *[d.cyl(f"固定孔 {x}{y}", 5.2, 30, [x, y, -5]) for x in (-30, 114) for y in (-38, 38)], **P(DARK))
    d.lib("NEMA 17 馬達", "nema", [*A, -.1], size="NEMA 17", L=40, sl=34)
    d.lib("20T 帶輪", "gt2", [*A, 17.2], z=20, w=6, bore=5, motion=turn("z", 3, (*A, 0)))
    big = d.lib("60T 齒圈", "gt2", [*B, 17.2], z=60, w=6, bore=8)
    d.fuse("60T 大帶輪", big, d.tube("大帶輪墊", 12, 8, 1.2, [*B, 16.1]), color=ORANGE, material="pla", motion=turn("z", 1, (*B, 0)))
    for i, z in enumerate((0, 9)): d.lib(f"608 軸承 {i + 1}", "bearing", [*B, z], size="608")
    d.lib("輸出軸 8 mm", "shaft", [*B, -4], d=8, L=62, motion=turn("z", 1, (*B, 0)))
    return cs, A, B, I, ri


def beltred2(d):
    cs, A, B, I, ri = beltred(d)
    zb = 25.7
    d.cut("GT2 皮帶", d.prof("皮帶外緣", beltloop(cs, .75), 6, [0, 0, zb]), d.prof("皮帶內緣", beltloop(cs, -.1), 20, [0, 0, 20]), color="#23272e", material="tpu", make="buy"); d.last(make="print")
    P0 = (-8, 36)
    m = Mech(d, up=False)
    m.bar("張緊臂", P0, I, 14, 4, 20.2, TEAL, hole=(4.3, 3.2), add=[d.cyl("惰輪凸台", 8, 5.2, [*I, 20.2]), d.box("彈簧耳", 8, 14, 4, [-14, 30, 20.2], [0, 0, 45])])
    d.cut("張緊惰輪", d.fuse("惰輪毛坯", d.cyl("惰輪體", 2 * ri, 7.4, [*I, 25.5]), d.cyl("惰輪上緣", 20, 1.4, [*I, 32.8])), d.cyl("惰輪孔", 3.3, 40, [*I, 0]), **P(YELLOW), motion=turn("z", -2, (*I, 0)))
    d.lib("惰輪螺絲 M3", "button", [*I, 34.3], size="M3", L=16)
    d.lib("張緊臂螺絲 M4", "button", [*P0, 24.3], size="M4", L=16)
    d.cut("輸出盤", d.fuse("輸出盤毛坯", d.cyl("輸出盤體", 58, 6, [*B, 47.3]), d.cyl("輸出盤轂", 22, 14, [*B, 33.4])), d.cyl("輸出盤軸孔", 8.05, 60, [*B, 0]), d.polar("輸出盤孔", d.cyl("單輸出盤孔", 4.3, 40, [B[0] + 21, B[1], 30]), 6, cx=B[0], cy=B[1]), d.cyl("輸出盤止付孔", 3.3, 30, [*B, 40], X90), **P(ORANGE), motion=turn("z", 1, (*B, 0)))


R(C, "GT2 皮帶 3:1 減速台", "20 齒帶動 60 齒，扭力放大 3 倍；張緊臂從背面壓住皮帶消除鬆弛。\n馬達孔為長槽可調中心距，輸出軸由兩顆 608 軸承支撐。", beltred2)


def qrclamp(d):
    D0 = 32
    mo = swing("y", 150, (46, 0, 34))
    base = d.fuse("夾座毛坯", d.rbox("座板", 104, 56, 8, 8, [6, 0, 0]), d.cyl("管套", 50, 30, [0, 15, 34], X90), d.box("管套座", 40, 30, 20, [0, 0, 7.9]), d.box("夾耳", 34, 30, 24, [32, 0, 22]))
    d.cut("快拆管夾座", base, d.cyl("管孔", f"管徑 + 2*間隙", 80, [0, 40, 34], X90), d.box("夾縫", 60, 40, 2.4, [38, 0, 32.8]), d.cyl("拉桿孔", 6.6, 60, [38, 0, 10]), d.box("螺母滑槽", 11, 40, 6, [38, 0, 21.9]), d.bolts4("座板孔", 5.5, 20, 88, 42, [6, 0, -5]), d.lin("管套止滑", d.cyl("單止滑槽", 1.6, 80, [0, 40, 34 - 16.2], X90), (1, 0)), **P(ORANGE))
    d.lib("M6 拉桿螺絲", "stud", [38, 0, 21], size="M6", L=42)
    d.lib("M6 方螺帽", "sqnut", [38, 0, 22.2], size="M6")
    c = (38, 60)
    mo = swing("y", 105, (38, 0, 54))
    cam = d.fuse("凸輪毛坯", *[d.cyl(f"凸輪 {s}", 15, 9, [36.6, s * 8.6 + 4.5, 54], X90) for s in (1, -1)], *[d.prof(f"撥柄側 {s}", [(38, 47), (38, 61.4), (0, 72), (-22, 74), (-22, 67), (4, 63), (28, 50)], 9, [0, s * 8.6 + 4.5, 0], X90) for s in (1, -1)], d.box("撥柄橋", 30, 26.2, 7, [-8, 0, 67]))
    d.cut("凸輪撥柄", cam, d.cyl("凸輪軸孔", 8.2, 60, [38, 30, 54], X90), **P(RED), motion=mo)
    d.cut("橫銷螺母", d.cyl("橫銷", 8, 26, [38, 13, 54], X90), d.cyl("橫銷螺孔", 5.9, 30, [38, 0, 40]), **P(GREY))
    d.cyl("示意管件", "管徑", 110, [0, 55, 34], X90, color=GREY, material="aluminum", make="buy"); d.last(make="print")


R(C, "快拆凸輪管夾座", "扳下紅色偏心撥柄就鎖緊圓管，往上一撥立即鬆開，不用工具。\n以 M6 拉桿調整鬆緊；改「管徑」就能配合三腳架、車架或水管。", qrclamp, dict(管徑=32, 間隙=.2))


def clutch(d):
    m = Mech(d, up=False, turns=6)
    m.let("e", "1.7*max(0,min(1,(t-0.6)/1.2))*max(0,min(1,(5.4-t)/1.2))")
    m.let("w", "360*(1-cos(180*max(0,min(1,(t-1.6)/3.2))))")
    d.cut("離合鼓", d.fuse("鼓毛坯", d.cyl("鼓體", 92, 24), d.cyl("鼓轂", 28, 16, [0, 0, -15.9]), d.polar("鼓散熱肋", d.box("單散熱肋", 5, 2.4, 24, [47, 0, 0]), 24)), d.cyl("鼓內腔", 84, 40, [0, 0, 4]), d.cyl("鼓軸孔", 22.1, 7.2, [0, 0, -16]), d.cyl("鼓通孔", 12, 60, [0, 0, -20]), d.polar("鼓窗", d.cyl("單鼓窗", 14, 20, [28, 0, -5]), 6), **P(TEAL), motion=m._mv((0, 0), "0", "0", "w"))
    hub = d.fuse("驅動轂毛坯", d.cyl("驅動轂", 26, 15, [0, 0, 5]), d.cyl("驅動底盤", 40, 3, [0, 0, 4.6]), d.polar("導臂", d.box("單導臂", 21, 9, 15, [18, 0, 5]), 3), d.cyl("驅動軸", 10, 34, [0, 0, 8]))
    mo = turn("z", 1)
    d.cut("驅動轂", hub, d.cyl("驅動軸孔", 5.1, 90, [0, 0, -30]), **P(ORANGE), motion=mo)
    for i in range(3):
        a = 120 * i
        c, s = (round(f(math.radians(a)), 6) for f in (math.cos, math.sin))
        shoe = d.cut(f"離心塊 {i + 1}", d.pie(f"離心塊扇 {i + 1}", 80, 13, 106, [0, 0, 7.8], [0, 0, a - 53]), d.cyl(f"離心塊內圓 {i + 1}", 43, 40), d.box(f"離心塊導槽 {i + 1}", 22, 9.5, 40, [*pol(21, a), 0], [0, 0, a]), d.cut(f"彈簧環溝 {i + 1}", d.cyl(f"溝外 {i + 1}", 90, 3, [0, 0, 12.8]), d.cyl(f"溝內 {i + 1}", 72, 9, [0, 0, 10])), **P(RED), motion=m._mv((0, 0), f"e*cos(q+{a})", f"e*sin(q+{a})", "q"))
    d.lib("608 軸承", "bearing", [0, 0, -15.95], size="608")
    d.cut("固定環", d.tube("固定環體", 24, 10.2, 7, [0, 0, 23.4]), d.cyl("固定環螺孔", 3.2, 30, [0, 0, 27], X90), **P(DARK), motion=mo)


R(C, "離心式離合器", "轉速升高時，三塊離心塊沿導臂外甩並貼上鼓面；轉速下降就收回分離。\n鼓面與離心塊各留間隙；溝槽套上 70 mm 級 O 環當回復彈簧。", clutch)
