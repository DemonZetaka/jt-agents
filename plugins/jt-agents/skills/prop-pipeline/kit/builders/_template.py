"""TEMPLATE BUILDER - copy this file, rename it, and reshape it into the prop you were asked for.

It builds one small, complete asset (an iron-strapped wooden crate with a burned-in nameplate) and walks through
every stage of the process in order:

    1. textures   - procedural PBR maps painted into Canvas objects and saved as T_<prefix>_BC/_N/_ORM
    2. mesh       - geometry accumulated in one MB (mesh builder) with explicit UVs + material indices
    3. materials  - one Principled material per texture set (the Unity packer reads these back)
    4. finish     - LODs, UCX collision boxes, .blend, Unity FBX, unity_manifest.json, repacked textures

usage:   <venv python> builders/_template.py
         NOTEX=1 <venv python> builders/_template.py     # geometry only: skips texture painting (fast iteration)
then:    <venv python> render.py SM_Template_Crate hero top
"""
import sys, os, math, random
import numpy as np
from PIL import ImageDraw

# Make the kit importable. A builder that lives in a project (not inside the kit) is run with RYDIA_KIT
# pointing at the kit folder; a builder inside the kit finds it as its own parent folder.
sys.path.insert(0, os.environ.get("RYDIA_KIT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # kit root (holds lib/)
from lib import meshkit as mk, texkit as tk, pipeline as pl

# ---------------------------------------------------------------------------------------------------
# Names and switches
# ---------------------------------------------------------------------------------------------------
ASSET = "SM_Template_Crate"                 # SM_ prefix = static mesh. This name becomes the .fbx and folder name.
SEED = 4242                                 # every random choice hangs off one seed, so a rebuild is identical
TEX = os.environ.get("NOTEX") != "1"        # NOTEX=1 -> reuse/skip textures and only rebuild the mesh

# Material slot indices. Faces are tagged with these numbers while building; the list handed to
# pl.finish() must be in the same order.
WOOD, IRON, LABEL = 0, 1, 2

# Texel density for tiling surfaces: 1 UV unit = 1/UVS metres. With a 2048 px texture and UVS = 1.25
# that is 2560 px per metre, which holds up in a close-up.
UVS = 1.25

# Dimensions in metres. Z is up, the floor is z = 0, and the pivot is the centre of the footprint.
W, D, H = 0.60, 0.45, 0.40                  # outer size of the crate
TH = 0.022                                  # board thickness


# ---------------------------------------------------------------------------------------------------
# 1. Textures
# ---------------------------------------------------------------------------------------------------
def build_textures(texdir):
    """Paint the two texture sets. Colours are authored in sRGB 0..1; height is in arbitrary 'texel' units."""
    # ---- weathered pine, tileable, grain running along U (x) ----
    S = 2048
    c = tk.Canvas(S, S)
    albedo, height, pores = tk.wood((S, S), SEED, dark=(0.33, 0.20, 0.10), light=(0.72, 0.55, 0.34), rings=5.0, along="x", figure=0.3)
    c.a[:] = albedo                                             # base colour
    c.ht[:] = height * 0.9                                      # drives the normal map and the AO
    c.r[:] = 0.62 + 0.25 * pores                                # roughness: open pores are rougher
    # grey weathering in broad soft patches (fbm = periodic fractal noise, so the texture still tiles)
    grey = tk.smoothstep(0.45, 0.8, tk.fbm((S, S), 3, 1.8, SEED + 1, aniso=(1, 4)))
    c.paint(grey * 0.45, color=(0.50, 0.48, 0.44), rough=0.85)
    c.save(texdir, f"{ASSET}_Wood", nstrength=3.0, ao_strength=0.8)

    # ---- nameplate: a UNIQUE (non-tiling) texture, because lettering must appear exactly once ----
    # Rule of thumb: tiling textures for plain surfaces, a unique 0..1 texture for anything with text,
    # carving, inlay or a traced drawing. Size the canvas to the aspect ratio of the face it covers.
    LW, LH = 2048, 512
    p = tk.Canvas(LW, LH)
    albedo, height, pores = tk.wood((LH, LW), SEED + 9, dark=(0.30, 0.18, 0.09), light=(0.66, 0.50, 0.30), rings=2.0, along="x", figure=0.2)
    p.a[:] = albedo
    p.ht[:] = height * 0.9
    p.r[:] = 0.6 + 0.25 * pores
    # Any mask (text, a logo, a traced sketch) is burned the same way:
    #   dark core + brown scorch halo + a slight V-groove in the height map.
    label = tk.text_mask(LW, LH, "FRAGILE", tk.fit_font("cardo_b", "FRAGILE", LW * 0.8, LH * 0.5), xy=(LW / 2, LH / 2), spacing=24)
    core = tk.aa(label, 0.8)                                    # anti-aliased stroke
    halo = tk.blur(label, 7, wrap=False)                        # soft scorch around it
    p.paint(np.clip(halo * 1.6, 0, 1) * 0.5, color=(0.30, 0.16, 0.07), rough=0.85)
    p.paint(core * 0.92, color=(0.05, 0.035, 0.03), rough=0.9)
    p.ht -= tk.vcut(label, 9) * 3.0                             # vcut = V-groove depth profile from a mask
    p.save(texdir, f"{ASSET}_Label", nstrength=3.0, ao_strength=0.8, wrap=False)   # wrap=False: not a tiling texture

    # ---- dark iron with rust, small tileable set ----
    S = 1024
    m = tk.Canvas(S, S, base=(0.11, 0.105, 0.10), rough=0.5, metal=1.0)
    n = tk.fbm((S, S), 12, 1.2, SEED + 5)
    rust = tk.smoothstep(0.62, 0.86, n)
    m.paint(rust * 0.7, color=(0.30, 0.13, 0.055), rough=0.9, metal=0.0)   # rust is NOT metallic
    m.ht[:] = n * 0.8 + rust * 0.8
    m.save(texdir, f"{ASSET}_Iron", nstrength=2.5, ao_strength=0.5)


# ---------------------------------------------------------------------------------------------------
# 2. Mesh
# ---------------------------------------------------------------------------------------------------
def build_mesh():
    """Returns (MB, colliders). Everything goes into ONE mesh builder -> one draw-call-friendly object per LOD."""
    rng = random.Random(SEED)
    mb = mk.MB()

    # Four walls made of horizontal boards. cbox = chamfered box; the chamfer catches light on every edge,
    # which is most of what makes simple shapes read as real objects.
    nb = 4                                                      # boards per wall
    bh = (H - 0.03) / nb                                        # board height
    for i in range(nb):
        z = 0.03 + bh * (i + 0.5)
        gap = 0.004                                             # visible gap between boards
        jx, jy = rng.uniform(-0.002, 0.002), rng.uniform(-0.002, 0.002)   # tiny misalignment = hand-built look
        mk.cbox(mb, (W, TH, bh - gap), (jx, -D / 2 + TH / 2, z), WOOD, chamfer=0.003, uvscale=UVS)      # front
        mk.cbox(mb, (W, TH, bh - gap), (jx, D / 2 - TH / 2, z), WOOD, chamfer=0.003, uvscale=UVS)       # back
        mk.cbox(mb, (TH, D - 2 * TH, bh - gap), (-W / 2 + TH / 2, jy, z), WOOD, chamfer=0.003, uvscale=UVS)   # left
        mk.cbox(mb, (TH, D - 2 * TH, bh - gap), (W / 2 - TH / 2, jy, z), WOOD, chamfer=0.003, uvscale=UVS)    # right
    # floor and lid
    mk.cbox(mb, (W - 0.004, D - 0.004, TH), (0, 0, 0.03 + TH / 2), WOOD, chamfer=0.003, uvscale=UVS)
    mk.cbox(mb, (W + 0.02, D + 0.02, TH), (0, 0, H + TH / 2), WOOD, chamfer=0.004, uvscale=UVS, rot=mk.rotz(3.0))  # lid sits askew
    # Nameplate on the front. uvfn gives explicit UVs: the front face (-Y normal) spans the whole unique
    # texture; the thin edges just sample a strip of it. Text must read left-to-right from the viewer's
    # side, so u grows with +X when the face looks toward -Y.
    pw, ph_, pz = 0.40, 0.10, H * 0.55

    def plate_uv(co, n):
        return ((co.x + pw / 2) / pw, (co.z - (pz - ph_ / 2)) / ph_)
    mk.cbox(mb, (pw, 0.012, ph_), (0, -D / 2 - 0.006, pz), LABEL, chamfer=0.002, uvfn=plate_uv)
    # two skids underneath
    for sx in (-1, 1):
        mk.cbox(mb, (0.06, D, 0.03), (sx * W * 0.32, 0, 0.015), WOOD, chamfer=0.004, uvscale=UVS)
    # iron corner straps: a rounded-rectangle cross-section swept up each corner
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = sx * (W / 2 + 0.001), sy * (D / 2 + 0.001)
            path = [mk.V(x, y, 0.03), mk.V(x, y, H)]
            mk.sweep(mb, mk.rounded_rect(0.045, 0.045, 0.006, 2), path, IRON, caps=True, uvscale=(1, UVS))
    # rivets: lathe = a profile [(radius, z)] revolved about Z. Order the profile from the axis at the
    # bottom, out, up, and back to the axis so the normals face outward.
    rivet = [(0.0, 0.0), (0.006, 0.0), (0.006, 0.002), (0.0035, 0.0045), (0.0, 0.005)]
    for sx in (-1, 1):
        for k in range(3):
            z = 0.08 + k * (H - 0.12) / 2
            # axis_rot turns the lathe axis: rotx(90) points it along -Y (out of the front face)
            mk.lathe(mb, rivet, IRON, segments=10, center=(sx * (W / 2 - 0.012), -D / 2 - 0.0225, z), axis_rot=mk.rotx(90), cap=False)

    # Collision: a few boxes are enough. Each becomes a UCX_ object -> a Box Collider in Unity.
    colliders = [((-W / 2, -D / 2, 0), (W / 2, D / 2, H + TH))]
    return mb, colliders


# ---------------------------------------------------------------------------------------------------
# 3 + 4. Materials and finishing
# ---------------------------------------------------------------------------------------------------
if __name__ == "__main__":
    d = pl.asset_dir(ASSET)                                     # <work>/out/<ASSET>/ (creates textures/ inside it)
    texdir = os.path.join(d, "textures")
    mk.clear_scene()                                            # always start from an empty Blender scene
    if TEX:
        build_textures(texdir)
    mb, colliders = build_mesh()
    # make_mat wires T_<prefix>_BC/_N/_ORM into a Principled BSDF. `detail` adds a tiling detail normal in
    # Unity: "<texture name>|<tiling>|<strength>". The matching file must be listed in finish(details=...).
    materials = [
        mk.make_mat(f"M_{ASSET}_Wood", texdir, f"{ASSET}_Wood", roughness=0.7, detail="T_Detail_WoodGrain_N|12|0.45"),
        mk.make_mat(f"M_{ASSET}_Iron", texdir, f"{ASSET}_Iron", roughness=0.5, metallic=1.0, detail="T_Detail_Metal_N|10|0.3"),
        mk.make_mat(f"M_{ASSET}_Label", texdir, f"{ASSET}_Label", roughness=0.7, detail="T_Detail_WoodGrain_N|12|0.45"),
    ]
    pl.finish(ASSET, mb, materials, colliders,
              desc="Template crate: pine boards, iron corner straps and a burned-in nameplate.",
              lod_ratios=(0.5, 0.2),                            # LOD1 / LOD2 triangle ratios relative to LOD0
              details=("T_Detail_WoodGrain_N", "T_Detail_Metal_N"))
    # Result:  <work>/out/<ASSET>/<ASSET>.blend + stats.json      (source + bounds/tri counts)
    #          <work>/packs/<ASSET>/                              (Unity-ready folder: fbx, manifest, Textures/, README)
