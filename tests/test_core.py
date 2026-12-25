"""核心測試：python tests/test_core.py [名稱片段]"""
import json, math, sys, time, traceback, zipfile, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import numpy as np
from easycad import exporter, meshio, sketch
from easycad.engine import Evaluator, describe_edge, describe_face
from easycad.expr import ExprError, evaluate, resolve_params

near = lambda a, b, t=1e-3: abs(a - b) <= t * max(1, abs(b))
RECT = lambda w, h, cx=0, cy=0: {"points": {"a": [cx - w / 2, cy - h / 2], "b": [cx + w / 2, cy - h / 2], "c": [cx + w / 2, cy + h / 2], "d": [cx - w / 2, cy + h / 2]},
    "entities": [{"id": "l" + p + q, "type": "line", "p": [p, q]} for p, q in ("ab", "bc", "cd", "da")], "constraints": []}
CIRC = lambda r, x=0, y=0: {"points": {"o": [x, y]}, "entities": [{"id": "c", "type": "circle", "p": ["o"], "r": r}], "constraints": []}


def N(id, type, p=None, ins=(), **k): return {"id": id, "type": type, "name": id, "p": p or {}, "in": list(ins), **k}
def run(*nodes, params=()): return Evaluator({"nodes": list(nodes), "params": list(params)}).run()
def vol(ev, i="x"):
    assert i not in ev.errors, ev.errors
    return ev.vals[i].shape.volume
def ref(ev, nid, kind, pred):
    s = ev.vals[nid].shape
    f = next(q for q in (s.faces() if kind == "face" else s.edges()) if pred(q))
    return {"node": nid, **(describe_face if kind == "face" else describe_edge)(f), "bb": meshio.bounds(s)}
TOP = lambda f: f.normal_at().Z > .99
BOX = N("b", "box", {"l": 40, "w": 30, "h": 10})


def test_expr():
    v, e = resolve_params([{"name": "b", "expr": "a*2"}, {"name": "a", "expr": "3+sin(30)"}, {"name": "x", "expr": "y"}, {"name": "y", "expr": "x"}])
    assert near(v["b"], 7) and "x" in e, (v, e)
    for bad in ("__import__('os')", "a.b", "1/0", "9**9**9", "[1]", "", "(1,2)", "'a'*9"):
        try: evaluate(bad, {}); raise SystemExit("accepted " + bad)
        except ExprError: pass

def test_primitives():
    for t, p, v in (("box", {"l": 2, "w": 3, "h": 4}, 24), ("cylinder", {"d": 2, "h": 5}, 5 * math.pi), ("sphere", {"d": 2}, 4 / 3 * math.pi), ("tube", {"do": 4, "di": 2, "h": 1}, 3 * math.pi),
                    ("cone", {"d1": 2, "d2": 0, "h": 3}, math.pi), ("torus", {"d1": 10, "d2": 2}, 2 * math.pi ** 2 * 5), ("prism", {"n": 4, "d": 2, "h": 1}, 2), ("wedge", {"l": 2, "w": 1, "h": 2, "t": 0}, 2)):
        assert near(vol(run(N("x", t, p))), v), t
    assert "必須大於" in run(N("x", "box", {"l": 0})).errors["x"]
    assert vol(run(N("x", "text", {"text": "零件 A1", "size": 10, "h": 2}))) > 50

def test_boolean():
    c = N("c", "cylinder", {"d": 10, "h": 10})
    full, hole = 12000, math.pi * 25 * 10
    assert near(vol(run(BOX, c, N("x", "cut", {}, "bc"))), full - hole)
    assert near(vol(run(BOX, c, N("x", "common", {}, "bc"))), hole)
    assert near(vol(run(BOX, {**c, "pos": [0, 0, 10]}, N("x", "fuse", {}, "bc"))), full + hole)
    e = run(BOX, {**c, "pos": [500, 0, 0]}, N("x", "common", {}, "bc"))
    assert "空" in e.errors["x"], e.errors

def test_edges():
    for m in ("all", "top", "bottom", "ends", "vertical"):
        assert 10000 < vol(run(BOX, N("x", "fillet", {"r": 2, "edges": m}, "b"))) < 12000, m
        assert 10000 < vol(run(BOX, N("x", "chamfer", {"dist": 1, "edges": m}, "b"))) < 12000, m
    assert "圓角" in run(BOX, N("x", "fillet", {"r": 50, "edges": "all"}, "b")).errors["x"]

def test_ref_survives_resize():
    ev = run(BOX)
    r = ref(ev, "b", "edge", lambda e: e.geom_type.name == "LINE" and abs((e @ .5).X - 20) < 1e-6 and abs((e @ .5).Y - 15) < 1e-6)
    big = {**BOX, "p": {"l": 90, "w": 30, "h": 25}}
    ev = run(big, N("x", "fillet", {"r": 3, "edges": "pick", "refs": [r]}, "b"))
    assert near(vol(ev), 90 * 30 * 25 - (9 - math.pi * 9 / 4) * 25)
    s = ev.vals["x"].shape
    assert any(f.geom_type.name == "CYLINDER" and f.center().X > 40 and f.center().Y > 10 for f in s.faces())

def test_shell_hole():
    ev = run(BOX); r = ref(ev, "b", "face", TOP)
    assert near(vol(run(BOX, N("x", "shell", {"thickness": 2, "refs": [r]}, "b"))), 12000 - 36 * 26 * 8)
    assert near(vol(run(BOX, N("x", "shell", {"thickness": 2}, "b"))), 12000 - 36 * 26 * 6)
    p = {"ref": r, "points": [[-10, 0], ["w/4", 0]], "size": "M5", "extent": "through"}
    assert near(vol(run(BOX, N("x", "hole", p, "b"), params=[{"name": "w", "expr": 40}])), 12000 - 2 * math.pi * 2.75 ** 2 * 10)
    for k in ("cbore", "csink", "tapped"):
        assert vol(run(BOX, N("x", "hole", {**p, "points": [[0, 0]], "kind": k, "extent": "blind", "depth": 6}, "b"))) < 12000

def test_sketch_ops():
    sk = lambda i, s, **p: N(i, "sketch", {"plane": "XY", **p}, sk=s)
    ring = {"points": {"o": [0, 0], "p": [0, 0]}, "entities": [{"id": "c", "type": "circle", "p": ["o"], "r": 5}, {"id": "d", "type": "circle", "p": ["p"], "r": 3}], "constraints": []}
    assert near(vol(run(sk("s", ring), N("x", "extrude", {"height": 2}, "s"))), 32 * math.pi)
    assert near(vol(run(sk("s", RECT(10, 4)), N("x", "extrude", {"height": 6, "both": True}, "s"))), 240)
    assert vol(run(sk("s", RECT(10, 10)), N("x", "extrude", {"height": 6, "taper": 10}, "s"))) < 600
    ev = run(BOX); r = ref(ev, "b", "face", TOP)
    s = sk("s", CIRC(4), plane="face", ref=r)
    assert near(vol(run(BOX, s, N("x", "extrude", {"op": "cut", "extent": "through", "reverse": True}, "sb"))), 12000 - 160 * math.pi)
    assert near(vol(run(BOX, s, N("x", "extrude", {"op": "join", "height": 5}, "sb"))), 12000 + 80 * math.pi)
    assert near(vol(run(sk("s", RECT(2, 4, 6, 0)), N("x", "revolve", {"axis": "y"}, "s"))), 2 * math.pi * 6 * 8)
    assert near(vol(run(sk("s", RECT(10, 10)), sk("t", CIRC(3), offset=20), N("x", "loft", {}, "st"))), vol(run(sk("s", RECT(10, 10)), sk("t", CIRC(3), offset=20), N("x", "loft", {}, "st"))))
    path = {"points": {"a": [0, 0], "b": [0, 20], "c": [30, 20]}, "entities": [{"id": "1", "type": "line", "p": ["a", "b"]}, {"id": "2", "type": "line", "p": ["b", "c"]}], "constraints": []}
    v = vol(run(sk("s", CIRC(2)), sk("t", path, plane="XZ"), N("x", "sweep", {}, "st")))
    assert 550 < v < 640, v
    assert "封閉" in run(sk("s", path), N("x", "extrude", {}, "s")).errors["x"]

def test_patterns():
    c = N("c", "cylinder", {"d": 4, "h": 5}); v = 20 * math.pi
    assert near(vol(run(c, N("x", "linear", {"nx": 3, "ny": 2, "dx": 10, "dy": 10}, "c"))), 6 * v)
    assert near(vol(run({**c, "pos": [20, 0, 0]}, N("x", "polar", {"count": 5}, "c"))), 5 * v)
    assert near(vol(run({**c, "pos": [20, 0, 0]}, N("x", "mirror", {"plane": "YZ"}, "c"))), 2 * v)
    for pl in ("XY", "XZ", "YZ"):
        for keep, sg in (("pos", 1), ("neg", -1)):
            ev = run({**BOX, "pos": [0, 0, -5]}, N("x", "split", {"plane": pl, "offset": 2, "keep": keep}, "b"))
            c_ = ev.vals["x"].shape.center(); q = {"XY": c_.Z, "XZ": c_.Y, "YZ": c_.X}[pl]
            assert (q - 2) * sg > 0, (pl, keep, q)
    assert near(vol(run(BOX, N("x", "scale", {"sx": 2, "sy": 2, "sz": 2}, "b"))), 96000)
    assert near(vol(run(BOX, N("x", "scale", {"sx": 2, "sy": 1, "sz": 1}, "b"))), 24000)

def test_solver():
    s = RECT(33, 21); C = s["constraints"]
    def add(t, *r, value=None): C.append({"id": f"k{len(C)}", "type": t, "refs": list(r), "value": value})
    add("horizontal", "lab"); add("vertical", "lbc"); add("horizontal", "lcd"); add("vertical", "lda")
    r = sketch.solve(s, {}); assert r["ok"] and r["dof"] == 4, r
    add("length", "lab", value="w"); add("length", "lbc", value=20)
    r = sketch.solve(s, {"w": 50}); P = r["points"]
    assert r["ok"] and r["dof"] == 2 and near(P["b"][0] - P["a"][0], 50) and near(P["c"][1] - P["b"][1], 20), r
    C.append({"id": "f", "type": "fix", "refs": ["a"], "at": [0, 0]})
    assert sketch.solve(s, {"w": 50})["dof"] == 0
    add("length", "lcd", value=10); assert not sketch.solve(s, {"w": 50})["ok"]
    t = {"points": {"a": [0, 0], "b": [10, 1], "o": [5, 8]}, "entities": [{"id": "l", "type": "line", "p": ["a", "b"]}, {"id": "c", "type": "circle", "p": ["o"], "r": 3}],
         "constraints": [{"id": "1", "type": "tangent", "refs": ["l", "c"]}, {"id": "2", "type": "radius", "refs": ["c"], "value": 4}, {"id": "3", "type": "angle", "refs": ["l", "l"], "value": 0}]}
    r = sketch.solve(t, {}); assert r["ok"] and near(r["radii"]["c"], 4), r
    r = sketch.solve(RECT(10, 10), {}, ["a", -20, -20]); assert near(r["points"]["a"][0], -20)

def test_errors():
    e = run(N("x", "cut", {}, "xx")).errors["x"]; assert "錯誤" in e or "循環" in e, e
    e = run(N("b", "box", {"l": "q"}), N("x", "fillet", {"edges": "all"}, "b")).errors; assert "q" in e["b"] and "上游" in e["x"], e

DOC = [BOX, N("p", "part", {"part": "bearing"}, pos=[50, 0, 0]), N("g", "group", {}, "bp", pos=[0, 0, 5])]
def test_exports():
    import lib3mf, build123d as bd
    ev = run(*DOC)
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        for f in ("step", "stl", "3mf", "glb", "obj", "brep"):
            assert exporter.export(ev, f, d / f"t.{f}", quality="draft").stat().st_size > 1000, f
        s = bd.import_step(str(d / "t.step")); tot = sum(q["shape"].volume for q in exporter.collect(ev))
        assert near(s.volume, tot), (s.volume, tot)
        w = lib3mf.get_wrapper(); m = w.CreateModel(); rd = m.QueryReader("3mf"); rd.SetStrictModeActive(True); rd.ReadFromFile(str(d / "t.3mf"))
        assert rd.GetWarningCount() == 0
        it = m.GetMeshObjects(); n = 0
        while it.MoveNext():
            o = it.GetCurrentMeshObject(); n += 1; assert o.IsManifoldAndOriented(), o.GetName()
        assert n == 4, n
        for f in ("stl", "obj", "3mf"):
            v, t = meshio.read_mesh((d / f"t.{f}").read_bytes(), f); assert near(meshio.mesh_props(v, t)[0], tot, .04), f
        v, t = meshio.read_mesh((d / "t.stl").read_bytes(), "stl")
        q = meshio.mesh_to_solid(v, t); assert near(q.volume, tot, .04) and q.is_valid

def test_blend():
    ev = run(*DOC)
    with tempfile.TemporaryDirectory() as d:
        p = exporter.export(ev, "blend", Path(d) / "t.blend")
        assert p.stat().st_size > 5000
        import subprocess
        code = f"import bpy;bpy.ops.wm.open_mainfile(filepath={str(p)!r});o=[x for x in bpy.data.objects if x.type=='MESH'];print('N',len(o),[round(c,1) for c in o[0].dimensions],len(bpy.data.materials))"
        r = subprocess.run([sys.executable, "-X", "utf8", "-c", code], capture_output=True, text=True, encoding="utf8")
        assert "N 4 [40.0, 30.0, 10.0]" in r.stdout, r.stdout + r.stderr

bad = 0
for n, f in list(globals().items()):
    if n.startswith("test_") and (len(sys.argv) < 2 or any(a in n for a in sys.argv[1:])):
        t = time.time()
        try: f(); print("ok  ", n, round(time.time() - t, 1))
        except BaseException: bad += 1; print("FAIL", n); traceback.print_exc()
sys.exit(bad)
