"""核心測試：python tests/test_core.py [名稱片段]"""
import copy, os, json, math, sys, time, traceback, zipfile, tempfile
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

def pose(m, k, t):
    import build123d as bd
    from easycad.motion import pose as P
    from nanocct.gp import gp_Trsf
    from nanocct.TopLoc import TopLoc_Location
    q = gp_Trsf(); q.SetValues(*P(m, k, t)[:3].ravel().tolist()); return bd.Location(TopLoc_Location(q))

def test_motion_gears():
    """行星齒輪在各角度都不互相穿透"""
    from easycad import motion
    d = json.loads(next((ROOT / "examples").glob("2-*.ecad")).read_text(encoding="utf-8")); ev = Evaluator(d).run()
    mo, err, turns = motion.collect(ev); assert not err and turns == 4 and len(mo) == 3, (err, turns, mo)
    by = {n["name"]: n["id"] for n in d["nodes"]}; S = lambda name, k, t: (lambda q: (pose(mo[by[name]], k, t) * q[2] if by[name] in mo else q[2]) and q[1].moved((pose(mo[by[name]], k, t) if by[name] in mo else __import__("build123d").Location()) * q[2]))(ev.parts(by[name])[k])
    assert len(ev.parts(by["行星輪 ×3"])) == 3
    hit = lambda a, b: (lambda r: sum(x.volume for x in r) if isinstance(r, (list, tuple)) else r.volume if r else 0)(a.intersect(b) or 0)
    for t in (0, .013, .37):
        p = S("行星輪 ×3", 1, t)
        for o in ("太陽輪", "齒環", "行星架"): v = hit(p, S(o, 0, t)); assert v < .5, (t, o, v)
    assert hit(S("行星輪 ×3", 1, .013), S("太陽輪", 0, 0)) > .5  # 對照：沒有同步轉動就會撞齒

def test_motion_errors():
    from easycad import motion
    ev = run(N("b", "box", {}, motion={"kind": "rotate", "ratio": "沒有這個"}), N("s", "box", {}, motion={"kind": "slide", "axis": "x", "ratio": 1, "stroke": "2*3"}))
    mo, err, turns = motion.collect(ev); assert "b" in err and mo["s"]["stroke"] == 6 and turns == 1, (mo, err)
    assert motion.period([{"ratio": .25, "spin": -.5}]) == 4 and motion.period([{"ratio": math.pi}]) is None

def test_motion_path():
    """公式運動：曲柄滑塊的連桿兩端始終落在曲柄銷與活塞上；錯誤要能回報"""
    from easycad import motion
    let = "cx=20*cos(q); cy=20*sin(q); px=cx + sqrt(60*60 - cy*cy)"
    ev = run(N("r", "box", {"l": 60}, pos=[50, 0, 0], motion={"kind": "path", "axis": "z", "cx": 20, "let": let, "x": "cx", "y": "cy", "a": "atan2(-cy, px - cx)"}),
             N("w", "box", {}, motion={"kind": "path", "axis": "z", "a": "q/4", "turns": 4}), N("b", "box", {}, motion={"kind": "path", "axis": "z", "x": "t"}), N("c", "box", {}, motion={"kind": "path", "axis": "z", "let": "沒有等號"}))
    mo, err, turns = motion.collect(ev); assert set(err) == {"b", "c"} and turns == 4, (err, turns)
    for t in (.1, .37, .5, .93):
        M = motion.pose(mo["r"], 0, t); a, b = M @ [20, 0, 0, 1], M @ [80, 0, 0, 1]; q = math.tau * t
        assert math.dist(a[:2], (20 * math.cos(q), 20 * math.sin(q))) < .02 and abs(b[1]) < .02, (t, a, b)
    assert np.allclose(motion.pose(mo["w"], 0, 1)[:2, :2], [[0, -1], [1, 0]], atol=1e-6)

def test_motion_blend():
    """.blend 的動畫與 CAD 姿態一致"""
    from easycad import motion
    import subprocess
    d = json.loads(next((ROOT / "examples").glob("2-*.ecad")).read_text(encoding="utf-8"))
    d["nodes"].append(N("sl", "box", {"l": 5, "w": 5, "h": 5}, pos=[200, 0, 0], motion={"kind": "slide", "axis": "x", "ratio": 2, "stroke": 30}))
    d["nodes"].append(N("pa", "box", {"l": 5, "w": 5, "h": 5}, pos=[200, 50, 0], motion={"kind": "path", "axis": "z", "cx": 200, "cy": 50, "x": "10*sin(q)", "a": "q + 20*sin(q)"}))
    ev = Evaluator(d).run(); mo = motion.collect(ev)[0]; pl = next(m for m in mo.values() if m["kind"] == "planet"); F = 60; t = F / 96
    with tempfile.TemporaryDirectory() as tmp:
        p = exporter.export(ev, "blend", Path(tmp) / "m.blend", quality="draft")
        code = f"""import bpy,json
bpy.ops.wm.open_mainfile(filepath={str(p)!r});s=bpy.context.scene;r={{'end':s.frame_end}}
for f in (1,{1 + F},385):
    s.frame_set(f);g=bpy.context.evaluated_depsgraph_get()
    r[f]={{o.name:[list(x) for x in o.evaluated_get(g).matrix_world] for o in s.objects if o.type=='MESH'}}
print('J'+json.dumps(r))"""
        r = subprocess.run([sys.executable, "-X", "utf8", "-c", code], capture_output=True, text=True, encoding="utf8")
    j = json.loads(next(l for l in r.stdout.splitlines() if l.startswith("J"))[1:]); assert j["end"] == 384
    ang = lambda M: math.atan2(M[1][0], M[0][0]); same = lambda a, b: abs(math.remainder(a - b, math.tau)) < 1e-3
    a = j[str(1 + F)]
    for k in range(3):
        M = a[f"行星輪 ×3 {k + 1}"]; L = pose(pl, k, t) * __import__("build123d").Location(tuple(pl["pivots"][k]))
        assert math.dist([M[i][3] for i in range(3)], [*L.position]) < 1e-3 and same(ang(M), math.tau * pl["spin"] * t), (k, M)
    M, L = a["pa"], motion.pose(next(m for m in mo.values() if m["kind"] == "path"), 0, t) @ [200, 50, 0, 1]; assert math.dist([M[i][3] for i in range(3)], L[:3]) < 1e-3 and same(ang(M), math.radians(t * 360 + 20 * math.sin(math.tau * t))), M
    assert same(ang(a["太陽輪"]), math.tau * t) and same(ang(a["行星架"]), math.tau * t / 4)
    assert abs(a["sl"][0][3] - 30 * (1 - math.cos(math.tau * 2 * t)) / 2) < .01, a["sl"]
    assert all(near(x, y, 1e-3) for n in j["1"] for A, B in zip(j["1"][n], j["385"][n]) for x, y in zip(A, B)), "loop"

def example(k): return json.loads(next((ROOT / "examples").glob(f"{k}-*.ecad")).read_text(encoding="utf-8"))

def test_bambu_project():
    """P3C 專案：混色、支撐面、省料模式；並模擬 Studio 開檔時的欄位還原規則。"""
    import io, re
    from easycad import assembly, bambu
    if not bambu.profiles(): return print("  （未安裝 Bambu Studio，略過）")
    ev = Evaluator(example(2)).run()
    for nz in ("0.2", "0.4"):
        with tempfile.TemporaryDirectory() as t:
            p = assembly.export_print(ev, "3mf", Path(t) / "b.3mf", None, "draft", title="測試<&>", studio={"nozzle": nz, "skin": "#ffa6a6", "support": True}); z = zipfile.ZipFile(io.BytesIO(p.read_bytes()))
            j = json.loads(z.read("Metadata/project_settings.config")); cfg = z.read("Metadata/model_settings.config").decode(); main = z.read("3D/3dmodel.model").decode()
        n = len(j["filament_colour"]); base = bambu._flat("process", j["print_settings_id"]); keep = j["different_settings_to_system"][0].split(";")
        gui = {k: j[k] if k in keep else base.get(k, "0") for k in ("enable_support", "support_interface_filament", *bambu.SUPPORT)}
        assert gui == {"enable_support": "1", "support_interface_filament": "7", **bambu.SUPPORT} and j["prime_volume_mode"] == "Saving", gui
        assert len(j["different_settings_to_system"]) == len(j["inherits_group"]) == n + 2 and len(j["flush_volumes_matrix"]) == n * n
        assert j["printer_model"] == "Bambu Lab P3C" and j["nozzle_diameter"] == [nz] and j["filament_colour"][:7] == [*bambu.CMYKW, "#FFA6A6", "#FFFFFF"]
        assert [x.split(" @")[0] for x in j["filament_settings_id"][:7]] == ["Bambu PLA Palette"] * 5 + ["Bambu PLA Basic", "Bambu PETG Basic"] and j["filament_type"][6] == "PETG"
        for c, r in zip(j["filament_mixed_components"][7:], j["filament_mixed_sublayer_ratios"][7:]):
            assert {*map(int, c.split(","))} <= {1, 2, 3, 4, 5} and abs(sum(map(float, r.split(","))) - 1) < 1e-6
        import xml.dom.minidom as X; X.parseString(main); X.parseString(cfg)
        use = {int(e) for e in re.findall(r'<part.*?key="extruder" value="(\d+)"', cfg, re.S)}; assert max(use) <= n and 7 not in use, use
    off = bambu.settings("0.4", "#FFA6A6", [], False, [(0, 0)]); assert off["enable_support"] == "0" and "enable_support" not in off["different_settings_to_system"][0]
    pick, mixed = bambu.match(["#FFFFFF", "#000000", "#0090DA", "#FFA6A6", "#FF8800"]); assert list(pick.values()) == [5, 4, 1, 6, 8] and len(mixed) == 1
    us = assembly.layout(ev, (256, 256), tower=bambu.TOWER)[0]
    for u in us:  # 換料塔區域不放零件
        hi = [u["T"][i, 3] + u["lo"][i] + u["size"][i] + 128 for i in (0, 1)]; assert u["tight"] or hi[0] <= 256 - bambu.TOWER[0] + 6 or hi[1] <= 256 - bambu.TOWER[1] + 6, (u["name"], hi)


def test_fuse_overlapping_pattern():
    """陣列成員互相重疊時，聯集與差集不可漏掉零件；停用特徵沿用來源"""
    a = N("a", "cylinder", {"d": 30, "h": 10}); b = N("b", "cylinder", {"d": 20, "h": 10}, pos=[15, 0, 0]); p = N("p", "polar", {"n": 6, "merge": False}, ["b"])
    u = vol(run(a, b, p, N("x", "fuse", {}, ["a", "p"]))); hull = math.pi * 25 ** 2 * 10; assert math.pi * 225 * 10 * 1.5 < u < hull, u
    plate = N("q", "box", {"l": 80, "w": 80, "h": 10}); c = vol(run(plate, a, b, p, N("x", "cut", {}, ["q", "a", "p"]))); assert near(c, 64000 - u), (c, u)
    assert near(vol(run(plate, N("x", "fillet", {"r": 5}, ["q"], off=True))), 64000)


def test_colormix():
    """CMYKW 線組配方，基準值由 Chibi3D 的 matchColor 產生"""
    from easycad import colormix as c
    for h, idx, w in (("#3F5F8F", (0, 1), (80, 20)), ("#C79A5B", (1, 2, 4), (20, 60, 20)), ("#CFA64A", (1, 2), (11, 89)), ("#D3D8DE", (4,), (100,)), ("#E8B93A", (2,), (100,)), ("#D2453C", (1, 2), (57, 43)), ("#7A5CC7", (0, 1, 4), (49, 27, 24)), ("#2B3038", (3,), (100,)), ("#F2EFE8", (4,), (100,))):
        assert c.match(h)[:2] == (idx, w), (h, c.match(h))
    rec = c._table()[0]; assert all(sum(w) == 100 and (len(w) < 3 or min(w) >= 20) and (3 not in i or w[i.index(3)] <= 20) for i, w in rec)
    assert c.to_hex(c.mix((0, 1), [(75, 25)])[0]) == "#525F90"  # Bambu Studio 實測值


def test_print_layout():
    """列印排版：貼床、不重疊、不出界、外購件分開、體積不變"""
    from easycad import assembly
    ev = Evaluator(example(2)).run(); us, buy, n, (w, d) = assembly.layout(ev, (180, 180)); assert len(us) == 6 and n > 1, n
    assert {b["name"]: b["count"] for b in buy} == {"輸出軸承 6002": 1, "M5 螺絲": 6}, buy
    box = []
    for u in us:
        h, s, m, _ = u["parts"][0]; v, _ = assembly.tri_mesh(h, s); M = u["T"] @ m; v = v @ M[:3, :3].T + M[:3, 3]; assert near(np.linalg.det(M[:3, :3]), 1)
        assert abs(v[:, 2].min()) < 1e-6 and abs(v[:, 0]).max() <= w / 2 and abs(v[:, 1]).max() <= d / 2, u["name"]; box.append((u["plate"], v.min(0), v.max(0)))
    for i, a in enumerate(box):
        for b in box[:i]: assert a[0] != b[0] or any(a[2][k] + 5 < b[1][k] or b[2][k] + 5 < a[1][k] for k in (0, 1)), "overlap"
    with tempfile.TemporaryDirectory() as t:
        z = assembly.export_print(ev, "3mf", Path(t) / "x.3mf", (180, 180)); assert z.suffix == ".zip" and len(zipfile.ZipFile(z).namelist()) == n
        p = assembly.export_print(ev, "3mf", Path(t) / "y.3mf", (256, 256)); v, tr = meshio.read_mesh(p.read_bytes(), "3mf")
        assert p.suffix == ".3mf" and abs(v[:, 2].min()) < 1e-3 and v[:, :2].min() > 0 and v[:, :2].max() < 256
        want = sum(s.volume for u in us for _, s, *_ in u["parts"]); a = v[tr]; got = (a[:, 0] * np.cross(a[:, 1], a[:, 2])).sum() / 6; assert near(got, want, .003), (got, want)

def test_print_orient():
    from easycad import assembly
    T_ = N("t", "cone", {"d1": 8, "d2": 40, "h": 10}); go = lambda **k: assembly.layout(run({**T_, **k}))[0][0]
    assert go()["R"][2][2] < -.99 and go(lay="keep")["R"][2][2] > .99 and go(lay="keep")["support"] and not go()["support"]
    assert go(lay="x+")["size"][2] > 39 and not assembly.layout(run({**T_, "make": "buy"}))[0]
    assert assembly.layout(run(N("b", "box", {"l": 290, "w": 10, "h": 5})), (220, 220))[0][0]["over"] is True
    assert assembly.layout(run(N("b", "box", {"l": 260, "w": 10, "h": 5})), (220, 220))[0][0]["over"] is False  # 斜放
    b = assembly.layout(run(N("s", "part", {"part": "shcs", "size": "M5", "L": 20, "thread": True}, rot=[90, 0, 0])))[0][0]; assert b["size"][2] > 24 and not b["support"], b["size"]  # 真實螺紋直立列印
    s = lambda th: assembly.layout(run(N("s", "part", {"part": "shcs", "size": "M5", "L": 20, "thread": th})))[1]
    assert s(False) and assembly.info(run(N("s", "part", {"part": "shcs", "thread": False}, rot=[90, 0, 0])), "s")["dir"] == [0, -1, 0]


def test_ai_claude():
    """Claude 整合：環境清理、合併修改、互撞檢查、自動重修與取消（不實際呼叫 Claude）"""
    from easycad import ai_claude as c
    os.environ["ANTHROPIC_API_KEY"] = "x"; e = c._env(); del os.environ["ANTHROPIC_API_KEY"]; assert not [k for k in e if k.startswith("ANTHROPIC")] and "PATH" in {k.upper() for k in e}
    B = lambda i, x, **k: {"id": i, "type": "box", "name": i, "visible": True, "pos": [x, 0, 0], "rot": [0, 0, 0], "p": {"l": 10, "w": 10, "h": 10}, "in": [], **k}
    doc = {"name": "測", "params": [], "nodes": [B("a", 0), B("b", 5), {**B("c", 0), "type": "cut", "p": {}, "in": ["a", "b"]}], "thumb": "z"}
    m = c.merge(doc, {"nodes": [B("d", 3), {**doc["nodes"][2], "in": ["a", "d"]}], "remove": ["b"]}); assert [n["id"] for n in m["nodes"]] == ["a", "d", "c"] and "thumb" not in m and len(doc["nodes"]) == 3
    try: c.merge(doc, {"remove": ["b"]}); assert False
    except ValueError: pass
    two = lambda x: {"name": "二", "params": [], "nodes": [B("a", 0), B("b", x)]}
    assert c.clashes(two(5)) == {("a", "b"): (500.0, 0)} and not c.clashes(two(10))
    sw = two(20); sw["nodes"][1]["motion"] = {"kind": "slide", "axis": "x", "cx": 0, "cy": 0, "cz": 0, "ratio": 1, "stroke": -15, "phase": 0}; assert c.clashes(sw)  # 只在運動途中相撞
    assert c.parse('說明\n```json\n{"a": 1}\n```') == {"a": 1}
    old, said = c.ask, []
    try:
        ans = iter(["不是 JSON", json.dumps(two(5)), json.dumps(two(12))]); c.ask = lambda s, p, *a: (said.append(p), next(ans))[1]
        d, k, w = c._loop("", "需求", "m", "low", "n", lambda d: d, c.review); assert k == 3 and not w and d["nodes"][1]["pos"][0] == 12 and "互相穿透" in said[2] and "JSON" in said[1]
        c.ask = lambda *a: json.dumps(two(5)); d, k, w = c._loop("", "", "m", "low", "n", lambda d: d, c.review); assert k == 3 and len(w) == 1 and not c._busy.locked()
    finally: c.ask = old



def test_ai_agy():
    """Antigravity CLI：權限限制與登入檢查（不實際呼叫 agy）"""
    from types import SimpleNamespace as N
    from easycad import ai, ai_agy as g
    assert {f"{a}(*)" for a in ("command", "write_file", "read_file", "read_url", "execute_url", "download_url", "mcp")} == set(g.RULES["permissions"]["deny"]) and not g.RULES["permissions"]["allow"]
    f, run, pop, v = g.find, g.subprocess.run, g.subprocess.Popen, g._state["v"]
    seen = []

    class P:
        returncode, res = 0, {"status": "SUCCESS", "response": "好\n"}
        def __init__(s, cmd, stdin, stdout, **k): seen.append((cmd, json.loads(stdin.read()))); stdout.write(b'{"event":"init"}\n' + json.dumps({"event": "result", "result": P.res}).encode())
        poll = wait = lambda s: 0
    try:
        g.find = lambda: "agy"
        for rc in (0, 1):
            g.subprocess.run = lambda *a, **k: N(returncode=rc, stdout="{}")
            assert g.status(fresh=True)["logged_in"] is (rc == 0) and ai.public_config()["ok"]["antigravity"] is (rc == 0)
        g.subprocess.Popen = P
        assert g.ask("系統", "長" * 40000, "m", "low", "l", "n") == "好"
        cmd, sent = seen[0]; assert json.loads(cmd[cmd.index("--settings") + 1]) == g.RULES and len(sent["message"]["content"]) > 40000 and max(map(len, cmd)) < 2000
        P.res = {"status": "ERROR", "response": "", "error": "沒登入"}
        try: g.ask("", "", "m", "low", "l", "n"); assert False
        except g.FeatureError as e: assert "沒登入" in str(e)
    finally: g.find, g.subprocess.run, g.subprocess.Popen, g._state["v"] = f, run, pop, v


def test_ai_progress():
    """AI 即時進度：逐段讀取串流、逐步紀錄、檢查途中停止"""
    from easycad import ai_agy, ai_claude as c
    parts = ['{"name":"模型","nod', 'es":[{"id":"a","type":"box","name":"底座"},{"id":"b","type":"cyl', 'inder","name":"軸"', '}]}']
    cl = lambda x: {"type": "stream_event", "event": {"delta": {"type": "text_delta", "text": x}}}
    ag = lambda x: {"event": "step_update", "step_update": {"step_type": "agent_response", "text_delta": x}}
    for mk, pick in ((cl, c.delta), (ag, ai_agy.delta)):
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, "o"); open(p, "w").close(); d = c._job.d = {"t0": time.monotonic()}; w = c.Watch(p, pick, "設計中", 2)
            try:
                w.poll(); assert d["stage"] == "think"
                for i, x in enumerate(parts):
                    line = json.dumps(mk(x)); cut = len(line) // 2  # 事件可能只寫到一半
                    with open(p, "a") as f: f.write(line[:cut])
                    w.poll()
                    with open(p, "a") as f: f.write(line[cut:] + "\n")
                    w.poll()
                    if i == 1: assert d["nodes"] == 1 and "底座" in d["name"]
                assert d["nodes"] == 2 and "軸" in d["name"] and d["stage"] == "write" and d["k"] == 2 and len(d["log"]) == 1
                c.found(["甲", "乙"]); assert "2 個問題" in d["log"][-1][1]
            finally: w.f.close(); c._job.d = None
    c._job.stop = lambda: True
    try: c.halt(); assert False
    except c.FeatureError: pass
    finally: c._job.stop = None


def gear(id, pos, z, part="spur", rot=(0, 0, 0), **p): return N(id, "part", {"part": part, "m": 2, "z": z, "h": 10, **({"wall": 5} if part == "ringgear" else {"bore": 8}), **p}, pos=list(pos), rot=list(rot))
def auto(ns, params=(), ids=None, **o):
    from easycad import automate
    return automate.plan({"nodes": ns, "params": list(params)}, ids, o)
SID = lambda r: {s["id"].split(":")[0] for s in r["steps"] if s["on"]}
GET = lambda r, i: next(n for n in r["doc"]["nodes"] if n["id"] == i)


def test_automate_pair():
    """自動組裝：貼合、對齒、連動、補件、取消項目、設計變數"""
    from easycad import assembly, automate
    src = [gear("a", (0, 0, 0), 17), gear("b", (50, 13, 3), 32)]; keep = json.dumps(src); r = auto(src, check=True)
    assert json.dumps(src) == keep and r["check"]["ok"] and r["check"]["moving"] and not r["problems"], (r["check"], r["problems"])
    b = GET(r, "b"); assert near(math.hypot(*b["pos"][:2]), 49) and near(b["motion"]["ratio"], -17 / 32) and near(b["motion"]["cx"], b["pos"][0])
    ev = Evaluator(r["doc"]).run(); assert not ev.errors, ev.errors
    buy = {q["name"] for q in assembly.units(ev)[1]}; assert any("608" in n for n in buy) and any("軸" in n for n in buy)
    # 對照組：故意轉半齒，模擬必須抓到
    from easycad.automate import Planner
    p = Planner({"nodes": src, "params": []}, None, {"off": ["shaft", "bearing", "keep", "base"]}); p.run(); assert p.check()["ok"]
    p.pairs[0][1].M = p.pairs[0][1].M @ automate.spin(2, 180 / 32); assert p.teeth({})
    # 取消勾選
    r = auto(src, off=["base", "keep", "motion"]); assert {"bearing", "shaft"} <= SID(r) and not {"base", "keep"} & SID(r) and "motion" not in GET(r, "b") and not any(n["type"] == "cut" for n in r["doc"]["nodes"])
    # 已組好的再跑一次，不再搬動或重複補件
    d = auto(src)["doc"]; r = auto(d["nodes"]); assert not SID(r), r["steps"]
    # 設計變數改變後仍貼合
    r = auto([gear("a", (0, 0, 0), "z1"), gear("b", (60, 0, 0), "z2")], [{"name": "z1", "expr": 16}, {"name": "z2", "expr": 24}], off=["base", "shaft", "bearing", "keep"])
    d = r["doc"]; d["params"][1]["expr"] = 31; ev = Evaluator(d).run(); assert near(ev.vals["b"].loc.position.X, 47) and not SID(auto(d["nodes"], d["params"], off=["base", "shaft", "bearing", "keep"]))


def test_automate_kinds():
    """自動組裝：各軸向、斜齒、人字齒、單顆配對、雙聯、模數不同"""
    for ns in ([gear("a", (0, 0, 0), 16, rot=(0, 90, 0)), gear("b", (0, 50, 5), 30, rot=(0, 90, 0))], [gear("a", (0, 0, 0), 16, rot=(-90, 0, 0)), gear("b", (40, 3, 5), 30, rot=(90, 0, 0))],
               [gear("a", (0, 0, 0), 16, "helical", beta=20), gear("b", (50, 0, 0), 24, "helical", beta=20)], [gear("a", (0, 0, 0), 12, "herring", beta=25), gear("b", (50, 0, 0), 16, "herring", beta=25)]):
        r = auto(ns, check=True, off=["base", "shaft", "bearing", "keep"]); assert r["check"]["ok"] and r["check"]["moving"] and not r["problems"], (ns[0], r["check"], r["problems"])
    r = auto([gear("a", (0, 0, 0), 18)], ratio=3); m = [n for n in r["doc"]["nodes"] if n["name"] == "配對齒輪"]; assert m[0]["p"]["z"] == 54 and near(m[0]["motion"]["ratio"], -1 / 3)
    r = auto([gear("a", (0, 0, 0), 16), gear("b", (50, 0, 0), 24, m=1.5)]); assert r["problems"] and "module" not in SID(r)
    r = auto([gear("a", (0, 0, 0), 16), gear("b", (50, 0, 0), 24, m=1.5)], on=["module:b"]); assert not r["problems"] and near(GET(r, "b")["pos"][0], 40)
    r = auto([gear("a", (0, 0, 0), 14), N("d", "part", {"part": "double_gear", "m": 2, "z1": 30, "z2": 12, "h1": 8, "h2": 8, "bore": 5}, pos=[60, 0, 0], rot=[0, 0, 0]), gear("c", (110, 0, 9), 28)]); assert near(GET(r, "c")["motion"]["ratio"], 14 / 30 * 12 / 28)
    assert auto([BOX])["problems"]


def test_automate_planet():
    """自動組裝：行星齒輪由一顆補成三顆並補行星架；齒數不合要說明"""
    r = auto([gear("r", (10, 5, 0), 48, "ringgear", (0, 0, 3)), gear("s", (70, 0, 0), 12, bore=5), gear("p", (90, 40, 0), 18)], check=True)
    assert r["check"]["ok"] and r["check"]["moving"] and not r["problems"], (r["check"], r["problems"])
    ps = [n for n in r["doc"]["nodes"] if (n.get("motion") or {}).get("kind") == "planet"]; assert len(ps) == 3 and near(ps[0]["motion"]["ratio"], .2) and any(n["name"] == "行星架" for n in r["doc"]["nodes"])
    r = auto([gear("r", (0, 0, 0), 50, "ringgear"), gear("s", (70, 0, 0), 18), gear("p", (90, 40, 0), 18)]); assert "54" in r["problems"][0]
    assert not auto([gear("r", (0, 0, 0), 50, "ringgear"), gear("s", (70, 0, 0), 18), gear("p", (90, 40, 0), 18)], on=["ringz"])["problems"]


def test_snap():
    """拖曳吸附：齒輪咬合、軸孔同心、平面貼平、太遠與模數不同不吸附"""
    from easycad import automate
    M = lambda *p: automate.loc_mat(p, (0, 0, 0))
    P = lambda r: r["m"][12:15]
    d = {"nodes": [{**gear("a", (0, 0, 0), 16), "motion": {"kind": "rotate", "axis": "z", "ratio": 1}}, gear("b", (90, 0, 0), 32), gear("c", (200, 0, 0), 32, m=1.5), N("s", "part", {"part": "shaft", "d": 8, "L": 40}, pos=[-60, 0, 0]), N("x", "box", {"l": 20, "w": 20, "h": 10}, pos=[0, 200, 0]), N("y", "box", {"l": 20, "w": 20, "h": 5}, pos=[0, 300, 0])], "params": []}
    r = automate.snap(d, "b", M(49, 1, .5), 3); assert r["kind"] == "mesh" and near(math.hypot(*P(r)[:2]), 48) and near(P(r)[2], 0) and near(r["motion"]["ratio"], -.5)
    assert automate.snap(d, "b", M(60, 0, 0), 3)["m"] is None and automate.snap(d, "b", M(49, 0, 0), 3, ["a"])["m"] is None
    assert "模數" in automate.snap(d, "c", M(40, 0, 0), 3)["warn"]
    r = automate.snap(d, "s", M(1.2, .8, .5), 3); assert r["kind"] == "coax" and np.abs(P(r)).max() < 1e-6, r
    r = automate.snap(d, "y", M(1, 201, 11), 3); assert np.allclose(P(r), [0, 200, 10], atol=1e-6) and "貼平" in r["text"], r



# ---------- 接合 ----------
def box(i, l, w, h, pos=(0, 0, 0)): return N(i, "box", {"l": l, "w": w, "h": h}, pos=list(pos))
def shaft(d, L, pos=(0, 0, 0)): return N("S", "part", {"part": "shaft", "d": d, "L": L}, pos=list(pos))
def holed(d, h=10): return [box("b", 40, 40, h), N("c", "cylinder", {"d": d, "h": h * 2}, pos=[0, 0, -h / 2]), N("板", "cut", ins=["b", "c"])]


def jrun(ns, **k):
    from easycad import joints
    d = {"nodes": ns, "params": [], **k}; return d, joints.check(d, (256, 256))


def jput(d, r):
    """把後端回傳的節點、移動與增量套回文件"""
    from easycad import automate, joints
    d = copy.deepcopy(d); d["nodes"] = r.get("nodes") or d["nodes"]; p = joints.Planner(d, None, {})
    for m in r.get("moves", []): p.apply(m["id"], np.array(m["m"]).reshape(4, 4).T)
    for e in r.get("edits", []):
        n = p.raw_node(e["id"]); n["pos"] = [automate.add_to(a, b) for a, b in zip(n["pos"], e.get("pos", (0, 0, 0)))]
        for k, v in e.get("p", {}).items(): n["p"][k] += v
        if "ratio" in e: n["motion"]["ratio"] = e["ratio"]
    d["nodes"] = p.doc["nodes"]; d["joints"] = r.get("joints", d.get("joints", [])); return d


def jpos(d, i): return next(n["pos"] for n in d["nodes"] if n["id"] == i)
def jbad(r): return [(q["st"], q["text"]) for q in r["items"] if q["st"] != "ok"]


def test_joints_check():
    """標記：貼平、差一點、穿入、孤立、軸孔、凸出、超出列印床、螺絲不誤標"""
    A = box("A", 20, 20, 10)
    for ns, st, kind in [([A, box("B", 10, 10, 5, (0, 0, 10))], "ok", "face"), ([A, box("B", 10, 10, 5, (0, 0, 11.2))], "near", "gap"), ([A, box("B", 10, 10, 5, (0, 0, 8))], "hit", "clash"),
                         (holed(8.2) + [shaft(8, 10)], "ok", "coax"), (holed(7.7) + [shaft(8, 10)], "hit", "bore"), (holed(8.2, 20) + [shaft(8, 20, (0, 0, 17))], "near", "depth"), (holed(8.2) + [shaft(8, 60)], "near", "poke"), ([box("A", 400, 20, 10)], "over", "bed")]:
        r = jrun(ns)[1]; assert r["done"] and (st, kind) in [(q["st"], q["kind"]) for q in r["items"]], (kind, r["items"])
    r = jrun([A, box("B", 10, 10, 5, (0, 0, 50))])[1]; assert not r["items"] and len(r["loose"]) == 2
    r = jrun([N("s", "part", {"part": "shcs", "size": "M5", "L": 20}), N("n", "part", {"part": "nut", "size": "M5"}, pos=[0, 0, -15])])[1]; assert not [q for q in r["items"] if q["st"] == "hit"], r["items"]


def test_joints_fix():
    """每種修正後重新檢查，問題消失且沒有新的重疊"""
    from easycad import joints
    A = box("A", 20, 20, 10)
    for ns, how in [([A, box("B", 10, 10, 5, (0, 0, 11.2))], "flush"), ([A, box("B", 10, 10, 5, (0, 0, 8))], "away"), (holed(7.7) + [shaft(8, 10)], "bore"), (holed(8.2, 20) + [shaft(8, 20, (0, 0, 17))], "seat"), (holed(8.2) + [shaft(8, 60)], "trim"), ([box("A", 400, 20, 10)], "bed"),
                    ([gear("A", (0, 0, 0), 16), gear("B", (48, 0, 0), 32, rot=[0, 0, .3])], "mesh"), ([gear("A", (0, 0, 0), 20), shaft(9, 20, (0, 0, -5))], "bore")]:
        d, r = jrun(ns); q = next(q for q in r["items"] if how in [f["how"] for f in q["fixes"]])
        e = jput(d, joints.fix(d, q, how, (256, 256))); r = joints.check(e, (256, 256)); assert r["done"] and not r["errors"] and not jbad(r), (how, jbad(r))


def pick(d, i, want):
    from easycad import joints
    s = joints.Planner(d, None, {}).ev.parts(i)[0][1]
    return {"id": i, "k": 0, "kind": "face", "i": next(k for k, f in enumerate(s.faces()) if want(f))}
def side(z): return lambda f: f.geom_type.name == "PLANE" and near(f.normal_at().Z, z)
def tube(f): return f.geom_type.name == "CYLINDER"


def jmate(d, a, b, **o):
    from easycad import joints
    r = joints.mate(d, a, b, o); e = jput(d, {"moves": [{"id": a["id"], "m": r["m"]}]}); e["joints"] = [r["joint"]]; return e


def test_joints_mate():
    """點選接合：貼平、間距、點哪貼哪、孔軸；之後移動或改尺寸會跟著"""
    from easycad import joints
    d = {"params": [], "nodes": [box("A", 60, 60, 10), box("B", 10, 10, 5, (90, 30, 40))]}; lo, hi = pick(d, "B", side(-1)), pick(d, "A", side(1))
    assert np.allclose(jpos(jmate(d, lo, hi, gap=2), "B"), [0, 0, 12], atol=1e-6)
    assert np.allclose(jpos(jmate(d, lo, {**hi, "at": [22, -20, 10]}), "B"), [22, -20, 10], atol=1e-6)
    e = jmate(d, pick(d, "B", side(1)), hi, flip=True); assert np.allclose(jpos(e, "B"), [0, 0, 10], atol=1e-6)  # 翻面不可陷進對方
    e = jmate(d, lo, hi); f = copy.deepcopy(e); f["nodes"][0]["pos"] = [5, 0, 3]; g = jput(f, joints.solve(f, ["A"])); assert np.allclose(jpos(g, "B"), [5, 0, 13], atol=1e-6)
    f = copy.deepcopy(e); f["nodes"][0]["p"]["h"] = 25; g = jput(f, joints.solve(f, ["A"])); assert np.allclose(jpos(g, "B"), [0, 0, 25], atol=1e-6) and not joints.solve(g, ["A"])["moves"]
    d = {"params": [], "nodes": holed(8.2, 20) + [{**shaft(8, 20, (70, 10, 5)), "rot": [0, 90, 0]}]}; e = jmate(d, pick(d, "S", tube), pick(d, "板", tube))
    assert near(jpos(e, "S")[0], 0) and not jbad(joints.check(e, (256, 256)))
    e["nodes"][2]["pos"] = [0, 30, 0]; assert near(jpos(jput(e, joints.solve(e, ["板"])), "S")[1], 30)


def test_joints_auto():
    """自動選面：六個方向、孔軸、齒輪、只給兩件、指定方向與沒有可用面"""
    from easycad import automate, joints
    A = box("A", 60, 50, 40); X = lambda n: {"id": n}; two = lambda *n: {"params": [], "nodes": list(n)}
    clean = lambda e: not [q for q in joints.check(e, (256, 256))["items"] if q["st"] == "hit"]
    d = two(A, box("B", 10, 14, 5, (90, 30, 70)))
    for v in [(0, 0, 1), (0, 0, -1), (1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0)]:
        hi = pick(d, "A", lambda f: np.allclose([*f.normal_at()], v, atol=1e-6)); r = joints.mate(d, X("B"), hi); m = np.array(r["m"]).reshape(4, 4).T
        assert np.allclose(m[:3, :3], np.eye(3), atol=1e-6) and clean(jmate(d, X("B"), hi)) and len(r["sides"]) == 6, v
        full = joints.mate(d, r["a"], hi); assert np.allclose(full["m"], r["m"]) and full["text"] == r["text"], v  # 與自己點同一面相同
        near_ = joints.check(jmate(d, X("B"), hi), (256, 256))["items"]; assert ("ok", "face") in [(q["st"], q["kind"]) for q in near_], (v, near_)
    top = pick(d, "A", side(1)); d["nodes"][1]["rot"] = [30, 0, 0]; e = jmate(d, X("B"), top); assert np.allclose(e["nodes"][1]["rot"], 0, atol=1e-6) and near(jpos(e, "B")[2], 40)
    d["nodes"][1]["rot"] = [0, 0, 0]; e = jmate(d, {"id": "B", "side": "右"}, top); assert near(jpos(e, "B")[2], 45) and clean(e)  # 右面朝下，寬 10 的一半
    d = two(*holed(8.2, 20), box("b2", 30, 30, 10, (80, 0, 0)), N("c2", "cylinder", {"d": 5.2, "h": 30}, pos=[74, 0, -5]), N("c3", "cylinder", {"d": 8.2, "h": 30}, pos=[86, 0, -5]), N("多孔", "cut", ins=["b2", "c2", "c3"]), {**shaft(8, 40, (0, 70, 5)), "rot": [0, 90, 0]})
    e = jmate(d, X("S"), pick(d, "板", tube)); assert near(jpos(e, "S")[0], 0) and near(jpos(e, "S")[1], 0) and clean(e)
    e = jmate(d, X("S"), X("多孔")); assert near(jpos(e, "S")[0], 86) and clean(e)
    e = jmate(d, X("多孔"), {**pick(d, "S", tube)}); assert clean(e) and ("ok", "coax") in [(q["st"], q["kind"]) for q in joints.check(e, (256, 256))["items"]]
    for a, b in (("板", tube), ("S", lambda f: tube(f) and near(f.radius, 2.6))):
        try: jmate(d, X("S" if a == "S" else "多孔"), pick(d, "多孔" if a == "S" else "板", b)); assert False, a
        except joints.FeatureError as x: assert "沒有能配" in str(x)
    d = two(A, N("O", "sphere", {"d": 20}, pos=[90, 0, 0]))
    try: jmate(d, X("O"), pick(d, "A", side(1))); assert False
    except joints.FeatureError as x: assert "沒有平面" in str(x)
    d = two(gear("A", (0, 0, 0), 16), gear("B", (51, 0, 0), 32)); r = joints.mate(d, X("B"), X("A")); assert r["kind"] == "mesh"
    d = two(A, box("B", 10, 14, 5, (50, 5, 10))); assert joints.apart(d, ["A", "B"]); e = jmate(d, X("B"), X("A")); assert np.allclose(jpos(e, "B"), [35, 5, 10], atol=1e-6) and not joints.apart(e, ["A", "B"])


def test_joints_attach():
    """貼附：保留轉好的方向、不穿入、有孔時螺絲坐進孔口"""
    from easycad import joints
    A = box("A", 60, 60, 20); scr = lambda rot=(0, 0, 0): N("S", "part", {"part": "shcs", "size": "M5", "L": 20}, pos=[90, 0, 0], rot=list(rot))
    def go(ns, i, b, **k):
        d = {"params": [], "nodes": ns}; r = joints.attach(d, i, b(d), **k); e = jput(d, {"moves": [{"id": i, "m": r["m"]}]}); p = joints.Planner(e, None, {}); p.eval(); return e, r, joints.world(p, i)[:3, :3], joints.world(p, i)[:3, 3]
    top = lambda d: pick(d, "A", side(1))
    for r in ((0, 0, 0), (180, 0, 0), (0, 180, 0), (0, 0, 30)):  # 平面：方向不變，也不穿入
        d0 = {"params": [], "nodes": [A, scr(r)]}; p = joints.Planner(d0, None, {}); p.eval(); R0 = joints.world(p, "S")[:3, :3]; e, q, R, t = go([A, scr(r)], "S", top); assert not q["clash"] and np.allclose(R, R0, atol=1e-6), (r, q); assert np.allclose(t[:2], 0, atol=1e-3)
        d0 = {"params": [], "nodes": [A, box("B", 10, 14, 5, (90, 0, 0))]}; d0["nodes"][1]["rot"] = list(r); p = joints.Planner(d0, None, {}); p.eval(); R0 = joints.world(p, "B")[:3, :3]; e, q, R, t = go(d0["nodes"], "B", top); assert not q["clash"] and np.allclose(R, R0, atol=1e-6), r
    H = [box("b", 60, 60, 20), N("c", "cylinder", {"d": 5.5, "h": 60}, pos=[10, 0, -20]), N("A", "cut", ins=["b", "c"])]
    def rim(d): s = joints.Planner(d, None, {}).ev.parts("A")[0][1]; return {"id": "A", "k": 0, "kind": "edge", "i": next(k for k, x in enumerate(s.edges()) if x.geom_type.name == "CIRCLE" and near(x.arc_center.Z, 20))}
    e, q, R, t = go(H + [scr()], "S", rim, view=(1, -1, 1)); assert not q["clash"] and np.allclose(t, [10, 0, 20], atol=1e-6) and near(R[2, 2], 1), (q, t)
    e, q, R, t = go(H + [scr((0, 90, 0))], "S", rim, view=(1, -1, 1)); assert not q["clash"] and np.allclose(t, [10, 0, 20], atol=1e-6) and near(R[2, 2], 1)
    two = [N("A", "part", {"part": "shcs", "size": "M8", "L": 30}), scr()]  # 螺絲頭上沒有合適的孔：整支放在外面
    for k in (0, 1):
        def ring(d): s = joints.Planner(d, None, {}).ev.parts("A")[0][1]; z = s.bounding_box().max.Z; return {"id": "A", "k": 0, "kind": "edge", "i": max((x.arc_center.Z, x.radius, i) for i, x in enumerate(s.edges()) if x.geom_type.name == "CIRCLE")[2]} if k else {"id": "A", "k": 0, "kind": "face", "i": next(i for i, x in enumerate(s.faces()) if x.geom_type.name == "PLANE" and near(x.normal_at().Z, 1) and near(x.center().Z, z))}
        e, q, R, t = go(two, "S", ring, view=(1, -1, 1)); assert not q["clash"] and near(abs(R[2, 2]), 1), (k, q)
    e, q, R, t = go([A, {**scr(), "pos": [0, 0, 20]}], "S", top, keep=True); assert not q["same"] and not q["clash"]
    e, q, R, t = go([A, box("B", 10, 10, 5, (20, 0, 20))], "B", top, keep=True); assert q["same"]
    e, q, R, t = go([A, N("O", "sphere", {"d": 20}, pos=[90, 0, 0])], "O", top); assert not q["clash"] and near(t[2], 30)


def test_joints_solve():
    """自動組裝後移動齒輪：軸件、底座孔與底板跟著；矛盾的接合要回報"""
    from easycad import automate, joints
    r = automate.plan({"params": [], "nodes": [gear("A", (0, 0, 0), 16), gear("B", (50, 13, 0), 32)]}); d = {**r["doc"], "joints": r["joints"]}
    b = next(n for n in d["nodes"] if n["id"] == "B"); b["pos"] = [b["pos"][0] + 30, b["pos"][1] + 5, b["pos"][2]]
    q = joints.solve(d, ["B"]); assert q["moves"] and q["edits"] and not q["conflicts"]
    g = jput(d, q); r = joints.check(g, (256, 256)); assert not jbad(r), jbad(r)
    q = joints.solve(g, ["B"]); assert not q["moves"] and not q["edits"]
    d = {"params": [], "nodes": [box("A", 20, 20, 10), box("B", 10, 10, 5, (0, 0, 10)), box("C", 10, 10, 5, (0, 0, 15))]}; p = joints.Planner(d, None, {}); w = lambda i: joints.world(p, i)
    d["joints"] = [{**joints.link(p, "link", a, b, w(a), w(b)), "id": a + b} for a, b in ("AB", "BC", "AC")]; d["nodes"][0]["pos"] = [3, 0, 0]
    q = joints.solve(d, ["A"]); assert not q["conflicts"] and len(q["moves"]) == 2
    d["joints"][2]["off"][0][0] += 4; assert joints.solve(d, ["A"])["conflicts"]


def test_joints_attach_face():
    """貼附時指定要用哪一面：那一面朝向目標、中心對中心，不穿入"""
    from easycad import joints
    for n in ((0, 0, 1), (0, 0, -1), (1, 0, 0), (0, -1, 0)):
        for to in ((0, 0, 1), (0, 1, 0)):
            d = {"params": [], "nodes": [box("A", 60, 50, 20), box("B", 10, 14, 6, (90, 0, 0))]}; p = joints.Planner(d, None, {})
            i = lambda q, v: next(k for k, f in enumerate(p.ev.parts(q)[0][1].faces()) if np.allclose([*f.normal_at()], v, atol=1e-6))
            r = joints.attach(d, "B", {"id": "A", "k": 0, "kind": "face", "i": i("A", to)}, face={"k": 0, "i": i("B", n)}); D = np.array(r["m"]).reshape(4, 4).T
            assert not r["clash"] and np.allclose(D[:3, :3] @ n, [-v for v in to], atol=1e-6), (n, to, r)


def test_joints_hold():
    """單獨微調：另一件不動、接合記住新位置；一起微調的兩件彼此不變"""
    from easycad import automate, joints
    d = {"params": [], "nodes": [box("A", 20, 20, 10), box("B", 10, 10, 5, (0, 0, 10)), box("C", 10, 10, 5, (0, 0, 15))]}; p = joints.Planner(d, None, {}); w = lambda i: joints.world(p, i)
    d["joints"] = [{**joints.link(p, "link", a, b, w(a), w(b)), "id": a + b} for a, b in ("AB", "BC")]; old = copy.deepcopy(d["joints"])
    d["nodes"][1]["pos"], d["nodes"][1]["rot"] = [3, 0, 12], [0, 0, 30]; plain = joints.solve(copy.deepcopy(d), ["B"]); assert len(plain["moves"]) == 2 and plain["joints"] == old
    q = joints.solve(d, ["B"], hold=["B"]); assert not q["moves"] and not q["conflicts"] and q["joints"] != old and not joints.solve(d, ["B"])["moves"]
    d["nodes"][0]["pos"] = [7, 0, 0]; q = joints.solve(d, ["A"]); assert len(q["moves"]) == 2; g = jput(d, q); assert np.allclose(g["nodes"][1]["pos"], [10, 0, 12]) and np.allclose(g["nodes"][2]["pos"], [7, 0, 15]), g["nodes"]
    keep = copy.deepcopy(g["joints"]); g["nodes"][1]["pos"][0] += 5; g["nodes"][2]["pos"][0] += 5; q = joints.solve(g, ["B", "C"], hold=["B", "C"]); assert not q["moves"] and not q["conflicts"] and q["joints"][1] == keep[1] and q["joints"][0] != keep[0]
    r = automate.plan({"params": [], "nodes": [gear("A", (0, 0, 0), 16), gear("B", (50, 13, 0), 32)]}); d = {**r["doc"], "joints": r["joints"]}
    b = next(n for n in d["nodes"] if n["id"] == "B"); b["pos"][0] += 1; assert not joints.solve(d, ["B"], hold=["B"])["moves"]


def test_snap_solid():
    """吸附不可插進沒有孔的零件"""
    from easycad import automate, joints
    d = {"params": [], "nodes": [N("h", "part", {"part": "shcs"}), N("e", "part", {"part": "eyebolt"}, pos=[60, 0, 40])]}
    for z in (2, 8, 16, 20):
        m = automate.snap(d, "e", automate.loc_mat((1, 1, z), (0, 0, 0)), 4)["m"]
        if m: d2 = copy.deepcopy(d); d2["nodes"][1]["pos"] = m[12:15]; assert not [q for q in joints.check(d2, (256, 256))["items"] if q["st"] == "hit"], z
        assert m or z < 16, z


bad = 0
for n, f in list(globals().items()):
    if n.startswith("test_") and (len(sys.argv) < 2 or any(a in n for a in sys.argv[1:])):
        t = time.time()
        try: f(); print("ok  ", n, round(time.time() - t, 1))
        except BaseException: bad += 1; print("FAIL", n); traceback.print_exc()
sys.exit(bad)
