"""逐一建構零件庫：預設值＋每個規格＋布林選項，檢查實體有效、封閉。用法：check_library.py [分片 總片數]"""
import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np
from easycad import library
from easycad.meshio import mesh_props, solid_mesh

k, n = (int(a) for a in sys.argv[1:3]) if len(sys.argv) > 2 else (0, 1)


def open_edges(t):
    e = np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]])
    key = lambda a: a[:, 0] * (t.max() + 1) + a[:, 1]
    return len(np.setxor1d(key(e), key(e[:, ::-1])))


cases = []
for pid, s in library.PARTS.items():
    cases.append((pid, {}))
    for q in s["params"]:
        if q["type"] == "sel":
            cases += [(pid, {q["key"]: o}) for o in q["options"]]
        elif q["type"] == "bool":
            cases.append((pid, {q["key"]: not q["default"]}))
bad = 0
mine = cases[k::n]
for pid, v in mine:
    t = time.time()
    try:
        for i, (s, c) in enumerate(library.build(pid, v)):
            msg = []
            if not s.is_valid: msg.append("invalid")
            v3, tri, _ = solid_mesh(s, "draft")
            if mesh_props(v3, tri)[0] <= 0: msg.append("volume<=0")
            o = open_edges(tri)
            if o: msg.append(f"open edges {o}")
            if msg: bad += 1; print("BAD", pid, v, f"#{i}", msg, flush=True)
    except Exception as e:
        bad += 1; print("ERR", pid, v, type(e).__name__, str(e)[:150], flush=True)
    if time.time() - t > 2: print("slow", pid, v, round(time.time() - t, 1), flush=True)
print(f"shard {k}/{n}: {len(mine)} cases, {bad} problems; parts={len(library.PARTS)}")
sys.exit(bool(bad))
