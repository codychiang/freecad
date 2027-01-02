"""在獨立行程中以 Blender 官方 bpy 模組產生 .blend（避免與 OpenCascade 的 DLL 互相影響）。

用法：python -m easycad.blender_worker job.json
"""
import json
import math
import sys
from pathlib import Path


FPS, TURN = 24, 96  # 驅動件每圈 4 秒


def fcurves(obj):
    a = obj.animation_data
    return a.action.layers[0].strips[0].channelbag(a.action_slot).fcurves


def spin(obj, axis, turns_per_drive, turns):
    """整段時間等速旋轉，前後無限延伸。"""
    obj.rotation_euler = (0, 0, 0)
    obj.keyframe_insert("rotation_euler", index=axis, frame=1)
    obj.rotation_euler[axis] = math.tau * turns_per_drive * turns
    obj.keyframe_insert("rotation_euler", index=axis, frame=1 + TURN * turns)
    obj.rotation_euler[axis] = 0
    for c in fcurves(obj):
        c.extrapolation = "LINEAR"
        for k in c.keyframe_points:
            k.interpolation = "LINEAR"


def animate(bpy, col, obj, mo, turns, empties):
    """把 CAD 的運動設定轉成關鍵影格；物件原點已移到旋轉中心。"""
    axis = "xyz".index(mo["axis"])
    if mo["kind"] == "rotate":
        spin(obj, axis, mo["ratio"], turns)
    elif mo["kind"] == "planet":  # 公轉交給父層空物件，子物件補上相對自轉
        key = (mo["axis"], *mo["c"], mo["ratio"])
        if key not in empties:
            e = empties[key] = bpy.data.objects.new("公轉中心", None)
            e.location = mo["c"]
            col.objects.link(e)
            spin(e, axis, mo["ratio"], turns)
        obj.parent = empties[key]
        obj.location = [a - b for a, b in zip(mo["pivot"], mo["c"])]
        spin(obj, axis, mo["spin"] - mo["ratio"], turns)
    elif mo["kind"] == "path":  # 逐格寫入樣本，與 motion.py 的內插一致
        from mathutils import Euler, Matrix
        ax2 = "xyz".index(mo["axis2"]) if "axis2" in mo else None
        base, n = tuple(obj.location), TURN * turns
        for f in range(n + 1):
            x = (f / TURN % mo["turns"]) * (len(mo["s"]) - 1) / mo["turns"]
            i = min(int(x), len(mo["s"]) - 2)
            dx, dy, dz, a, *rest = [p + (q - p) * (x - i) for p, q in zip(mo["s"][i], mo["s"][i + 1])]
            obj.location = [p + q for p, q in zip(base, (dx, dy, dz))]
            ang1 = math.radians(a) + math.tau * round((mo["s"][-1][3] - mo["s"][0][3]) / 360) * (f // (TURN * mo["turns"]))
            if ax2 is not None and rest:
                ang2 = math.radians(rest[0]) + math.tau * round((mo["s"][-1][4] - mo["s"][0][4]) / 360) * (f // (TURN * mo["turns"]))
                obj.rotation_euler = (Matrix.Rotation(ang1, 3, "XYZ"[axis]) @ Matrix.Rotation(ang2, 3, "XYZ"[ax2])).to_euler("XYZ")
                obj.keyframe_insert("rotation_euler", frame=1 + f)
            else:
                obj.rotation_euler[axis] = ang1
                obj.keyframe_insert("rotation_euler", index=axis, frame=1 + f)
            obj.keyframe_insert("location", frame=1 + f)
        obj.location, obj.rotation_euler = base, (0, 0, 0)
        for c in fcurves(obj):
            for k in c.keyframe_points:
                k.interpolation = "LINEAR"
    else:
        if not mo["ratio"]:
            return
        prop, full = ("location", mo["stroke"]) if mo["kind"] == "slide" else ("rotation_euler", math.radians(mo["angle"]))
        value, f = getattr(obj, prop), lambda x: (1 - math.cos(math.tau * x)) / 2
        base, n = value[axis], math.ceil(turns * abs(mo["ratio"]) * 24)  # 每次往復 24 個影格點
        for i in range(n + 1):
            t = turns * i / n
            value[axis] = base + full * (f(mo["ratio"] * t + mo["phase"]) - f(mo["phase"]))
            obj.keyframe_insert(prop, index=axis, frame=1 + TURN * t)
        value[axis] = base


def main(job_path):
    import bpy
    import numpy as np
    from mathutils import Vector

    job = json.loads(Path(job_path).read_text(encoding="utf-8"))
    data = np.load(job["npz"])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    us = scene.unit_settings
    us.system, us.length_unit, us.scale_length = "METRIC", "MILLIMETERS", 0.001  # 1 單位 = 1 mm
    col = bpy.data.collections.new(job["title"][:60])
    scene.collection.children.link(col)

    lo, hi, mats, empties = np.full(3, 1e18), np.full(3, -1e18), {}, {}
    turns = job["turns"]
    scene.render.fps = FPS
    for i, m in enumerate(job["meshes"]):
        v, t, n = data[f"v{i}"], data[f"t{i}"], data[f"n{i}"]
        lo, hi = np.minimum(lo, v.min(0)), np.maximum(hi, v.max(0))
        mo = m["motion"]
        if mo:
            v = v - np.array(mo["pivot"], v.dtype)
        me = bpy.data.meshes.new(m["name"])
        me.from_pydata(v.tolist(), [], t.tolist())
        me.validate()
        if len(me.loops) == n.shape[0] * 3:  # 沿用 CAD 曲面法向，圓柱面平滑、稜線銳利
            me.normals_split_custom_set(n.reshape(-1, 3).tolist())
        key = (m["color"], m["metal"], m["alpha"])
        if key not in mats:
            mat = bpy.data.materials.new(m["material"])
            mat.use_nodes = True
            rgb = [int(m["color"][k:k + 2], 16) / 255 for k in (1, 3, 5)]
            lin = [((c + .055) / 1.055) ** 2.4 if c > .04045 else c / 12.92 for c in rgb]
            b = next(x for x in mat.node_tree.nodes if x.type == "BSDF_PRINCIPLED")
            b.inputs["Base Color"].default_value = (*lin, 1)
            b.inputs["Metallic"].default_value = 0.9 if m["metal"] else 0.0
            b.inputs["Roughness"].default_value = 0.32 if m["metal"] else 0.45
            b.inputs["Alpha"].default_value = m["alpha"]
            mat.diffuse_color = (*lin, 1)
            mats[key] = mat
        me.materials.append(mats[key])
        obj = bpy.data.objects.new(m["name"], me)
        col.objects.link(obj)
        if mo:
            obj.location = mo["pivot"]
            animate(bpy, col, obj, mo, turns, empties)
            scene.frame_end = TURN * turns  # 最後一格的下一格等於第 1 格，可無縫循環

    # 攝影機與燈光：開檔後可直接算圖
    c, r = Vector(((lo + hi) / 2).tolist()), float(np.linalg.norm(hi - lo)) / 2 or 1
    cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    cam.data.lens = 60
    d = Vector((1, -1.35, .85)).normalized()
    cam.location = c + d * r * 4.6
    cam.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    cam.data.clip_start, cam.data.clip_end = r * .01, r * 100
    scene.collection.objects.link(cam)
    scene.camera = cam
    for name, dv, power, size in (("Key", (1.5, -1, 2), 110, 2.0), ("Fill", (-2, -1, 1), 45, 3.0), ("Rim", (0, 2, 1.5), 60, 2.0)):
        li = bpy.data.lights.new(name, "AREA")
        li.energy, li.size = power * r * r, size * r
        o = bpy.data.objects.new(name, li)
        dv = Vector(dv).normalized()
        o.location, o.rotation_euler = c + dv * r * 4, dv.to_track_quat("Z", "Y").to_euler()
        scene.collection.objects.link(o)
    w = bpy.data.worlds.new("World")
    scene.world = w
    w.use_nodes = True
    bg = next((x for x in w.node_tree.nodes if x.type == "BACKGROUND"), None)
    if bg:
        bg.inputs[0].default_value = (.75, .8, .88, 1)
        bg.inputs[1].default_value = .45
    bpy.ops.wm.save_as_mainfile(filepath=job["out"], compress=True)
    if job.get("render"):
        scene.render.engine = "CYCLES"
        scene.cycles.samples, scene.cycles.use_denoising = 24, False
        scene.render.resolution_x, scene.render.resolution_y = 960, 640
        scene.render.filepath = job["render"]
        bpy.ops.render.render(write_still=True)
    print("OK", math.floor(len(job["meshes"])))


if __name__ == "__main__":
    main(sys.argv[1])
