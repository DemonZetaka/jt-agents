# Job log

What has already been built with this pipeline, what JT said about it, and
what is still unproven. Read the entry nearest to a new job before starting.
When a project has no `props.md` yet, start it from the entries that apply.

This file is public. Wording JT keeps private (the exact carved phrases, his
in-world names, his signature sketch) is not here. It lives in
`~/.claude/knowledge/rydia/private-notes.md` on his PC. If a job needs it and
that file is not reachable, ask JT; do not guess the wording.

## Standing facts

- **Nothing below has been confirmed in Unity by this pipeline.** Every pack
  was checked in Cycles renders only. The first job in a real project should
  prove one pack in the editor before a batch is built.
- Packs expect `AncientLibraryImporter.cs` in the Unity project's
  `Assets/Editor/`. That script is in JT's project, not in this kit.
- Upload limit is about 400 MB per file. Keep zips at or under 340 MB.
- Never overwrite JT's originals. Save beside them, and ask before saving to
  his PC.
- Usage matters to JT. One build at a time, geometry before textures, and
  open an image only to act on it.

## What JT has corrected, in his words

| He said | What it meant | What fixed it or will |
|---|---|---|
| "when I press play they look broken" | Bookcases were fine in Scene and Game view, wrong in Play mode | Fixed on the Unity side at the time. The cause was not written down; static batching is the first thing to check if it recurs. |
| "They don't look as photoreal as I thought they would" | The first packs fell short of the GTA VI-level target he set | HD repack with much larger atlases; since then, the texel and wear standards in the agent file |
| "blurry up close" | Texel density too low for a first-person camera | 2000-2500 px per metre, unique textures for content, detail normals |
| "add more vines than you think you need to" | Decoration quantity: his taste runs denser than a first pass | Roughly double the first instinct for growth, clutter and ornament |
| Study piles "needs work" | Electronics looked new, paper looked fresh | See the study piles entry |

The pattern: he wants props with a history. Clean and new reads as wrong
unless the brief says glossy (the marble tables).

## Jobs

### Bookcases (22 assets, before the kit existed)

One tall fantasy library bookcase, then 21 variants lettered A to U: 4 plain
variants without the rolling ladder, 5 dark academia, 5 "evil" and 3
"angelic" for a world run by time mages, and 4 with uniform encyclopedia
sets themed by element and magical discipline. Almost every book unique,
except the encyclopedia group where uniform sets were the brief.

- Delivered as HD Unity packs with large book atlases.
- **The builders were lost** when the workspace was wiped. They are not in
  the kit. A new bookcase is a new builder; `studypiles.py` has the nearest
  book and tome code.
- The three corrections at the top of the table above all came from this job.

### Marble tables (5): `builders/tables_marble.py`

`SM_MarbleTable_A_NoirRondo` (1.32 m round, 10,198 tris),
`B_BlancConsole` (1.60 x 0.40, 6,374), `C_Octave` (0.76 octagon, 3,882),
`D_LongAltar` (2.40 x 1.20, 22,518), `E_LowSalon` (1.10 low, 5,162).

Brief: glossy clean marble, black and white, dense ornate filigree.

- First pass failed three ways: filigree too sparse, veins that looked like
  contour lines, and a ring pattern with the wrong cell count. The rinceau
  and medallion generators in `texkit` are the rewritten ones; use them.
- Inlay is the opposite marble painted through a mask with a thin recessed
  joint line.

### Wood tables (4): builder kept out of this repo

`SM_WoodTable_A` to `D` (1,182 to 6,414 tris). Auburn wood with carved
lettering and JT's maker's mark.

- The brief listed five carvings for four tables. Call made and reported:
  one phrase per table, the maker's mark on all four.
- First palette was too orange and too stripey. Fixed with fewer growth
  rings, soft ring lines and a deeper red-brown.
- A perimeter band texture spans `1/repeats` of the perimeter. Lettering
  laid out as if it spanned the whole perimeter landed offset.
- The builder holds JT's private wording, so it stays on his side. The
  carving method itself (`vcut`, `text_mask`, `fit_font`) is in `texkit`.

### Scroll sets (5): `builders/scrolls.py`

`SM_Scrolls_A_GamblersStudy` (14,896 tris), `B_ScratchedAncients` (13,676),
`C_BurntWardScrolls` (11,612), `D_NovicesHeap` (24,908, the 15 to 20 scroll
pile), `E_Animalia` (16,208).

- Seals on set A are small emissive green tetrahedra.
- Torn edges need a few low-frequency waves. Per-vertex random gives a saw.
- The bird and stag plates were redrawn after a `pagekit` layer bug wiped
  them. Look at the page sheet itself, not only the render.

### Study piles (7): `builders/studypiles.py` is version 1

Version 1: `SM_StudyPile_1_ScribesCorner` to `7_LateStudyGroup`, 5,764 to
12,254 tris each. Candles, quills, papers, odd-coloured potted plants,
cyberpunk screens, media players, book stacks.

JT's verdict: needs work.

- Screens and players must look broken or old, handed down from owners who
  made a mess of everything: cracked glass, dead pixel columns, burn-in,
  tape, grime, missing keys, stickers half peeled.
- Papers must look old and worn, and each pile's papers must be about one
  concept that mattered in 1300s China (movable type, the calendar reform
  and its instruments, dietary and herbal medicine, paper money, a bamboo
  painting treatise, a mathematics treatise, the water clock).

Version 2 (delivered 2026-12-03, builder `studypiles_v2.py`, kept with JT's
private files because it carries his in-world names): 6,938 to 16,132 tris
each. JT renamed the piles and gave each concept an in-world author, so real
historical names and dates stay off the pages. The names are in the private
notes. Piles 1 to 4 changed asset name, so they import as new assets beside
the old ones.

- Every device is broken in its own way: knocked-out corner with the board
  showing, dead screen with writing in the dust, burn-in of an older
  screen, collapsed picture, leaked display, missing keys and battery door,
  tape, stickers, snapped and coat-hanger antennas, frayed and patched
  cables, wax melted onto the casing.
- Papers are torn, wormed and burnt in the mesh outline, about 300 tris a
  sheet against 144 before. One blank aged sheet per atlas backs every page.
- Chinese terms were limited to a list JT approved and each glyph was
  checked for missing-character boxes. In-world names are in Latin letters
  only; never invent characters for them.
- A kit `cbox` cannot take a local dent. Use broken vents, splits and tape,
  or build the panel as a grid.
- Mesh-only previews of pale props need `MOOD=dark`.
- A textured build is about 40 s a pile and a near render about a minute.
- Not checked: page art for piles 1 and 7 beyond render size, the last
  layout fix on pile 5's declaration sheet, LOD1 and LOD2, and some items
  hidden in the near shot (pile 7's player, pile 6's ink spill). Papers read
  a little pale under the preview lights.
- JT had not given a verdict on version 2 when this was written.

### Cryptid statues (10): `builders/statues.py`

`SM_Cryptid_01_Mothman` to `10_FlatwoodsMonster`, each about 17,000 /
7,000 / 2,100 tris, 0.27 to 0.63 m tall, in stone, wood and metal.

- Method: overlapping primitives, voxel remesh, displacement for tool
  marks, decimated low mesh, bake from high to low.
- Bake time is pixels x samples x AO-node samples. With the AO node at 3
  samples a statue takes 3 to 4 minutes; before that it did not finish.
- Unclamped Math nodes for signed vein masks, or half the stone turns to
  vein colour.
- The Kraken's round fins read as mouse ears and were rebuilt as swept
  plates. Judge the silhouette before baking.
- **Weakest of the set: Wendigo and Sasquatch.** Redo these first if JT asks
  for another pass.

### The Spool: `builders/spool.py`, `builders/spool_carve.py`

`SM_TheSpool`, 2.3 m across lying flat, **209,234 / 79,508 / 25,108 tris**.
An old cable spool from two reference photos. One face carries initials and
signatures burned into the wood, lifted stroke for stroke from JT's sketch.
Vines grow from the cracks; planks are split, splintered and missing in
large pieces.

- The sketch is not in this repo. The builders need `SPOOL_SKETCH` set to
  its path.
- Damage and vines were placed only where the lettering mask is empty, which
  is why the carving stayed readable.
- LOD0 is heavy for a prop. Say so, and offer a lighter LOD0 if it is going
  into a crowded scene.

### Victorian Study bracket clock: `builders/victorian_clock.py`

`SM_VictorianStudy_A_BracketClock`, 0.300 x 0.190 x 0.485 m, 8,226 / 4,112
/ 1,644 tris. The first job done as Rydia with the kit as shipped.

- Not checked: the key emblem. Known gap: no glass in the door.

### FableTree canopy rework: see `editing-existing-assets.md`

JT's existing tree, canopy made "more detailed and soft". Not a builder job:
the work was done on his .blend and exported as FBX and GLB.

- 75 leaf clusters, bent normals, repainted leaf atlas. Leaves went from
  7,200 to 13,208 tris at LOD0, the whole tree from 53,200 to 59,208.
  Alpha-card area dropped to roughly a fifth.
- In Unity it needs Normals set to Import and a two-sided alpha-clipped
  leaf material. Neither has been tried in the editor.
- Known flaws: one dark gap upper left; lower LODs only lightly checked.
- Saved beside his originals in `FableTree_output\FableTree_soft\`. The
  .blend shows the trunk untextured until the `trunk_*` maps are copied
  into its `game\textures` folder.

## Rydia herself

- Lives in the `jt-agents` plugin with this skill and kit. Builds can run in
  a cloud session or on JT's PC.
- The Windows setup of the kit has not been run end to end.
- Blender MCP is optional. On JT's PC it was failing to connect on
  2026-12-02; do not depend on it.
