# Playbook

How props are built with this kit, what the library offers, and what has already gone wrong once.

## 1. Conventions

| Thing | Rule |
|---|---|
| Units / axes | Metres. Z up while building. Floor at z = 0, pivot at the centre of the footprint. Props face -Y. |
| Names | Asset `SM_<Family>_<Key>_<Name>`; materials `M_<asset>_<Part>`; textures `T_<prefix>_BC/_N/_ORM/_E`; colliders `UCX_<asset>_NN`; LODs `<asset>_LOD0/1/2`. |
| Textures on disk | `_BC` sRGB base colour, `_N` OpenGL normal, `_ORM` = AO (R), roughness (G), metallic (B), `_E` emissive. |
| Unity pack | `pipeline.finish` repacks `_ORM` into `_MS` (metallic RGB + smoothness A) and `_AO`, exports FBX with -Z forward / Y up, transform baked, scale 1. |
| Work folders | `<work>/out/<asset>/` (.blend, stats.json, textures/, renders/) and `<work>/packs/<asset>/` (Unity folder). `<work>` is `$RYDIA_WORK` or `~/rydia-work`. |
| Materials | Indices into the list given to `finish`. One material per texture set. Constant-colour and emissive materials need no texture. |
| LODs | Decimated from LOD0; ratios per asset (`lod_ratios`). Manifest LOD screen heights 45% / 15% / 3%. |
| Collision | A handful of boxes per asset: `[(lo, hi), ...]`. |

`unity_manifest.json` (see `unity.md`) lists, per material:
`name`, `tex` (texture prefix) or `color`, `roughness`, `metallic`, `emission` + `emission_strength`,
`transmission` / `transparent`, and optional `detail_n`, `detail_tiling`, `detail_scale`. It is generated
from the Principled BSDF of each material in the scene, so set values on the material, not by hand.

## 2. Commands

```
<py> <builder>.py <keys...>                build (textures + mesh + pack)
NOTEX=1 <py> <builder>.py <keys...>        mesh only; reuses textures already on disk
<py> <kit>/render.py <asset> hero top           preview renders -> <work>/out/<asset>/renders/<shot>.png
    shots: hero near front top face close side low back      env: SPP (48) SCALE (1) MOOD (warm|cool|dark|light)
<py> details.py                            regenerate the tiling detail normals in <work>/details/ (done automatically on first use)
```

Zip for delivery from Python: `pipeline.zip_group("GroupName", [asset, ...], limit_mb=340)` splits into
parts of whole asset folders. Keep parts under the upload limit of wherever they are going.

## 3. Library map

### meshkit (`mk`)
- `MB()` - mesh builder. `add(verts, faces, uvs, mat)`, `merge(other, matrix)`, `transform(m)`, `bounds()`,
  `to_object(name, sharp_deg)`.
- Primitives, all appending to an MB: `cbox` (chamfered box, optional `rot`, `uvfn`), `lathe` (profile
  `[(r, z)]`, optional `rmod(angle, row, r)` for flutes and wobble, `axis_rot`), `sweep` (2D section along
  a 3D path with `scale_fn` / `twist_fn`), `tube`, `extrude_poly` (with holes), `uvsphere`, `capsule`,
  `torus`.
- Shapes and maths: `circle`, `rounded_rect`, `bezier`, `arc`, `rotx/roty/rotz/euler`, `box_uv`, `planar_uv`.
- Scene: `clear_scene`, `make_mat(name, texdir, prefix, roughness, metallic, color, emissive,
  emission_strength, transmission, detail)`, `make_lod`, `ucx_box`.

### texkit (`tk`)
- `Canvas(w, h, base, rough, metal)` with `.a` (albedo), `.r`, `.m`, `.ht` (height), `.e` (emissive),
  `.alpha`; `paint(mask, color, rough, metal, height, emis)`, `stamp(sub, x, y)`, `save(dir, prefix,
  nstrength, ao_strength, wrap)`.
- Noise and filters: `fbm` (periodic fractal noise, `aniso` stretches it), `warp`, `blur`, `smoothstep`,
  `lerp`, `shear`.
- Materials: `marble`, `wood` (returns albedo, height, pores), `stone`, `parchment`.
- Ornament: `filigree_strip`, `filigree_border`, `filigree_medallion`, `corner_block`, `polar_ring`,
  `rosette`, `draw_scroll`, `clothoid`, `radial_repeat`, `symmetrize`.
- Lettering and carving: `font`, `fit_font`, `text_mask`, `text_arc_mask`, `vcut` (V-groove profile),
  `crest_symbol`, `shield_mask`, `Script` (invented alphabets).

### pagekit (`pk`)
`Page(w, h, seed)` draws named ink layers and composites them onto paper with `compose`. It has text
(`text`, `para`, `hand`, `script`, `initial`), layout (`rule`, `frame`, `table`), diagrams (`circle_magic`,
`dome`, `hexgrid`, `wheel`, `tetra`, `die`, `card`, `arrow`, `wave_rings`) and naturalist plates (`fish`,
`bird`, `beast`, `octopus`, `serpent`, `moth`, `jelly`). `blots` makes ink and paint splashes.

### pipeline (`pl`)
`asset_dir`, `finish(asset, mb, materials, colliders, desc, lod_ratios, details, obj=None)`, `zip_group`.

### kit/builders/tables_common (`tc`)
`loop_rect / loop_ngon / loop_circle` + `profile_solid` (stacked outline loops: slabs, aprons, plinths,
with an optional texture `band`), `turned_leg`, `fluted_column`, `cabriole_leg`.

## 4. Techniques that worked

- **Tops and faces with content**: unique texture, planar UV 0..1 over the face (`top_uv`), canvas in the
  face's aspect ratio. Tiling body texture everywhere else.
- **Inlay**: paint the opposite material through an anti-aliased mask, then a thin dark joint line from
  `4*b*(1-b)` of the blurred mask, slightly recessed.
- **Carving**: `vcut(mask, half_px)` subtracted from height, stain darkened inside the cut, roughness up.
- **Burning (pyrography)**: dark core, brown scorch halo from a wide blur, shallow groove.
- **A sketch or photo as detail**: threshold the strokes out of the image against a blurred copy of the
  paper, drop the drawn outline and scribbles, recentre, and use the result as the mask
  (`kit/builders/spool_carve.py`; the sketch itself is not bundled). Place damage only where the mask is empty so the marks stay readable.
- **Boards and breakage**: build planks as 2D polygons, subtract jagged cutters with shapely, extrude,
  add shard geometry along the break (`kit/builders/spool.py`).
- **Paper, leaves, feathers**: thin two-sided grids with real outlines. No alpha.
- **Rolled and unrolled scrolls**: a thick spiral section extruded along the axis; written side inside.
- **Atlases of small things**: grid of cells, UVs padded inside each cell (`kit/builders/studypiles.py`).
- **Organic figures**: overlap closed primitives, voxel-remesh into one skin, displace for tool marks,
  decimate a low copy, smart-UV it and bake colour / roughness / metal / normal / AO from the dense one
  (`kit/builders/statues.py`). Procedural 3D noise in the bake material means no seams.
- **Emissive**: constant-colour emissive material for flames and glows; `_E` texture for screens.
- **Glass**: `make_mat(..., transmission=1.0)` marks the material transparent in the manifest. Use it for
  clock doors, domes and bottles instead of leaving them open.
- **Small precious objects** (a clock, a box): double the furniture texel density, give engraved metal its
  own unique sheet, and build hands, hinges and finials as real geometry (`kit/builders/victorian_clock.py`).
- **Lettering proof**: render the `front` shot (straight on) for anything read from the front.
- **Trees and other large organic heroes** (`kit/builders/tree_fable.py`): sweep tubes for trunk, roots and
  limbs, voxel-remesh, then drive the displacement, an "unwound" fibre coordinate and any glow or groove
  attributes from ONE procedural field so shape, texture and light agree. Bake to a ~20k game mesh in more
  than one texture set when one set would fall far below texel density (split by height: the lower trunk is
  what the player sees up close). Compute the detail-normal tiling from metres-per-UV, not by eye.
- **Old trees need the same age story as old furniture**: grey weathering on upward ridges, earth and moss at
  ground contact, dirt in crotches (from the baked AO), deep checks low down, and a break with rot.
- **Foliage as geometry**: two-sided leaves on short twig sprays that lie ACROSS the crown surface, tilted
  ~25 deg out, leaf normal close to the surface normal; an opaque core with a painted tiling foliage texture
  fills the creases; soft normals 60 / 25 / 15 (cluster / crown / own). Build each LOD's foliage separately
  (fewer, larger, simpler leaves); decimating leaves destroys them. Expect foliage to exceed the hero budget;
  say so before building.
- **Spirals and twists** read as "more twisted, less obvious" with several soft rounded flutes, about one turn
  over the trunk, shallow relief; add drift in pitch, local wander and uneven spacing so it does not look
  machined.

## 5. Mistakes already made once

- **Normals guessed from colour.** Normal and AO maps come from the painted height channel (`Canvas.ht`).
  Never derive them from an image's brightness, such as a photo JT supplies or an AI-made colour
  texture: dark mortar is lower, but dark wood grain is not, and baked-in shadows turn into false relief.

- **Winding.** `lathe` profiles run from the axis at the bottom, outward, up, and back to the axis. A
  profile drawn the other way is inside-out. `sweep` sections are counter-clockwise.
- **Text direction.** On a face looking toward -Y, u grows with +X. On a perimeter band, check which side
  each stretch of u lands on, and remember `band=(row, mat, repeats)` means the texture spans
  `1/repeats` of the perimeter, not all of it.
- **Atlas arithmetic.** Three rows of 683 px do not fit in 2048. Compute cell sizes with integer division.
- **PIL layers.** Never replace a layer image after handing out its `ImageDraw`; paste into it instead.
- **Random jitter per vertex** on an edge gives a saw-tooth, not a tear. Use a few low-frequency waves.
- **Contour-line marble and zebra wood** come from isotropic ridged noise and high ring counts. Use
  anisotropic noise with an integer shear for veins, few rings and soft ring lines for wood.
- **Clamped maths nodes** silently flatten `abs(x - 0.5)`; turn clamping off for signed values.
- **Bake cost** is pixels x samples x AO-node samples. Keep the AO node at 3 samples and colour at 16.
- **Memory.** One 4K texture job at a time on a small machine; parallel jobs get killed.
- **Detached shell jobs** die with the session. Run long work as a tracked background task.
- **Round forms that read as something else.** Step back and look at the silhouette alone before baking.
- **Unchecked last edits.** A detail redrawn after the final review pass has not been seen. Keep one look
  in reserve for it, or say it is unverified.
- **Leaves edge-on.** Sprays pointing straight out along the surface normal show their leaves edge-on and
  leave the core bald. Lay them across the surface.
- **Thorns at the ground line.** Roots cut at z = 0 where they are thin become spikes. Keep them broad where
  the cut falls, and do not let a ground mound in a render hide a root flare JT drew.
- **NaN from fractional powers.** Any value that can dip below zero - a float32 `np.sin(np.pi * t)` at
  t = 1, a falloff like `1 - d / L` past its end - turns NaN under `** 0.5` or `** 0.75`, and NaN survives
  multiplication by a zero mask. It shows as black or transparent rectangles. Clip to >= 0 before every
  fractional power (hit twice on the Fable Tree leaf sheets).
- **Pastel "old" bark.** Weathering applied a little everywhere washes a coloured bark to pastel; keep it on
  upward ridges only. Voronoi cracks at one even scale read as a dragonfly-wing net: stretch them along the
  grain and thin them. Ground-contact moss lands on every root tip unless gated by noise and height.
- **Bright light emission turns white.** A pale emissive colour at strength ~1.5+ under AgX reads white; use a
  saturated colour around 1.0-1.2 and let Bloom in Unity do the rest.
- **UV density.** After `smart_project`, `uv.pack_islands(rotate=True, shape_method="CONCAVE")` packs
  organic islands 15-20% tighter.
- **Scripts for JT's own Blender.** Stock Blender's Python has no Pillow. A single-file script he runs in his
  Blender draws with numpy and saves through `bpy.data.images`.
- **Fresh-looking "old" props.** Age needs grey weathering, checks, rot at breaks and ground contact, and
  dirt in joints; a clean stain pass is not enough.
- **Bezier easing on computed shape keys.** Blender's default keyframe interpolation eases in and out between
  keys, so a drain driven by computed per-step shapes slows at every step and the flow pulses (invisible in a
  25 s clip, about once a minute in a 1 h one). Set every such keyframe to LINEAR.
- **A reference feature missed silently.** The hourglass reference's lion-head column sculptures were never
  built and nothing said so. List the reference's features before building (section 7) and report omissions.

## 6. Animated props

The kit has no animation support yet; this is the technique to implement in a builder (learned from an
animated hourglass, built outside the kit). Keep it deterministic so one command still rebuilds the prop.

- **Computed shapes as shape keys, LINEAR.** Sand, liquid and other per-step shapes are ordinary shape keys
  computed in the builder, not a physics sim. Set interpolation to LINEAR on every fcurve keyframe of
  computed keys (see the Bezier pulse in section 5). Check this on any clip driven by computed keys.
- **Rigid motion on one parent.** A flip, spin or swing is a single rotating parent object over the meshes;
  keep it separate from the shape-key flow.
- **Constant volume.** What leaves one body is what builds the other, at a constant rate. Do not let a mass
  collapse to a sliver mid-motion: keep it as one body that slides to its exit, volume held throughout.
- **Named clips on shared data.** Several clips (e.g. `HourglassLoop`, `HourglassLoop_1h`) share the same
  meshes and shape keys, so extra clips add almost nothing to file size. Name them for the engine. Keep a
  small `Switch_Clip` text block in the .blend that sets the active clip and frame range.
- **Seamless loops.** Make the model and textures symmetric under the loop's own motion (mirror copies;
  UVs that look the same either way up), so the end pose equals frame 0 and the clip wraps unseen. Prove it
  with a seam-comparison render of the first and last frames (the difference should be render-noise speckle
  only), a contact sheet of checkpoint frames (e.g. 9 across a long clip), and a numeric volume / position
  check. Do not render a full long loop.
- **Mid-flip limit.** A rotationally symmetric sand shape cannot slide sideways along the glass wall while
  the prop is tipped. Say so; fixing it needs a cloth or particle pass.
- **Timing wording.** If the length or cycle is ambiguous ("1 hour": one drain, or two halves?), ask before
  building a long clip. The cycle is one repeatable loop, not split into pieces.

### glTF clip size (post-export step)

Blender's glTF exporter samples every frame: a 108,000-frame (1 h at 30 fps) clip came out at 150 MB. After
export, compact the clip as its own step: drop redundant (collinear or unchanged) samples from the animation
accessors in the .glb, then verify playback against Blender's per-frame output within a tolerance (the
hourglass reached about 42 MB at error under 0.0002) and record the size before and after in the report.
The kit has no script for this yet; until one exists, treat it as a step to do and a kit TODO, and state in
the delivery that it was done by hand or not done. Alternative: keep the clip short and loop it in the
engine, if the timing allows.

### Animated hero props: LODs and baked textures by default

- **LODs.** An 825k-triangle animated hero shipped with none. It still gets LOD0/1/2. Decimation breaks
  shape keys, so build LODs from the base mesh or bake the shape-key states, and check this before promising
  animated LODs. State the triangle budget and LOD plan up front.
- **Bake node shaders to textures.** Engines do not read Blender node shaders; the glTF materials of that
  build were approximations. Bake BC / N / ORM / E from the UVs as the pipeline already does.

## 7. Reference-feature checklist

When JT supplies a reference (image, photo, sketch), before building:

1. List every distinct feature in it, by name: sculpted figures, inlays, hardware, wear, text.
2. Mark each as built, simplified, or left out, and why (budget, scale, not visible).
3. Report every one that is simplified or left out in the delivery. A feature missing without a word is a
   defect; one reported as left out is a judgement call JT can reverse.
4. Tick the list again at the final review, against the render.

## 8. Review loop

1. `NOTEX=1` build, `SPP=24` render of `hero` (and `top` or `face` when a surface carries content).
2. Open the render. Compare with the brief line by line, and with the reference-feature list (section 7).
   Fix geometry.
3. Full build. Look at the texture sheet itself for anything with lettering or drawings.
4. Final renders at `SPP=48`, contact sheet per group, zip, report.
