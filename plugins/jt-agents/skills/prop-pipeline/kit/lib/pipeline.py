"""Finish an asset: LODs, collision, .blend, Unity FBX + manifest + repacked textures."""
import os, json, shutil, zipfile
import numpy as np
from PIL import Image
import bpy
from mathutils import Vector
from . import meshkit as mk

# KIT  = the folder that holds lib/, builders/, fonts/ ... (read-only: it ships inside the plugin)
# WORK = where builds land: out/<asset>/ and packs/<asset>/. Set RYDIA_WORK to choose it; the default is
#        ~/rydia-work, never the kit folder, because the plugin folder is replaced on every update.
KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.environ.get("RYDIA_WORK") or os.path.join(os.path.expanduser("~"), "rydia-work")
OUT = os.path.join(ROOT, "out")
PACKS = os.path.join(ROOT, "packs")
DETAILS = os.path.join(ROOT, "details")      # tiling detail normals, generated on first use (see details.py)


def asset_dir(name):
    d = os.path.join(OUT, name)
    os.makedirs(os.path.join(d, "textures"), exist_ok=True)
    return d


def tri_count(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    n = sum(len(p.vertices) - 2 for p in me.polygons)
    ev.to_mesh_clear()
    return n


def manifest_from_scene(asset, lod=(0.45, 0.15, 0.03)):
    mats = []
    for m in bpy.data.materials:
        if not m.use_nodes or m.users == 0:
            continue
        bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None:
            continue
        d = {"name": m.name}
        bc = bsdf.inputs["Base Color"]
        if bc.is_linked:
            node = bc.links[0].from_node
            if node.type == "TEX_IMAGE" and node.image:
                nm = node.image.name
                nm = nm[:-4] if nm.lower().endswith(".png") else nm
                d["tex"] = nm[:-3] if nm.endswith("_BC") else nm
        else:
            d["color"] = [round(float(x), 4) for x in bc.default_value]
        for key, inp in (("roughness", "Roughness"), ("metallic", "Metallic"), ("transmission", "Transmission Weight"),
                         ("emission_strength", "Emission Strength")):
            s = bsdf.inputs[inp]
            d[key] = round(float(s.default_value), 4) if not s.is_linked else 0.0
        ec = bsdf.inputs["Emission Color"]
        if not ec.is_linked:
            c = [round(float(x), 4) for x in ec.default_value[:3]]
            if max(c) > 0 and d["emission_strength"] > 0:
                d["emission"] = c
        d["transparent"] = d["transmission"] > 0.2
        det = m.get("unity_detail", "")
        if det:
            nm, til, sc = det.split("|")
            d["detail_n"], d["detail_tiling"], d["detail_scale"] = nm, float(til), float(sc)
        mats.append(d)
    return {"asset": asset, "materials": mats, "lod": list(lod)}


def repack_textures(src_dir, dst_dir):
    os.makedirs(dst_dir, exist_ok=True)
    n = 0
    for f in sorted(os.listdir(src_dir)):
        if not f.startswith("T_") or not f.endswith(".png"):
            continue
        src = os.path.join(src_dir, f)
        if f.endswith("_ORM.png"):
            prefix = f[:-8]
            arr = np.asarray(Image.open(src).convert("RGB"))
            ao, rough, metal = arr[..., 0], arr[..., 1], arr[..., 2]
            ms = np.dstack([metal, metal, metal, 255 - rough]).astype(np.uint8)
            Image.fromarray(ms, "RGBA").save(os.path.join(dst_dir, prefix + "_MS.png"))
            Image.fromarray(np.dstack([ao, ao, ao]).astype(np.uint8), "RGB").save(os.path.join(dst_dir, prefix + "_AO.png"))
            n += 2
        else:
            shutil.copy(src, os.path.join(dst_dir, f))
            n += 1
    return n


README = """# {asset} — Unity pack

Needs `AncientLibraryImporter.cs` in the Unity project (Assets/Editor/). Drag this folder into `Assets/`;
the importer builds the materials, LOD Group and Box Colliders from `unity_manifest.json`.
If a material comes in pink/empty: select the folder, Tools > Ancient Library > Rebuild Materials (selected folder).

{desc}

- `{asset}.fbx` — LOD0/1/2 + UCX collision boxes, -Z forward / Y up, 1 unit = 1 m, pivot on the floor at the centre.
- `Textures/` — `_BC` base colour, `_N` normal (OpenGL), `_MS` metallic+smoothness(A), `_AO`, `_E` emissive (if any).
- Triangles: {tris}
- Size (m): {size}
"""


def finish(asset, mb, materials, colliders=None, desc="", lod_ratios=(0.5, 0.2), sharp_deg=32.0, extra_objects=None,
           details=(), obj=None):
    """mb: MB with material indices into `materials` (list of bpy materials). colliders: list of (lo, hi).
    obj: an already-built LOD0 object (materials assigned) to use instead of mb."""
    d = asset_dir(asset)
    if obj is not None:
        lod0 = obj
        lod0.name = asset + "_LOD0"
        lod0.data.name = asset + "_LOD0"

        class _B:
            def bounds(self_):
                xs = [v.co.x for v in lod0.data.vertices]; ys = [v.co.y for v in lod0.data.vertices]; zs = [v.co.z for v in lod0.data.vertices]
                return Vector((min(xs), min(ys), min(zs))), Vector((max(xs), max(ys), max(zs)))
        mb = _B()
    else:
        lod0 = mb.to_object(asset + "_LOD0", sharp_deg=sharp_deg)
        for m in materials:
            lod0.data.materials.append(m)
    lods = [lod0]
    for i, r in enumerate(lod_ratios):
        lods.append(mk.make_lod(lod0, f"{asset}_LOD{i + 1}", r))
    mk.triangulate(lod0)
    mk.add_modifiers(lod0)
    lo, hi = mb.bounds()
    if not colliders:
        colliders = [(lo, hi)]
    for i, (a, b) in enumerate(colliders):
        mk.ucx_box(f"UCX_{asset}_{i + 1:02d}", a, b)
    tris = [tri_count(o) for o in lods]
    stats = {"asset": asset, "tris": tris, "bounds": {"lo": list(lo), "hi": list(hi), "width": hi.x - lo.x, "depth": hi.y - lo.y, "height": hi.z - lo.z}}
    json.dump(stats, open(os.path.join(d, "stats.json"), "w"), indent=1)
    blend = os.path.join(d, asset + ".blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend)
    # ---- Unity pack folder
    pack = os.path.join(PACKS, asset)
    if os.path.isdir(pack):
        shutil.rmtree(pack)
    os.makedirs(pack)
    for o in bpy.data.objects:
        o.select_set(o.type == "MESH")
    bpy.ops.export_scene.fbx(filepath=os.path.join(pack, asset + ".fbx"), use_selection=True, object_types={"MESH"},
                             apply_scale_options="FBX_SCALE_ALL", bake_space_transform=True, axis_forward="-Z", axis_up="Y",
                             mesh_smooth_type="OFF", use_tspace=True, use_mesh_modifiers=True, add_leaf_bones=False,
                             path_mode="STRIP", embed_textures=False, use_custom_props=False)
    man = manifest_from_scene(asset)
    json.dump(man, open(os.path.join(pack, "unity_manifest.json"), "w"), indent=1)
    ntex = repack_textures(os.path.join(d, "textures"), os.path.join(pack, "Textures"))
    if details and not all(os.path.exists(os.path.join(DETAILS, f + ".png")) for f in details):
        import importlib.util                 # build the detail normals once per work folder
        spec = importlib.util.spec_from_file_location("rydia_details", os.path.join(KIT, "details.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mod.generate(DETAILS)
    for f in details:
        src = os.path.join(DETAILS, f + ".png")
        if os.path.exists(src):
            shutil.copy(src, os.path.join(pack, "Textures", f + ".png"))
    size = f"{hi.x - lo.x:.2f} W x {hi.y - lo.y:.2f} D x {hi.z - lo.z:.2f} H"
    open(os.path.join(pack, "README_Unity.md"), "w").write(README.format(asset=asset, desc=desc, tris=" / ".join(str(t) for t in tris), size=size))
    print(f"DONE {asset}: tris {tris}, {len(man['materials'])} mats, {ntex} tex, {size}")
    return stats


def zip_group(group, assets, limit_mb=340):
    """Zip whole asset folders into as few parts as possible (each part <= limit)."""
    sizes = []
    for a in assets:
        p = os.path.join(PACKS, a)
        s = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(p) for f in fs)
        sizes.append((a, s))
    parts, cur, cs = [], [], 0
    for a, s in sizes:
        if cur and cs + s > limit_mb * 1048576:
            parts.append(cur); cur, cs = [], 0
        cur.append(a); cs += s
    if cur:
        parts.append(cur)
    for old in os.listdir(PACKS):
        if old.startswith(f"Unity_{group}") and old.endswith(".zip"):
            os.remove(os.path.join(PACKS, old))
    out = []
    for i, part in enumerate(parts):
        name = f"Unity_{group}.zip" if len(parts) == 1 else f"Unity_{group}_part{i + 1}of{len(parts)}.zip"
        zp = os.path.join(PACKS, name)
        with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
            for a in part:
                for r, _, fs in os.walk(os.path.join(PACKS, a)):
                    for f in fs:
                        p = os.path.join(r, f)
                        z.write(p, os.path.join(group, os.path.relpath(p, PACKS)))
        out.append((zp, os.path.getsize(zp) / 1048576, part))
        print(f"ZIP {name}: {os.path.getsize(zp) / 1048576:.0f} MB  {part}")
    return out
