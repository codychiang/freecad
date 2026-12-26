"""Bambu Studio 專案 3MF：P3C、CMYKW 混色、膚色、PETG 支撐面。

機器、製程與耗材參數直接讀取本機安裝的 Bambu Studio 設定檔，因此永遠與使用者的版本一致。
"""
import json
import math
import os
import uuid
import zipfile
from datetime import date
from functools import lru_cache
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

import numpy as np

from . import colormix
from .engine import PROGRESS, FeatureError

BED = (256, 256)
TOWER = (64, 62)  # 為換料塔預留的床面（右後角）
PROCESS = {"0.2": "0.10mm Standard @BBL P3C 0.2 nozzle", "0.4": "0.20mm Standard @BBL P3C"}
SKIN = "#FFA6A6"
CMYKW = colormix.CMYKW
IFACE = 7        # 支撐面使用第 7 卷：PETG Basic 白
MAX_MIXED = 16
SUPPORT = {"support_top_z_distance": "0", "support_interface_spacing": "0", "support_interface_pattern": "rectilinear_interlaced", "independent_support_layer_height": "0"}
VERSION = "02.09.02.65"
# 設定檔裡只供 Studio 管理用、不寫入專案的欄位
META = {"type", "name", "from", "instantiation", "inherits", "include", "setting_id", "filament_id", "compatible_printers", "compatible_prints",
        "compatible_printers_condition", "compatible_prints_condition", "description", "printer_settings_id", "print_settings_id", "filament_settings_id",
        "filament_contact_safe", "filament_emission_safe", "filament_ingredients_safe", "filament_long_retractions_when_ec",
        "filament_retraction_distances_when_ec", "extruder_height_gap", "extruder_clearance_radius", "deretract_speed_extruder_change",
        "adaptive_layer_height", "layer_time_smoothing", "layer_time_smoothing_threshold", "only_one_wall_top", "wall_infill_order", "pre_start_fan_time"}


# ---------- 設定檔 ----------
def _dirs():
    prog = [Path(os.environ[k]) / "Bambu Studio" / "resources" for k in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)") if os.environ.get(k)]
    return ([Path(os.environ["APPDATA"]) / "BambuStudio" / "system" / "BBL"] if os.environ.get("APPDATA") else []) + [p / "profiles" / "BBL" for p in prog]


@lru_cache(1)
def profiles():
    """含有 P3C 設定的 Bambu Studio 設定檔資料夾；沒有安裝時為 None。"""
    return next((p for p in _dirs() if all((p / "machine" / f"Bambu Lab P3C {n} nozzle.json").is_file() for n in PROCESS)), None)


@lru_cache(256)
def _flat(kind, name):
    f = profiles() / kind / f"{name}.json"
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise FeatureError(f"Bambu Studio 缺少設定檔「{name}」，請更新 Bambu Studio 或改用標準 3MF")
    out = dict(_flat(kind, d["inherits"])) if d.get("inherits") else {}
    for i in d.get("include", []):
        out |= _flat(kind, i)
    return out | d


def _filament(base, nozzle):
    for n in (f"{base} @BBL P3C {nozzle} nozzle", f"{base} @BBL P3C"):
        if (profiles() / "filament" / f"{n}.json").is_file():
            return n, _flat("filament", n)
    raise FeatureError(f"Bambu Studio 沒有「{base}」的 P3C 設定，請更新 Bambu Studio")


# ---------- 配色 ----------
def match(colors, skin=SKIN):
    """每個顏色 → 耗材編號。回傳 (對照表, 混色 [(預測顏色, 耗材編號, 比例 %)])。膚色只單獨使用，不參與混色。"""
    pick, mixed = {}, []
    for c in colors:
        idx, w, hx, d = colormix.match(c.upper())
        ds = float(colormix.delta(colormix.lab(colormix.rgb(c))[0], colormix.lab(colormix.rgb(skin)))[0])
        if ds <= d + .5 or (ds < colormix.DIRECT and len(idx) > 1):
            pick[c] = IFACE - 1
        elif len(idx) == 1:
            pick[c] = idx[0] + 1
        else:
            r = (hx, tuple(q + 1 for q in idx), w)
            if r not in mixed and len(mixed) >= MAX_MIXED:  # 混色太多時併入最接近的
                L = colormix.lab([colormix.rgb(q[0]) for q in mixed])
                r = mixed[int(colormix.delta(colormix.lab(colormix.rgb(c))[0], L).argmin())]
            elif r not in mixed:
                mixed.append(r)
            pick[c] = IFACE + 1 + mixed.index(r)
    return pick, mixed


# ---------- 專案設定 ----------
def _flush(colors, mixed_from):
    """換色沖刷量。P3C 每卷各用一個噴嘴，只有換卷共用噴嘴時才會用到。"""
    rgb = [[int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)] for c in colors]
    lum = [.3 * r + .59 * g + .11 * b for r, g, b in rgb]
    out = []
    for i, a in enumerate(rgb):
        for j, b in enumerate(rgb):
            v = 0 if i == j else 280 if max(i, j) >= mixed_from else 90 + 220 * math.dist(a, b) / math.sqrt(3) + 330 * max(lum[j] - lum[i], 0)
            out.append(str(round(v)))
    return out


def settings(nozzle, skin, mixed, support, towers):
    machine, process = f"Bambu Lab P3C {nozzle} nozzle", PROCESS[nozzle]
    palette, basic, petg = (_filament(b, nozzle) for b in ("Bambu PLA Palette", "Bambu PLA Basic", "Bambu PETG Basic"))
    fil = [palette] * 5 + [basic, petg] + [palette] * len(mixed)
    colors = [*CMYKW, skin, "#FFFFFF", *(m[0] for m in mixed)]
    n, nm = len(fil), len(mixed)
    per = lambda v: [str(v)] * n
    mix = lambda blank, vals: [blank] * IFACE + vals
    out = {k: v for src in (_flat("process", process), _flat("machine", machine)) for k, v in src.items() if k not in META}
    keys = dict.fromkeys(k for _, f in fil for k in f if k not in META)
    for k in keys:
        size = max(len(f[k]) if isinstance(f.get(k), list) else 1 for _, f in fil)
        some = next(f[k] for _, f in fil if k in f)
        vals = [f.get(k, some) for _, f in fil]
        out[k] = [str(x) for v in vals for x in ((v if isinstance(v, list) else [v]) * size)[:size]]
    drying = [k for k in keys if k.startswith("filament_dev_ams_drying_") or k == "filament_dev_drying_softening_temperature"]
    out |= {
        "name": "project_settings", "from": "project", "version": VERSION,
        "printer_settings_id": machine, "print_settings_id": process, "print_compatible_printers": [machine],
        "filament_settings_id": [f[0] for f in fil], "filament_ids": [f[1]["filament_id"] for f in fil],
        "filament_colour": colors, "filament_multi_colour": colors, "filament_colour_type": per(1), "default_filament_colour": per(""),
        "filament_is_mixed": ["0"] * IFACE + ["1"] * nm,
        "filament_mixed_components": mix("", [",".join(map(str, m[1])) for m in mixed]),
        "filament_mixed_sublayer_ratios": mix("", [",".join(f"{x / 100:.4f}" for x in m[2]) for m in mixed]),
        "filament_mixed_gradient": per(0), "filament_mixed_gradient_per_part": per(0), "filament_mixed_gradient_range": per(""), "filament_mixed_gradient_curve": per(""),
        "filament_map": per(1), "filament_map_mode": "Auto For Flush", "filament_nozzle_map": per(0), "filament_volume_map": per(0), "filament_diameter_map": per(nozzle),
        "filament_self_index": [str(i + 1) for i in range(n) for _ in range(2)],
        "filament_dev_value_count": [f"{k}:" + ",".join([str(len(out[k]) // n)] * n) for k in drying],
        "extruder_nozzle_count": ["7"], "extruder_nozzle_diameter": [nozzle] * 7, "extruder_nozzle_slot": [str(i) for i in range(7)],
        "extruder_nozzle_stats": ["Standard#7"], "extruder_nozzle_stats_new": ["Standard#7"], "extruder_nozzle_volume_type": ["Standard"] * 7,
        "nozzle_volume_type": ["Standard"], "curr_bed_type": "Textured PEI Plate",
        "flush_volumes_matrix": _flush(colors, IFACE), "flush_volumes_vector": ["140"] * (2 * n), "flush_multiplier": ["1"], "flush_multiplier_fast": ["1.2"],
        "prime_volume_mode": "Saving", "enable_prime_tower": "1",
        "wipe_tower_x": [str(t[0]) for t in towers], "wipe_tower_y": [str(t[1]) for t in towers],
        "enable_support": "1" if support else "0", "support_interface_filament": str(IFACE), "support_interface_not_for_body": "1",
    }
    if support:  # PLA 與 PETG 黏不牢：介面不留縫、填滿，底面較平整也好拆
        out |= SUPPORT
    # Studio 開啟專案時，沒列在這裡的製程欄位會被換回系統預設值（支撐會因此變成關閉）
    base = _flat("process", process)
    diff = [k for k in ("enable_support", "support_interface_filament", *SUPPORT) if k in out and out[k] != str(base.get(k, "0"))]
    out["different_settings_to_system"] = [";".join(diff)] + [""] * (n + 1)  # 製程、各耗材、機器
    out["inherits_group"] = [""] * (n + 2)
    return out


# ---------- 寫檔 ----------
def write(plates, path, title="EasyCAD", nozzle="0.2", skin=SKIN, support=True):
    """plates：每盤一組獨立物件（每個物件是一組網格，座標以該盤左前角為原點）。
    若每盤直接傳入網格清單（組裝狀態輸出），則整組視為單一組合體以維持相對懸空位置。"""
    if not profiles():
        raise FeatureError("找不到 Bambu Studio 的 P3C 設定。請安裝或更新 Bambu Studio，或改用標準 3MF")
    nozzle = str(nozzle) if str(nozzle) in PROCESS else "0.2"
    skin = skin.upper()
    norm = [[p] if p and isinstance(p[0], dict) else list(p) for p in plates]
    col = lambda m: (m["color"] or "#9aa7b8").upper()
    pick, mixed = match(dict.fromkeys(col(m) for p in norm for grp in p for m in grp), skin)
    cols = math.ceil(math.sqrt(len(norm)))
    uid = lambda: str(uuid.uuid4())
    ns = ('<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" '
          'xmlns:BambuStudio="http://schemas.bambulab.com/package/2021" xmlns:p="http://schemas.microsoft.com/3dmanufacturing/production/2015/06" requiredextensions="p">\n')
    rel = lambda ts: ('<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
                      + "".join(f' <Relationship Target="{t}" Id="rel-{i + 1}" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>\n' for i, t in enumerate(ts)) + "</Relationships>")
    res, items, conf, plate_xml, asm, oid, ident, files = [], [], [], [], [], 0, 100, []
    total, done = sum(len(grp) for p in norm for grp in p), 0
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=4) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\n'
                   ' <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>\n'
                   ' <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>\n'
                   ' <Default Extension="png" ContentType="image/png"/>\n <Default Extension="gcode" ContentType="text/x.gcode"/>\n</Types>')
        z.writestr("_rels/.rels", rel(["/3D/3dmodel.model"]))
        for k, groups in enumerate(norm):
            dx, dy = (k % cols) * BED[0] * 1.2, -(k // cols) * BED[1] * 1.2  # Studio 各盤的間距為床寬的 1.2 倍
            insts = []
            for grp in groups:
                f = f"/3D/Objects/object_{len(files) + 1}.model"
                files.append(f)
                comps, parts = [], []
                all_v = np.concatenate([np.asarray(m["v"], float) for m in grp])
                oc = (all_v.min(0) + all_v.max(0)) / 2
                with z.open(f[1:], "w", force_zip64=True) as w:
                    w.write((ns + ' <metadata name="BambuStudio:3mfVersion">1</metadata>\n <resources>\n').encode())
                    for m in grp:
                        PROGRESS.update(step="產生畫面", name=m["name"], i=done, n=total)
                        done += 1
                        oid += 1
                        v = np.asarray(m["v"], float)
                        c = (v.min(0) + v.max(0)) / 2
                        w.write(f'  <object id="{oid}" p:UUID="{uid()}" type="model">\n   <mesh>\n    <vertices>\n'.encode())
                        w.write("".join('<vertex x="%.9g" y="%.9g" z="%.9g"/>\n' % tuple(q) for q in (v - c).round(6).tolist()).encode())
                        w.write(b"    </vertices>\n    <triangles>\n")
                        w.write("".join('<triangle v1="%d" v2="%d" v3="%d"/>\n' % tuple(q) for q in m["t"].tolist()).encode())
                        w.write(b"    </triangles>\n   </mesh>\n  </object>\n")
                        rx, ry, rz = (c - oc).round(6).tolist()
                        comps.append(f'    <component p:path="{f}" objectid="{oid}" p:UUID="{uid()}" transform="1 0 0 0 1 0 0 0 1 {rx:.9g} {ry:.9g} {rz:.9g}"/>\n')
                        meta = {"name": m["name"], "matrix": f"1 0 0 {rx!r} 0 1 0 {ry!r} 0 0 1 {rz!r} 0 0 0 1", "source_file": Path(path).name, "source_object_id": len(comps) - 1,
                                "source_volume_id": 0, "source_offset_x": rx, "source_offset_y": ry, "source_offset_z": rz, "extruder": pick[col(m)]}
                        parts.append(f'    <part id="{oid}" subtype="normal_part" uuid="{uid()}">\n' + "".join(f'      <metadata key="{a}" value={quoteattr(str(b))}/>\n' for a, b in meta.items())
                                     + f'      <mesh_stat face_count="{len(m["t"])}" edges_fixed="0" degenerate_facets="0" facets_removed="0" facets_reversed="0" backwards_edges="0"/>\n    </part>\n')
                    w.write(b" </resources>\n <build/>\n</model>\n")
                oid += 1
                top = oid
                ix, iy, iz = (dx + float(oc[0])), (dy + float(oc[1])), float(oc[2])
                name = grp[0]["name"] if len(groups) > 1 or len(grp) == 1 else (title if len(norm) == 1 else f"{title}－第 {k + 1} 盤")
                res.append(f'  <object id="{top}" p:UUID="{uid()}" type="model">\n   <components>\n{"".join(comps)}   </components>\n  </object>\n')
                items.append(f'  <item objectid="{top}" p:UUID="{uid()}" transform="1 0 0 0 1 0 0 0 1 {ix:.9g} {iy:.9g} {iz:.9g}" printable="1"/>\n')
                conf.append(f'  <object id="{top}">\n    <metadata key="name" value={quoteattr(name)}/>\n    <metadata key="extruder" value="{pick[col(grp[0])]}"/>\n'
                            f'    <metadata face_count="{sum(len(m["t"]) for m in grp)}"/>\n{"".join(parts)}  </object>\n')
                insts.append(f'    <model_instance>\n      <metadata key="object_id" value="{top}"/>\n'
                             f'      <metadata key="instance_id" value="0"/>\n      <metadata key="identify_id" value="{ident}"/>\n    </model_instance>\n')
                ident += 1
                asm.append(f'   <assemble_item object_id="{top}" instance_id="0" transform="1 0 0 0 1 0 0 0 1 {ix!r} {iy!r} {iz!r}" offset="0 0 0" />\n')
            plate_xml.append(f'  <plate>\n    <metadata key="plater_id" value="{k + 1}"/>\n    <metadata key="plater_name" value=""/>\n    <metadata key="locked" value="false"/>\n'
                             f'    <metadata key="filament_map_mode" value="Auto For Match"/>\n{"".join(insts)}  </plate>\n')
        today = date.today().isoformat()
        info = {"Application": f"BambuStudio-{VERSION}", "BambuStudio:3mfVersion": "1", "CreationDate": today, "ModificationDate": today, "Title": title}
        z.writestr("3D/3dmodel.model", ns + "".join(f' <metadata name="{a}">{escape(b)}</metadata>\n' for a, b in info.items())
                   + f' <resources>\n{"".join(res)} </resources>\n <build p:UUID="{uid()}">\n{"".join(items)} </build>\n</model>\n')
        z.writestr("3D/_rels/3dmodel.model.rels", rel(files))
        z.writestr("Metadata/model_settings.config", f'<?xml version="1.0" encoding="UTF-8"?>\n<config>\n{"".join(conf)}{"".join(plate_xml)}  <assemble>\n{"".join(asm)}  </assemble>\n</config>\n')
        tower = (BED[0] - TOWER[0] + 5, BED[1] - TOWER[1] + 5)
        z.writestr("Metadata/project_settings.config", json.dumps(settings(nozzle, skin, mixed, support, [tower] * len(norm)), ensure_ascii=False, indent=4))
        z.writestr("Metadata/slice_info.config", f'<?xml version="1.0" encoding="UTF-8"?>\n<config>\n  <header>\n    <header_item key="X-BBL-Client-Type" value="slicer"/>\n    <header_item key="X-BBL-Client-Version" value="{VERSION}"/>\n  </header>\n</config>\n')
    return path
