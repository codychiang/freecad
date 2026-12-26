"""逐一檢查範例：無錯誤、實體有效、各角度不互相穿透、可放進列印床、列印網格封閉。用法：check_examples.py [--shard k n] [編號或範圍 101~199 …]"""
import json, re, sys, tempfile, time, traceback
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import build123d as bd
from nanocct.gp import gp_Trsf
from nanocct.TopLoc import TopLoc_Location
from easycad import assembly, meshio, motion
from easycad.engine import Evaluator

BED = (256, 256)
def loc(M):
    q = gp_Trsf(); q.SetValues(*M[:3].ravel().tolist()); return bd.Location(TopLoc_Location(q))
def vol(r): return sum(x.volume for x in r) if isinstance(r, (list, tuple)) else r.volume if r else 0

def check(f):
    d = json.loads(f.read_text(encoding="utf-8")); ev = Evaluator(d).run(); used = ev.consumed()
    assert not ev.errors and not ev.param_errors, (ev.errors, ev.param_errors)
    assert not any(n["type"] == "sketch" for i, n in ev.nodes.items() if i not in used)
    mo, err, turns = motion.collect(ev); assert not err and (turns or not mo or any(0 < abs(m.get("ratio", 1)) < 1 / motion.MAX_TURNS for m in mo.values())), (err, turns)
    items = [(q[4], nid, k, s, l) for nid in ev.nodes if nid not in used for k, q in enumerate(ev.parts(nid)) for s, l in [(q[1], q[2])]]
    for n, *_, s, _ in items: assert s.is_valid and s.volume > 0, n
    for nid, n in ev.nodes.items():  # 布林結果的體積要合理，且不該意外斷成數塊
        if n["type"] not in ("fuse", "cut"): continue
        V = [ev.vals[i].shape.volume for i in n["in"]]; v = ev.vals[nid].shape.volume
        big = max(q.volume for i in n["in"] for q in ev.vals[i].shape.solids())  # 陣列成員可能互相重疊，下限取單一實體
        lo, hi = (big * .999, sum(V) * 1.001) if n["type"] == "fuse" else (V[0] - sum(V[1:]) * 1.001 - .01, V[0] * 1.001)
        assert lo <= v <= hi, ("布林體積異常", n["name"], round(v), [round(q) for q in V])
        c = lambda i: len(ev.vals[i].shape.solids())
        if nid not in used and c(nid) > 1 and ALONE: print("分離", f.stem, n["name"], c(nid))
    bad = {}
    for t in ((0, .083, .21, .37, .5, .71, *((t * turns for t in (.29, .61, .87)) if turns and 1 < turns <= 6 else ())) if mo else (0,)):
        P = [(n, nid, s.moved(loc(motion.pose(mo[nid], k, t)) * l if nid in mo else l)) for n, nid, k, s, l in items]
        B = [(b.min, b.max) for b in (p[2].bounding_box() for p in P)]
        for i, (n, a, s) in enumerate(P):
            for j in range(i):
                m, b, q = P[j]
                if a == b and ev.nodes[a].get("lay") != "whole": continue
                if t and a not in mo and b not in mo: continue
                if any(min(getattr(B[i][1], x), getattr(B[j][1], x)) - max(getattr(B[i][0], x), getattr(B[j][0], x)) < .01 for x in "XYZ"): continue
                v = vol(s.intersect(q) or 0)
                if re.search("螺絲|螺栓|螺帽", m + n) and v < .2 * min(x.volume * sum(q[0] == w for q in P) for x, w in ((s, n), (q, m)) if re.search("螺絲|螺栓|螺帽", w)): continue  # 螺牙咬合
                if v > .5: bad[f"{m} × {n}"] = max(bad.get(f"{m} × {n}", (0, 0)), (round(v, 1), t))
    assert not bad, f"穿透：{bad}"
    us, buy, n, _ = assembly.layout(ev, BED); assert us and not any(u["over"] for u in us), [(u["name"], u["size"]) for u in us if u["over"]]
    for u in us:
        if u["lay"] == "whole":  # 原位列印：各件須分離
            ps = [s.moved(q) for *_, s, q in [(None, p[1], loc(p[2])) for p in u["parts"]]]; ps = [x for p in ps for x in p.solids()]
            g = min(a.distance_to(b) for i, a in enumerate(ps) for b in ps[:i] if (a.bounding_box().center() - b.bounding_box().center()).length < 40) if len(ps) > 1 and any((a.bounding_box().center() - b.bounding_box().center()).length < 40 for i, a in enumerate(ps) for b in ps[:i]) else 99; print(f"      {u['name']} {len(ps)} 件，最小間隙 {g:.2f}")
            assert g > .05 or u["name"].startswith("雙色"), "整組零件相連"  # 雙色件刻意貼合
    with tempfile.TemporaryDirectory() as tmp:
        p = assembly.export_print(ev, "3mf", Path(tmp) / "a.3mf", BED, "normal")
        for u in us:
            for h, s, m, c in u["parts"]:
                _, tr = assembly.tri_mesh(h, s); e = np.sort(np.concatenate([tr[:, [0, 1]], tr[:, [1, 2]], tr[:, [2, 0]]]), 1); _, c = np.unique(e, axis=0, return_counts=True); assert (c == 2).all(), ("不封閉", u["name"])
    if QUIET: sup = [u["name"] for u in us if u["support"]]; sup and print("支撐", f.stem, sup)
    else: print(f"      列印 {len(us)} 件／{n} 盤，外購 {[(b['name'], b['count']) for b in buy]}，建議支撐 {[u['name'] for u in us if u['support']]}，週期 {turns}")

ALONE = "--alone" in sys.argv
bad, args = 0, [a for a in sys.argv[1:] if a != "--alone"]
k, n = (int(args[1]), int(args[2])) if args[:1] == ["--shard"] else (0, 1)
if args[:1] == ["--shard"]: args = args[3:]
QUIET = n > 1
for f in [f for f in sorted((ROOT / "examples").glob("*.ecad"), key=lambda p: int(p.name.split("-")[0])) if not args or f.name.split("-")[0] in args or any("~" in a and int(a.split("~")[0]) <= int(f.name.split("-")[0]) <= int(a.split("~")[1]) for a in args)][k::n]:
    t = time.time()
    try: check(f); QUIET or print("ok  ", f.stem, round(time.time() - t, 1))
    except Exception as e: bad += 1; print("FAIL", f.stem, str(e)[:900]) if isinstance(e, AssertionError) and str(e) else (print("FAIL", f.stem), traceback.print_exc(limit=-3))
sys.exit(bad)
