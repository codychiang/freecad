from . import *

C = "可動玩具"


def pol(r, a): return (round(r * math.cos(math.radians(a)), 4), round(r * math.sin(math.radians(a)), 4))
def rd(p): return [round(c, 4) for c in p]


def walker(d):
    """Theo Jansen 腿，尺寸比例取原作 0.9 倍"""
    k = .9
    a_, l_, r = 38 * k, 7.8 * k, 15 * k
    b, c, D, e, f, g, h, i, j, kk = (x * k for x in (41.5, 39.3, 40.1, 55.8, 39.4, 36.7, 65.7, 49, 50, 61.9))
    T, w0 = 3.4, 24
    pin, hole = 4, "4 + 2*間隙"
    body = d.fuse("機身毛坯", *[d.box(f"側板 {s}", 104, 4, 22, [0, s * 20, -l_ - 9]) for s in (1, -1)], *[d.box(f"橫樑 {x}", 8, 40, 14, [x * 47, 0, -l_ - 9]) for x in (1, -1)], *[d.cyl(f"樞軸 {x}{s}", pin, 28, [x * a_, s * 46 if s > 0 else -18, -l_], X90) for x in (1, -1) for s in (1, -1)])
    d.cut("機身", d.fuse("機身加軸套", body, *[d.cyl(f"曲軸套 {s}", 13, 4, [0, s * 20 + 2, 0], X90) for s in (1, -1)]), d.cyl("曲軸孔", "6 + 2*間隙", 80, [0, 40, 0], X90), **P(DARK))
    d.fuse("風輪與曲軸", d.cyl("曲軸", 6, 45.4, [0, 22.7, 0], X90), d.polar("風葉", d.box("單風葉", 36, 30, 2.4, [23, 0, -1.2]), 6, axis="y"), d.cyl("風輪轂", 14, 30, [0, 15, 0], X90), **P(ORANGE), motion=turn("y", -1))
    for sd, ph0 in ((1, 0), (-1, 180)):
        W = lambda n: (w0 - 1 + n * T) if sd > 0 else -(w0 - 1 + n * T + T - .3)
        m0 = Mech(d)
        m0.crank("A", (0, 0), r, ph0)
        ax, ay = rd(m0.at("A"))
        q = d.fuse(f"曲柄 {sd}", d.box(f"曲柄臂 {sd}", r, 9, T - .3, [ax / 2, ay / 2, W(0)], [0, 0, ph0]), d.cyl(f"曲柄根 {sd}", 11, T - .3, [0, 0, W(0)]), d.cyl(f"曲柄端 {sd}", 9, T - .3, [ax, ay, W(0)]), d.cyl(f"曲柄銷 {sd}", pin, 5 * T + 1, [ax, ay, W(0) if sd > 0 else W(5) - 1 + .3]))
        m0.fin(RED, m0.turn())
        for lr in (-1, 1):
            m = Mech(d)
            t = -lr
            m.crank("A", (0, 0), r, ph0)
            m.pt("O", lr * a_, -l_)
            m.dyad("B", "A", j, "O", b, -t)
            m.dyad("C", "A", kk, "O", c, t)
            m.dyad("D", "B", e, "O", D, -t)
            m.dyad("E", "D", f, "C", g, -t)
            m.dyad("F", "E", h, "C", i, -t)
            n = f"{'右' if lr > 0 else '左'}{'前' if sd > 0 else '後'}"
            H = T - .3
            def tri(nm, p, col, foot=False):
                P3 = [m.at(x) for x in p]
                holes = [d.cyl(f"{n}{nm}孔 {x}", hole, 40, [*rd(m.at(x)), W(1) - 15]) for x in (p[:2] if foot else p)]
                frame = [d.box(f"{n}{nm}邊 {i_}", round(math.dist(P3[i_], P3[(i_ + 1) % 3]), 4), 6, H, [*rd(((P3[i_][0] + P3[(i_ + 1) % 3][0]) / 2, (P3[i_][1] + P3[(i_ + 1) % 3][1]) / 2)), W(1)], [0, 0, round(math.degrees(math.atan2(P3[(i_ + 1) % 3][1] - P3[i_][1], P3[(i_ + 1) % 3][0] - P3[i_][0])), 4)]) for i_ in range(3)]
                d.cut(f"{n}{nm}", d.fuse(f"{n}{nm}毛坯", *frame, *[d.cyl(f"{n}{nm}節 {x}", 12 if x == "F" else 9, H, [*rd(m.at(x)), W(1)]) for x in p]), *holes)
                m.fin(col, m.mv(p[0], p[1]))
            tri("上三角", ("O", "B", "D"), TEAL)
            tri("腳", ("E", "C", "F"), YELLOW, True)
            m.bar(f"{n}桿 c", "O", "C", 8, H, W(2), BLUE, hole=hole)
            m.bar(f"{n}桿 f", "D", "E", 8, H, W(2), BLUE, hole=hole)
            top, low = (2, 3) if lr < 0 else (4, 5)
            m.bar(f"{n}桿 j", "A", "B", 8, H, W(top), WHITE, hole=hole)
            m.bar(f"{n}桿 k", "A", "C", 8, H, W(low), WHITE, hole=hole)
            for x, hi in (("B", top), ("C", low), ("D", 2), ("E", 2)):
                z0, z1 = (W(1) - .3, W(hi) + H + 1.2) if sd > 0 else (W(hi) - 1.2, W(1) + H + .3)
                m.pin(f"{n}銷 {x}", x, pin, round(z0, 3), round(z1, 3))


R(C, "風力步行獸", "仿 Theo Jansen 海灘獸：四條腿各 11 根桿件長度的比例，讓腳尖走出平底軌跡。\n吹動或手轉中央風輪即可邁步；插銷裝好後端面點膠固定。", walker, dict(間隙=.2))


def loco(d):
    m = Mech(d)
    zc, R1, p, sp = 15, 15, 8, 36
    X = [-sp, 0, sp]
    boiler = [d.cyl("鍋爐", 34, 112, [-34, 0, 47], Y90), d.cyl("煙箱", 38, 24, [54, 0, 47], Y90), d.cyl("煙囪", 13, 26, [66, 0, 62]), d.cone("煙囪口", 13, 20, 8, [66, 0, 87.9]), d.cyl("汽包", 18, 14, [22, 0, 60]), d.ball("汽包頂", 18, [22, 0, 74]), d.cyl("沙箱", 14, 10, [-8, 0, 60]), d.cyl("車燈", 11, 8, [76, 0, 60], Y90), d.box("燈座", 6, 6, 12, [75, 0, 50])]
    cab = d.cut("駕駛室", d.box("駕駛室外", 38, 52, 44.4, [-52, 0, 38.6]), d.box("駕駛室內", 34, 44, 34, [-54, 0, 44]), d.box("側窗", 18, 70, 18, [-52, 0, 58]), d.box("前窗", 60, 34, 10, [-40, 0, 68]))
    frame = d.fuse("車架毛坯", d.box("車架", 170, 26, 12, [4, 0, 17]), d.box("踏板", 130, 48, 3, [6, 0, 38.6]), *boiler, cab, d.box("屋頂", 48, 60, 4, [-52, 0, 82.9]), *[d.box(f"汽缸座 {s}", 30, 13, 18, [72, s * 24.4, 18]) for s in (1, -1)], *[d.cyl(f"汽缸 {s}", 16, 34, [55, s * 32, 24], Y90) for s in (1, -1)], d.prof("排障器", [(86, -22), (104, 0), (86, 22)], 12, [0, 0, 8]), d.box("拖鉤座", 14, 12, 8, [-86, 0, 19]))
    d.cut("車身", frame, d.lin("輪軸孔", d.cyl("單輪軸孔", "6 + 2*間隙", 80, [-sp, 40, zc + 6.5 - .5], X90), (3, sp)), *[d.cyl(f"活塞孔 {s}", 5.6, 38, [48, s * 32, 24], Y90) for s in (1, -1)], **P(BLUE))
    zw = zc + 6
    m = Mech(d)
    for i, x in enumerate(X):
        for s in (1, -1):
            ph = 0 if s > 0 else 90
            px, pz = pol(p, ph)
            y = lambda w, t: -s * w - (0 if s > 0 else -0)  # 以外側為正
            Y0 = -s * 15.4 if s > 0 else 15.4 + 6
            wheel = d.fuse(f"輪體 {i}{s}", d.tube(f"輪緣 {i}{s}", 2 * R1 + 4, 24, 6, [x, Y0, zw], X90), d.polar(f"輪輻 {i}{s}", d.box(f"單輻 {i}{s}", 13, 5, 3.4, [x + 7, Y0 - 3, zw - 1.7]), 8, axis="y", cx=x, cz=zw), d.cyl(f"輪心 {i}{s}", 12, 6, [x, Y0, zw], X90), d.cyl(f"銷座 {i}{s}", 9.4, 6, [x + px, Y0, zw + pz], X90), d.cyl(f"曲柄銷 {i}{s}", 4, 4.6 if i != 1 else 10.6, [x + px, (-s * 21.2) if s > 0 else (25.8 if i != 1 else 31.8), zw + pz], X90))
            if s > 0: None
            if s > 0:
                front = d.fuse(f"動輪 {i + 1}（含軸）", wheel, d.cyl(f"軸 {i}", 6, 37, [x, 21.4, zw], X90), **P(RED), motion=turn("y", 1, (x, 0, zw)))
            else:
                d.cut(f"動輪 {i + 1} 左", wheel, d.cyl(f"軸孔 {i}", 6.05, 6.1, [x, 21.5, zw], X90), **P(RED), motion=turn("y", 1, (x, 0, zw)))
    for s, nm in ((1, "右"), (-1, "左")):
        q = Mech(d)
        ph = 0 if s > 0 else 90
        q.crank("A", (0, zw), p, ph, -1)
        q.pt("L", f"Ax-{sp}", "Ay"); q.pt("N", f"Ax+{sp}", "Ay")
        zz = (21.8, 26) if s > 0 else (-25.2, -30.2)
        q.bar(f"{nm}連動桿", "L", "N", 8, 3.4, zz[0], GREY, hole="4 + 2*間隙", motion=q.mv("A"), sub=[d.cyl(f"{nm}中孔", "4 + 2*間隙", 60, [*rd(q.at("A")), -30])])
        q.sl("S", "A", 40, y=24, side=1)
        q.bar(f"{nm}主連桿", "A", "S", 7, 3.4, zz[1], YELLOW, hole="4 + 2*間隙")
        x = q.at("S")[0]
        ys = -s * 32
        d.fuse(f"{nm}活塞桿", d.cyl(f"{nm}桿身", 5, 25, [x + 5, ys, 24], Y90), d.cyl(f"{nm}十字頭銷", 4, 9, [x, ys + 4.5 + s * 1.6, 24], X90), d.box(f"{nm}十字頭", 9, 2.4, 9, [x + 1, -s * 31.6, 19.5]), **P(WHITE), motion=q.mv("S"))
    d.cut("展示軌道", d.fuse("軌道毛坯", *[d.box(f"鋼軌 {s}", 230, 4, 6, [4, s * 18.4, -2.6]) for s in (1, -1)], d.lin("枕木", d.box("單枕木", 12, 66, 5, [-104, 0, -7]), (8, 31))), *[d.cyl(f"讓輪 {x}", 2 * R1 + 5, 80, [x, 40, zw], X90) for x in X], **P(BROWN))


R(C, "蒸汽火車頭", "三軸連動：活塞桿、主連桿與連動桿都會跟著輪子動，左右相差 90°。\n放在軌道座上展示；左輪最後壓上車軸。", loco, dict(間隙=.2))


def excavator(d, pip=False):
    m = Mech(d)
    m.pt("O", 22, 60)
    m.let("ba", "38+14*sin(q)"); m.let("sa", "-62-26*sin(q+70)"); m.let("ka", "-100-42*sin(q+130)")
    m.on("J", "O", 78, "ba", 0)
    m.on("K", "J", 58, "sa", 0)
    m.on("H", "O", 40, "ba", 17)
    m.pt("G", 34, 44)
    m.on("U", "O", 58, "ba", 14); m.on("V", "J", 16, "sa", 180)
    crawler = []
    for s in (1, -1):
        crawler.append(d.fuse(f"履帶 {s}", d.box(f"履帶身 {s}", 90, 18, 24, [0, s * 29, 0]), *[d.cyl(f"履帶端 {x}{s}", 24, 18, [x * 45, s * 29 + 9, 12], X90) for x in (1, -1)], *[d.lin(f"履齒 {k}{s}", d.box(f"單履齒 {k}{s}", 4, 20, 2, [-42, s * 29, z]), (9, 10.5)) for k, z in ((0, -1), (1, 23))], *[d.cyl(f"支重輪 {x}{s}", 15, 20.6, [x * 24, s * 29 + 10.3, 12], X90) for x in (-1, 0, 1)]))
    if pip:
        d.fuse("履帶底盤", *crawler, d.box("底盤", 60, 50, 12, [0, 0, 8]), d.cyl("迴轉座", 44, 6, [0, 0, 19.9]),
               d.cyl("迴轉頸", 10, 6.2, [0, 0, 25.8]), d.cyl("迴轉防脫盤", 16, 3.1, [0, 0, 31.9]), **P(DARK))
    else:
        d.fuse("履帶底盤", *crawler, d.box("底盤", 60, 50, 12, [0, 0, 8]), d.cyl("迴轉座", 44, 6, [0, 0, 19.9]),
               d.cyl("迴轉軸", 11.6, 9, [0, 0, 25.8]), **P(DARK))
    cabin = d.cut("駕駛艙", d.fil("駕駛艙圓角", d.box("駕駛艙毛坯", 40, 24, 44, [8, 22, 36.9]), 4), d.box("前窗", 20, 18, 24, [24, 22, 52]), d.box("側窗", 24, 20, 20, [6, 34, 54]))
    body_parts = [d.rbox("平台", 88, 68, 9, 8, [-8, 0, 28]), d.rbox("引擎室", 34, 66, 28, 6, [-34, 0, 36.9]), cabin,
                  d.box("臂座 1", 28, 4, 34, [26, 9.2, 32]), d.box("臂座 2", 28, 4, 34, [26, -9.2, 32]),
                  d.cyl("排氣管", 6, 14, [-36, -18, 64.8]), d.box("配重", 10, 60, 18, [-53, 0, 32])]
    if pip:
        body_parts.append(d.cyl("臂座銷 O", 5, 22.4, m.W(*rd(m.at("O")), -11.2), X90))
        d.cut("上部車體", d.fuse("車體毛坯", *body_parts),
              d.cyl("迴轉頸孔", "10 + 2*間隙", 5.5, [0, 0, 26]), d.cyl("迴轉防脫腔", "16 + 2*間隙", 4.0, [0, 0, 31.5]), **P(YELLOW))
    else:
        d.cut("上部車體", d.fuse("車體毛坯", *body_parts),
              d.cyl("迴轉孔", 12.2, 20, [0, 0, 20]), *[d.cyl(f"臂座孔 {n}", 5.05, 80, m.W(*rd(m.at(n)), -40), X90) for n in "OG"], **P(YELLOW))
        d.lin("臂座銷", d.cyl("臂座銷單", 5, 23, m.W(*rd(m.at("O")), -11.5), X90), (1, 0), **P(GREY)); d.cyl("油缸座銷", 5, 23, m.W(*rd(m.at("G")), -11.5), X90, **P(GREY))
    hs = "5 + 2*間隙"
    O, J, H, U, V, K = (rd(m.at(x)) for x in "OJHUVK")
    boom = d.prof("動臂形", [O, H, U, J], 9, [0, 0, -4.5])
    if pip:
        d.cut("動臂", d.fuse("動臂毛坯", boom, *[d.cyl(f"動臂節 {n}", dd, 9, [*p, -4.5]) for n, p, dd in (("O", O, 15), ("H", H, 11), ("U", U, 11), ("J", J, 13))],
                             d.box("動臂筋", 78, 10, 9, [*rd(((O[0] + J[0]) / 2, (O[1] + J[1]) / 2)), -4.5], [0, 0, m.env["ba"]])),
              d.cyl("動臂孔 O", hs, 40, [*O, -20]), d.cyl("動臂孔 J", hs, 40, [*J, -20]),
              d.cyl("減重孔", 9, 40, [*rd(((H[0] * 1.1 + J[0]) / 2.1, (H[1] * 1.1 + J[1]) / 2.1)), -20]))
    else:
        d.cut("動臂", d.fuse("動臂毛坯", boom, *[d.cyl(f"動臂節 {n}", dd, 9, [*p, -4.5]) for n, p, dd in (("O", O, 15), ("H", H, 11), ("U", U, 11), ("J", J, 13))],
                             d.box("動臂筋", 78, 10, 9, [*rd(((O[0] + J[0]) / 2, (O[1] + J[1]) / 2)), -4.5], [0, 0, m.env["ba"]])),
              *[d.cyl(f"動臂孔 {n}", hs if n == "O" else 5.05, 40, [*p, -20]) for n, p in (("O", O), ("H", H), ("U", U), ("J", J))],
              d.cyl("減重孔", 9, 40, [*rd(((H[0] * 1.1 + J[0]) / 2.1, (H[1] * 1.1 + J[1]) / 2.1)), -20]))
    m.fin(ORANGE, m.rot("O", "ba"))
    if pip:
        ang_s = round(m.ang("V", "K"), 4)
        L_s = round(math.dist(V, K), 4)
        mid_s = [round((V[0] + K[0]) / 2, 4), round((V[1] + K[1]) / 2, 4)]
        cheeks = [d.fuse(f"斗桿片 {sg}", d.box(f"斗桿身 {sg}", L_s, 12, 4.4, [*mid_s, z], [0, 0, ang_s]),
                         d.cyl(f"斗桿端 V{sg}", 12, 4.4, [*V, z]), d.cyl(f"斗桿端 K{sg}", 12, 4.4, [*K, z]))
                  for sg, z in ((1, 4.9), (-1, -9.3))]
        d.fuse("斗桿", *cheeks, d.cyl("關節銷 J", 5, 18.6, [*J, -9.3]), d.cyl("關節銷 K", 5, 18.6, [*K, -9.3]))
        m.fin(ORANGE, m.mv("J", "K"))
    else:
        for x, l in (("J", 26), ("H", 23), ("U", 23)): m.pin(f"銷 {x}", x, 5, -l / 2, l / 2, GREY)
        for sg, z in ((1, 4.9), (-1, -9.3)):
            m.bar(f"斗桿片 {sg}", "V", "K", 12, 4.4, z, ORANGE, hole=(5.05, 5.05), sub=[d.cyl(f"斗桿孔 {sg}", hs, 60, [*J, -30])], motion=m.mv("J", "K"))
        m.pin("銷 V", "V", 5, -9.3, 9.3, GREY); m.pin("銷 K", "K", 5, -9.3, 9.3, GREY)
    ka = m.env["ka"]
    loc = lambda u, v: rd((K[0] + u * math.cos(math.radians(ka)) - v * math.sin(math.radians(ka)), K[1] + u * math.sin(math.radians(ka)) + v * math.cos(math.radians(ka))))
    shell = [loc(*q) for q in ((-4, -6), (6, -8), (26, -4), (36, 10), (34, 26), (31, 26), (32, 11), (24, 0), (6, -3), (-2, 24), (-6, 24))]
    side = [loc(*q) for q in ((-4, -6), (6, -8), (26, -4), (36, 10), (34, 24), (-5, 22))]
    d.cut("鏟斗外殼", d.fuse("鏟斗毛坯", d.prof("斗殼", shell, 40, [0, 0, -20]), *[d.prof(f"斗側板 {z}", side, 2.4, [0, 0, z]) for z in (-20, 17.6)],
                            *[d.prof(f"斗齒 {z}", [loc(30.5, 25), loc(35, 25), loc(35, 34)], 5, [0, 0, z]) for z in (-19, -8, 3, 14)]),
          d.cyl("斗耳空", 26, 19.4, [*K, -9.7]))
    d.cut("鏟斗", d.fuse("鏟斗組", d.last(), d.box("斗耳", 15, 9, 8.6, [*loc(5, -4.2), -4.3], [0, 0, ka]), d.cyl("斗耳圓", 13, 8.6, [*K, -4.3])),
          d.cyl("斗銷孔", hs, 60, [*K, -30]))
    m.fin(GREY, m._mv(K, "Kx", "Ky", "ka"))


R(C, "挖土機", "【拆件列印・手動組裝】動臂、斗桿與鏟斗依序協調動作，上部車體可手動迴轉。\n各關節用 5 mm 插銷，履帶底盤一體列印。", excavator, dict(間隙=.2))


def bird(d):
    m = Mech(d)
    m.crank("L", (-16, 0), 9, 180, 1); m.crank("N", (16, 0), 9, 0, -1)
    m.pt("P", -10, 62); m.pt("Q", 10, 62)
    m.dyad("U", "L", 55, "P", 20, 1); m.dyad("V", "N", 55, "Q", 20, -1)
    d.cut("展示架", d.fuse("展示架毛坯", d.box("背板", 74, 100, 5, [0, 24, 0]), d.box("底座", 120, 8, 70, [0, -28, -24]), *[d.cyl(f"齒輪軸 {s}", 8, 11.4, [s * 16, 0, 0]) for s in (1, -1)], *[d.cyl(f"翅軸 {n}", 6, 24, [*m.at(n), 0]) for n in "PQ"], *[d.cyl(f"翅墊 {n}", 12, 16, [*m.at(n), 0]) for n in "PQ"]), d.box("鏤空", 30, 24, 20, [0, 34, -5]))
    m.fin(DARK)
    for s, n, k in ((-1, "L", 1), (1, "N", -1)):
        c = (s * 16, 0)
        g = d.lib(f"齒輪 {n}齒", "spur", [*c, 5.6], [0, 0, 0 if s < 0 else 180 - 180 / 16], m=2, z=16, h=6, bore="8 + 2*間隙", back=.2)
        x, y = rd(m.at(n))
        d.fuse(f"曲柄齒輪 {n}", g, d.cyl(f"曲柄銷 {n}", 5, 11, [x, y, 11.5]), *([]))
        m.fin(YELLOW, m.turn(c, k))
        w, o, u = (("左翅", "P", "U") if s < 0 else ("右翅", "Q", "V"))
        ang = "wl" if s < 0 else "wr"
        m.let(ang, f"atan2({u}y-{o}y,{u}x-{o}x)")
        O, U = rd(m.at(o)), rd(m.at(u))
        t = m.env[ang]
        loc = lambda a, b: rd((O[0] + a * math.cos(math.radians(t)) - s * b * math.sin(math.radians(t)), O[1] + a * math.sin(math.radians(t)) + s * b * math.cos(math.radians(t))))
        feathers = [loc(0, -6), loc(26, -7), loc(52, -3), loc(76, 5), loc(98, 17), loc(82, 17), loc(80, 22), loc(62, 16), loc(58, 21), loc(40, 13), loc(34, 17), loc(18, 8), loc(0, 6)]
        d.cut(w, d.fuse(w + "毛坯", d.prof(w + "形", feathers if s > 0 else feathers[::-1], 4, [0, 0, 16.4]), d.cyl(w + "根", 14, 4, [*O, 16.4]), d.cyl(w + "節", 11, 4, [*U, 16.4])), d.cyl(w + "軸孔", "6 + 2*間隙", 40, [*O, 0]), d.cyl(w + "節孔", 5.05, 40, [*U, 0]))
        m.fin(WHITE, m.rot(o, ang))
        m.pin(w + "銷", u, 5, 11.8, 20.4)
        m.bar(f"{w}連桿", n, u, 9, 3.8, 12, ORANGE, hole="5 + 2*間隙")
    d.cut("海鷗身體", d.fuse("身體毛坯", d.prof("身形", [(0, 88), (7, 84), (9, 76), (15, 62), (12, 44), (5, 34), (0, 22), (-5, 34), (-12, 44), (-15, 62), (-9, 76), (-7, 84)], 4, [0, 0, 21]), d.prof("嘴", [(-3, 80), (0, 72), (3, 80)], 3, [0, 0, 24.9])), *[d.cyl(f"身孔 {n}", 6.05, 40, [*m.at(n), 0]) for n in "PQ"], *[d.cyl(f"眼 {s}", 2.6, 3, [s * 3.6, 83, 23.8]) for s in (1, -1)])
    m.fin(BLUE)


R(C, "拍翅海鷗", "一對齒輪反向轉動，兩支連桿讓左右翅膀完全對稱地拍動。\n撥動任一齒輪就會飛；身體直接壓在翅膀軸上固定。", bird, dict(間隙=.2))


NOTCH = [[], [(-2, 0, -1), (-2, 0, 0), (-1, 0, -1), (-1, 0, 0), (-1, 1, 0), (0, 0, 0), (0, 1, 0), (1, 0, -1), (1, 0, 0)], [(-1, -2, -1), (-1, -1, -2), (-1, -1, -1), (-1, 0, -2), (-1, 0, -1), (-1, 1, -1), (0, -2, -1), (0, -1, -1), (0, 0, -1), (0, 1, -1)], [(-1, -2, 0), (-1, -1, 0), (0, -2, 0), (0, -1, 0)], [(-2, -1, -1), (-2, -1, 0), (-1, -1, -1), (-1, -1, 0), (-1, -1, 1), (-1, 0, 0), (-1, 0, 1)], [(0, -1, -2), (0, -1, -1), (0, -1, 0), (0, -1, 1), (0, 0, -2), (0, 0, -1), (0, 0, 0), (0, 0, 1), (1, -1, -1), (1, -1, 0)]]


def burr(d):
    """缺口表由搜尋程式算出：實心無空洞，第一步只有鑰匙木能抽"""
    u = "單位"
    for i, cells in enumerate(NOTCH):
        ax, off = i // 2, i % 2
        c = [0, 0, 0]
        c[(ax + 1) % 3] = 1 if off else -1
        size = [2, 2, 2]
        size[ax] = 6
        bx = lambda n, s, p, g: d.box(n, *[f"{q}*{u} {'+' if g > 0 else '-'} {abs(g)}*間隙" for q in s], [f"{p[0]}*{u}", f"{p[1]}*{u}", f"{p[2] - s[2] / 2}*{u} - {g / 2}*間隙"])
        rod = d.cham(f"木條倒角 {i + 1}", bx(f"木條 {i + 1}", size, c, -1), .8, "all")
        name, col = f"{'鑰匙木' if i == 0 else f'構件 {i + 1}'}", (RED, WOOD, YELLOW, TEAL, BLUE, PURPLE)[i]
        if cells: d.cut(name, rod, *[bx(f"缺口 {i + 1}-{k + 1}", (1, 1, 1), [q + .5 for q in cell], 1) for k, cell in enumerate(cells)], **P(col))
        else: d.last(name=name, **P(col), motion=slide("x", f"6.5*{u}"))


R(C, "六柱魯班鎖", "六根構件互相卡死、內部完全實心，只有紅色鑰匙木能先抽出來。\n拆解順序：1 → 6 → 4 → 3 → 2 → 5；裝回去請反向操作。", burr, dict(單位=10, 間隙=.25))


def marble(d):
    n, W, g = 6, 150, 24
    H = 22 + n * g
    m = Mech(d)
    drop = 9
    walls = d.fuse("塔架毛坯", d.box("背板", W + 20, 4, H + 20, [0, 13, 0]), d.box("底座", W + 20, 64, 5), *[d.box(f"側板 {s}", 4, 26, H + 20, [s * (W / 2 + 8), 2, 0]) for s in (1, -1)])
    ramps, pts = [], []
    ang = math.degrees(math.atan2(drop, W - 30))
    for i in range(n):
        s = 1 if i % 2 == 0 else -1
        z = H - i * g
        ramps.append(d.cut(f"坡道 {i + 1}", d.box(f"坡道體 {i + 1}", W - 14, 22, 10, [-s * 7 - 0, 0, z - 12], [0, s * ang, 0]), d.cyl(f"滾道 {i + 1}", 16.6, W + 20, [-W / 2 - 10 - s * 7 + 0, 0, z + 1.2 + s * math.tan(math.radians(ang)) * (W / 2 + 10)], [0, 90 + s * ang, 0])))
        pts += [(-s * (W / 2 - 12), z + 2 - .0), (s * (W / 2 - 14), z - drop)]
    tray = d.cut("集珠盤", d.box("集珠盤外", W + 20, 30, 16, [0, -17, 4.9]), d.box("集珠盤內", W + 12, 26, 20, [0, -16, 9]))
    d.fuse("彈珠塔", walls, *ramps, tray, d.box("塔頂", W + 20, 26, 4, [0, 2, H + 19.9]), **P(BLUE))
    d.lin("彈珠（16 mm）", d.ball("彈珠單", 15.6, [-60, -17, 17]), (6, 22), color=RED, material="pla")


R(C, "之字形彈珠塔", "彈珠沿六段斜坡一路滾到底部集珠盤，一體列印免組裝。\n適用 16 mm 彈珠；可多印幾座比賽誰先到。", marble)


def trebuchet(d):
    m = Mech(d)
    m.let("ar", "195-120*(1-cos(180*min(1,(q%360)/150)))/2+120*(1-cos(180*max(0,min(1,(q%360-190)/150))))/2")
    m.pt("O", 0, 92)
    m.on("C", "O", 32, "ar", 180)
    m.on("E", "O", 100, "ar", 0)
    side = lambda s: d.fuse(f"側架 {s}", *[d.box(f"斜撐 {s}{x}", 8, 98, 6, [x * 21, 47, s * 20 - 3], [0, 0, x * 24]) for x in (1, -1)], d.box(f"底樑 {s}", 180, 8, 8, [-14, 2, s * 20 - 4]), d.box(f"橫撐 {s}", 48, 6, 6, [0, 40, s * 20 - 3]), d.cyl(f"軸座 {s}", 16, 8, [0, 92, s * 20 - 4]))
    d.cut("投石機架", d.fuse("架毛坯", side(1), side(-1), *[d.box(f"連樑 {x}", 8, 6, 48, [x, 3, -24]) for x in (-100, -60, 60)], d.box("滑道", 60, 3, 22, [-74, 6.5, -11])), d.cyl("主軸孔", 6.05, 80, [0, 92, -40]))
    m.fin(WOOD)
    m.pin("主軸", "O", 6, -26, 26, motion=False)
    a = m.env["ar"]
    O, C_, E_ = (rd(m.at(x)) for x in "OCE")
    m.bar("投臂", "E", "C", 9, 8, -4, BROWN, hole=(3, "6 + 2*間隙"), ends=(12, 14), sub=[d.cyl("臂軸孔", "6 + 2*間隙", 40, [*O, -20])], add=[d.cyl("臂心", 16, 8, [*O, -4]), d.cyl("掛網鉤", 4, 12, [*rd(m.at("E")), -6])], motion=m.rot("O", "ar"))
    m.pin("配重銷", "C", 6, -14, 14)
    c = C_
    d.cut("配重箱", d.fuse("配重毛坯", d.box("箱體", 34, 26, 29, [c[0], c[1] - 26, -14.5]), *[d.box(f"吊耳 {z}", 12, 20, 4, [c[0], c[1] - 6, z]) for z in (-12, 8)], *[d.cyl(f"吊耳圓 {z}", 12, 4, [*c, z]) for z in (-12, 8)]), d.box("箱內", 28, 23, 23, [c[0], c[1] - 24, -11.5]), d.cyl("吊孔", 6.1, 60, [*c, -30]))
    m.fin(DARK, m.mv("C"))


R(C, "中世紀投石機", "配重落下，長臂甩出；真的可以投擲小紙團。\n配重箱放入硬幣或螺帽，臂端掛上棉線與小布袋。", trebuchet, dict(間隙=.25))


def tank(d):
    tracks = []
    for s in (1, -1):
        prof = [(-62, 10), (-50, 0), (46, 0), (64, 14), (62, 24), (52, 28), (-54, 28), (-64, 22)]
        t = d.cut(f"履帶 {s}", d.prof(f"履帶外 {s}", [(x, z) for x, z in prof], 18, [0, 0, 0]), d.prof(f"履帶內 {s}", [(x * .95, 14 + (z - 14) * .82) for x, z in prof], 14, [0, 0, -2 if s > 0 else 6]))
        d.last(pos=[0, s * 27 + 9, 0], rot=X90)
        teeth = d.lin(f"履齒 {s}", d.box(f"單履齒 {s}", 4, 18, 1.6, [-46, s * 27, 0 - 1.2]), (10, 10))
        tracks += [t, teeth]
        tracks += [d.cyl(f"負重輪 {k}{s}", 13, 14, [x, s * 24.5 + 7, z], X90) for k, (x, z) in enumerate(((-48, 13), (-24, 11), (0, 11), (24, 11), (48, 15)))]
    hull = d.fuse("車體", d.prof("車體側形", [(-60, 6), (50, 6), (66, 20), (30, 38), (-62, 38), (-64, 20)], 35.8, [0, 17.9, 0], X90), d.prof("擋泥板側形", [(-64, 29.2), (60, 29.2), (56, 33), (-62, 33)], 72, [0, 36, 0], X90))
    d.cut("底盤與履帶", d.fuse("底盤毛坯", hull, *tracks, d.lin("引擎格柵", d.box("單格柵", 3, 40, 2, [-60, 0, 37.5]), (5, 6))), d.cyl("砲塔座孔", "30 + 2*間隙", 20, [4, 0, 24]), **P(GREEN))
    mo = lambda: swing("z", 70, (4, 0, 0), .5)
    tur = d.fuse("砲塔毛坯", d.cyl("砲塔座", 30, 13, [4, 0, 25.4]), d.loft("砲塔體", [([(-26, -20), (26, -22), (36, -10), (36, 10), (26, 22), (-26, 20)], 38.4), ([(-20, -14), (18, -14), (24, -7), (24, 7), (18, 14), (-20, 14)], 56)]), d.cyl("車長塔", 15, 6, [-6, 6, 55.9]), d.cyl("車長蓋", 12, 2, [-6, 6, 61.8]), d.cyl("天線", 2.4, 28, [-16, -8, 52]))
    d.cut("砲塔", tur, d.cyl("砲耳孔", 6.1, 80, [24, 40, 47], X90), d.box("砲盾槽", 42, 16.8, 18, [35, 0, 38.8]), **P(GREEN), motion=mo())
    d.cut("主砲", d.fuse("主砲毛坯", d.cyl("砲管", 7, 72, [30, 0, 47], Y90), d.cyl("制退器", 11, 9, [98, 0, 47], Y90), d.cyl("抽煙器", 10, 14, [64, 0, 47], Y90), d.cyl("砲耳塊", 15, 16, [24, 8, 47], X90)), d.cyl("砲膛", 3.4, 40, [70, 0, 47], Y90), d.cyl("砲耳銷孔", "6 + 2*間隙", 40, [24, 20, 47], X90), **P(DARK), motion=mo())
    d.cyl("砲耳銷", 6, 27, [24, 13.5, 47], X90, **P(GREY), motion=mo())


R(C, "旋轉砲塔坦克", "砲塔可 360° 旋轉，主砲上下俯仰，履帶與負重輪一體成形。\n主砲用 6 mm 插銷裝入砲塔，鬆緊由「間隙」調整。", tank, dict(間隙=.25))


def pirate(d):
    c = 118
    legs = [d.box(f"支腿 {s}{x}", 9, 7, 126, [x * 47 - 0, s * 36, 0], [0, -x * 22, 0]) for s in (1, -1) for x in (1, -1)]
    d.cut("遊樂場支架", d.fuse("支架毛坯", d.rbox("平台", 190, 92, 6, 12), *legs, *[d.cyl(f"軸座 {s}", 20, 8, [0, s * 36 + 4, c], X90) for s in (1, -1)], *[d.box(f"階梯 {k}", 24, 12, 4 + 4 * k, [-70 + 0, -40 + 0 * k, 5.9]) for k in range(0)]), d.cyl("主軸孔", 8.05, 100, [0, 50, c], X90), **P(BLUE))
    d.cyl("主軸", 8, 84, [0, 42, c], X90, **P(GREY))
    mo = swing("y", 84, (0, 0, c), .5)
    side = [(-66, 46), (-58, 30), (-40, 20), (0, 16), (40, 20), (58, 30), (66, 46), (48, 40), (0, 36), (-48, 40)]
    hull = d.cut("船殼", d.prof("船側形", side, 34, [0, 17, 0], X90), d.prof("船艙形", [(-46, 60), (-44, 32), (-30, 25), (0, 22), (30, 25), (44, 32), (46, 60)], 27, [0, 13.5, 0], X90))
    seats = [d.box(f"座椅 {x}", 5, 28, 12 + abs(x) * .12, [x, 0, 21.5]) for x in (-32, -16, 16, 32)]
    arms = [d.box(f"吊臂 {s}{x}", 6, 5, 96, [x * 30, s * 14.6, 22], [0, -x * 18.6, 0]) for s in (1, -1) for x in (1, -1)]
    hub = d.cyl("吊轂", 20, 34.2, [0, 17.1, c], X90)
    boat = d.fuse("船體毛坯", hull, *seats, *arms, hub, d.cone("船首像", 9, 3, 16, [64, 0, 44], [0, 30, 0]), d.cyl("桅杆", 5, 60, [0, 0, 21]))
    d.cut("海盜船", boat, d.cyl("吊轂孔", "8 + 2*間隙", 80, [0, 40, c], X90), **P(BROWN), motion=mo)
    flag = d.fuse("帆與旗", d.box("帆", 2.4, 26, 30, [0, 0, 46]), d.cyl("帆套", 9, 30, [0, 0, 46])) 
    d.cut("骷髏帆", flag, d.cyl("帆套孔", 5.1, 60, [0, 0, 30]), d.lin("眼", d.cyl("單眼", 5, 10, [-5, -8, 66], Y90), y=(2, 16)), d.lin("牙", d.cyl("單牙", 2.4, 10, [-5, -9, 54], Y90), y=(2, 18)), **P(WHITE), motion=mo)


R(C, "海盜船鞦韆", "遊樂園的海盜船，船身繞高處主軸大角度擺盪，船上有四排座位。\n輕推就能擺很久；底部可塞配重。", pirate, dict(間隙=.25))


def crane(d):
    H = 168
    def lattice(n, L, w, axis):
        """方形桁架：四根主桿與交錯斜撐"""
        k = round(L / w)
        q = L / k
        rails = [d.box(f"{n}主桿 {a}{b}", 4, 4, L, [a * w / 2, b * w / 2, 0]) for a in (1, -1) for b in (1, -1)]
        br = []
        for f in range(4):
            for i in range(k):
                s = 1 if i % 2 else -1
                br.append(d.box(f"{n}斜撐 {f}-{i}", round(math.hypot(w, q) - 1, 3), 3, 3, [0, 0, 0]))
                t = math.degrees(math.atan2(q, w)) * s
                cx, cy = pol(w / 2, 90 * f)
                d.last(pos=[cx, cy, round((i + .5) * q - 0, 4)], rot=[0, 0, 0])
                nd = d.d["nodes"][-1]
                nd["rot"] = [0, -t, 0] if f in (1, 3) else [t, 0, 90]
        return rails + br
    tower = lattice("塔身", H, 18, "z")
    d.fuse("塔身與基座", d.rbox("基座", 100, 100, 6, 8), d.box("塔腳", 26, 26, 5, [0, 0, 5.9]), *tower, d.cyl("迴轉座", 30, 5, [0, 0, H - .1]), d.cyl("迴轉軸", 10, 12, [0, 0, H + 4.8]), **P(YELLOW))
    m = Mech(d, up=False)
    m.let("a", "100*sin(q)")
    m.let("r", "78+40*cos(q)")
    z = H + 5.3
    jib = [d.box(f"吊臂弦 {s}", 170, 4, 4, [62, s * 9, z]) for s in (1, -1)] + [d.box("吊臂上弦", 160, 4, 4, [62, 0, z + 16])]
    k = 11
    for i in range(k):
        x = -16 + i * 14.6
        for s in (1, -1):
            jib.append(d.box(f"臂斜撐 {i}{s}", 21, 2.8, 2.8, [x + 6, s * 4.6, z + 8.8], [s * 28, -57 if i % 2 else 57, 0]))
    d.cut("起重臂", d.fuse("起重臂毛坯", *jib, d.box("迴轉台", 38, 34, 5, [0, 0, z]), d.box("平衡臂", 52, 22, 5, [-44, 0, z]), d.box("配重塊", 20, 26, 22, [-62, 0, z + 4.9]), d.box("操作室", 20, 14, 20, [12, -18, z - 0]), d.prof("塔頂", [(-4, 0), (14, 0), (6, 44), (2, 44)], 6, [0, 3, z + 4.8], X90)), d.cyl("迴轉孔", "10 + 2*間隙", 40, [0, 0, z - 10]), d.box("室窗", 30, 9, 9, [18, -19, z + 8]), **P(YELLOW), motion=turn_expr(m, "a"))
    r0 = m.env["r"]
    mo = m._mv((r0, 0), "r*cos(a)", "r*sin(a)", "a")
    d.cut("小車與吊鉤", d.fuse("小車毛坯", d.box("小車", 18, 34, 4, [r0, 0, z - 4.6]), *[d.box(f"夾耳 {s}", 18, 3, 9, [r0, s * 15, z - 4.6]) for s in (1, -1)], d.cyl("鋼索", 2.6, 74, [r0, 0, z - 78]), d.box("鉤座", 10, 10, 12, [r0, 0, z - 88])), d.box("鉤柄槽", 5.6, 4.6, 14.6, [r0, 0, z - 96.5]), d.cyl("鉤座孔", 3.2, 30, [r0, 15, z - 82], X90), **P(DARK), motion=mo)
    d.cut("吊鉤", d.fuse("吊鉤毛坯", d.tube("鉤圓", 20, 11, 4, [r0, 2, z - 104], X90), d.box("鉤柄", 5, 4, 14, [r0, 0, z - 96.4 + 0])), d.box("鉤口", 12, 10, 7, [r0 - 7, 0, z - 103]), **P(RED), motion=mo)


def turn_expr(m, a): return m._mv((0, 0), "0", "0", a)


R(C, "塔式起重機", "桁架塔身、迴轉吊臂與可滑動的小車，動畫展示吊運路徑。\n吊臂套在塔頂軸上旋轉，小車由臂端推入下弦。", crane, dict(間隙=.3))


def hens(d):
    m = Mech(d)
    base = [d.box("底板", 190, 6, 74, [0, -35, -10])]
    n = 3
    sub = []
    for i in range(n):
        x = (i - 1) * 58
        a = f"A{i}"
        m.crank(a, (x, 0), 5, 90 + 120 * i, 1 if i % 2 == 0 else -1)
        m.pt(f"P{i}", x + 6, 44)
        m.dyad(f"B{i}", a, 40, f"P{i}", 15, 1)
        m.let(f"h{i}", f"atan2(B{i}y-P{i}y,B{i}x-P{i}x)")
        base.append(d.cyl(f"柱座 {i}", 16, 9.6, [x, 0, 0])); base.append(d.cyl(f"樞軸 {i}", 5, 32, [*m.at(f"P{i}"), 0]))
        sub.append(d.cyl(f"曲柄孔 {i}", "6 + 2*間隙", 40, [x, 0, -5]))
    d.cut("雞舍機座", d.fuse("機座毛坯", *base, d.box("背板", 180, 98, 5, [0, 12, 0]), d.box("飼料槽", 160, 8, 16, [0, -29, 50])), *sub)
    m.fin(BROWN)
    for i in range(n):
        x = (i - 1) * 58
        a, p, b = f"A{i}", f"P{i}", f"B{i}"
        ax = rd(m.at(a))
        d.fuse(f"曲柄齒輪 {i + 1}", d.lib(f"曲柄齒 {i}", "spur", [x, 0, -7], [0, 0, 0], m=2, z=29, h=6, bore=5, back=.3), d.cyl(f"曲柄軸 {i}", 6, 17.4, [x, 0, -7]), d.cyl(f"曲柄盤 {i}", 20, 4, [x, 0, 10]), d.cyl(f"曲柄銷 {i}", 5, 6, [*ax, 13.9]))
        k = 1 if i % 2 == 0 else -1
        m.fin(GREY, m.turn((x, 0), k))
        P0 = rd(m.at(p))
        q = lambda u, v: [round(P0[0] - .76 * u, 4), round(P0[1] + .76 * v, 4)]
        B0 = rd(m.at(b))
        body = d.prof(f"雞身形 {i}", [q(-20, 6), q(-34, 26), q(-26, 24), q(-18, 14), q(0, 14), q(10, 32), q(18, 38), q(25, 34), q(26, 28), q(36, 24), q(26, 21), q(22, 6), q(12, -8), q(-6, -12)][::-1], 6, [0, 0, 20])
        comb = d.lin(f"雞冠 {i}", d.cyl(f"單冠 {i}", 6, 6, [*q(22, 38), 20]), (3, 4.5))
        d.cut(f"母雞 {i + 1}", d.fuse(f"母雞毛坯 {i}", body, comb, d.box(f"雞臂 {i}", 15, 8, 6, [*rd(((P0[0] + B0[0]) / 2, (P0[1] + B0[1]) / 2)), 20], [0, 0, m.env[f"h{i}"]]), d.cyl(f"雞臂端 {i}", 10, 6, [*B0, 20])), d.cyl(f"雞軸孔 {i}", "5 + 2*間隙", 40, [*P0, 0]), d.cyl(f"雞臂孔 {i}", 4.05, 40, [*B0, 0]), d.cyl(f"雞眼 {i}", 3, 3, [*q(20, 31), 24.6]))
        m.fin((WHITE, YELLOW, ORANGE)[i], m.rot(p, f"h{i}"))
        m.pin(f"雞銷 {i + 1}", b, 4, 14.2, 25.6)
        m.bar(f"雞連桿 {i + 1}", a, b, 9, 4.6, 14.6, TEAL, hole=("5 + 2*間隙", "4 + 2*間隙"))


R(C, "輪流啄米的母雞", "三隻母雞依序低頭啄米，曲柄相位相差 120°。\n背面齒輪串動；加一根搖把就是經典木製自動玩具。", hens, dict(間隙=.2))


def rower(d):
    m = Mech(d)
    m.crank("A", (0, 0), 8, 0)
    m.pt("H", 4, 58)
    m.dyad("B", "A", 52, "H", 24, 1)
    m.let("ta", "atan2(By-Hy,Bx-Hx)")
    ta0 = m.env["ta"]
    m.on("S", "H", 34, "ta", -100)
    m.pt("L", 44, 62)
    m.dyad("G", "S", 42, "L", 26, 1)
    m.let("oa", "atan2(Gy-Ly,Gx-Lx)")
    hull = d.fuse("船身毛坯", d.prof("船側", [(-70, 66), (-62, 48), (-40, 42), (50, 42), (76, 50), (88, 70), (70, 60), (-52, 60)], 5, [0, 0, 0]), d.cyl("髖軸", 6, 21, [*m.at("H"), 0]), d.cyl("槳軸", 6, 29, [*m.at("L"), 0]), d.box("支柱", 26, 66, 5, [0, 12, 0]), d.box("底座", 130, 8, 56, [0, -24, -10]), d.cyl("曲柄座", 24, 5), d.box("座位", 20, 6, 5, [-4, 44, 0]))
    waves = d.prof("波浪", [(-86, -20), (86, -20), (86, 30)] + [(86 - 8.6 * i, 30 + 7 * abs(math.sin(math.pi * i / 4))) for i in range(1, 20)] + [(-86, 30)], 4, [0, 0, 36])
    d.cut("船與底座", hull, d.cyl("曲柄孔", "8 + 2*間隙", 30, [0, 0, -5]))
    m.fin(BROWN)
    d.fuse("波浪板", waves, *[d.box(f"波浪腳 {s}", 10, 6, 30, [s * 60, -17, 10]) for s in (1, -1)])
    m.fin(BLUE)
    d.fuse("曲柄", d.cyl("曲柄盤", 40, 4.4, [0, 0, 5.6]), d.cyl("曲柄軸", 8, 24, [0, 0, -18]), d.cyl("曲柄銷", 5, 5.2, [8, 0, 9.9]), d.box("搖臂", 34, 10, 5, [12, 0, -18]), d.cyl("搖把", 8, 18, [25, 0, -35.9]))
    m.fin(RED, m.turn())
    H, B, S, L, G = (rd(m.at(x)) for x in "HBSLG")
    head = rd((H[0] + 47 * math.cos(math.radians(ta0 - 100)), H[1] + 47 * math.sin(math.radians(ta0 - 100))))
    d.cut("划槳手", d.fuse("划槳手毛坯", d.box("軀幹", 40, 15, 4.6, [*rd(((H[0] + S[0]) / 2, (H[1] + S[1]) / 2)), 15.2], [0, 0, m.ang("H", "S")]), d.cyl("肩", 15, 4.6, [*S, 15.2]), d.cyl("頭", 20, 4.6, [*head, 15.2]), d.cyl("髖", 18, 4.6, [*H, 15.2]), d.box("驅動腿", 24, 9, 4.6, [*rd(((H[0] + B[0]) / 2, (H[1] + B[1]) / 2)), 15.2], [0, 0, ta0]), d.cyl("驅動端", 10, 4.6, [*B, 15.2])), d.cyl("髖孔", "6 + 2*間隙", 60, [*H, -5]), d.cyl("驅動孔", 4.05, 60, [*B, 0]), d.cyl("肩孔", 4.05, 60, [*S, 0]))
    m.fin(ORANGE, m.rot("H", "ta"))
    m.pin("驅動銷", "B", 4, 10, 19.8); m.pin("肩銷", "S", 4, 15.2, 25); m.pin("手銷", "G", 4, 20.4, 30)
    m.bar("連桿", "A", "B", 9, 4.4, 10.3, GREY, hole=("5 + 2*間隙", "4 + 2*間隙"))
    m.bar("手臂", "S", "G", 9, 4.4, 20.4, ORANGE, hole="4 + 2*間隙")
    o = m.env["oa"]
    far = lambda r: rd((L[0] - r * math.cos(math.radians(o)), L[1] - r * math.sin(math.radians(o))))
    d.cut("船槳", d.fuse("船槳毛坯", d.box("槳桿", 82, 7, 4.4, [*rd(((G[0] + far(60)[0]) / 2, (G[1] + far(60)[1]) / 2)), 25.4], [0, 0, o]), d.cyl("槳握", 10, 4.4, [*G, 25.4]), d.cyl("槳座", 13, 4.4, [*L, 25.4]), d.box("槳葉", 26, 14, 4.4, [*far(58), 25.4], [0, 0, o])), d.cyl("槳軸孔", "6 + 2*間隙", 60, [*L, 0]), d.cyl("槳握孔", 4.05, 60, [*G, 0]))
    m.fin(YELLOW, m.rot("L", "oa"))


R(C, "搖把划船手", "轉動背後搖把，划槳手前俯後仰，手臂帶動船槳划過波浪。\n一根曲柄串起身體、手臂、船槳三組連桿。", rower, dict(間隙=.2))


def four(d):
    p, r, cs, rs = 24, 20, 7, 6
    W, H = cs * p + 6, rs * p + 4
    hx = f"-({cs} - 1)*{p}/2"
    for s, y in (("前", -5.6), ("後", 5.6)):
        plate = d.box(f"{s}板", W + 12, 2.6, H, [0, y, 14])
        if s == "後":
            plate = d.fuse("後面板毛坯", plate, d.lin("隔條", d.box("單隔條", 1.8, 8.8, H, [-cs * p / 2, .25, 14]), (cs + 1, p)), *[d.box(f"端條 {k}", 5, 8.8, H, [k * (W / 2 + 3.5), .25, 14]) for k in (1, -1)])
        d.cut(f"{s}面板", plate, d.lin(f"{s}孔", d.cyl(f"{s}單孔", r - 1, 20, [hx, 10, 18 + p / 2], X90), (cs, p), z=(rs, p)), *[d.cyl(f"{s}螺孔 {a}{b}", 3.2, 60, [a * (W / 2 + 3.5), 30, 14 + b], X90) for a in (1, -1) for b in (6, H - 6)], **P(BLUE))
    for s in (1, -1):
        d.cut(f"腳座 {s}", d.box(f"腳座毛坯 {s}", 14, 70, 26, [s * (W / 2 - 1), 0, 0]), d.box(f"腳槽 {s}", 30, 14.2, 40, [s * (W / 2 - 1), 0, 14 - .1]), d.box(f"閘板槽 {s}", 40, 9, 4.2, [s * (W / 2 - 1) - s * 0, 0, 9.4]), **P(DARK))
    d.fuse("落子閘板", d.box("閘板", W + 24, 8.2, 3.6, [6, 0, 9.7]), d.box("閘板拉把", 5, 20, 10, [W / 2 + 18, 0, 7]), **P(YELLOW), motion=slide("x", 60))
    red = [(0, 0), (2, 0), (3, 1), (4, 2), (3, 0), (5, 0)]
    yel = [(1, 0), (4, 0), (4, 1), (3, 2), (2, 1), (5, 1)]
    for nm, L, c in (("紅棋", red, RED), ("黃棋", yel, YELLOW)):
        d.group(nm, *[d.cut(f"{nm} {i + 1}", d.cyl(f"{nm}體 {i}", 21.4, 7, [(a - 3) * p, 3.5, 14 + 11 + b * 21.45], X90), d.cut(f"{nm}紋 {i}", d.cyl(f"{nm}紋外 {i}", 15, 1, [(a - 3) * p, -2.6, 14 + 11 + b * 21.45], X90), d.cyl(f"{nm}紋內 {i}", 11, 3, [(a - 3) * p, -1.6, 14 + 11 + b * 21.45], X90))) for i, (a, b) in enumerate(L)], **P(c))


R(C, "四子連線棋", "7×6 直立棋盤，抽開底部閘板，棋子一次落下。\n棋子雙色各需 21 枚，這裡示範 12 枚，列印時自行加份數。", four)


def slide15(d):
    p, g = 24, "間隙"
    n = 4
    S = n * p
    d.cut("外框", d.rbox("外框毛坯", S + 16, S + 16, 11, 8), d.box("框內", f"{S} + 2*{g}", f"{S} + 2*{g}", 20, [0, 0, 3]), d.cut("框槽", d.box("框槽外", f"{S} + 5 + 2*{g}", f"{S} + 5 + 2*{g}", "3 + 2*間隙", [0, 0, "4.6 - 間隙"]), d.box("框槽內", 1, 1, 30, [0, 0, -5])), **P(DARK))
    cs = (RED, ORANGE, YELLOW, TEAL)
    for i in range(15):
        r, c = divmod(i, 4)
        x, y = (c - 1.5) * p, (1.5 - r) * p
        tongue = [d.box(f"凸榫 X{i}", 2.2 + 4, f"{p} - 2*{g}", "3 - 間隙", [x + p / 2 - .9 - 0, y, 4.6]), d.box(f"凸榫 Y{i}", f"{p} - 2*{g}", 2.2 + 4, "3 - 間隙", [x, y + p / 2 - .9, 4.6])]
        body = d.fuse(f"方塊毛坯 {i + 1}", d.box(f"方塊 {i + 1}", f"{p} - {g}", f"{p} - {g}", 8, [x, y, 3.2]), *tongue)
        body = d.cut(f"方塊開槽 {i + 1}", body, d.box(f"凹槽 X{i}", 5.6, p + 6, "3 + 2*間隙", [x - p / 2, y, "4.6 - 間隙"]), d.box(f"凹槽 Y{i}", p + 6, 5.6, "3 + 2*間隙", [x, y - p / 2, "4.6 - 間隙"]))
        d.cut(f"滑塊 {i + 1}", body, d.txt(f"字 {i + 1}", str(i + 1), 11, 2, [x, y, 10.2], font="Arial"), **P(cs[r]))


R(C, "十五格滑塊拼圖", "方塊四邊有榫槽互相咬住，推得動但拿不出來。\n先把框內格子依序滑入，最後一塊稍微用力壓入；字可填色。", slide15, dict(間隙=.25))


def cylmaze(d):
    """圓筒迷宮：溝槽由深度優先搜尋產生，單一路徑可解"""
    import random
    rng = random.Random(15)
    N, M, R_, p = 14, 8, 21, 9.4
    seen, link, st = {(0, 0)}, set(), [(0, 0)]
    while st:
        c, r = st[-1]
        o = [q for q in (((c + 1) % N, r), ((c - 1) % N, r), (c, r + 1), (c, r - 1)) if 0 <= q[1] < M and q not in seen]
        if not o: st.pop(); continue
        q = rng.choice(o); seen.add(q); link.add(((c, r), q)); st.append(q)
    z = lambda r: 22 + r * p
    cuts = []
    k = 0
    for (c, r), (c2, r2) in sorted(link):
        a = 360 / N * c
        if c == c2: cuts.append(d.box(f"直槽 {k}", 5, 4.4, p + 4.4, [*pol(R_, a), z(min(r, r2)) - 2.2], [0, 0, a]))
        else:
            b = 360 / N * (c if (c + 1) % N == c2 else c2)
            cuts.append(d.pie(f"橫槽 {k}", 2 * R_ + 6, 4.4, 360 / N, [0, 0, z(r) - 2.2], [0, 0, b]))
        k += 1
    exit_c = max((c for c in range(N)), key=lambda c: rng.random())
    H = z(M - 1) + 12
    cuts.append(d.box("出口槽", 5, 4.4, 30, [*pol(R_, 360 / N * exit_c), z(M - 1) - 2.2], [0, 0, 360 / N * exit_c]))
    shell = d.cut("溝槽群", d.fuse("溝槽聯集", *cuts), d.cyl("槽底限制", 2 * R_ - 4.4, 300, [0, 0, -5]))
    d.cut("迷宮內筒", d.fuse("內筒毛坯", d.poly("底座", 10, 62, 12), d.cyl("內筒", 2 * R_, H - 11.9, [0, 0, 11.9])), shell, d.cyl("藏寶空間", 30, H, [0, 0, 6]), **P(ORANGE))
    a = 360 / N * exit_c
    d.fuse("外套筒", d.cut("外套毛坯", d.poly("外套外形", 10, 58, H - 7.5, [0, 0, 12.3]), d.cyl("外套孔", f"{2 * R_} + 2*間隙", H - 11.5, [0, 0, 12.2])), d.box("導引銷", 3.6, 3.2, 3.2, [*pol(R_ + .2, a), z(0) - 1.6], [0, 0, a]), **P(DARK), pos=[0, 0, (M - 1) * p + 6], motion=slide("z", 22))


R(C, "圓筒迷宮藏寶盒", "外套筒內側的小銷走在內筒迷宮溝槽裡，解開迷宮才能打開。\n內有直徑 30 mm 的藏寶空間，送小禮物最有趣。", cylmaze, dict(間隙=.3))
