---
name: prop-pipeline
description: JT's process for building a game prop procedurally in Blender and delivering it to a Unity project, with the toolkit that does it. Use when building, varying, reworking, exporting or packing a 3D prop or asset for Unity, or when editing an existing Blender asset.
---

# Prop pipeline: Blender to Unity

Props are written as Python "builder" scripts. A builder paints its own
textures, builds the mesh, and hands both to the pipeline, which writes the
LODs, collision, FBX, a material manifest and a Unity-ready folder. Blender
runs headless as a Python module, so this works on JT's PC and in a cloud
session alike. A prop is finished when one command rebuilds it.

This file is the procedure. The details live beside it:

- `reference/PLAYBOOK.md`: conventions, the library map, techniques that
  worked, and mistakes already made once. Read it before your first build in a
  session.
- `reference/unity.md`: what a pack contains, the manifest, and the manual
  import checklist for a project without the importer script.
- `reference/editing-existing-assets.md`: for reworking an asset that was not
  built with this kit.
- `kit/`: the toolkit. `kit/builders/_template.py` is the starting point for
  a new prop; the other builders are finished examples.
- `reference/JOB-LOG.md`: every job built so far, what JT said about each,
  and what is still unproven. Read the nearest entry before a new job.

JT corrects this process as he uses it. When he changes a step, record the
change in your memory and propose the edit to this file. JT approves before
the file changes.

## 0. Find the kit and its Python

- **Kit folder:** `$RYDIA_KIT` if set. Otherwise the `kit/` folder beside
  this file. If you do not know where this file is, find it:
  `find ~/.claude -type d -path "*prop-pipeline/kit" | head -1`.
  Treat the kit as read-only; it is replaced when the plugin updates.
- **Python:** it must be Python 3.11 with the packages in
  `kit/requirements.txt` (`bpy==4.2.0`, numpy, pillow, scipy, shapely). Look
  for a virtual environment at `~/rydia-venv`. If there is none, create it
  once (`python3.11 -m venv ~/rydia-venv`, then `pip install -r
  kit/requirements.txt`) and note it in `tool-notes.md`. On Windows the
  interpreter is `~/rydia-venv/Scripts/python.exe`.
- **Work folder:** builds land in `$RYDIA_WORK`, or `~/rydia-work` when it is
  not set: `out/<asset>/` holds the .blend, stats and preview renders, and
  `packs/<asset>/` is the Unity-ready folder.
- **Your builders** are saved in the project, not in the kit:
  `Tools/Rydia/builders/<name>.py`, or where the project keeps scripts. Run
  them with `RYDIA_KIT` pointing at the kit so they can import it.

## 1. Pin down the brief

List what was asked for by name: counts, materials, colours, exact words to
carve, mood. Those are requirements; the rest is yours to decide. Before
building, know these, and ask JT only for the ones a wrong guess would make
expensive:

- **Prop and purpose:** what it is, where it sits, whether the player
  touches it.
- **Target project and folder.** If the project has no convention, use
  `Assets/Art/Props/<AssetName>/`.
- **Real-world size** in metres.
- **Triangle budget.** Take it from the project if it states one. Otherwise:
  a few thousand for small props, up to about 20,000 for a hero prop. Dense
  foliage or sculpted figures can exceed that; say so before building and
  report the count after.
- **Art direction.** Read the project's notes and follow them. Monkey's Paw,
  for example, is painterly with clearly darker painted shadows, and its
  materials must work in both Unity and Maya.

If the brief contradicts itself, make the sensible call and report it. Then
state the asset list in a line or two each and start.

## 2. Write the builder

- Copy `kit/builders/_template.py`, or the finished builder closest to the
  job, into the project and reshape it. One builder per asset family;
  variants are chosen by a key on the command line.
- Adjustable values (size, counts, wear, seed) go at the top. Every random
  choice hangs off one seed so a rebuild is identical.
- Comment the builder thoroughly: what each block does and why.
- No hard-coded absolute paths.

## 3. Geometry first

Build with `NOTEX=1` (mesh only) and render a preview until the silhouette
and proportions are right:

```
NOTEX=1 <python> <builder>.py [key]
SPP=24 <python> <kit>/render.py <asset> hero
```

Open the render and judge it against the brief as a critic would. Textures
are the slow, expensive part; do not start them on a shape that is wrong.

## 4. Textures

- Tiling textures for plain surfaces, at about 2,000–2,500 pixels per
  metre. A unique, non-tiling texture for any surface that carries text,
  carving, inlay or a traced drawing. Blurry up close is a defect.
- Requested words are spelled exactly as given. When JT supplies a sketch,
  lift the actual strokes from the image; do not redraw them.
- No transparency tricks for leaves, paper, feathers or torn edges on new
  props: build them as thin two-sided geometry. Glass is the exception and
  is supported (a material with transmission becomes transparent in Unity).
- Age needs a story: grey weathering, cracks, rot at breaks and ground
  contact, dirt in joints. A clean stain pass does not read as old.

## 5. Check your own work

- Render again with textures. For anything with lettering, render it from
  the side it will be read from (`front`, `top` or `face`) and confirm it
  reads the right way round.
- Look at the texture sheet itself when its content matters (pages, dials,
  screens, carvings).
- Before delivery, look at the prop from more than the hero angle: put
  `hero`, `side` and `back` (plus `low` for anything seen from below) on one
  contact sheet. Thin backs, floating parts and flipped normals hide behind
  the hero shot.
- Fix what is wrong before finishing. Two geometry passes and two textured
  passes are normally enough.

## 6. Finish and deliver

`pipeline.finish()` in the builder writes everything: `<asset>_LOD0/1/2`,
`UCX_` collision boxes, the .blend, the FBX (−Z forward, Y up, transform
baked, scale 1), `unity_manifest.json`, the repacked textures and a short
README. Then:

- **On JT's PC with the project present:** copy `packs/<asset>/` into the
  project's props folder. The importer script builds the materials, LOD
  Group and colliders on import. See `reference/unity.md` if the project
  does not have the importer.
- **In a cloud session, or when asked for a download:** zip with
  `pipeline.zip_group("<Group>", [assets])` and hand over the zip with one
  contact-sheet preview image.

## 7. Report

In a few lines: what you made, where the files are, size in metres, triangle
counts per LOD, every judgement call you made on the brief, and anything
weaker than it should be or that you could not verify. You cannot run Unity
from a cloud session; say so rather than implying it was tested.

## 8. Blender MCP (optional)

When the Blender MCP tools are available and JT has Blender open, use them
for a quick viewport look instead of a preview render, to edit a scene JT
already has open, or to pull an asset he asks for. The builder script stays
the source of truth: anything changed live is written back into it.

Two Blender MCP servers exist. The community "MCP for Blender" (formerly
blender-mcp) runs Python, takes viewport screenshots and imports assets;
it is the one for this work. Blender's own Blender Lab server (Blender 5.1+)
is a smaller natural-language window onto the Python API and docs, useful
for explaining or analysing a scene. Blender Lab warns that it runs generated
code with no guards, so it belongs on a machine without private files.

## 9. Budget

- One build or render at a time. Large texture jobs do not run in parallel.
- Iterate with `NOTEX=1`, low samples and half-size renders; finish at full
  quality once.
- Open an image only when you will act on it. Put several renders on one
  contact sheet.
- Do not re-read files you just wrote or rebuild assets that did not change.
- Run anything longer than a couple of minutes as a tracked background task.

## 10. Remember

- In `props.md`, log the prop type, the approach, and what worked or failed.
  If the file is empty, start it from the matching entries in
  `reference/JOB-LOG.md`.
- In `export.md`, record any import setting confirmed in Unity, and the
  project where it was confirmed.
- In `tool-notes.md`, record where the Python environment and the kit are on
  this machine, and any Blender or add-on quirk you hit.
