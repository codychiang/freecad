from . import *

C = "齒輪機構"


def polar(r, a): return (round(r * math.cos(math.radians(a)), 4), round(r * math.sin(math.radians(a)), 4))


def cyclo(d):
    N, Rp, rp, e, g = 12, 42, 4, 2.2, .18
    pts = []
    for i in range(264):
        f = math.tau * i / 264
        psi = math.atan2(math.sin((1 - N) * f), Rp / (e * N) - math.cos((1 - N) * f))
        r = rp + g
        pts.append((Rp * math.cos(f) - r * math.cos(f + psi) - e * math.cos(N * f), -Rp * math.sin(f) + r * math.sin(f + psi) + e * math.sin(N * f)))
    h = "盤厚"
    d.cut("外殼與針齒", d.fuse("外殼毛坯", d.tube("外殼環", 2 * Rp + 22, 2 * Rp + 4, f"2*{h} + 7.6"), d.cyl("外殼底", 2 * Rp + 22, 5), d.polar("針齒 ×12", d.cyl("單針齒", 2 * rp, f"2*{h} + 7.6", [Rp, 0, 0]), N)), d.cyl("輸入孔", 24, 20, [0, 0, -5]), d.polar("安裝孔", d.cyl("單安裝孔", 3.4, 40, [Rp + 7.8, 0, -5]), 6), **P(GREY))
    for k, s in enumerate((1, -1)):
        z = f"5.4 + {k}*({h} + 0.4)"
        d.cut(f"擺線盤 {k + 1}", d.prof(f"擺線輪廓 {k + 1}", pts, h), d.cyl(f"軸承孔 {k + 1}", 22.2, 40, [0, 0, -5]), d.polar(f"輸出孔 {k + 1}", d.cyl(f"單輸出孔 {k + 1}", f"8 + 2*{e} + 0.3", 40, *([[24, 0, -5]])), 6), pos=[s * e, 0, z], rot=[0, 0, 0 if s > 0 else 180], **P((ORANGE, YELLOW)[k]), motion={"kind": "planet", "axis": "z", "cx": 0, "cy": 0, "cz": 0, "ratio": 1, "spin": -1 / 11})
        d.lib(f"偏心軸承 {k + 1}", "bearing", [s * e, 0, f"{z} + ({h} - 7)/2"], size="608", motion=turn())
    d.cut("偏心軸", d.fuse("偏心軸毛坯", d.cyl("輸入軸", 10, 14, [0, 0, -9]), d.cyl("偏心 1", 7.95, f"{h} + 0.6", [e, 0, 4.9]), d.cyl("偏心 2", 7.95, f"{h}", [-e, 0, f"5.4 + {h}"]), d.cyl("輸入手輪", 34, 6, [0, 0, -14.9]), d.cyl("撥桿", 7, 16, [12, 0, -30.8])), d.cyl("輕量孔", 3, 60, [0, 0, -50]), **P(RED), motion=turn())
    zt = f"2*{h} + 7.2"
    d.fuse("輸出盤", d.cyl("輸出盤面", 66, 6, [0, 0, zt]), d.polar("輸出銷 ×6", d.cyl("單輸出銷", 8, f"2*{h} + 2", [24, 0, 5.4]), 6), d.poly("輸出六角", 6, 22, 12, [0, 0, f"{zt} + 5.9"]), d.box("輸出指標", 14, 4, 2, [24, 0, f"{zt} + 5.9"]), **P(TEAL), motion=turn("z", "-1/11"))


R(C, "擺線針輪減速機 11:1", "兩片擺線盤偏心相差 180°，在 12 根針齒間滾動，單級就有 11:1，幾乎無背隙。\n工業機器人關節常用；每片盤壓入一顆 608 軸承。", cyclo, dict(盤厚=8))


def geneva(d):
    m = Mech(d, up=False, turns=6)
    cc, r, Rg, rl = 64, 32, 64 * math.cos(math.pi / 6), 23
    d.cut("底板", d.fuse("底板毛坯", d.rbox("板", 190, 122, 5, 12, [40, 0, 0]), *[d.cyl(f"軸 {x}", 8, 24, [x, 0, 0]) for x in (0, cc)], *[d.cyl(f"墊 {x}", 14, 6, [x, 0, 0]) for x in (0, cc)]), d.lin("板孔", d.cyl("單板孔", 4.5, 20, [-48, -54, -5]), (2, 176), (2, 108)), **P(DARK))
    m.let("th", "max(-60, min(60, q%360-180))")
    m.let("bb", f"atan2({r}*sin(th), {cc}-{r}*cos(th))")
    wheel = d.cut("馬爾他輪", d.cyl("輪體", 2 * Rg - .6, 7, [cc, 0, 12.4]), d.cyl("輪軸孔", "8 + 2*間隙", 40, [cc, 0, 0]),
                  *[d.box(f"徑向槽 {k}", 40, "6 + 2*間隙", 20, [round(cc + (cc - r - 3.6 + 20) * math.cos(math.radians(30 + 60 * k)), 4), round((cc - r - 3.6 + 20) * math.sin(math.radians(30 + 60 * k)), 4), 5], [0, 0, 30 + 60 * k]) for k in range(6)],
                  *[d.cyl(f"鎖止弧 {k}", f"{2 * rl} + 2*間隙", 20, [cc + polar(cc, 60 * k)[0], polar(cc, 60 * k)[1], 5]) for k in range(6)])
    wheel = d.fuse("馬爾他輪（6 槽）", wheel, *[d.txt(f"站號 {k + 1}", str(k + 1), 8, 1, [cc + polar(24, 60 * k)[0], polar(24, 60 * k)[1], 19.3], font="Arial") for k in range(6)], **P(TEAL), motion=m.rot((cc, 0), "-(60*floor(t+0.000001)+30+bb)"))
    lock = d.cut("鎖止盤", d.cyl("鎖止圓", 2 * rl, 7.4, [0, 0, 12]), d.cyl("鎖止缺口", 2 * Rg + 3, 20, [-cc, 0, 5]))
    d.cut("主動盤", d.fuse("主動盤毛坯", d.cyl("主動底盤", 78, 5.6, [0, 0, 6.4]), lock, d.cyl("撥銷", 6, 8, [-r, 0, 11.9]), d.cyl("主動軸套", 14, 10, [0, 0, 11.9]), d.cyl("搖柄", 9, 22, [14, 0, 19.3])), d.cyl("主動孔", "8 + 2*間隙", 60), **P(ORANGE), motion=turn())


R(C, "日內瓦間歇機構", "主動盤等速轉，從動輪每圈只前進一站（60°），其餘時間由圓弧鎖死。\n電影放映機、自動換站台都用它；輪面印有站號。", geneva, dict(間隙=.25))


def shaper(d):
    m = Mech(d)
    m.crank("A", (0, 50), 16, 0)
    m.let("la", "atan2(Ay, Ax)")
    m.pt("T", "105*cos(la)", "105*sin(la)")
    yr = 103
    posts = []
    for s in (1, -1):
        posts.append(d.cut(f"導軌 {s}", d.box(f"導柱 {s}", 14, 34, 27, [s * 52, yr, 0]), d.box(f"導槽 {s}", 40, "16 + 2*間隙", "6 + 2*間隙", [s * 52, yr, "17 - 間隙"])))
    d.cut("機架", d.fuse("機架毛坯", d.box("背板", 122, 132, 5, [0, 54, 0]), d.box("底座", 190, 10, 60, [20, -14, -12]), d.box("工作台", 34, 44, 36, [98, 8, 0]), d.box("工作台背", 60, 20, 5, [78, -2, 0]), d.cyl("擺桿軸", 8, 17, [0, 0, 0]), *posts), d.cyl("曲柄軸孔", "10 + 2*間隙", 30, [0, 50, -5]), d.box("T 槽", 5, 40, 12, [98, 32, 20]), d.box("T 槽 2", 12, 5, 12, [98, 14, 26]))
    m.fin(GREY)
    d.fuse("曲柄盤", d.cyl("盤", 48, 5, [0, 50, 5.6]), d.cyl("盤軸", 10, 24, [0, 50, -18]), d.cyl("曲柄銷", 7, 6, [16, 50, 10.5]))
    m.fin(RED, m.turn((0, 50)))
    a = m.env["la"]
    c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
    at = lambda r, z: [round(r * c, 4), round(r * s, 4), z]
    d.cut("擺桿", d.fuse("擺桿毛坯", d.box("擺桿身", 105, 17, 5, at(52.5, 11.2), [0, 0, a]), d.cyl("擺桿根", 17, 5, [0, 0, 11.2]), d.cyl("擺桿頂", 17, 5, at(105, 11.2)), d.cyl("驅動銷", 6, 9, at(105, 16))), d.box("滑槽", 42, "7 + 2*間隙", 20, at(50, 5), [0, 0, a]), d.cyl("根孔", "8 + 2*間隙", 20, [0, 0, 5]))
    m.fin(BLUE, m.rot((0, 0), "la"))
    x = m.at("T")[0]
    d.cut("滑枕與刨刀", d.fuse("滑枕毛坯", d.box("滑枕", 172, 16, 6, [x + 12, yr, 17]), d.box("撥動框", 20, 34, 6, [x, yr - 1, 17]), d.box("刀座", 14, 34, 12, [x + 98, yr - 5, 14]), d.prof("刨刀", [(x + 95, yr - 21.9), (x + 101, yr - 21.9), (x + 101, yr - 40), (x + 98, yr - 48), (x + 95, yr - 40)], 6, [0, 0, 17])), d.box("撥動槽", "6 + 2*間隙", 24, 20, [x, yr - 1, 10]))
    m.fin(ORANGE, m._mv((x, yr), "Tx", "0", "0"))
    d.fuse("手輪", d.tube("手輪圈", 56, 46, 6, [0, 50, -14]), d.box("手輪輻", 48, 8, 5, [0, 50, -14]), d.tube("手輪轂", 18, 10.1, 6, [0, 50, -14]), d.cyl("手輪柄", 8, 16, [22, 50, -29]))
    d.cut("手輪成品", d.last(), d.cyl("手輪孔", 10.05, 40, [0, 50, -30]))
    m.fin(DARK, m.turn((0, 50)))


R(C, "牛頭刨床急回機構", "曲柄銷在擺桿長槽內滑動：切削行程慢、回程快，兩者時間不同。\n注意看刨刀去程與回程的速度差。", shaper, dict(間隙=.25))


def cardan(d):
    M, zr, zp = 1.5, 48, 24
    e = M * (zr - zp) / 2
    leg = d.polar("腳", d.cyl("單腳", 12, 26, [46, 0, -26]), 4, cz=0)
    rail = [d.cut(f"滑軌 {s}", d.box(f"滑軌座 {s}", 12, 26, 26.4, [s * 58, 0, 0]), d.box(f"軌槽 {s}", 30, "10 + 2*間隙", "6 + 2*間隙", [s * 58, 0, "19.4 - 間隙"])) for s in (1, -1)]
    d.cut("機座（固定內齒）", d.fuse("機座毛坯", d.cyl("座底", 90, 5), d.box("滑軌底板", 128, 26, 5), d.tube("座牆", 90, 84, 10.4), d.lib("固定內齒環", "ringgear", [0, 0, 10.2], m=M, z=zr, h=7.4, wall=5, back=.4), leg, *rail), d.cyl("主軸孔", "10 + 2*間隙", 20, [0, 0, -8]), **P(GREY))
    d.fuse("曲柄", d.cyl("曲柄盤", 60, 4.4, [0, 0, 5.6]), d.cyl("主軸", 10, 22, [0, 0, -16]), d.cyl("行星軸", 8, 8, [e, 0, 9.9]), d.cyl("旋鈕", 32, 6, [0, 0, -22]), **P(RED), motion=turn())
    g = d.cut("行星輪毛坯", d.lib("行星齒", "spur", [0, 0, 10.6], m=M, z=zp, h=7.2, bore=8.5, back=.4), d.cyl("記號", 3, 2, [-13, 0, 17]))
    d.fuse("行星輪（含銷）", d.last(), d.cyl("直線銷座", 7, 1.4, [13.4, 0, 17.7]), d.box("直線銷臂", 12, 7, 1.4, [14, 0, 17.7]), d.cyl("直線銷座 2", 8, 1.4, [e, 0, 17.7]), d.cyl("直線銷", 5, 8, [e, 0, 18.7]), **P(YELLOW), motion={"kind": "planet", "axis": "z", "cx": 0, "cy": 0, "cz": 0, "ratio": 1, "spin": -1})
    d.last(pos=[e, 0, 0])
    d.cut("直線滑桿", d.fuse("滑桿毛坯", d.box("滑桿", 226, 10, 6, [2 * e, 0, 19.4]), d.cyl("滑桿眼", 14, 6, [2 * e, 0, 19.4])), d.cyl("滑桿孔", "5 + 2*間隙", 20, [2 * e, 0, 15]), **P(TEAL), motion=slide("x", -4 * e))


R(C, "卡丹齒輪直線機構", "小齒輪在兩倍齒數的內齒環裡滾動，節圓上的銷會走出完美直線。\n不靠連桿就把旋轉變成往復，行程等於內齒環節徑 72 mm。", cardan, dict(間隙=.25))


def peaucellier(d):
    m = Mech(d, up=False)
    m.pt("O", 0, 0); m.pt("M", 32, 0)
    m.let("th", "46*sin(q)")
    m.pt("C", "32+32*cos(th)", "32*sin(th)")
    a, b = 100, 45
    m.dyad("A", "O", a, "C", b, 1); m.dyad("B", "O", a, "C", b, -1)
    m.pt("D", "Ax+Bx-Cx", "Ay+By-Cy")
    X = (a * a - b * b) / 64
    lz = lambda k: round(6 + 4.6 * k, 2)
    d.cut("底板", d.fuse("底板毛坯", d.rbox("板", 178, 176, 4, 10, [66, 0, 0]), d.cyl("O 墊", 14, lz(1) - .4), d.cyl("O 軸", 6, lz(3) - 1), d.cyl("M 墊", 14, lz(0) - .4, [32, 0, 0]), d.cyl("M 軸", 6, lz(1) - .6, [32, 0, 0]), d.txt("標題", "波塞利耶直線機構", 8, .8, [60, -78, 3.9])), d.box("直線槽", 2.4, 150, 1.4, [X, 6, 3]), **P(WHITE))
    cc = {"hole": ("6 + 2*間隙",) * 2}
    m.bar("主動曲柄", "M", "C", 12, 4, lz(0), RED, hole=("6 + 2*間隙", 5.05))
    m.bar("長桿 OA", "O", "A", 11, 4, lz(1), BLUE, hole=("6 + 2*間隙", 5.05))
    m.bar("長桿 OB", "O", "B", 11, 4, lz(2), BLUE, hole=("6 + 2*間隙", 5.05))
    s = "5 + 2*間隙"
    m.bar("短桿 AC", "A", "C", 11, 4, lz(3), YELLOW, hole=s)
    m.bar("短桿 BD", "B", "D", 11, 4, lz(3), YELLOW, hole=s)
    m.bar("短桿 BC", "B", "C", 11, 4, lz(4), ORANGE, hole=s)
    m.bar("短桿 AD", "A", "D", 11, 4, lz(4), ORANGE, hole=s)
    for n, k in (("C", 0), ("A", 1), ("B", 2)): m.pin(f"銷 {n}", n, 5, lz(k), lz(5) + 1.6, head=9)
    x, y = m.at("D")
    d.cut("描點銷 D", d.fuse("描點銷毛坯", d.cyl("描點軸", 5, 21, [x, y, lz(3) - 1 + .4]), d.cyl("描點頭", 11, 3, [x, y, lz(5) + .4])), d.cyl("筆芯孔", 2.5, 60, [x, y, 0]), **P(DARK), motion=m.mv("D"))


R(C, "波塞利耶直線機構", "只用轉動關節就畫出數學上完全精確的直線，1864 年才被發明。\n菱形外側的關節沿板上的直線槽移動，可插筆芯驗證。", peaucellier, dict(間隙=.2))


def gearbox(d):
    m = Mech(d, up=False, turns=6)
    m.let("w", "360*(min(t,2)+max(0,min(t-3,2)))")
    m.let("sA", "max(0,min(1,(t-2)/0.8))"); m.let("sB", "max(0,min(1,(t-5)/0.8))")
    m.let("oo", "180*min(t,2)+360*max(0,min(t-3,2))")
    m.let("sh", "9.7*((1-cos(180*sA))/2-(1-cos(180*sB))/2)")
    cc = 48
    side = d.fuse("前板毛坯", d.rbox("前板", 146, 96, 5, 12, [24, 0, 0]), *[d.box(f"撐柱 {x}{y}", 10, 10, 61.6, [x, y, 0]) for x in (-42, 90) for y in (-40, 40)])
    d.cut("箱體", side, d.cyl("輸入孔", "10 + 2*間隙", 20, [0, 0, -5]), d.cyl("輸出孔", "10 + 2*間隙", 20, [cc, 0, -5]), *[d.cyl(f"柱孔 {x}{y}", 2.6, 14, [x, y, 50]) for x in (-42, 90) for y in (-40, 40)], **P(DARK))
    d.cut("後板", d.rbox("後板毛坯", 146, 96, 5, 12, [24, 0, 61.8]), d.cyl("輸入後孔", "10 + 2*間隙", 20, [0, 0, 55]), d.cyl("輸出後孔", "10 + 2*間隙", 20, [cc, 0, 55]), d.lin("後板螺絲孔", d.cyl("單後孔", 3.4, 20, [-42, -40, 55]), (2, 132), (2, 80)), color="#a9d5e5", material="petg")
    g = lambda n, z, zz, c, a, bore: d.lib(n, "spur", [c, 0, zz], [0, 0, a], m=2, z=z, h=9, bore=bore, back=.2)
    d.fuse("輸入軸（16T＋24T）", d.cyl("輸入軸桿", 10, 92, [0, 0, -18]), g("輸入 16T", 16, 8, 0, 0, 9), g("輸入 24T", 24, 46, 0, 0, 9), d.cyl("輸入環 1", 16, 2.3, [0, 0, 5.6]), d.cyl("輸入環 2", 16, 29.2, [0, 0, 16.9]), **P(ORANGE), motion=m.rot((0, 0), "w"))
    for n, z, zz, k, c in (("低速輪 32T", 32, 8, "-w/2", TEAL), ("高速輪 24T", 24, 46, "-w", BLUE)):
        lo = zz < 20
        a = 180 / z if z == 24 else 180 / 32
        d.cut(n, d.fuse(f"{n}毛坯", g(f"{n}齒", z, zz, cc, a, 9), d.cyl(f"{n}轂", 34, 3.2, [cc, 0, zz + 8.9 if lo else zz - 3.1])), d.cyl(f"{n}孔", "12.2 + 2*間隙", 40, [cc, 0, zz - 10]), d.polar(f"{n}爪槽", d.box(f"{n}單爪槽", 5, 7.4, 6, [cc + 11.5, 0, zz + 7.2 if lo else zz - 4.2]), 4, cx=cc), **P(c), motion=m.rot((cc, 0), k))
    d.fuse("輸出軸（六角）", d.cyl("輸出軸下", 10, 30, [cc, 0, -18]), d.cyl("輸出軸肩下", 12, 15, [cc, 0, 5.6]), d.poly("輸出六角段", 6, 13.8, 22.2, [cc, 0, 20.5]), d.cyl("輸出軸肩上", 12, 18.5, [cc, 0, 42.6]), d.cyl("輸出軸上", 10, 12, [cc, 0, 61]), d.polar("飛輪葉", d.box("單飛輪葉", 24, 8, 5, [cc + 14, 0, -18]), 3, cx=cc), **P(RED), motion=m.rot((cc, 0), "-oo"))
    ring = d.fuse("離合器毛坯", d.cyl("離合器體", 34, 12, [cc, 0, 21]), d.polar("下爪", d.box("下單爪", 4, 6.4, 4, [cc + 11.5, 0, 17.4]), 4, cx=cc), d.polar("上爪", d.box("上單爪", 4, 6.4, 4, [cc + 11.5, 0, 32.6]), 4, cx=cc))
    d.cut("牙嵌離合器", ring, d.poly("六角孔", 6, 14.6, 60, [cc, 0, 0]), d.cut("撥叉槽", d.cyl("槽外", 40, 4, [cc, 0, 25]), d.cyl("槽內", 28, 6, [cc, 0, 24])), **P(YELLOW), motion={**m._mv((cc, 0), "0", "0", "-oo"), "z": "sh"})
    d.cut("換檔撥叉", d.fuse("撥叉毛坯", d.box("叉體", 34, 34, 3.4, [cc + 16, 0, 25.3]), d.box("撥桿", 56, 9, 3.4, [cc + 56, 0, 25.3]), d.ball("撥桿球", 14, [cc + 88, 0, 27])), d.cyl("叉口", 29, 20, [cc, 0, 15]), d.box("叉口直段", 40, 29, 20, [cc - 20, 0, 15]), **P(PURPLE), motion={**m._mv((cc, 0), "0", "0", "0"), "z": "sh"})


R(C, "兩檔常嚙合變速箱", "兩對齒輪永遠嚙合，牙嵌離合器左右滑動，選 2:1 低速檔或 1:1 高速檔。\n動畫會自動換檔，與機車變速箱同原理。", gearbox, dict(間隙=.25))


def differential(d):
    zc = -24
    mo = turn()
    base = d.fuse("座架毛坯", d.rbox("座板", 150, 116, 5, 10, [24, 0, -66]), d.cyl("下軸承", 26, 12, [0, 0, -61.1]), d.box("小齒輪架", 10, 34, 62, [84, 0, -61.1]), *[d.box(f"側柱 {s}", 14, 10, 108, [-6, s * 51, -61.1]) for s in (1, -1)])
    d.cut("座架", base, d.cyl("下軸孔", "10 + 2*間隙", 40, [0, 0, -70]), d.cyl("小齒輪軸孔", "10 + 2*間隙", 40, [70, 0, zc], Y90), *[d.cyl(f"橋螺孔 {s}", 2.6, 14, [-6, s * 51, 36]) for s in (1, -1)], **P(DARK))
    d.cut("上橋", d.fuse("上橋毛坯", d.box("橋板", 14, 112, 6, [-6, 0, 47.1]), d.cyl("橋軸承", 26, 6, [0, 0, 47.1])), d.cyl("上軸孔", "10 + 2*間隙", 40, [0, 0, 30]), *[d.cyl(f"橋孔 {s}", 3.4, 40, [-6, s * 51, 30]) for s in (1, -1)], **P(DARK))
    d.fuse("主動小齒輪", d.lib("小齒", "bevel", [41.3, 0, zc], [0, -90, 180 / 16], m=2.5, z=16, z2=32, b=9, bore=9), d.cyl("小齒輪軸", 10, 66, [44, 0, zc], Y90), d.poly("手把", 8, 34, 8, [103, 0, zc], Y90), **P(RED), motion=turn("x", 2, (0, 0, zc)))
    cage = d.cut("差速殼籠", d.cyl("籠體", 54, 58, [0, 0, -30]), d.cyl("籠內", 46, 52, [0, 0, -27]), d.box("籠窗", 40, 80, 40, [0, 0, -20]), d.cyl("籠軸孔", "10 + 2*間隙", 90, [0, 0, -45]), d.cyl("行星軸孔", 6.1, 90, [-45, 0, 0], Y90))
    ring = d.lib("盆形齒", "bevel", [0, 0, zc - 20], [0, 0, 0], m=2.5, z=32, z2=16, b=9, bore=44)
    d.fuse("盆形齒輪與差速殼", ring, cage, d.tube("連接環", 52, 43.9, 20, [0, 0, -46.5]), **P(YELLOW), motion=mo)
    d.cyl("行星軸", 6, 53, [-26.5, 0, 0], Y90, **P(GREY), motion=mo)
    for s, r in ((1, [0, -90, 180 / 16]), (-1, [0, 90, 180 / 16])):
        d.lib(f"行星傘齒 {s}", "bevel", [s * 12.2, 0, 0], r, m=1.5, z=16, z2=16, b=6, bore=6.5, motion=mo, **P(ORANGE))
    for s, nm, c in ((-1, "左半軸", TEAL), (1, "右半軸", BLUE)):
        d.fuse(nm, d.lib(f"{nm}齒", "bevel", [0, 0, s * 12.2], [0, 0, 0] if s < 0 else [180, 0, 0], m=1.5, z=16, z2=16, b=6, bore=9), d.cyl(f"{nm}桿", 10, 72, [0, 0, 14 if s > 0 else -86]), d.poly(f"{nm}輪", 12, 40, 7, [0, 0, 79 if s > 0 else -92.9]), **P(c), motion=mo)


R(C, "汽車差速器", "小齒輪帶動盆形齒輪，殼內四顆傘齒輪把動力分給左右半軸。\n捏住一側輪子再轉，另一側會加倍轉——車子轉彎靠的就是它。", differential, dict(間隙=.2))


def oldham(d):
    m = Mech(d, up=False)
    e = 7
    m.pt("P", f"{e}*cos(q)^2", f"{e}*cos(q)*sin(q)")
    def axle(n, x, z, up): return d.cyl(n, 10, 30, [x, 0, z])
    d.cut("下軸承架", d.fuse("下架毛坯", d.rbox("下架板", 130, 90, 5, 10), d.cyl("下軸套", 22, 14), *[d.box(f"立柱 {x}{y}", 12, 12, 72, [x, y, 0]) for x in (-56, 56) for y in (-36, 36)]), d.cyl("下軸孔", "10 + 2*間隙", 40, [0, 0, -5]), **P(DARK))
    d.cut("上軸承架", d.fuse("上架毛坯", d.rbox("上架板", 130, 90, 5, 10, [0, 0, 72.2]), d.cyl("上軸套", 22, 14, [e, 0, 63.2])), d.cyl("上軸孔", "10 + 2*間隙", 60, [e, 0, 55]), **P(DARK))
    g = "2*間隙"
    d.fuse("輸入半聯軸器", d.cyl("輸入軸", 10, 34, [0, 0, -14]), d.cyl("輸入盤", 58, 9, [0, 0, 19]), d.box("輸入舌", 58, 9, 7, [0, 0, 27.9]), d.cyl("輸入旋鈕", 34, 7, [0, 0, -20.9]), **P(ORANGE), motion=turn())
    d.cut("中間浮動盤", d.cyl("浮動盤", 58, 16, [e, 0, 28.4]), d.box("下槽", 90, f"9 + {g}", 7.2, [e, 0, 28.3]), d.box("上槽", f"9 + {g}", 90, 9, [e, 0, 37.2]), **P(YELLOW), motion=m._mv((e, 0), "Px", "Py", "q"))
    d.fuse("輸出半聯軸器", d.box("輸出舌", 9, 58, 7, [e, 0, 37.7]), d.cyl("輸出盤", 58, 9, [e, 0, 44.6]), d.cyl("輸出軸", 10, 38, [e, 0, 53.5]), d.polar("輸出指針", d.box("單指針", 26, 7, 4, [e + 13, 0, 87.5]), 3, cx=e), **P(TEAL), motion=turn("z", 1, (e, 0, 0)))


R(C, "歐丹聯軸器展示架", "兩軸平行但錯開 7 mm，浮動盤的十字榫槽讓轉速仍然完全相等。\n看中間盤一邊轉一邊繞小圈，吸收軸心偏差。", oldham, dict(間隙=.2))


def barrel(d):
    m = Mech(d, up=False)
    A, r, z0 = 32, 24, 26
    cuts = [d.cyl(f"溝槽 {i}", 6.8, 12, [*polar(r - 5.5, i * 7.5), round(z0 + A / 2 * (1 - math.cos(math.radians(2 * i * 7.5))), 4)], [0, 90, 0]) for i in range(48)]
    for i in range(48):  # 圓柱軸向轉成徑向
        d.d["nodes"][int(cuts[i][1:]) - 1]["rot"] = [0, 90, 0] if i == 0 else [0, 90, 0]
        d.d["nodes"][int(cuts[i][1:]) - 1].update(pos=[0, 0, d.d["nodes"][int(cuts[i][1:]) - 1]["pos"][2]], rot=[*_radial(i * 7.5)], p={"d": 7.2, "h": 40, "angle": 360})
    d.cut("圓柱凸輪", d.fuse("凸輪毛坯 2", d.cut("凸輪毛坯", d.cyl("滾筒", 2 * r, 70, [0, 0, 8]), *cuts), d.cyl("滾筒芯軸", 2 * r - 11, 70, [0, 0, 8]), d.cyl("下墊", 16, 2.6, [0, 0, 5.5]), d.cyl("上軸", 10, 30, [0, 0, 77.9]), d.box("曲柄臂", 44, 12, 6, [16, 0, 101]), d.cyl("曲柄把", 9, 22, [32, 0, 106.9])), d.cyl("凸輪孔", 8.5, 60), **P(ORANGE), motion=turn())
    y = 40
    d.cut("機座", d.fuse("機座毛坯", d.rbox("座板", 118, 80, 5, 10, [18, 0, 0]), d.cyl("凸輪軸心", 8, 50), d.cyl("導桿 1", 8, 92, [y + 12, 12, 0]), d.cyl("導桿 2", 8, 92, [y + 12, -12, 0])), d.lin("座孔", d.cyl("單座孔", 4.5, 20, [-32, -32, -5]), (2, 100), (2, 64)), **P(DARK))
    d.cut("上橋板", d.fuse("上橋毛坯", d.box("橋板", 76, 40, 6, [24, 0, 87.6]), d.cyl("橋圓", 40, 6, [0, 0, 87.6])), d.cyl("橋軸孔", 10.6, 20, [0, 0, 80]), d.lin("橋桿孔", d.cyl("單橋桿孔", 8.1, 20, [y + 12, -12, 80]), y=(2, 24)), **P(DARK))
    d.cut("往復滑塊", d.fuse("滑塊毛坯", d.box("滑塊體", 24, 44, 16, [y + 12, 0, z0 - 8]), d.cyl("從動銷", 6, 23, [y + 2, 0, z0], YN90), d.box("載台", 22, 44, 5, [y + 28, 0, z0 + 3])), d.lin("滑塊孔", d.cyl("單滑塊孔", "8 + 2*間隙", 40, [y + 12, -12, 5]), y=(2, 24)), **P(TEAL), motion=slide("z", A, 0, 2))


def _radial(a):
    """讓 +Z 指向水平角 a 的固有 XYZ 尤拉角"""
    c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
    y = math.degrees(math.asin(max(-1, min(1, c))))
    x = math.degrees(math.atan2(-s, 0)) if abs(s) > 1e-9 else 0
    return [round(x, 6), round(y, 6), 0]


R(C, "圓柱凸輪往復機構", "滾筒表面的封閉溝槽帶著滑塊上下，每轉一圈往復兩次，不必彈簧回程。\n縫紉機與釣魚捲線器的排線就是這種凸輪。", barrel, dict(間隙=.25))


def trammel(d):
    m = Mech(d, up=False)
    L = 34
    m.pt("X", f"{L}*cos(q+30)", 0); m.pt("Y", 0, f"-{L}*sin(q+30)")
    m.let("ra", "-(q+30)")
    slot = lambda n, a: [d.box(f"{n}上槽", 118, "9 + 2*間隙", 10, [0, 0, 8.6], [0, 0, a]), d.box(f"{n}下槽", 118, "15 + 2*間隙", "4 + 2*間隙", [0, 0, "5 - 間隙"], [0, 0, a])]
    d.cut("十字滑槽座", d.rbox("座板", 126, 126, 13, 14), *slot("橫", 0), *slot("直", 90), **P(WOOD))
    for n, a, c in (("X", 0, RED), ("Y", 90, BLUE)):
        x, y = m.at(n)
        d.fuse(f"滑塊 {n}", d.box(f"滑塊底 {n}", 20, 15, 4, [x, y, 5], [0, 0, a]), d.box(f"滑塊頸 {n}", 20, 9, 4.6, [x, y, 8.9], [0, 0, a]), d.cyl(f"滑塊銷 {n}", 6, 12, [x, y, 13]), **P(c), motion=m.mv(n))
    X, Y = m.at("X"), m.at("Y")
    a = m.ang("Y", "X")
    ux, uy = math.cos(math.radians(a)), math.sin(math.radians(a))
    E = (X[0] + 62 * ux, X[1] + 62 * uy)
    d.cut("橢圓規臂", d.fuse("規臂毛坯", d.box("規臂", 118, 14, 5, [round((Y[0] + E[0]) / 2 - 0 * ux, 4), round((Y[1] + E[1]) / 2, 4), 13.6], [0, 0, a]), d.cyl("臂端圓", 18, 5, [*[round(c, 4) for c in E], 13.6]), d.cyl("握把柱", 12, 26, [*[round(c, 4) for c in E], 18.5])), *[d.cyl(f"臂孔 {n}", "6 + 2*間隙", 20, [*[round(c, 4) for c in m.at(n)], 10]) for n in "XY"], d.cyl("筆孔", 7.6, 80, [*[round(c, 4) for c in E], 0]), **P(YELLOW), motion=m.mv("Y", "X"))


R(C, "阿基米德橢圓規", "兩個滑塊分別走橫槽與直槽，臂端畫出精確橢圓。\n握把中空可插筆，換孔距就能改橢圓長短軸；純轉著玩也很療癒。", trammel, dict(間隙=.25))


def toggle(d):
    m = Mech(d)
    m.crank("A", (-62, 100), 15, 0)
    m.pt("T", 0, 128)
    m.dyad("K", "A", 60, "T", 36, -1)
    m.sl("S", "K", 36, x=0, side=-1)
    fr = d.fuse("機架毛坯", d.box("背板", 60, 170, 5, [0, 62, 0]), d.box("背板左", 80, 60, 5, [-60, 100, 0]), d.box("底座", 176, 12, 70, [-28, -22, -20]), d.box("砧座", 46, 22, 32, [0, -6, 0]), d.cyl("頂銷座", 22, 10.6, [0, 128, 0]), *[d.cut(f"滑軌 {s}", d.box(f"滑軌柱 {s}", 12, 34, 28, [s * 22, 40, 0]), d.box(f"滑軌槽 {s}", 8, 60, 12.6, [s * 16, 40, 10.7])) for s in (1, -1)])
    d.cut("機架", fr, d.cyl("曲柄孔", "10 + 2*間隙", 30, [-62, 100, -5]), d.cyl("頂銷孔", 6.05, 60, [0, 128, -5]), d.box("模穴", 10, 10, 10, [0, 2, 12]))
    m.fin(GREY)
    m.pin("頂銷", "T", 6, 0, 29, motion=False, head=10)
    d.fuse("曲柄輪", d.cyl("曲柄盤", 46, 5, [-62, 100, 5.6]), d.cyl("曲柄軸", 10, 24, [-62, 100, -18]), d.cyl("曲柄銷", 6, 13, [-47, 100, 10.5]))
    m.fin(RED, m.turn((-62, 100)))
    g = "6 + 2*間隙"
    m.bar("推桿", "A", "K", 12, 5, 11.2, BLUE, hole=g)
    m.bar("上肘桿", "T", "K", 16, 5, 16.8, ORANGE, hole=g)
    m.bar("下肘桿", "K", "S", 14, 5, 23.2, YELLOW, hole=g)
    m.pin("肘節銷", "K", 6, 11.2, 30.4, head=10)
    y = m.at("S")[1]
    d.cut("沖頭滑塊", d.fuse("滑塊毛坯", d.box("滑塊", 30, 30, 11.8, [0, y - 11, 11]), d.box("滑塊耳", 13, 16, 11.2, [0, y, 11]), d.box("沖頭", 8, 16, 8, [0, y - 33, 13]), d.cyl("耳銷座", 14, 11.2, [0, y, 11])), d.cyl("滑塊銷孔", 6.05, 60, [0, y, 0]))
    m.fin(TEAL, m.mv("S"))
    m.pin("滑塊銷", "S", 6, 11.4, 30.4, head=10)


R(C, "肘節沖床機構", "兩支肘桿接近拉直時，很小的推力就能產生極大的下壓力。\n沖床、碎石機與快速夾都靠這個原理。", toggle, dict(間隙=.2))


def scroll(d):
    pitch, t = 16, 3
    e = pitch / 2 - t - .28
    def spiral(n, z, h, off):
        def pt(a, k): r = 3.2 + pitch * a / math.tau + k; return (r * math.cos(a + off), r * math.sin(a + off))
        A = [math.tau * 2.35 * i / 110 + .5 for i in range(111)]
        return d.prof(n, [pt(a, -t / 2) for a in A] + [pt(a, t / 2) for a in reversed(A)], h, [0, 0, z])
    d.cut("固定渦卷", d.fuse("固定件毛坯", d.cyl("固定盤", 122, 5), d.tube("外牆", 122, 114, 23), spiral("固定渦線", 4.9, 16, 0)), d.cyl("排氣孔", 7, 20, [0, 0, -5]), d.cyl("進氣口", 11, 30, [0, -48, 13], X90), **P(GREY))
    mo = {**Mech(d, up=False)._mv((0, 0), f"{e}*cos(q)", f"{e}*sin(q)", "0")}
    orb = d.fuse("動渦卷毛坯", d.cyl("動盤", 88, 4.4, [0, 0, 21.4]), spiral("動渦線", 5.4, 16.1, math.pi), d.tube("軸承座", 28, 22.05, 8, [0, 0, 25.7]), d.polar("防轉孔座", d.tube("單防轉孔", 6 + 2 * e + 4.6, 6 + 2 * e + .5, 5, [33, 0, 25.7]), 3), **P(ORANGE), motion=mo)
    d.last(name="動渦卷", pos=[e, 0, 0])
    d.lib("動渦卷軸承 608", "bearing", [e, 0, 26.4], size="608", motion=mo)
    d.cut("機蓋", d.fuse("機蓋毛坯", d.tube("蓋裙", 122, 114, 18, [0, 0, 23.2]), d.cyl("蓋板", 122, 5, [0, 0, 41.1]), d.polar("防轉銷 ×3", d.cyl("單防轉銷", 6, 13.5, [33, 0, 28]), 3)), d.cyl("蓋軸孔", "14 + 2*間隙", 30, [0, 0, 35]), d.cyl("蓋視窗", 26, 20, [0, 0, 60]), d.polar("蓋觀察孔", d.cyl("單觀察孔", 22, 20, [38, 0, 35]), 3, rot=[0, 0, 60]), **P(BLUE))
    d.cut("偏心軸", d.fuse("偏心軸毛坯", d.cyl("偏心銷", 7.95, 8, [e, 0, 26.4]), d.cyl("平衡盤", 30, 5, [0, 0, 34.4]), d.cyl("驅動軸", 14, 24, [0, 0, 39.3]), d.box("把手臂", 48, 14, 6, [14, 0, 56]), d.cyl("把手", 10, 20, [32, 0, 61.9])), d.cyl("輕量孔", 4, 30, [0, 0, 50]), **P(RED), motion=turn())


R(C, "渦卷壓縮機", "動渦卷只繞小圈、不自轉，月牙形氣室從外往內愈縮愈小，把氣體壓到中心。\n冷氣機的核心零件；三支防轉銷維持方向。", scroll, dict(間隙=.2))


def wiper(d):
    m = Mech(d, up=False)
    m.pt("P", -62, 0); m.pt("Q", 62, 0); m.pt("O", 0, -34)
    m.crank("A", (0, -34), 16, 90)
    m.dyad("B", "A", 66, "P", 30, 1)
    m.let("wa", "atan2(By-Py, Bx-Px)")
    m.on("D", "Q", 30, "wa")
    plate = d.fuse("車體板毛坯", d.rbox("車體板", 224, 160, 4, 16, [4, 30, 0]), *[d.cyl(f"軸座 {n}", 15, 5, [*m.at(n), 0]) for n in "PQO"], *[d.cyl(f"軸 {n}", 7, h, [*m.at(n), 0]) for n, h in (("P", 24), ("Q", 24), ("O", 10))])
    glass = [(-92, 34), (92, 34), (76, 100), (-76, 100)]
    d.cut("車體板", plate, d.prof("擋風玻璃凹槽", glass, 5, [0, 0, 3]), **P(DARK))
    m.bar("馬達曲柄", "O", "A", 14, 4, 5.4, RED, hole=("7 + 2*間隙", 0), motion=m.turn((0, -34)), add=[d.cyl("馬達曲柄銷", 5, 4.9, [*[round(c, 4) for c in m.at("A")], 9.3])])
    wx = m.env["wa"]
    for n, b, col in (("P", "B", BLUE), ("Q", "D", TEAL)):
        o, j = m.at(n), m.at(b)
        blade_a = wx + 180 - 0
        ca, sa = math.cos(math.radians(blade_a)), math.sin(math.radians(blade_a))
        tip = lambda r, z: [round(o[0] + r * ca, 4), round(o[1] + r * sa, 4), z]
        d.cut(f"雨刷臂 {n}", d.fuse(f"雨刷臂毛坯 {n}", d.cyl(f"臂根 {n}", 15, 13, [*o, 5.4]), d.box(f"驅動臂 {n}", 30, 11, 4, [round((o[0] + j[0]) / 2, 4), round((o[1] + j[1]) / 2, 4), 5.4 if n == "P" else 5.4], [0, 0, wx]), d.cyl(f"驅動端 {n}", 12, 4, [*[round(c, 4) for c in j], 5.4]), d.cyl(f"驅動銷 {n}", 5, 13.4 if n == "P" else 9, [*[round(c, 4) for c in j], 9.3]), d.box(f"長臂 {n}", 84, 7, 4, tip(42, 19 - .7), [0, 0, blade_a]), d.box(f"膠條 {n}", 62, 3, 12, tip(62, 6.4), [0, 0, blade_a])), d.cyl(f"臂孔 {n}", "7 + 2*間隙", 60, [*o, -5]), **P(col), motion=m.rot(n, "wa"))
    m.bar("馬達連桿", "A", "B", 10, 4, 10, YELLOW, hole="5 + 2*間隙")
    m.bar("同步拉桿", "B", "D", 10, 3.6, 14.4, ORANGE, hole="5 + 2*間隙")


R(C, "汽車雨刷連桿", "一顆馬達經曲柄搖桿帶動左臂，再用平行四邊形拉桿讓右臂完全同步。\n馬達不必反轉，雨刷就會來回擺動。", wiper, dict(間隙=.2))


def googol(d):
    z1, z2 = 8, 80
    cc = "中心距"
    step = "(齒寬 + 2*間隙 + 0.15)"
    zL = lambda expr: f"3 + ({expr})*{step}"
    ztop = f"3 + 層數*{step}"
    col_y = "(模數*41 + 1.5)"
    bore = "軸徑 + 2*間隙"
    cols = (YELLOW, GREEN, TEAL, BLUE, PURPLE, ORANGE, YELLOW, GREEN, TEAL, BLUE)

    d.fuse("機座",
           d.rbox("機座底板", f"{cc} + 模數*82 + 8", f"2*{col_y} + 8", 2.5, 8, [f"{cc}/2", 0, 0]),
           d.cyl("墊高 A", "軸徑 + 2.5", 2.8),
           d.cyl("墊高 B", "軸徑 + 2.5", 2.8, [cc, 0, 0]),
           d.cyl("軸 A", "軸徑", f"{ztop} - 0.85"),
           d.cyl("軸 B", "軸徑", f"{ztop} + 2.4", [cc, 0, 0]),
           *[d.cyl(f"撐柱 {s}", 5, f"{ztop} - 0.05", [f"{cc}/2", f"{s}*{col_y}", 0]) for s in (1, -1)],
           *[d.cyl(f"定位銷 {s}", 3, f"{ztop} + 2.4", [f"{cc}/2", f"{s}*{col_y}", 0]) for s in (1, -1)],
           **P(DARK))

    bridge = d.fuse("上橋毛坯",
                    d.rbox("橋橫條", f"{cc} + 12", 11, 2.5, 4, [f"{cc}/2", 0, ztop]),
                    d.rbox("橋縱條", 9, f"2*{col_y} + 8", 2.5, 4, [f"{cc}/2", 0, ztop]))
    d.cut("上橋板", bridge,
          d.cyl("輸入軸套孔", "4.5 + 2*間隙", 12, [0, 0, f"{ztop} - 3"]),
          d.cyl("軸 B 頂孔", bore, 12, [cc, 0, f"{ztop} - 3"]),
          *[d.cyl(f"定位孔 {s}", "3 + 2*間隙", 12, [f"{cc}/2", f"{s}*{col_y}", f"{ztop} - 3"]) for s in (1, -1)],
          **P(DARK))

    d.fuse("輸入小齒輪",
           d.lib("輸入齒", "spur", [0, 0, zL("層數 - 1")], m="模數", z=z1, h="齒寬", bore=bore, hub_d=0, hub_h=0, key=False, back="背隙", pa="20"),
           d.cyl("輸入軸套", 4.5, 3.65, [0, 0, f"{zL('層數 - 1')} + 齒寬 - 0.05"]),
           d.poly("輸入六角", 6, 3.5, 2.5, [0, 0, f"{ztop} + 3"]),
           **P(ORANGE), motion=turn("z", 1))

    zcrank = f"{ztop} + 3.3"
    d.cut("手搖柄",
          d.fuse("手搖柄毛坯",
                 d.box("搖柄臂", 12, 6, 2, [6, 0, zcrank]),
                 d.cyl("搖柄根", 7, 2, [0, 0, zcrank]),
                 d.cyl("搖柄端", 6, 2, [12, 0, zcrank]),
                 d.cyl("搖柄握把", 4, 7.5, [12, 0, f"{zcrank} + 1.95"])),
          d.poly("搖柄六角孔", 6, "3.5 + 2*間隙", 12, [0, 0, f"{zcrank} - 3"]),
          **P(RED), motion=turn("z", 1))

    a = 0.0
    for k in range(1, 10):
        a = round(360 / z2 * (0.5 - a * z1 / 360), 5)
        odd = k % 2 == 1
        x = cc if odd else 0
        hx = f"{cc} + 模數*28" if odd else "-模數*28"
        big = d.lib(f"第 {k} 級大輪", "spur", [x, 0, zL(f"層數 - {k}")], [0, 0, a], m="模數", z=z2, h="齒寬", bore=bore, hub_d=0, hub_h=0, key=False, back="背隙", pa="20")
        small = d.lib(f"第 {k} 級小輪", "spur", [x, 0, zL(f"層數 - {k + 1}")], [0, 0, a], m="模數", z=z1, h=f"{step} + 0.1", bore=bore, hub_d=0, hub_h=0, key=False, back="背隙", pa="20")
        d.cut(f"第 {k} 級雙層齒輪", d.fuse(f"第 {k} 級毛坯", big, small),
              d.cyl(f"第 {k} 級記號孔", "模數*4.5", "齒寬 + 2", [hx, 0, f"{zL(f'層數 - {k}')} - 1"]),
              **P(cols[k - 1]), motion=turn("z", f"{'-' if odd else ''}1/{10**k}", (x, 0, 0)))

    ox = "(層數 % 2)*中心距"
    ohx = "(層數 % 2)*(中心距 + 模數*28) - (1 - 層數 % 2)*模數*28"
    big10 = d.lib("輸出大輪", "spur", [ox, 0, zL("0")], [0, 0, "2.04545 + max(0, 2 - 層數)*0.20455"], m="模數", z=z2, h="齒寬", bore=bore, hub_d=0, hub_h=0, key=False, back="背隙", pa="20")
    d.cut("輸出齒輪", big10,
          d.cyl("輸出記號孔", "模數*4.5", "齒寬 + 2", [ohx, 0, f"{zL('0')} - 1"]),
          **P(cols[9]), motion=turn("z", "(-1)^層數/10^層數", (ox, 0, 0)))


R(C, "Googol 齒輪組 10 級", "10 組 10:1（8:80 齒）雙層齒輪在雙軸間交替疊層減速，總減速比達 10¹⁰:1。\n改「層數」（1～10）並隱藏多餘雙層齒輪即可組裝任意層數；各級雙層齒輪規格完全相同，全零件免支撐列印。", googol, dict(層數=10, 模數=0.625, 齒寬=2.25, 軸徑=2.0, 間隙=.2, 背隙=.1, 中心距="模數*44"))


def wolfram(d):
    s, p1, r1, p2, r2, n = 12, 18, 48, 15, 45, 3
    ro = "公轉半徑"
    od = f"模數*{r1} + 2.5*模數 + 10"
    id_base = f"模數*{r1} + 2.5*模數"
    h = "齒寬"
    bore = "軸徑 + 0.5"

    # 1. 固定外殼（下內齒環 48T）
    d.fuse("固定外殼（48T）",
           d.lib("下內齒環", "ringgear", [0, 0, 4.2], [0, 0, 180 / r1], m="模數", z=r1, h=h, wall=5, back="背隙"),
           d.tube("外殼下環", od, id_base, 4.3),
           d.tube("底座法蘭", f"{od} + 8", id_base, 2.4),
           **P(BLUE))

    # 2. 太陽輪（輸入 12T，含頂部手轉六角軸）
    sun = d.lib("太陽輪齒", "spur", [0, 0, 4.6], m="模數", z=s, h=h, bore=0, hub_d=0, hub_h=0, key=False, back="背隙", pa="20")
    d.fuse("太陽輪（輸入 12T）",
           sun,
           d.poly("輸入六角鈕", 6, "模數*8.5", f"2*{h} + 13", [0, 0, 4.6]),
           **P(YELLOW), motion=turn("z", 1))

    # 3. 複合行星輪 ×3（下 18T + 上 15T，免支撐）
    g1 = d.lib("下行星齒 18T", "spur", [ro, 0, 4.6], [0, 0, 180 / p1], m="模數", z=p1, h=f"{h} + 0.1", bore=bore, hub_d=0, hub_h=0, key=False, back="背隙", pa="20")
    g2 = d.lib("上行星齒 15T", "spur", [ro, 0, f"4.6 + {h}"], [0, 0, 0], m="模數", z=p2, h=f"{h} + 0.1", bore=bore, hub_d=0, hub_h=0, key=False, back="背隙", pa="20")
    cp = d.fuse("複合行星輪", g1, g2)
    d.polar(f"複合行星輪 ×{n}", cp, n, **P(ORANGE), motion={"kind": "planet", "axis": "z", "cx": 0, "cy": 0, "cz": 0, "ratio": "1/5", "spin": "-1/3"})

    # 4. 行星架（浮動均載，公轉 1/5）
    d.fuse("行星架",
           d.cyl("架盤", f"2*{ro} + 軸徑 + 6", 3.8),
           d.polar("行星軸",
                   d.fuse("行星軸單",
                          d.cyl("軸柱", "軸徑", f"2*{h} + 4.8", [ro, 0, 0]),
                          d.cyl("軸墊", "軸徑 + 3", 4.4, [ro, 0, 0])),
                   n),
           **P(RED), motion=turn("z", "1/5"))

    # 5. 輸出內齒環（上內齒環 45T，輸出 1/45）
    z2 = f"5.2 + {h}"
    d.fuse("輸出內齒環（45T）",
           d.lib("上內齒環", "ringgear", [0, 0, z2], [0, 0, 0], m="模數", z=r2, h=h, wall="5 + 1.5*模數", back="背隙"),
           d.tube("輸出上環", od, f"2*{ro} + 模數*10", 3.2, [0, 0, f"{z2} + {h} - 0.1"]),
           d.box("輸出指標", 8, 5, 3.2, [f"({od})/2 + 2", 0, f"{z2} + {h} - 0.1"]),
           **P(TEAL), motion=turn("z", "1/45"))


R(C, "3K 差動行星減速機 45:1", "進階複合行星（Wolfram 3K）機構：固定下內齒環 48 齒、輸出上內齒環 45 齒，三組 18T/15T 雙層行星輪同軸咬合。\n同尺寸單級即可達 45:1 高減速比，上方開窗可觀察行星輪公轉與自轉；全零件免支撐列印。", wolfram, dict(模數=1.6, 齒寬=8, 軸徑=6, 背隙=.2, 公轉半徑="模數*15", 減速比=45))
