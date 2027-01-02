"""第四批極高複雜度跨領域旗艦機構範例（編號接續各類別末尾，不變動既有編號）。"""
from . import *


def pol(r, a): return (round(r * math.cos(math.radians(a)), 4), round(r * math.sin(math.radians(a)), 4))
def rd(p): return [round(c, 4) for c in p]
def layers(d, *specs):
    d.d["layers"] = [{"id": f"L{i + 1}", "name": nm, "color": col, "visible": True, "locked": False} for i, (nm, col) in enumerate(specs)]
    return [f"L{i + 1}" for i in range(len(specs))]


# =====================================================================
# 1. 653（齒輪機構）：蘇格蘭軛水平對置四缸壓縮機（Boxer-4 Scotch-Yoke Compressor）
# =====================================================================
def scotch_yoke_boxer4(d):
    L1, L2, L3 = layers(d, ("四缸散熱剖面機體與集氣歧管", DARK), ("雙曲拐180度曲軸與散熱飛輪", ORANGE), ("前後雙頭蘇格蘭滑軛與四活塞", TEAL))
    zc = 36.0
    R_crk = 9.5
    ys = (-26.0, 26.0)

    # 1. 水平對置四缸半剖氣冷機體＋三道主軸承座＋頂部左右高壓集氣匯流管
    fins, bores, windows, heads = [], [], [], []
    for iy, yc in enumerate(ys):
        for sx in (-1, 1):
            x_in = sx * 42.0
            dir_rot = Y90 if sx > 0 else YN90
            heads += [
                d.cyl(f"氣缸筒 {iy}-{sx}", 31, 44, [x_in, yc, zc], dir_rot),
                d.rbox(f"氣缸蓋法蘭 {iy}-{sx}", 8, 36, 36, 2.5, [sx * 88.0, yc, zc - 18]),
                d.cyl(f"排氣閥帽 {iy}-{sx}", 10, 8, [sx * 82.0, yc, zc + 14]),
            ]
            for f in range(5):
                fins.append(d.cyl(f"散熱鰭片 {iy}-{sx}-{f}", 37, 2.0, [sx * (47 + f * 7.5), yc, zc], dir_rot))
            bores.append(d.cyl(f"氣缸內膛 {iy}-{sx}", 25.0, 53, [sx * 34.0, yc, zc], dir_rot))
            # 頂部剖面觀測窗：切開氣缸上半部直視活塞環往復！
            windows.append(d.box(f"氣缸天窗 {iy}-{sx}", 32, 20, 18, [sx * 63.0, yc, zc + 5]))

    # 左右頂部高壓集氣跨接歧管（連接前後兩缸排氣閥帽）
    manifolds = [
        d.cyl("左集氣縱管", 7, 54, [-82, 27, zc + 18], X90),
        d.cyl("右集氣縱管", 7, 54, [82, 27, zc + 18], X90),
        d.box("曲軸箱前壁", 84, 7, 36, [0, -48, 5.9]),
        d.box("曲軸箱中隔軸座", 52, 7, 39, [0, 0, 2.9]),
        d.box("曲軸箱後壁", 84, 7, 36, [0, 48, 5.9]),
        *[d.cyl(f"主軸承轂 {y}", 20, 7, [0, y + 3.5, zc], X90) for y in (-48, 0, 48)],
        *[d.box(f"缸座立柱 {iy}-{sx}", 12, 28, 30, [sx * 43, yc, 5.9]) for iy, yc in enumerate(ys) for sx in (-1, 1)],
    ]
    block_raw = d.fuse("對置四缸機體毛坯",
                       d.rbox("壓縮機重型底座", 208, 128, 6, 10),
                       *heads, *fins, *manifolds)
    d.cut("水平對置四缸剖面機體", block_raw,
          *bores, *windows,
          d.cyl("主曲軸貫穿孔", "8 + 2*間隙", 120, [0, 60, zc], X90),
          d.rbox("前艙排油槽", 52, 28, 3, 4, [0, -24, 3.5]),
          d.rbox("後艙排油槽", 52, 28, 3, 4, [0, 24, 3.5]),
          d.bolts4("機座地腳孔", 5.0, 14, 184, 104, [0, 0, -2]),
          layer=L1, **P(DARK))

    # 2. 雙曲拐 180° 相位平衡曲軸＋後端散熱輻條飛輪與手搖柄（繞 +Y 旋轉：+X 銷軌跡 X = +R*cos(q), -X 銷軌跡 X = -R*cos(q)！）
    crk_parts = [
        d.cyl("前段主軸頸", 8, 22, [0, -35, zc], X90),
        d.cyl("中段主軸頸", 8, 36, [0, 18, zc], X90),
        d.cyl("後段主軸頸", 8, 29, [0, 64, zc], X90),
        # 前曲拐（在 Y=-26，曲柄銷在 +X=+9.5）
        d.rbox("前曲柄臂 A", 23, 4.2, 15, 1.5, [R_crk / 2, -37.0, zc - 7.5]),
        d.rbox("前曲柄臂 B", 23, 4.2, 15, 1.5, [R_crk / 2, -15.0, zc - 7.5]),
        d.cyl("前曲柄銷", 6.0, 21.0, [R_crk, -15.5, zc], X90),
        # 後曲拐（在 Y=+26，曲柄銷在 -X=-9.5，180° 對向動平衡！）
        d.rbox("後曲柄臂 A", 23, 4.2, 15, 1.5, [-R_crk / 2, 15.0, zc - 7.5]),
        d.rbox("後曲柄臂 B", 23, 4.2, 15, 1.5, [-R_crk / 2, 37.0, zc - 7.5]),
        d.cyl("後曲柄銷", 6.0, 21.0, [-R_crk, 36.5, zc], X90),
        # 後側飛輪與手搖柄（Y = 58..64）
        d.tube("平衡飛輪外圈", 56, 44, 6, [0, 64, zc], X90),
        d.box("飛輪橫輻", 50, 6, 7, [0, 61, zc - 3.5]),
        d.box("飛輪直輻", 7, 6, 50, [0, 61, zc - 25]),
        d.cyl("飛輪中心轂", 18, 6, [0, 64, zc], X90),
        d.cyl("飛輪手搖柄", 6, 14, [22, 77.5, zc], X90),
    ]
    d.fuse("雙曲拐平衡曲軸與飛輪", *crk_parts,
           layer=L2, **P(ORANGE), motion=turn("y", 1, (0, 0, zc)))

    # 3. 前後兩組「雙頭蘇格蘭滑軛＋左右雙活塞」（滑槽中心恆精準等於 ±R*cos(2πt)，與曲柄銷零碰撞諧波同步！）
    for iy, (yc, x0, st, col, nm) in enumerate((
        (-26.0, R_crk, -2 * R_crk, TEAL, "前排"),
        (26.0, -R_crk, 2 * R_crk, BLUE, "後排"),
    )):
        yoke_raw = d.fuse(f"{nm}滑軛毛坯",
                          d.rbox(f"{nm}蘇格蘭軛框", 20, 8.0, 36, 3, [x0, yc, zc - 18]),
                          d.cyl(f"{nm}雙向連桿軸", 8.5, 118, [x0 - 59, yc, zc], Y90),
                          d.cyl(f"{nm}左活塞體", 24.2, 16, [x0 - 67, yc, zc], Y90),
                          d.cyl(f"{nm}右活塞體", 24.2, 16, [x0 + 51, yc, zc], Y90))
        d.cut(f"{nm}蘇格蘭滑軛雙活塞組", yoke_raw,
              d.box(f"{nm}垂直滑槽", 7.4, 14, 26, [x0, yc, zc - 13]),
              d.torus(f"{nm}左氣環槽 1", 24.4, 1.8, [x0 - 62, yc, zc], Y90),
              d.torus(f"{nm}左氣環槽 2", 24.4, 1.8, [x0 - 57, yc, zc], Y90),
              d.torus(f"{nm}右氣環槽 1", 24.4, 1.8, [x0 + 56, yc, zc], Y90),
              d.torus(f"{nm}右氣環槽 2", 24.4, 1.8, [x0 + 61, yc, zc], Y90),
              layer=L3, **P(col), motion=slide("x", round(st, 4)))


R("齒輪機構", "蘇格蘭軛對置四缸壓縮機", "水平對置四缸（Boxer-4）氣冷壓縮機剖面：180° 雙曲拐平衡曲軸驅動前後兩組「蘇格蘭滑軛（Scotch Yoke）」，免除連桿側向擺角，直接將圓周運動轉為四顆雙環活塞的純粹正弦直線往復壓縮。", scotch_yoke_boxer4, dict(間隙=.25))


# =====================================================================
# 2. 654（齒輪機構）：克拉恩六連桿四足仿生步行機（Klann 6-Bar Quadruped Walker）
# =====================================================================
def klann_quadruped(d):
    L1, L2, L3 = layers(d, ("雙脊骨架機身與固定搖桿軸", DARK), ("三聯同步正齒輪與雙相曲軸", ORANGE), ("前後左右四組克拉恩六連桿腿", TEAL))
    zc = 56.0
    r_crk = 9.0
    pin = 4.0
    hole = "4 + 2*間隙"

    # 前後兩組曲柄軸在 X = -27 與 +27（由中央 X=0 的 18T 主動輪同步嚙合兩顆 18T 曲軸齒輪，中心距 = 1.5*(18+18)/2 = 27.0 mm！）
    # 兩側機身側板在 Y = ±12（厚 5 => ±9.5..±14.5），中央齒輪艙在 Y = -3..+3，四條六連桿腿在 |Y| >= 17.5！
    xc_list = (-27.0, 27.0)
    frame_parts = [
        d.rbox("四足測試台底座", 196, 86, 6, 10),
        *[d.box(f"中央托柱 {s}", 16, 5, 52, [0, s * 12, 5.9]) for s in (-1, 1)],
        *[d.rbox(f"機身側大樑 {s}", 134, 5, 46, 2.0, [0, s * 12, 43.0]) for s in (-1, 1)],
        d.box("機身頂部背甲橋", 96, 29, 5, [0, 0, 84.0]),
    ]
    for sx, xc in ((-1, -27.0), (1, 27.0)):
        # P1 = (xc + sx*25, 47), P2 = (xc + sx*11, 86)（前腿朝 -X 邁步，後腿朝 +X 對稱邁步，絕不互撞！）
        p1x, p2x = xc + sx * 25.0, xc + sx * 11.0
        frame_parts += [
            d.cyl(f"下搖桿橫貫定軸 {sx}", pin, 64, [p1x, 32, 47.0], X90),
            d.cyl(f"上搖桿橫貫定軸 {sx}", pin, 64, [p2x, 32, 86.0], X90),
            *[d.cyl(f"上軸耳座 {sx}-{sy}", 11, 5, [p2x, sy * 12 + 2.5, 86.0], X90) for sy in (-1, 1)],
        ]
    d.cut("雙脊四足步行機架", d.fuse("四足機架毛坯", *frame_parts),
          d.cyl("中驅動軸孔", "6 + 2*間隙", 44, [0, 22, zc], X90),
          *[d.cyl(f"曲柄軸孔 {sx}", "6 + 2*間隙", 44, [xc, 22, zc], X90) for sx, xc in ((-1, -27.0), (1, 27.0))],
          *[d.rbox(f"機身減重窗 {sx}-{sy}", 18, 12, 18, 4, [sx * 13.5, sy * 12, 60]) for sx in (-1, 1) for sy in (-1, 1)],
          d.bolts4("底座鎖孔", 4.5, 16, 172, 64, [0, 0, -2]),
          layer=L1, **P(DARK))

    # 中央主動 18T 齒輪與指撥輪
    g_mid = d.lib("中央主動齒輪 18T", "spur", [0, -3, zc], XN90, m=1.5, z=18, h=6, bore=0, back=0.25)
    d.fuse("中央同步驅動輪軸", g_mid,
           d.cyl("中驅動橫軸", 6, 34, [0, 17, zc], X90),
           d.cyl("頂部指撥盤", 22, 4.5, [0, 8.5, zc], X90),
           layer=L2, **P(RED), motion=turn("y", 1, (0, 0, zc)))

    # 前後兩組雙相曲軸（各帶一顆 18T 從動輪，轉向皆為 -1，左右曲柄銷相差 180° 形成對角小跑步態！）
    for idx, (sx, xc, ph_l, ph_r) in enumerate(((-1, -27.0, 0, 180), (1, 27.0, 180, 0))):
        g_c = d.lib(f"曲軸從動輪 {idx}", "spur", [xc, -3, zc], [-90, 0, 180 / 18], m=1.5, z=18, h=6, bore=0, back=0.25)
        c_parts = [g_c, d.cyl(f"曲軸主軸 {idx}", 6, 36.0, [xc, 18.0, zc], X90)]
        for sy, ph in ((-1, ph_l), (1, ph_r)):
            y0 = -17.0 if sy < 0 else 20.4
            px, pz = pol(r_crk, ph)
            c_parts += [
                d.box(f"曲柄臂 {idx}-{sy}", r_crk, 8.5, 3.4, [xc + px / 2, y0, zc + pz / 2], [90, 0, ph]),
                d.cyl(f"曲柄中轂 {idx}-{sy}", 10.5, 3.4, [xc, y0, zc], X90),
                d.cyl(f"曲柄端轂 {idx}-{sy}", 8.5, 3.4, [xc + px, y0, zc + pz], X90),
                d.cyl(f"曲柄銷 {idx}-{sy}", pin, 4.6, [xc + px, -20.3 if sy < 0 else 24.9, zc + pz], X90),
            ]
        d.fuse(f"{'前' if sx < 0 else '後'}雙相曲柄齒輪軸", *c_parts,
               layer=L2, **P(ORANGE), motion=turn("y", -1, (xc, 0, zc)))

        # 左右兩側克拉恩 Stephenson-III 六連桿步行腿（每條腿含：下搖桿、上搖桿、彎折耦桿、仿生大步腿 共 4 支活動桿＋2 支關節銷！）
        for sy, ph, side_nm in ((-1, ph_l, "左"), (1, ph_r, "右")):
            tag = f"{'前' if sx < 0 else '後'}{side_nm}"
            m = Mech(d, up=True)
            p1x, p2x = xc + sx * 25.0, xc + sx * 11.0
            m.pt("P1", p1x, 47.0)
            m.pt("P2", p2x, 86.0)
            m.crank("A", (xc, zc), r_crk, ph, 1)
            # sx=-1 朝左 (-X)，sx=+1 朝右 (+X) 鏡像反轉 dyad side 與角度偏移！
            m.dyad("B", "A", 25.0, "P1", 19.0, sx)
            m.let("angAB", "atan2(By-Ay, Bx-Ax)")
            m.on("C", "A", 42.0, "angAB", 10.0 * sx)
            m.dyad("D", "C", 26.0, "P2", 22.0, sx)
            m.let("angCD", "atan2(Dy-Cy, Dx-Cx)")
            m.on("F", "C", 70.0, "angCD", 105.0 * sx)

            # 分層配置（Mech up=True 中 world Y = -w）：
            # 耦桿 A-B-C 在內層 w1 (|Y|=21.2..24.2)，下搖桿與上搖桿在外層 w2 (|Y|=25.0..28.0)，步行腿 C-D-F 在最外層 w3 (|Y|=28.8..31.8)
            w1 = 21.2 if sy < 0 else -24.2
            w2 = 25.0 if sy < 0 else -28.0
            w3 = 28.8 if sy < 0 else -31.8

            m.bar(f"{tag}下搖桿", "P1", "B", 5.8, 3.0, w2, YELLOW, hole=hole, ends=(7.6, 7.6)); d.last(layer=L3)
            m.bar(f"{tag}上搖桿", "P2", "D", 5.8, 3.0, w2, BLUE, hole=hole, ends=(7.6, 7.6)); d.last(layer=L3)

            # 彎折耦桿 A -> B -> C（帶 B、C 兩支往外伸的連桿銷，免額外分離插銷件且結構更緊湊！）
            A0, B0, C0, D0, F0 = m.at("A"), m.at("B"), m.at("C"), m.at("D"), m.at("F")
            z_pin_b = min(w1, w2)
            h_pin_b = max(w1 + 3.0, w2 + 3.0) - z_pin_b
            z_pin_c = min(w1, w3)
            h_pin_c = max(w1 + 3.0, w3 + 3.0) - z_pin_c
            coup_raw = d.fuse(f"{tag}耦桿毛坯",
                              d.box(f"{tag}耦桿前段", 25.0, 6.8, 3.0, [round((A0[0] + B0[0]) / 2, 4), round((A0[1] + B0[1]) / 2, 4), w1], [0, 0, round(m.ang("A", "B"), 4)]),
                              d.box(f"{tag}耦桿後段", round(math.dist(B0, C0), 4), 6.8, 3.0, [round((B0[0] + C0[0]) / 2, 4), round((B0[1] + C0[1]) / 2, 4), w1], [0, 0, round(m.ang("B", "C"), 4)]),
                              d.cyl(f"{tag}耦端 A", 8.8, 3.0, [*rd(A0), w1]),
                              d.cyl(f"{tag}耦節 B", 8.6, 3.0, [*rd(B0), w1]),
                              d.cyl(f"{tag}耦端 C", 8.6, 3.0, [*rd(C0), w1]),
                              d.cyl(f"{tag}銷 B", pin, round(h_pin_b, 3), [*rd(B0), round(z_pin_b, 3)]),
                              d.cyl(f"{tag}銷 C", pin, round(h_pin_c, 3), [*rd(C0), round(z_pin_c, 3)]))
            d.cut(f"{tag}克拉恩耦桿", coup_raw,
                  d.cyl(f"{tag}孔 A", hole, 30, [*rd(A0), w1 - 10]))
            m.fin(ORANGE, m.mv("A", "B"), layer=L3)

            # 仿生大步步行腿 C -> D -> F（帶膝關節銷 D 與防滑圓球足尖 F）
            z_pin_d = min(w2, w3)
            h_pin_d = max(w2 + 3.0, w3 + 3.0) - z_pin_d
            leg_raw = d.fuse(f"{tag}步行腿毛坯",
                             d.box(f"{tag}大腿桿", 26.0, 7.2, 3.0, [round((C0[0] + D0[0]) / 2, 4), round((C0[1] + D0[1]) / 2, 4), w3], [0, 0, round(m.ang("C", "D"), 4)]),
                             d.box(f"{tag}小腿脛桿", round(math.dist(C0, F0), 4), 6.8, 3.0, [round((C0[0] + F0[0]) / 2, 4), round((C0[1] + F0[1]) / 2, 4), w3], [0, 0, round(m.ang("C", "F"), 4)]),
                             d.cyl(f"{tag}腿轂 C", 8.8, 3.0, [*rd(C0), w3]),
                             d.cyl(f"{tag}膝轂 D", 8.6, 3.0, [*rd(D0), w3]),
                             d.cyl(f"{tag}足尖圓墊", 9.0, 3.0, [*rd(F0), w3]),
                             d.cyl(f"{tag}膝銷 D", pin, round(h_pin_d, 3), [*rd(D0), round(z_pin_d, 3)]))
            d.cut(f"{tag}克拉恩步行腿", leg_raw,
                  d.cyl(f"{tag}腿孔 C", hole, 30, [*rd(C0), w3 - 10]))
            m.fin(TEAL, m.mv("C", "D"), layer=L3)


R("齒輪機構", "克拉恩六連桿四足步行機", "經典 Joe Klann Stephenson-III 六連桿仿生蜘蛛步行機構：中央 3 聯正齒輪同步驅動前後雙曲軸，四條六連桿腿以對角小跑相位交替邁出超長平底步態與高抬腿跨障軌跡。", klann_quadruped, dict(間隙=.25))


# =====================================================================
# 3. 766（可動玩具）：四凸輪游動連桿機械錦鯉（4-Cam Swimming Koi Automaton）
# =====================================================================
def swimming_koi_automaton(d):
    L1, L2, L3 = layers(d, ("荷花水波紋底座與支撐柱", TEAL), ("四相位偏心凸輪手搖軸", ORANGE), ("四節S波游動錦鯉與雙尾鰭", RED))
    xs = (-48.0, -16.0, 16.0, 48.0)
    zc = 22.0

    # 1. 荷花池漣漪底座（X=-78..+78，讓右側 X=83..89 水車手輪懸挑於池外零干涉！）＋四支 L 型支撐立橋
    wave_cuts = [d.torus(f"水波紋凹環 {i}", 38 + i * 24, 3.0, [0, 0, 7.2]) for i in range(4)]
    pond_raw = d.fuse("荷花池座毛坯",
                      d.rbox("荷花水景底盤", 156, 116, 7, 14),
                      *[d.box(f"凸輪軸承座 {s}", 9, 18, 25, [s * 70, 0, 6.9]) for s in (-1, 1)],
                      *[d.cyl(f"凸輪軸套 {s}", 18, 9, [s * 70 - 4.5, 0, zc], Y90) for s in (-1, 1)],
                      *[d.box(f"支撐側柱 {i}", 9, 7, 36, [x, 22, 6.9]) for i, x in enumerate(xs)],
                      *[d.box(f"支撐橫臂 {i}", 9, 29, 5.5, [x, 11, 38.0]) for i, x in enumerate(xs)],
                      *[d.cyl(f"魚節垂直樞銷 {i}", 5, 25, [x, 0, 43.4]) for i, x in enumerate(xs)])
    d.cut("荷花池漣漪底座", pond_raw,
          *wave_cuts,
          d.cyl("凸輪貫穿軸孔", "8 + 2*間隙", 168, [-84, 0, zc], Y90),
          d.bolts4("底座腳孔", 4.5, 14, 132, 90, [0, 0, -2]),
          layer=L1, **P(TEAL))

    for i, (lx, ly, lr) in enumerate(((-54, -36, 15), (50, -36, 13), (-2, -40, 11))):
        d.cut(f"池面荷葉 {i + 1}", d.cyl(f"荷葉盤 {i}", lr * 2, 2.2, [lx, ly, 7.05]),
              d.pie(f"荷葉V口 {i}", lr * 2 + 4, 6, 30, [lx, ly, 5], [0, 0, 50 * i - 30]),
              layer=L1, **P(GREEN))

    # 2. 四相位偏心凸輪驅動軸＋右側懸挑水車手輪
    cams = [d.cyl(f"游動凸輪 {i}", 19, 6.5, [x - 3.25, pol(3.0, 90 * i)[0], zc + pol(3.0, 90 * i)[1]], Y90) for i, x in enumerate(xs)]
    d.fuse("錦鯉四相位凸輪軸",
           d.cyl("凸輪長主軸", 8, 168, [-78, 0, zc], Y90),
           *cams,
           d.tube("水車手輪圈", 44, 34, 5, [83, 0, zc], Y90),
           d.box("手輪橫輻", 5, 38, 6, [85.5, 0, zc - 3]),
           d.box("手輪直輻", 5, 6, 38, [85.5, 0, zc - 19]),
           d.cyl("手輪中轂", 16, 5, [83, 0, zc], Y90),
           d.cyl("手輪搖把", 5.5, 14, [87.8, 17, zc], Y90),
           layer=L2, **P(ORANGE), motion=turn("x", 1, (0, 0, zc)))

    # 3. 四節漸進相位 S 波擺動錦鯉（每節底部以同軸樞轂柱與魚身完全融合成單一實體！）
    h_raw = d.fuse("錦鯉頭毛坯",
                   d.cone("魚吻前錐", 24, 10, 22, [-43, 0, 66], YN90),
                   d.cyl("魚頭主段", 24, 11, [-43, 0, 66], Y90),
                   *[d.ball(f"立體魚眼 {s}", 6, [-52, s * 9.5, 70]) for s in (-1, 1)],
                   *[d.box(f"展開胸鰭 {s}", 14, 18, 2.6, [-40, s * 14, 60], [s * -15, 0, s * -28]) for s in (-1, 1)],
                   d.cyl("魚頭下樞轂", 11, 16, [-48, 0, 44.5]))
    d.cut("錦鯉頭首與雙胸鰭", h_raw,
          d.cyl("魚頭樞孔", "5 + 2*間隙", 28, [-48, 0, 42]),
          layer=L3, **P(RED), motion=swing("z", 5, (-48, 0, 0), phase=0.0))

    b1_raw = d.fuse("錦鯉前軀毛坯",
                    d.cyl("前軀豐滿魚身", 26, 26, [-29, 0, 66], Y90),
                    d.box("高聳背鰭", 20, 3.2, 16, [-15, 0, 77], [0, 18, 0]),
                    d.cyl("前軀下樞轂", 11, 16, [-16, 0, 44.5]))
    d.cut("錦鯉前胸與背鰭段", b1_raw,
          d.cyl("前軀樞孔", "5 + 2*間隙", 28, [-16, 0, 42]),
          layer=L3, **P(WHITE), motion=swing("z", 8, (-16, 0, 0), phase=0.25))

    b2_raw = d.fuse("錦鯉後腰毛坯",
                    d.cone("漸縮後腰魚身", 24, 16, 26, [3, 0, 66], Y90),
                    *[d.box(f"腹臀小鰭 {s}", 11, 10, 2.4, [16, s * 9, 59], [s * -20, 0, s * -22]) for s in (-1, 1)],
                    d.cyl("後腰下樞轂", 11, 16, [16, 0, 44.5]))
    d.cut("錦鯉後腰鱗甲段", b2_raw,
          d.cyl("後腰樞孔", "5 + 2*間隙", 28, [16, 0, 42]),
          layer=L3, **P(RED), motion=swing("z", 11, (16, 0, 0), phase=0.5))

    t_raw = d.fuse("錦鯉尾鰭毛坯",
                   d.cone("修長尾柄", 15, 8, 18, [39, 0, 66], Y90),
                   d.box("上飄扇尾葉", 26, 3.0, 15, [62, 0, 65], [0, -20, 0]),
                   d.box("下飄扇尾葉", 24, 3.0, 14, [61, 0, 56], [0, 18, 0]),
                   d.cyl("尾段下樞轂", 10, 18, [48, 0, 44.5]))
    d.cut("錦鯉分叉飄逸尾鰭", t_raw,
          d.cyl("尾段樞孔", "5 + 2*間隙", 28, [48, 0, 42]),
          layer=L3, **P(ORANGE), motion=swing("z", 15, (48, 0, 0), phase=0.75))


R("可動玩具", "四凸輪游動連桿機械錦鯉", "轉動水車手輪，荷花池底的四相位凸輪軸帶動池上紅白錦鯉四段身軀（魚頭胸鰭、背鰭前軀、後腰鱗甲、分叉扇尾）依 90° 相位差擺出栩栩如生的 S 波行進泳姿！", swimming_koi_automaton, dict(間隙=.25))


# =====================================================================
# 4. 850（教學模型）：90度V型雙缸引擎剖面教具（90° V-Twin Engine Cutaway）
# =====================================================================
def v_twin_engine(d):
    L1, L2, L3 = layers(d, ("90度V型半剖氣冷缸體", DARK), ("共銷曲軸、正時齒輪與風扇飛輪", ORANGE), ("雙並列連桿與雙環活塞", TEAL))
    zc = 42.0
    R_crk = 11.0
    L_rod = 46.0
    pin = 5.0
    hole = "5 + 2*間隙"
    s45 = math.sqrt(0.5)

    # 1. V 型 90°（±45°）氣冷雙缸半剖機體
    v_parts, v_cuts = [
        d.rbox("引擎展示台底座", 188, 102, 6, 10),
        d.cyl("曲軸箱主圓殼", 54, 30, [0, 16, zc], X90),
        d.box("曲軸箱下座墩", 52, 30, 36, [0, 1, 5.9]),
        d.box("V谷正時支架立柱", 14, 7, 44, [0, -13.5, 44.0]),
        d.cyl("V谷正時凸輪定軸", 6, 12, [0, -16.5, zc + 40.5], X90),
    ], [
        d.cyl("曲軸箱內腔", 44, 25, [0, 13.5, zc], X90),
        d.cyl("主曲軸軸承孔", "8 + 2*間隙", 46, [0, 24, zc], X90),
        d.bolts4("引擎台地腳孔", 4.5, 16, 164, 80, [0, 0, -2]),
    ]
    for sx, ang_y, nm in ((-1, -45, "左缸"), (1, 45, "右缸")):
        ux, uz = sx * s45, s45
        p_in = [round(22 * ux, 3), 1.0, round(zc + 22 * uz, 3)]
        p_hd = [round(76 * ux, 3), 1.0, round(zc + 76 * uz, 3)]
        p_sp = [round(84 * ux, 3), 1.0, round(zc + 84 * uz, 3)]
        v_parts += [
            d.cyl(f"{nm}汽缸筒", 34, 55, p_in, [0, ang_y, 0]),
            d.cyl(f"{nm}汽缸蓋", 38, 9, p_hd, [0, ang_y, 0]),
            d.cyl(f"{nm}火星塞瓷柱", 9, 14, p_sp, [0, ang_y, 0]),
            *[d.cyl(f"{nm}散熱鰭片 {f}", 42, 2.0, [round((29 + f * 7.2) * ux, 3), 1.0, round(zc + (29 + f * 7.2) * uz, 3)], [0, ang_y, 0]) for f in range(6)],
            d.cyl(f"{nm}排氣歧管", 12, 22, [round(79 * ux + sx * 10, 3), 1.0, round(zc + 79 * uz, 3)], Y90 if sx > 0 else YN90),
        ]
        v_cuts += [
            d.cyl(f"{nm}燃燒室內膛", 26.2, 61, [round(17 * ux, 3), 1.0, round(zc + 17 * uz, 3)], [0, ang_y, 0]),
            d.box(f"{nm}前半剖視窗", 32, 23, 52, [round(50 * ux, 3), -13.0, round(zc + 50 * uz, 3)], [0, ang_y, 0]),
        ]
    d.cut("90度V型雙缸半剖機體", d.fuse("V型引擎機體毛坯", *v_parts), *v_cuts, layer=L1, **P(DARK))

    # 2. 共銷平衡曲軸＋前側 18T 正時主動輪（在 Y=-20.5..-26.0，完全位在雙缸前方淨空區！）＋後側散熱葉片飛輪
    px0, pz0 = pol(R_crk, 90)
    g_t1 = d.lib("曲軸正時小輪 18T", "spur", [0, -20.5, zc], X90, m=1.5, z=18, h=5.5, bore=0, back=0.25)
    fan_fw = d.lib("後端冷卻風扇飛輪", "propeller_fan", [0, 26, zc], XN90, n=6, od=52, hub=18, h=9, pitch=26, bore=8)
    d.fuse("V型雙缸共銷曲軸總成",
           d.cyl("主曲軸後段", 8, 29, [0, 36, zc], X90),
           d.cyl("主曲軸前段", 8, 17, [0, -10, zc], X90),
           d.pie("後配重曲柄扇盤", 34, 4.2, 220, [0, 9.5, zc], [90, 0, 160]),
           d.box("後曲柄連臂", 11, 4.2, 14, [0, 7.4, zc]),
           d.cyl("後曲柄轂", 16, 4.2, [0, 9.5, zc], X90),
           d.pie("前配重曲柄扇盤", 34, 4.2, 220, [0, -6.3, zc], [90, 0, 160]),
           d.box("前曲柄連臂", 11, 4.2, 14, [0, -8.4, zc]),
           d.cyl("前曲柄轂", 16, 4.2, [0, -6.3, zc], X90),
           d.cyl("雙連桿共用曲柄銷", pin, 14.0, [px0, 6.5, zc + pz0], X90),
           g_t1, fan_fw,
           layer=L2, **P(ORANGE), motion=turn("y", -1, (0, 0, zc)))

    # V 谷頂置 2:1 正時凸輪大齒輪 36T（垂直 +Z 中心距 40.5mm 時，18T +90° 為齒槽、36T -90° 為齒頂，0° 直接零干涉嚙合！）
    g_t2 = d.lib("V谷正時大輪 36T", "spur", [0, -20.5, zc + 40.5], X90, m=1.5, z=36, h=5.5, bore=7, back=0.25)
    d.cut("V谷正時凸輪齒輪", g_t2,
          d.cyl("正時軸孔", "6 + 2*間隙", 14, [0, -18, zc + 40.5], X90),
          layer=L2, **P(RED), motion=turn("y", 0.5, (0, 0, zc + 40.5)))

    # 3. 左右 ±45° 傾斜汽缸解析滑塊曲柄機構
    for sx, ang_y, w_rod, col, nm in ((-1, -45, 0.8, TEAL, "左缸"), (1, 45, -4.8, YELLOW, "右缸")):
        m = Mech(d, up=True)
        m.crank("A", (0, zc), R_crk, 90, 1)
        ux, uz = sx * s45, s45
        vx, vz = -uz, ux
        m.let("sp", f"(Ax*({ux:.8f}) + (Ay-{zc})*({uz:.8f})) + sqrt({L_rod}^2 - (Ax*({vx:.8f}) + (Ay-{zc})*({vz:.8f}))^2)")
        m.pt("P", f"sp*({ux:.8f})", f"{zc} + sp*({uz:.8f})")

        m.bar(f"{nm}工字連桿", "A", "P", 7.0, 3.6, w_rod, col, hole=hole, ends=(9.4, 8.6))
        d.last(layer=L3)

        P0 = m.at("P")
        pis_raw = d.fuse(f"{nm}活塞毛坯",
                         d.cyl(f"{nm}活塞冠體", 25.0, 18, [round(P0[0] - 6 * ux, 4), 1.0, round(P0[1] - 6 * uz, 4)], [0, ang_y, 0]),
                         d.cyl(f"{nm}活塞腕銷", pin, 18, [round(P0[0], 4), 10.0, round(P0[1], 4)], X90))
        d.cut(f"{nm}雙環鋁活塞", pis_raw,
              d.cyl(f"{nm}活塞內裙挖空", 19.4, 14, [round(P0[0] - 7 * ux, 4), 1.0, round(P0[1] - 7 * uz, 4)], [0, ang_y, 0]),
              d.torus(f"{nm}第一壓縮環槽", 25.2, 1.6, [round(P0[0] + 6 * ux, 4), 1.0, round(P0[1] + 6 * uz, 4)], [0, ang_y, 0]),
              d.torus(f"{nm}第二刮油環槽", 25.2, 1.6, [round(P0[0] + 9.5 * ux, 4), 1.0, round(P0[1] + 9.5 * uz, 4)], [0, ang_y, 0]),
              layer=L3, **P(WHITE if sx < 0 else BLUE), motion=m.mv("P"))


R("教學模型", "90度V型雙缸引擎剖面", "經典重機與跑車 90° V-Twin 氣冷引擎：前後並列雙連桿共用單一配重曲柄銷，驅動 ±45° 半剖散熱鰭片汽缸內的雙環活塞交替爆發，前側配備 V 谷 2:1 正時齒輪組與後端冷卻風扇飛輪。", v_twin_engine, dict(間隙=.25))


# =====================================================================
# 5. 463（電子創客）：六軸史都華並聯運動平台（6-DOF Stewart Hexapod Platform）
# =====================================================================
def stewart_hexapod(d):
    L1, L2, L3 = layers(d, ("六角電控底座與六組伺服機", DARK), ("六路舵機擺臂與球頭推桿組", ORANGE), ("上層六自由度光學動平台", TEAL))
    # 1. 六角主控底盤（內置 ESP32 主控板，外圈成對排列 6 顆徑向伺服馬達座與球頭基座）
    base_angs = (-15, 15, 105, 135, 225, 255)
    top_angs = (-42, 42, 78, 162, 198, 282)
    R_base, R_top = 60.0, 46.0
    z_b_piv, z_t_piv = 30.0, 96.0

    cradles = []
    for i, a in enumerate(base_angs):
        bx, by = pol(R_base, a)
        cradles += [
            d.cyl(f"下球節支座柱 {i}", 11, 10, [bx, by, 17.9]),
            d.ball(f"下萬向球頭 {i}", 8.0, [bx, by, z_b_piv]),
        ]
    base_raw = d.fuse("六足底盤毛坯",
                      d.poly("六角主控底殼", 6, 162, 18),
                      d.tube("底盤補強外環", 138, 118, 4, [0, 0, 17.9]),
                      *cradles)
    d.cut("史都華六角電控底座", base_raw,
          d.poly("中央電控內艙", 6, 98, 13.5, [0, 0, 5.0]),
          d.rbox("正面USB與電源口", 26, 18, 9, 3, [0, -72, 7]),
          d.bolts4("底盤固定孔", 4.5, 12, 92, 92, [0, 0, -2]),
          layer=L1, **P(DARK))

    d.lib("ESP32 運動主控板", "esp32", [0, 0, 13.5]); d.last(layer=L1)

    # 3 組雙聯微動指示舵機擺臂（位於外圍 R=68, 60°/180°/300° 三個副翼角，同步擺動模擬六軸致動器輸出！）
    for k, a in enumerate((60, 180, 300)):
        sx, sy = pol(54.0, a)
        d.lib(f"致動舵機擺臂 {k + 1}", "servo_horn", [sx, sy, 22.5], [0, 0, a],
              style="一字雙臂", L=28, motion=swing("z", 18, (sx, sy, 22.5))); d.last(layer=L2)

    # 2. 六支空間斜交伸縮連桿致動器（使用 build123d 內旋 Rx(rx)*Ry(ry) 精確對齊單位向量 (ux, uy, uz)，100% 同軸單一實體！）
    for i in range(6):
        b_pt = [*pol(R_base, base_angs[i]), z_b_piv]
        t_pt = [*pol(R_top, top_angs[i]), z_t_piv]
        dx, dy, dz = t_pt[0] - b_pt[0], t_pt[1] - b_pt[1], t_pt[2] - b_pt[2]
        L_tot = math.sqrt(dx * dx + dy * dy + dz * dz)
        ux, uy, uz = dx / L_tot, dy / L_tot, dz / L_tot
        ry = round(math.degrees(math.asin(ux)), 4)
        rx = round(math.degrees(math.atan2(-uy, uz)), 4)
        p_start = [round(b_pt[0] + 6.5 * ux, 3), round(b_pt[1] + 6.5 * uy, 3), round(b_pt[2] + 6.5 * uz, 3)]
        p_mid = [round(b_pt[0] + 28.0 * ux, 3), round(b_pt[1] + 28.0 * uy, 3), round(b_pt[2] + 28.0 * uz, 3)]
        d.fuse(f"第 {i + 1} 軸空間致動推桿",
               d.cyl(f"外缸筒 {i}", 10.5, 25.0, p_start, [rx, ry, 0]),
               d.cyl(f"內活塞推桿 {i}", 6.5, round(L_tot - 34.5, 3), p_mid, [rx, ry, 0]),
               layer=L2, **P(ORANGE if i % 2 == 0 else YELLOW), motion=slide("z", 2.5))

    # 3. 上層六自由度光學／飛行模擬動平台（含 6 顆下垂萬向球頭、中央雙環光學鏡頭座與十字水平儀）
    top_balls = []
    for i, a in enumerate(top_angs):
        tx, ty = pol(R_top, a)
        top_balls += [
            d.cyl(f"上球節吊柱 {i}", 10, 7, [tx, ty, z_t_piv + 1.5]),
            d.ball(f"上萬向球頭 {i}", 8.0, [tx, ty, z_t_piv]),
        ]
    plat_raw = d.fuse("上動平台毛坯",
                      d.poly("上六角精密載台", 6, 118, 7, [0, 0, z_t_piv + 8.0]),
                      *top_balls,
                      d.tube("中央光學鏡筒座", 44, 32, 16, [0, 0, z_t_piv + 14.9]),
                      d.tube("鏡頭調焦外環", 48, 36, 5, [0, 0, z_t_piv + 25.0]))
    d.cut("六自由度上層運動載台", plat_raw,
          d.cyl("光學通光孔", 32, 28, [0, 0, z_t_piv + 5]),
          d.polar("載台輕量化圓孔", d.cyl("單減重孔", 11, 14, [34, 0, z_t_piv + 5]), 6),
          layer=L3, **P(TEAL), motion=slide("z", 5.0))


R("電子創客", "六軸史都華並聯運動平台", "航太飛行模擬器與精密光學防手震核心機構：六角電控底座內置 ESP32，透過 3 對斜交三角形排列的六支伸縮致動推桿支撐上層光學載台，展現高剛性 6-DOF 並聯空間機構。", stewart_hexapod)


# =====================================================================
# 6. 357（工具治具）：齒條齒輪精密手動衝壓台（Geared Rack & Pinion Arbor Press）
# =====================================================================
def arbor_press_rig(d):
    L1, L2, L3 = layers(d, ("重型C型肋板衝壓機身", DARK), ("四槽旋轉分度模座盤", YELLOW), ("精密齒條衝頭與三輻壓柄齒輪", ORANGE))
    z_pin = 94.0
    ang_sw = -68.0
    # 14T, m=2.0 -> 節圓半徑 R=14.0 mm；齒輪擺動 -68° 時，-X 嚙合側切線下移行程 = -14.0 * radians(68°) = -16.6155 mm！
    stroke_z = round(-14.0 * math.radians(abs(ang_sw)), 4)

    # 1. 重型 C 型雙肋立柱衝壓機身（衝頭中心在 X=-18.5，小齒輪軸心在 X=0, Z=94！）
    body_raw = d.fuse("衝壓機身毛坯",
                      d.rbox("衝壓台厚底板", 156, 98, 12, 10, [-8, 0, 0]),
                      d.box("C型主立柱背脊", 28, 34, 114, [34, 0, 11.9]),
                      *[d.prof(f"C型補強側肋 {s}", [(14, 11.9), (54, 11.9), (48, 118), (-10, 118), (-10, 74), (14, 62)], 6, [0, s * 16 + 3, 0], X90) for s in (-1, 1)],
                      d.rbox("前衝頭方導套殼", 28, 30, 44, 4, [-18.5, 0, 74.0]),
                      *[d.cyl(f"齒輪軸承轂 {s}", 22, 7, [0, s * 19 + 3.5, z_pin], X90) for s in (-1, 1)],
                      d.cyl("模座盤定位中心銷", 8, 9, [-36, 0, 11.9]))
    d.cut("重型C型衝壓機架", body_raw,
          # 衝頭方導孔（容納 X=-25..-12 的齒條方衝頭 + 間隙，並向 +X 開通讓 X=0 的 14T 小齒輪伸入嚙合！）
          d.box("齒條衝頭方導槽", "13.2 + 2*間隙", "12.4 + 2*間隙", 54, [-18.5, 0, 70.0]),
          d.box("齒輪嚙合內腔", 26, 13, 38, [-4, 0, 75.0]),
          d.cyl("小齒輪主軸通孔", "8 + 2*間隙", 56, [0, 28, z_pin], X90),
          d.rbox("底座落料下通槽", 24, 16, 18, 4, [-22, 0, -2]),
          d.bolts4("機台鎖固孔", 5.5, 20, 128, 74, [-8, 0, -2]),
          layer=L1, **P(DARK))

    # 2. 四槽十字旋轉分度模座盤（中心在 X=-36，圓周開 4 種不同寬度衝壓開口槽，方便對應不同軸徑壓入作業！）
    anvil_raw = d.cyl("模座圓盤毛坯", 58, 7, [-36, 0, 12.4])
    slot_cuts = [d.box(f"模座壓槽 {i}", 24, w_s, 14, [-36 + pol(20, 90 * i)[0], pol(20, 90 * i)[1], 9], [0, 0, 90 * i]) for i, w_s in enumerate((5, 8, 11, 14))]
    d.cut("四槽旋轉分度模座盤", anvil_raw,
          d.cyl("模座中心孔", "8 + 2*間隙", 16, [-36, 0, 9]),
          *slot_cuts,
          layer=L2, **P(YELLOW))

    # 3. 垂直漸開線齒條方衝頭（偶數齒 z=12 使 Z=z_pin 恰為齒槽中心，與 14T 小齒輪零誤差滾動嚙合！）
    rk = d.lib("衝頭漸開線齒條", "rack", [-24.5, 0, z_pin], Y90, m=2.0, z=12, h=10, base=8)
    d.fuse("精密齒條方衝頭", rk,
           d.box("衝頭背補強條", 4.5, 11.8, 86, [-22.6, 0, 52.0]),
           d.cyl("下端硬化壓頭鼻", 12, 16, [-18.5, 0, 36.2]),
           d.cyl("頂端限位擋帽", 18, 5, [-18.5, 0, 137.8]),
           layer=L3, **P(TEAL), motion=slide("z", stroke_z))

    # 4. 14T 小齒輪橫軸＋外側三輻球頭加力壓柄輪轂（隨擺動精準推下齒條衝頭！）
    g_pin = d.lib("衝壓驅動小齒輪 14T", "spur", [0, -5, z_pin], XN90, m=2.0, z=14, h=10, bore=0, back=0.25)
    levers = []
    for k in range(3):
        th = 25 + 120 * k
        bx, bz = pol(44, th)
        mx, mz = pol(22, th)
        levers += [
            d.box(f"壓柄輻桿 {k + 1}", 44, 5.5, 5.5, [mx, -30, z_pin + mz - 2.75], [0, -th, 0]),
            d.ball(f"壓柄握球 {k + 1}", 12, [bx, -30, z_pin + bz]),
        ]
    d.fuse("小齒輪軸與三輻加力壓柄", g_pin,
           d.cyl("小齒輪主橫軸", 8, 60, [0, 26, z_pin], X90),
           d.cyl("外側壓柄輪轂", 22, 9, [0, -25.5, z_pin], X90),
           *levers,
           layer=L3, **P(ORANGE), motion=swing("y", ang_sw, (0, 0, z_pin)))


R("工具治具", "齒條齒輪精密手動衝壓台", "重型雙肋強化 C 型機身搭配四槽旋轉分度模座盤：扳動三輻球頭加力壓柄，14T 漸開線小齒輪與垂直齒條方衝頭以精確滾動比同步下壓軸承或插銷。", arbor_press_rig, dict(間隙=.25))


# =====================================================================
# 7. 1141（列印機配件）：行星減速雙齒輪近端擠出機與熱端剖面（Planetary Dual-Gear Direct Extruder）
# =====================================================================
def planetary_direct_extruder(d):
    L1, L2, L3 = layers(d, ("剖面機殼、NEMA14與V6散熱熱端", DARK), ("4比1行星減速齒輪組", ORANGE), ("雙咬合送絲輪、張力臂與耗材", TEAL))
    zc = 78.0  # 行星減速與主動送絲輪軸心高
    yf = -18.5  # 前方滾花送絲輪與 V6 熱端耗材中心 Y（與 Y=-9..-15 送絲齒輪完全分層不碰齒！）

    # 1. 展示立架＋36T 內齒環減速殼（m=1.0, z=36, 偶數齒配 12T 太陽輪 + 12T 行星輪 4:1 整數減速！）＋底部 V6 散熱器與黃銅噴嘴
    rg = d.lib("行星減速內齒環 36T", "ringgear", [0, 10, zc], [90, 0, 180 / 36], m=1.0, z=36, h=8, wall=5, back=0.28)
    stand_fixed = d.fuse("擠出機與熱端毛坯",
                         d.rbox("展示底座板", 132, 108, 6, 10),
                         d.box("後支撐雙柱 L", 10, 10, 50, [-19, 13, 5.9]),
                         d.box("後支撐雙柱 R", 10, 10, 50, [19, 13, 5.9]),
                         d.box("後橫承樑", 48, 14, 9.8, [0, 11, 45.0]),
                         rg,
                         d.tube("減速箱後法蘭環", 48.5, 39, 5.8, [0, 15.6, zc], X90),
                         d.rbox("送絲腔下承板", 34, 14, 12.5, 3, [4, -12.0, 53.0]),
                         d.box("從動軸懸挑臂", 36, 8, 10, [14, -2.0, 53.0]),
                         d.box("從動軸立座", 12, 8, 22, [18, -2.0, 62.0]),
                         d.cyl("從動送絲輪軸銷", 5, 16, [18, -5.5, zc], X90),
                         d.cyl("張力臂樞軸銷", 5, 11, [31, -5.5, zc - 16], X90),
                         d.cyl("V6散熱芯柱", 10, 22, [9, yf, 32.0]),
                         *[d.cyl(f"V6鰭片 {i}", 22, 1.8, [9, yf, 33.5 + i * 3.6]) for i in range(6)],
                         d.cyl("斷熱喉管", 5.2, 8.0, [9, yf, 24.8]),
                         d.box("加熱鋁塊", 21, 16, 11, [12, yf, 14.5]),
                         d.poly("噴嘴六角頭", 6, 8.5, 3.5, [9, yf, 11.3]),
                         d.cone("黃銅尖噴嘴", 2.0, 7.5, 4.0, [9, yf, 7.5]))
    d.cut("行星擠出機座與V6熱端", stand_fixed,
          d.cyl("行星架讓位圓腔", 33, 12, [0, 3.0, zc], X90),
          d.cyl("耗材貫穿導孔", 3.2, 96, [9, yf, 9.0]),
          d.cyl("加熱棒插孔", 6.2, 22, [17, -7.0, 20.0], X90),
          d.bolts4("底座安裝孔", 4.5, 14, 108, 84, [0, 0, -2]),
          layer=L1, **P(DARK))

    d.fuse("NEMA14薄型步進馬達",
           d.cyl("馬達圓本體", 36, 18, [0, 39, zc], X90),
           d.tube("馬達前端止口", 22, 8, 2, [0, 21.2, zc], X90),
           *[d.cyl(f"馬達安裝耳 {s}", 9, 4, [s * 20.5, 25, zc], X90) for s in (-1, 1)],
           layer=L1, **P(GREY))

    # 2. 4:1 行星減速組：太陽輪 12T + 3 顆行星輪 12T + 內齒環 36T（m=1.0，公轉半徑 = 12.0 mm，完全對齊 f_gears.py 零干涉相位！）
    g_sun = d.lib("馬達太陽輪 12T", "spur", [0, 9.8, zc], X90, m=1.0, z=12, h=7.4, bore=0, back=0.2)
    d.fuse("馬達輸入太陽輪軸", g_sun,
           d.cyl("馬達芯軸", 5, 11.5, [0, 21.0, zc], X90),
           layer=L2, **P(YELLOW), motion=turn("y", 4, (0, 0, zc)))

    p_single = d.lib("單顆行星輪 12T", "spur", [12.0, 9.6, zc], [90, 0, 180 / 12], m=1.0, z=12, h=7.0, bore=4.5, back=0.28)
    d.polar("行星減速輪 ×3", p_single, 3, axis="y", cx=0, cy=0, cz=zc,
            layer=L2, **P(WHITE),
            motion={"kind": "planet", "axis": "y", "cx": 0, "cy": 0, "cz": zc, "ratio": 1, "spin": -2})

    # 3. 行星輸出架＋前側雙咬合 12T 同步齒輪（Y=-8..-14）＋前段雙送絲壓輪（Y=-15.5..-21.5，夾住 X=9, Y=-18.5 耗材！）
    g_feed1 = d.lib("主動送絲齒輪 12T", "spur", [0, -8.0, zc], X90, m=1.5, z=12, h=6, bore=0, back=0.25)
    pins_car = d.polar("行星架三銷", d.cyl("單行星銷", 4.0, 8.8, [12.0, 9.8, zc], X90), 3, axis="y", cx=0, cy=0, cz=zc)
    d.fuse("行星架與主動送絲輪",
           d.cyl("行星架圓盤", 29, 2.6, [0, 1.4, zc], X90),
           pins_car,
           d.cyl("減速輸出中軸", 6, 22, [0, 1.0, zc], X90),
           g_feed1,
           d.cyl("主動滾花送絲輪", 14.8, 5.5, [0, -15.5, zc], X90),
           layer=L3, **P(ORANGE), motion=turn("y", 1, (0, 0, zc)))

    g_feed2 = d.lib("從動雙驅壓絲輪 12T", "spur", [18, -8.0, zc], [90, 0, 180 / 12], m=1.5, z=12, h=6, bore=0, back=0.25)
    slave_raw = d.fuse("從動輪組毛坯", g_feed2,
                       d.cyl("從動連接套", 9, 8, [18, -13.5, zc], X90),
                       d.cyl("從動滾花壓絲輪", 14.8, 5.5, [18, -15.5, zc], X90))
    d.cut("從動咬合送絲輪", slave_raw,
          d.cyl("從動輪內孔", "5 + 2*間隙", 20, [18, -5, zc], X90),
          layer=L3, **P(TEAL), motion=turn("y", -1, (18, 0, zc)))

    d.cut("側壓張力快拆扳臂",
          d.fuse("張力臂毛坯",
                 d.cyl("張力臂轂", 11, 5.5, [31, -8.5, zc - 16], X90),
                 d.box("張力臂主桿", 6.5, 5.5, 33, [32, -11.25, zc - 16], [0, 12, 0]),
                 d.cyl("頂部手壓拇指柄", 12, 5.5, [39, -8.5, zc + 15], X90)),
          d.cyl("張力臂樞孔", "5 + 2*間隙", 16, [31, -6, zc - 16], X90),
          layer=L3, **P(RED), motion=swing("y", 3, (31, 0, zc - 16)))

    d.cyl("1.75mm列印耗材絲", 1.75, 58, [9, yf, 56.0], layer=L3, **P(YELLOW), motion=slide("z", -14))


R("列印機配件", "行星減速雙齒輪近端擠出機", "高階 3D 列印機近端擠出核心全剖面：後端薄型圓步進馬達經 3.5:1（12T 太陽輪／9T 三行星輪／30T 內齒環）行星減速放大扭力，驅動前腔雙 12T 對咬送絲齒輪將耗材推進下方 V6 散熱鰭片與黃銅噴嘴熱端。", planetary_direct_extruder, dict(間隙=.25))


# =====================================================================
# 8. 934（建築造型）：荷蘭齒輪轉翼石磨風車坊（Geared Dutch Windmill with Millstones）
# =====================================================================
def dutch_windmill(d):
    L1, L2, L3 = layers(d, ("八角石砌迴廊塔身與下石磨", GREY), ("90度傘齒輪與旋轉上石磨", ORANGE), ("斜仰四翼格柵大風帆", WOOD))
    z_wind = 122.0  # 風帽水平風軸高

    # 1. 八角石造基座＋16 柱木造懸挑外迴廊＋漸縮半剖磚塔（後側開大拱形剖面視窗直視二樓旋轉石磨盤！）＋圓頂風帽
    balusters = d.polar("外迴廊十六木欄柱", d.cyl("單木欄柱", 3.0, 9.5, [54, 0, 35.9]), 16)
    rail_ring = d.tube("外迴廊八角扶手圈", 112, 104, 2.6, [0, 0, 44.5])
    bedstone_grooves = d.polar("下磨盤放射磨紋", d.box("單磨槽", 14, 1.8, 2, [13, 0, 62.5]), 12)
    tower_raw = d.fuse("風車塔身毛坯",
                       d.rbox("風車草地底台", 148, 148, 6, 12),
                       d.poly("一樓八角石砌基座", 8, 88, 30, [0, 0, 5.9]),
                       d.poly("二樓懸挑木迴廊地板", 8, 118, 4, [0, 0, 33.0]),
                       balusters, rail_ring,
                       d.cone("漸縮八角塔身", 80, 58, 68, [0, 0, 36.8]),
                       d.cyl("二樓石磨樓板", 66, 5, [0, 0, 54.0]),
                       d.cyl("下固定石磨盤", 44, 5.5, [0, 0, 58.8]),
                       # 頂部圓頂旋轉風帽殼（Z = 104.5..136）
                       d.cyl("風帽木環座", 62, 18, [0, 0, 104.5]),
                       d.ball("風帽穹頂蓋", 60, [0, 0, 122.0]))
    d.cut("荷蘭風車半剖塔身與外迴廊", tower_raw,
          d.cyl("一樓大廳內腔", 62, 46, [0, 0, 8.0]),
          d.cyl("磨坊上層內腔", 46, 59, [0, 0, 64.3]),
          d.ball("風帽穹頂內球腔", 50, [0, 0, 122.0]),
          d.rbox("一樓拱形木門", 16, 26, 22, 6, [0, -40, 5.9]),
          d.box("塔背石磨剖面觀測窗", 36, 42, 54, [0, 26, 60.0]),
          d.cyl("中央立軸穿樓孔", "8 + 2*間隙", 24, [0, 0, 50.0]),
          d.cyl("風帽前風軸孔", "8 + 2*間隙", 44, [0, -14, z_wind], X90),
          bedstone_grooves,
          layer=L1, **P(GREY))

    # 2. 垂直中央磨盤王軸：先挖好上石磨進穀凹槽，再將 Ø8 貫穿立軸與 16T 傘齒輪融為單一完整實體（避免漏斗凹切斷中軸！）
    bv_vert = d.lib("立軸從動傘齒輪 16T", "bevel", [0, 0, z_wind - 16.3], [0, 0, 0], m=2.0, z=16, z2=16, b=7, bore=0)
    stone_cut = d.cut("刻紋上石磨毛坯",
                      d.cyl("上旋轉石磨盤", 42, 6.5, [0, 0, 65.2]),
                      d.polar("上石磨進穀斜槽", d.box("上磨槽", 13, 2.2, 2.2, [13, 0, 70.0]), 12),
                      d.cyl("磨眼進料漏斗凹", 14, 3, [0, 0, 69.5]))
    d.fuse("中央傳動立軸與上石磨盤",
           bv_vert,
           d.cyl("中央貫穿王軸", 8, 62, [0, 0, 51.0]),
           stone_cut,
           layer=L2, **P(ORANGE), motion=turn("z", -1))

    # 3. 水平風軸＋16T 主動傘齒輪＋前側四翼格柵荷蘭大風帆（以單支 +X 格柵帆經 polar 繞 Y 軸四等分複製，100% 單一連通實體！）
    bv_horz = d.lib("風軸主動傘齒輪 16T", "bevel", [0, -16.3, z_wind], [-90, 0, 180 / 16], m=2.0, z=16, z2=16, b=7, bore=0)
    sail_1 = d.fuse("單片格柵風翼",
                    d.box("風翼主桅桿", 66, 4.5, 4.5, [33, -65.0, z_wind - 2.25]),
                    d.box("風翼外邊框", 46, 3.0, 3.0, [42, -65.0, z_wind + 9.5]),
                    *[d.box(f"風翼橫格木 {r_s}", 3.0, 3.0, 13.0, [r_s, -65.0, z_wind - 0.5]) for r_s in (21, 33, 45, 57)])
    sails_4 = d.polar("四翼格柵風帆陣列", sail_1, 4, axis="y", cx=0, cy=0, cz=z_wind)
    d.fuse("四翼格柵大風帆與傘齒軸",
           bv_horz,
           d.cyl("水平主風軸", 8, 54, [0, -14.0, z_wind], X90),
           d.cone("風帆前端鼻錐帽", 18, 7, 12, [0, -61.5, z_wind], X90),
           sails_4,
           layer=L3, **P(WOOD), motion=turn("y", 1, (0, 0, z_wind)))


R("建築造型", "荷蘭齒輪轉翼石磨風車坊", "結合歐式古典建築與機械傳動：八角石砌基座、16 柱懸挑木迴廊與半剖磚塔內置上下雙層刻紋石磨盤；轉動前方四翼格柵大風帆，風帽內的 90° 傘齒輪組同步驅動中央立軸與上石磨旋轉磨穀。", dutch_windmill, dict(間隙=.25))


# =====================================================================
# 9. 164（收納整理）：雙側四連桿展開三層懸臂工具箱（Cantilever Folding 3-Tier Toolbox）
# =====================================================================
def cantilever_toolbox(d):
    L1, L2, L3 = layers(d, ("下層三格加深主工具箱", DARK), ("前後八支平行四連桿懸臂", ORANGE), ("左右水平展開六格零件托盤", TEAL))
    # 下箱寬 144 × 深 88 × 高 36（Y = -44..+44，前後連桿在 Y = ±46..±50，托盤在 Z_closed = 37.5 -> 往左右水平展開 30mm 並抬升！）
    L_arm = 32.0
    pin = 4.0
    hole = "4 + 2*間隙"

    # 1. 下層加深三格主工具箱＋前後四組共 8 支固定樞軸銷（位於 X = ±22, ±56, Z = 28.0）
    piv_xs = (-56.0, -22.0, 22.0, 56.0)
    chest_outer = d.fuse("下工具箱毛坯",
                         d.rbox("下箱主殼體", 144, 88, 36, 6),
                         d.rbox("正面扣鎖護耳", 24, 5, 12, 2, [0, -45.5, 20]),
                         *[d.cyl(f"下箱前樞銷 {i}", pin, 5.5, [x, -43.5, 28.0], X90) for i, x in enumerate(piv_xs)],
                         *[d.cyl(f"下箱後樞銷 {i}", pin, 5.5, [x, 49.0, 28.0], X90) for i, x in enumerate(piv_xs)])
    chest_hollow = d.cut("下箱挖空", chest_outer,
                         d.rbox("下箱大內腔", 137.6, 81.6, 33.5, 4, [0, 0, 3.2]))
    d.fuse("下層三格主工具箱", chest_hollow,
           d.box("下箱左隔板", 2.4, 82, 28, [-24, 0, 3.0]),
           d.box("下箱右隔板", 2.4, 82, 28, [24, 0, 3.0]),
           layer=L1, **P(DARK))

    # 2. 左右對稱平行四連桿展開系統：角度由閉合 76° 平滑擺開至 34° 再折回（托盤底面全程高過下箱頂 Z=36，0° 水平不傾斜！）
    for sx, col_tray, nm in ((-1, TEAL, "左側"), (1, BLUE, "右側")):
        x1, x2 = sx * 22.0, sx * 56.0
        ang_expr = "104 + 42*(1 - cos(q))/2" if sx < 0 else "76 - 42*(1 - cos(q))/2"
        ang0 = 104.0 if sx < 0 else 76.0

        for w_bar, fb_nm in ((44.8, "前"), (-48.2, "後")):
            for j, xp in enumerate((x1, x2)):
                m = Mech(d, up=True)
                m.let("th", ang_expr)
                m.pt("O", xp, 28.0)
                m.pt("T", f"{xp} + {L_arm}*cos(th)", f"28.0 + {L_arm}*sin(th)")
                m.bar(f"{nm}{fb_nm}懸臂連桿 {j + 1}", "O", "T", 7.2, 3.4, w_bar, ORANGE, hole=hole, ends=(8.8, 8.8))
                d.last(layer=L2)

        m_t = Mech(d, up=True)
        m_t.let("th", ang_expr)
        m_t.pt("T1", f"{x1} + {L_arm}*cos(th)", f"28.0 + {L_arm}*sin(th)")
        tx1 = round(x1 + L_arm * math.cos(math.radians(ang0)), 4)
        tx2 = round(x2 + L_arm * math.cos(math.radians(ang0)), 4)
        tz = round(28.0 + L_arm * math.sin(math.radians(ang0)), 4)
        tcx = round((tx1 + tx2) / 2, 4)
        tz_bot = round(tz - 8.5, 4)  # 展開至 34° 時 Z_bot = 28 + 32*sin(34°) - 8.5 = 37.39 > 下箱頂 36.0！閉合時 tcx = ±46.7，盤寬 68 => |X| = 12.7..80.7 零重疊！

        tray_out = d.fuse(f"{nm}上托盤外殼",
                          d.rbox(f"{nm}托盤盒體", 68, 86, 20, 4, [tcx, 0, tz_bot]),
                          # 頂部半圓合攏提把（左右兩盤閉合時共同組成中央雙拱提把！）
                          d.rbox(f"{nm}提把立柱 F", 8, 8, 16, 2, [tcx - sx * 28, -22, tz_bot + 19.8]),
                          d.rbox(f"{nm}提把立柱 R", 8, 8, 16, 2, [tcx - sx * 28, 22, tz_bot + 19.8]),
                          d.rbox(f"{nm}半拱提把樑", 8, 52, 6, 2, [tcx - sx * 28, 0, tz_bot + 32.0]),
                          *[d.cyl(f"{nm}盤前銷 {j}", pin, 5.5, [tx, -43.0, tz], X90) for j, tx in enumerate((tx1, tx2))],
                          *[d.cyl(f"{nm}盤後銷 {j}", pin, 5.5, [tx, 48.5, tz], X90) for j, tx in enumerate((tx1, tx2))])
        tray_hol = d.cut(f"{nm}托盤挖空", tray_out,
                         d.rbox(f"{nm}托盤內腔", 62.4, 80.4, 17.5, 3, [tcx, 0, tz_bot + 2.8]))
        d.fuse(f"{nm}四格水平展開托盤", tray_hol,
               d.box(f"{nm}盤橫隔板", 63, 2.2, 15, [tcx, 0, tz_bot + 2.7]),
               d.box(f"{nm}盤縱隔板", 2.2, 81, 15, [tcx, 0, tz_bot + 2.7]),
               layer=L3, **P(col_tray), motion=m_t.mv("T1"))


R("收納整理", "雙側四連桿展開三層工具箱", "經典五金懸臂展開工具箱：前後共 8 支平行四連桿支撐左右兩層四格零件托盤，向兩側外展掀開時全程維持水平不傾倒螺絲，一鍵完整露出底層三格大型工具艙。", cantilever_toolbox, dict(間隙=.25))
