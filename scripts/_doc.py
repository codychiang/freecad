"""以程式建立參數化專案（供 make_*.py 使用）。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from easycad.engine import Evaluator, describe_edge, describe_face  # noqa: E402
from easycad.meshio import bounds  # noqa: E402


# 不在範例庫的編號：重複、太相似，或沒有收錄（645、754、762、840、843、845）。再刪範例時請加在這裡
REMOVED = {n for q in """
3 5~7 9 13~16 18 101~108 110~147 149~156 158~161 201 203~214 216~224 226~242 244~276 278~282 301~334 336~342 344~346
401~449 501~504 506~512 514~522 524~525 527~531 533~539 541~542 601~631 633~635 645 701~738 740~748 754 762 801~828 830~832 840 843 845
901~903 905~912 914~916 918~921 924~929 931~932 1001 1003~1008 1011~1012 1014~1021 1023 1025~1036 1101~1103 1105~1107 1109~1110 1112~1139
""".split() for a, _, b in [q.partition("~")] for n in range(int(a), int(b or a) + 1)}


def wanted(no, asked=()):
    """這個編號要不要產生：有指定就做；沒指定時只補缺少的，不重做已移除的，也不覆蓋現有檔案"""
    return str(no) in asked or no not in REMOVED and not any((ROOT / "examples").glob(f"{no}-*.ecad"))


class Doc:
    def __init__(self, name, desc, cat="機構展示", **params):
        self.d = {"name": name, "desc": desc, "cat": cat, "params": [{"name": k, "expr": v} for k, v in params.items()], "nodes": []}
        self.i = 0

    def add(self, type, name, p=None, ins=(), **k):
        self.i += 1
        n = {"id": f"n{self.i}", "type": type, "name": name, "visible": True, "p": p or {}, "in": list(ins), **k}
        if type != "sketch":
            n.setdefault("pos", [0, 0, 0])
            n.setdefault("rot", [0, 0, 0])
        self.d["nodes"].append(n)
        return n["id"]

    def refs(self, nid, kind, pred):
        ev = Evaluator(self.d).run()
        if ev.errors:
            raise SystemExit(f"{self.d['name']}: {ev.errors}")
        s = ev.vals[nid].shape
        fn = describe_face if kind == "face" else describe_edge
        out = [{"node": nid, **fn(x), "bb": bounds(s)} for x in (s.faces() if kind == "face" else s.edges()) if pred(x)]
        assert out, f"no {kind} matched on {nid}"
        return out

    def save(self, file):
        ev = Evaluator(self.d).run()
        assert not ev.errors, ev.errors
        assert not ev.param_errors, ev.param_errors
        path = ROOT / "examples" / f"{file}.ecad"
        if path.exists():  # 保留既有縮圖
            self.d["thumb"] = json.loads(path.read_text(encoding="utf-8")).get("thumb")
        path.write_text(json.dumps(self.d, ensure_ascii=False), encoding="utf-8")
        if not file[:3].isdigit():
            print("ok", file, len(self.d["nodes"]), "features")


class Sk:
    """以程式建立含約束的草圖。"""

    def __init__(self):
        self.s = {"points": {}, "entities": [], "constraints": []}

    def con(self, t, *refs, value=None, **k):
        c = {"id": f"c{len(self.s['constraints'])}", "type": t, "refs": list(refs), **k}
        if value is not None:
            c["value"] = value
        self.s["constraints"].append(c)

    def pt(self, x, y, fix=False):
        i = f"p{len(self.s['points'])}"
        self.s["points"][i] = [x, y]
        if fix:
            self.con("fix", i, at=[x, y])
        return i

    def ent(self, t, *p, **k):
        i = f"e{len(self.s['entities'])}"
        self.s["entities"].append({"id": i, "type": t, "p": list(p), **k})
        return i

    def crect(self, w, h, wv, hv, x=0, y=0, center=None):
        """中心矩形，寬高由算式 wv/hv 決定。"""
        o = center or self.pt(x, y, True)
        a, b, c, d = (self.pt(x + sx * w / 2, y + sy * h / 2) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)))
        e = [self.ent("line", *q) for q in ((a, b), (b, c), (c, d), (d, a))]
        for i, q in enumerate(e):
            self.con("vertical" if i % 2 else "horizontal", q)
        self.con("midpoint", o, self.ent("line", a, c, aux=True))
        if center is None:
            self.ent("circle", o, r=1, aux=True)
            self.con("radius", self.s["entities"][-1]["id"], value=1)
        self.con("length", e[0], value=wv)
        self.con("length", e[1], value=hv)
        return o

    def circle(self, p, r, dia):
        e = self.ent("circle", p, r=r)
        self.con("diameter", e, value=dia)
        return e


Z = lambda s: lambda f: f.geom_type.name == "PLANE" and f.normal_at().Z * s > .99
