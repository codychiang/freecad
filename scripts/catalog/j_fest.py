from . import *

C = "節慶裝飾"
CS = (RED, ORANGE, YELLOW, GREEN, TEAL, BLUE, PURPLE, PINK)


def xtree(d, kind):
    if kind == "立體": d.fuse("聖誕樹", d.cyl("底座", 34, 5), d.cyl("樹幹", 10, 16), *[d.cone(f"層 {i + 1}", 70 - i * 13, 14 - i * 2, 26, [0, 0, 14 + i * 18]) for i in range(5)], d.cone("樹頂", 7, .5, 14, [0, 0, 110]), **P(GREEN))
    elif kind == "旋轉":
        d.fuse("樹架", d.cyl("底座", 60, 6), d.cyl("軸", 5, 128), **P(WOOD))
        for i in range(9):
            w = 92 - i * 9
            q = d.fuse(f"枝毛坯 {i + 1}", d.rbox(f"枝條 {i + 1}", w, 12, 9.6, 3, [0, 0, 8 + i * 12]), d.cyl(f"枝轂 {i + 1}", 14, 11.8, [0, 0, 8 + i * 12]))
            d.cut(f"枝 {i + 1}", q, d.cyl(f"枝孔 {i + 1}", 5.6, 40, [0, 0, 4 + i * 12]), rot=[0, 0, i * 20], **P(GREEN if i % 2 else TEAL), motion=turn("z", 1 if i % 2 else -1))
        d.fuse("樹頂星", star5("星", d, 11, 4, [0, 0, 128.2]), d.cyl("星墊", 9, 1, [0, 0, 128.2]), **P(YELLOW))
    else:
        for i, r in enumerate((0, 90)):
            b = d.fuse(f"樹片毛坯 {i + 1}", *[d.wedge(f"葉 {i}{k}{s}", 34 - k * 8, 0, 3, 34 - k * 4, [s * (17 - k * 4 - .01), 0, 12 + k * 22], [0, 0, 0 if s > 0 else 180]) for k in range(4) for s in (1, -1)], d.box(f"幹 {i}", 12, 3, 14))
            d.cut(f"樹片 {i + 1}", b, d.box(f"插槽 {i}", 3.3, 20, 56, [0, 0, 50 if i == 0 else -6]), rot=[0, 0, r], **P(GREEN))


def star5(n, d, r, h, pos=(0, 0, 0)):
    """五芒星：五個尖角楔形環狀排列"""
    q = [(r * (1 if i % 2 == 0 else .42) * math.cos(math.radians(90 + 36 * i)), r * (1 if i % 2 == 0 else .42) * math.sin(math.radians(90 + 36 * i))) for i in range(10)]
    s = d.add("sketch", n + "輪廓", {"plane": "XY", "offset": 0}, sk={"points": {f"p{i}": [round(u, 5), round(v, 5)] for i, (u, v) in enumerate(q)}, "entities": [{"id": f"l{i}", "type": "line", "p": [f"p{i}", f"p{(i + 1) % 10}"]} for i in range(10)], "constraints": []})
    return d.add("extrude", n, {"height": h, "op": "new"}, [s], pos=list(pos))


for k, t in (("立體", "五層圓錐聖誕樹，單件列印"), ("旋轉", "九層枝條可各自旋轉擺成螺旋或十字"), ("插片", "兩片互插成立體樹，平躺列印好收納")):
    R(C, f"聖誕樹・{k}", f"{t}。\n用「縮放」特徵可整組放大縮小。", xtree, kind=k)


def flake(d, kind):
    arm = [d.box("主枝", "半徑", 3.4, "厚", ["半徑/2", 0, 0])]
    for i, (p, l) in enumerate({"枝晶": ((.45, .3), (.68, .22)), "羽狀": ((.3, .27), (.48, .25), (.68, .2)), "簡約": ((.62, .3),), "星芒": ((.4, .28),), "雙環": ((.5, .22), (.78, .22))}[kind]):
        for s in (1, -1): arm.append(d.box(f"側枝 {i}{s}", f"半徑*{l}", 2.8, "厚", [f"半徑*{p + l / 2 * .5}", f"{s}*半徑*{l / 2 * .866:.5f}", 0], [0, 0, 60 * s]))
    if kind in ("星芒", "簡約"): arm.append(d.cyl("枝端", 8, "厚", ["半徑", 0, 0]))
    ps = [d.polar("六枝", d.fuse("單枝", *arm), 6), d.hexa("中心", 16, "厚")]
    if kind == "雙環": ps.append(d.cut("環", d.hexa("環外", "半徑*1.16", "厚"), d.hexa("環內", "半徑*1.16 - 7", 20, [0, 0, -5])))
    ps.append(d.cyl("吊環外", 10, "厚", ["半徑 + 3", 0, 0]))
    d.cut("雪花吊飾", d.fuse("雪花毛坯", *ps), d.cyl("吊孔", 4, 20, ["半徑 + 4", 0, -5]), **P(WHITE))


for k in ("枝晶", "羽狀", "簡約", "星芒", "雙環"):
    R(C, f"雪花吊飾・{k}", "六重對稱雪花，附吊孔，平躺列印。\n改「半徑、厚」調整大小與強度。", flake, dict(半徑=36, 厚=3), kind=k)


def snowman(d):
    b = d.fuse("雪人毛坯", d.ball("下球", 56, [0, 0, 24]), d.ball("中球", 42, [0, 0, 62]), d.ball("頭球", 32, [0, 0, 91]), d.cone("鼻子", 5, .8, 13, [0, -14.5, 91], X90), *[d.ball(f"鈕扣 {i}", 5, [0, -20.2, z]) for i, z in enumerate((56, 63, 70))], *[d.ball(f"眼 {s}", 4.5, [s * 6, -14, 96]) for s in (1, -1)])
    d.cut("雪人", b, d.box("底切平", 90, 90, 20, [0, 0, -20]), d.cyl("帽孔", 10.4, 9, [0, 0, 100]), **P(WHITE))
    d.fuse("帽子", d.cyl("帽簷", 36, 3, [0, 0, 107.2]), d.cyl("帽筒", 22, 20, [0, 0, 110]), d.cyl("帽插銷", 10, 7, [0, 0, 100.5]), **P(DARK))


R(C, "雪人與禮帽", "三顆雪球加可拆禮帽。\n鼻子為小懸空，慢速列印即可；帽子倒扣列印。", snowman)


def lantern(d, kind):
    if kind == "六角宮燈":
        o = d.poly("燈身外", 6, 80, 90)
        b = d.cut("燈身", o, d.poly("燈身內", 6, 72, 100, [0, 0, 3]), d.polar("窗格", d.cut("窗洞", d.box("窗大", 40, 28, 66, [34.6, 0, 12]), d.box("直櫺", 50, 2, 90, [34, 0, 0]), *[d.box(f"橫櫺 {i}", 50, 40, 2, [34, 0, 28 + i * 16]) for i in range(3)]), 6), **P(RED))
        d.cut("燈蓋", d.fuse("燈蓋毛坯", d.cone("蓋錐", 92, 30, 18, [0, 0, 93.2]), d.poly("蓋緣", 6, 100, 3.1, [0, 0, 90.2]), d.tube("吊環", 16, 8, 12, [0, 0, 111])), d.cyl("散熱孔", 12, 60, [0, 0, 80]), d.box("穿繩槽", 40, 4, 5, [0, 0, 116]), **P(YELLOW))
    else:
        n = 14
        d.cut("燈籠", d.fuse("燈籠毛坯", d.cone("下錐", 44, 84, 30, [0, 0, 0]), d.cyl("中段", 84, 24, [0, 0, 29.9]), d.cone("上錐", 84, 44, 30, [0, 0, 53.8])), d.fuse("燈籠內", d.cone("內下錐", 38, 78, 30.1, [0, 0, -.1]), d.cyl("內中段", 78, 24.2, [0, 0, 29.8]), d.cone("內上錐", 78, 38, 30.3, [0, 0, 53.8])), d.polar("直縫", d.box("單縫", 30, 5, 56, [36, 0, 14]), n), **P(ORANGE))


for k, t in (("六角宮燈", "六面窗格與可拆燈蓋"), ("圓燈籠", "十四道直縫透光")):
    R(C, f"燈籠・{k}", f"{t}，請放 LED 電子蠟燭，不可用明火。\n底部與頂部開口方便放燈。", lantern, kind=k)


def heart(d, kind):
    s = "邊長"
    def h(n, o, t, z): return d.fuse(n, d.box(n + "方", f"{s} + {o}", f"{s} + {o}", t, [0, 0, z], [0, 0, 45]), *[d.cyl(n + f"圓 {q}", f"{s} + {o}", t, [f"{q}*{s}*0.35355", f"{s}*0.35355", z]) for q in (1, -1)])
    if kind == "盒":
        d.cut("心形盒", h("盒外", 0, "高", 0), h("盒內", -4.4, "高", 2), **P(RED))
        d.fuse("心形盒蓋", h("蓋板", 0, 2.4, "高 + 0.2"), d.cut("蓋內緣", h("緣外", -4.8, 4, "高 - 3.7"), h("緣內", -8.8, 9, "高 - 7")), **P(PINK))
    elif kind == "鑰匙圈": d.cut("愛心鑰匙圈", d.fuse("愛心毛坯", h("愛心", 0, 4, 0), d.cyl("圈座", 12, 4, [0, f"{s}*0.80", 0])), d.cyl("圈孔", 5, 20, [0, f"{s}*0.82", -5]), **P(RED))
    else: d.cut("鏤空愛心", h("外心", 0, "高", 0), h("內心", -14, 60, -5), **P(PINK))


for k, a, q in (("鑰匙圈", 30, {}), ("盒", 55, {"高": 28}), ("鏤空擺飾", 60, {"高": 14})):
    R(C, f"愛心{k}", "由正方形與兩個圓組成的標準愛心。\n改「邊長」調整大小" + ("，盒蓋為插接式。" if k == "盒" else "。"), heart, dict(邊長=a, **q), kind=k)


def cup(d, kind):
    b = d.fuse("底座", d.poly("座下", 8, 60, 14), d.poly("座上", 8, 48, 8, [0, 0, 13.9]), **P(DARK))
    z = 22.1
    q = [d.cone("足", 34, 9, 14, [0, 0, z]), d.cyl("柱", 9 if kind == "獎盃" else 8, 14 if kind == "獎盃" else 28, [0, 0, z + 13.9])]
    if kind == "獎盃":
        cup_ = d.cut("杯", d.cone("杯外", 14, 62, 46, [0, 0, z + 27.8]), d.cone("杯內", 6, 57, 42, [0, 0, z + 32]))
        d.fuse("獎盃杯身", *q, cup_, *[d.cut(f"把手 {s}", d.tube(f"把環 {s}", 28, 19, 6, [s * 27, 3, z + 56], X90), d.box(f"把環切 {s}", 30, 30, 60, [s * 8, 0, z + 28])) for s in (1, -1)], **P(YELLOW))
    else:
        s = star5("星", d, 30, 9)
        d.fuse("星星獎座", *q, d.add("scale", "立星", {"s": 1}, [s], pos=[0, 4.5, z + 48], rot=[90, 0, 0]), **P(YELLOW))


for k in ("獎盃", "星星獎座"):
    R(C, f"{k}", "底座八面可貼名條，與上半部分色列印後黏合。\n" + ("把手下緣較懸空，建議支撐。" if k == "獎盃" else "星星為垂直薄件，請放慢速度。"), cup, kind=k)


def medal(d, t, col):
    b = d.cut("獎牌加框", d.fuse("獎牌毛坯", d.cyl("牌", 60, 4), d.box("掛耳", 26, 12, 4, [0, 32, 0])), d.cyl("凹面", 52, 4, [0, 0, 2.6]), d.box("緞帶孔", 20, 4, 20, [0, 34, -5]))
    d.fuse("獎牌", b, d.txt("名次", t, 26, 1.6, [0, -1, 2.5], font="Arial" if t.isdigit() else "Microsoft JhengHei"), **P(col))


for t, c, n in (("1", YELLOW, "金牌"), ("2", GREY, "銀牌"), ("3", BROWN, "銅牌"), ("讚", RED, "鼓勵獎牌")):
    R(C, n, "正面凹底浮字，緞帶孔寬 20 mm。\n在「名次」特徵改成任何文字。", medal, t=t, col=c)


def pumpkin(d, face):
    n = 8
    b = d.fuse("南瓜毛坯", *[d.ball(f"瓜瓣 {i}", 46, [17 * math.cos(i * math.pi / 4), 17 * math.sin(i * math.pi / 4), 19]) for i in range(n)])
    c = [d.box("底切平", 120, 120, 30, [0, 0, -30])]
    if face: c += [d.cyl("內腔", 46, 32, [0, 0, -1]), *[d.poly(f"眼 {s}", 3, 13, 30, [s * 12, -14, 25], [90, 0, 90]) for s in (1, -1)], *[d.box(f"嘴 {i}", 9, 40, 5, [(i - 2) * 7.4, -34, 9 + abs(i - 2) * 2.2 + (i % 2) * 2]) for i in range(5)]]
    d.fuse("南瓜", d.cut("南瓜雕刻", b, *c), d.cone("蒂", 11, 7, 14, [0, 0, 36]), **P(ORANGE))


for name, f in (("南瓜擺飾", False), ("南瓜燈", True)):
    R(C, name, "八瓣南瓜" + ("，雕出眼睛與嘴，底部可放 LED 蠟燭。\n內腔頂部較寬，建議列印時開支撐。" if f else "，底部切平好列印。\n縮小後可當吊飾或磁鐵。"), pumpkin, face=f)


def gift(d):
    d.cut("禮物盒", d.box("盒外", "邊長", "邊長", "盒高"), d.box("盒內", "邊長 - 4", "邊長 - 4", "盒高", [0, 0, 2]), *[d.lin(f"緞帶溝 {i}", d.box(f"單溝 {i}", *(["邊長*0.16", 1.6] if i else [1.6, "邊長*0.16"]), "盒高 + 9", [0, "-邊長/2", -4] if i else ["-邊長/2", 0, -4]), *([(1, 0), (2, "邊長")] if i else [(2, "邊長")])) for i in (0, 1)], **P(RED))
    z = "盒高 + 0.2"
    d.cut("盒蓋", d.fuse("盒蓋毛坯", d.box("蓋板", "邊長 + 6", "邊長 + 6", 3, [0, 0, z]), d.box("蓋緣", "邊長 + 6", "邊長 + 6", 9, [0, 0, "盒高 - 8.7"]), *[d.box(f"緞帶 {i}", *(["邊長*0.16", "邊長 + 6"] if i else ["邊長 + 6", "邊長*0.16"]), 1.2, [0, 0, "盒高 + 3.1"]) for i in (0, 1)], *[d.tube(f"蝴蝶結 {s}", "邊長*0.3", "邊長*0.3 - 5", 8, [f"{s}*邊長*0.14", 4, "盒高 + 3 + 邊長*0.145"], X90) for s in (1, -1)]), d.box("蓋內", "邊長 + 0.6", "邊長 + 0.6", 9, [0, 0, "盒高 - 8.8"]), **P(YELLOW))


for name, a, h in (("小禮物盒", 40, 32), ("禮物盒 80 mm", 80, 60)):
    R(C, name, "套蓋式禮物盒，蓋上有蝴蝶結。\n改「邊長、盒高」配合禮物。", gift, dict(邊長=a, 盒高=h))


def topper(d, text, size):
    w = round(width(text, size) * .97)
    b = d.fuse("插牌底板", d.rbox("底板", w + 12, size * 1.35, 2, 5, [0, 0, 0]), *[d.box(f"插桿 {s}", 4, 60, 2, [s * w * .3, -size * .67 - 27, 0]) for s in (1, -1)], **P(WHITE))
    t = d.txt("文字", text, size, 1.2, [0, 0, 2], **P(PINK))
    d.group("雙色蛋糕插牌", b, t, lay="whole", material="pla")


for t in ("生日快樂", "HAPPY", "LOVE", "恭喜畢業"):
    R(C, f"蛋糕插牌「{t}」", "底板與文字分色，平躺列印；單色印好再貼字也可以。\n插桿請用保鮮膜或食品級材料包覆。", topper, text=t, size=26)


def couplet(d, t):
    b = d.box("牌毛坯", 62, 62, 2.4, [0, 0, 0], [0, 0, 45])
    f = d.cut("框", d.box("框外", 62, 62, 3.6, [0, 0, 0], [0, 0, 45]), d.box("框內", 56, 56, 9, [0, 0, -2], [0, 0, 45]))
    b = d.cut("牌面", d.fuse("牌面加框", b, f), d.cyl("吊孔", 3.6, 20, [0, 37, -5]))
    q = d.txt("字", t, 32, 1.2, [0, 0, 2.4])
    d.d["nodes"][int(b[1:]) - 1].update(P(RED)); d.d["nodes"][int(q[1:]) - 1].update(P(YELLOW))
    d.group("雙色春聯吊牌", b, q, lay="whole", material="pla")


for t in "福春喜財":
    R(C, f"春聯吊牌「{t}」", "紅底金字，底板與文字分色，適合多色列印。\n在「字」特徵改成任何單字。", couplet, t=t)


def bauble(d, k):
    c = d.fuse("吊飾毛坯", *[d.tube(f"環 {i}", "直徑", "直徑 - 5", 5, [0, 0, 0]) for i in range(1)], d.tube("吊環", 9, 4.5, 5, [0, "直徑/2 + 3", 0])) if k != "鈴鐺" else None
    if k == "星星": d.fuse("星星吊飾", c, star5("星", d, 27, 5), d.box("連接", 3, 14, 5, [0, 23, 0]), **P(YELLOW)); d.d["nodes"][-1]["name"] = "星星吊飾"
    elif k == "六芒星": d.fuse("六芒星吊飾", c, d.poly("三角 A", 3, 56, 5), d.poly("三角 B", 3, 56, 5, [0, 0, 0], [0, 0, 180]), **P(TEAL))
    else: d.cut("鈴鐺", d.fuse("鈴鐺毛坯", d.cyl("鈴口", 44, 5), d.cone("鈴身", 40, 24, 30, [0, 0, 4.9]), d.ball("鈴頂", 24, [0, 0, 34.8]), d.cyl("鈕", 9, 14, [0, 0, 40])), d.cone("鈴內", 36, 18, 31, [0, 0, -.1]), d.cyl("穿繩孔", 3, 30, [0, 15, 50.5], X90), **P(YELLOW))


for k in ("星星", "六芒星", "鈴鐺"):
    R(C, f"聖誕吊飾・{k}", "附吊孔，可掛聖誕樹或禮物。\n" + ("內部中空，倒扣直立列印。" if k == "鈴鐺" else "平躺列印，免支撐。"), bauble, dict(直徑=60) if k != "鈴鐺" else {}, k=k)


def ghost(d):
    b = d.fuse("幽靈毛坯", d.cyl("身體", 40, 42), d.ball("頭", 40, [0, 0, 42]), d.polar("裙襬", d.cyl("單襬", 12, 12, [17, 0, 0]), 8))
    d.cut("小幽靈", b, *[d.cyl(f"眼 {s}", 8, 14, [s * 8, -10, 46], X90) for s in (1, -1)], d.cyl("嘴", 6, 14, [0, -10, 35], X90), d.cyl("燈孔", 26, 30, [0, 0, -1]), **P(WHITE))


R(C, "小幽靈", "底部可放小型 LED 燈，眼睛與嘴為凹孔。\n燈孔頂面較寬，可開支撐或塞燈前清理。", ghost)
