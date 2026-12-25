"""在獨立行程中以 Blender 官方 bpy 模組產生 .blend（避免與 OpenCascade 的 DLL 互相影響）。

用法：python -m easycad.blender_worker job.json
"""
import json
import math
import sys
from pathlib import Path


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

    lo, hi, mats = np.full(3, 1e18), np.full(3, -1e18), {}
    for i, m in enumerate(job["meshes"]):
        v, t, n = data[f"v{i}"], data[f"t{i}"], data[f"n{i}"]
        lo, hi = np.minimum(lo, v.min(0)), np.maximum(hi, v.max(0))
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
        col.objects.link(bpy.data.objects.new(m["name"], me))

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
