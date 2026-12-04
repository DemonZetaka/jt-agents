# Reworking an asset that was not built with the kit

Learned on the FableTree canopy job (a script-generated Blender tree with an
alpha leaf atlas, reworked into soft leaf clusters).

## Before touching anything

- Work on a copy. Never write into the source folder; deliver the result
  beside the originals as new files and let JT decide when to replace them.
- Inspect first and say what you found: objects and their LODs, how the part
  you are changing was made (cards, instances, particles, geometry nodes),
  materials and how textures are used, triangle counts, the camera and render
  settings. Check the .blend's text blocks: a generated asset often carries
  its own build script.
- Match the original's contract exactly: object names, LOD names, material
  names and slots, texture file names and layout, FBX axis and scale. Find
  the export settings by importing the original FBX, not by guessing.
- Leave everything outside the brief untouched, and list what you left.

- "Keep the asset's conventions" holds when JT asks for a change within the original. When he asks for an
  asset to be brought up to these standards, rebuild it with the kit instead (the Fable Tree became
  `SM_Tree_01_FableAncient`, with geometry leaves, by his choice) and say that it is no longer a drop-in
  replacement for the old files.

## While changing it

- Keep the asset's own conventions even where they differ from the kit's.
  An alpha-card canopy stays alpha cards.
- If a mesh and a texture change together, say plainly that they are a pair
  and must not be mixed with the old ones.
- Render before and after from the scene's own camera so they compare, with
  the cost capped (check the engine and sample count first).
- Keep the generator: save the scripts that made the change with the result.

## Foliage that reads as soft

- Build the crown from many overlapping rounded clusters with depth between
  them, not one blob: large clusters, small ones in the creases, small ones
  hanging under the rim.
- Bend the normals. Each card vertex blends its cluster's outward normal,
  the whole crown's, and a little of its own, so a cluster lights as one
  soft volume. About 60 / 25 / 15 worked.
- Use bent grids rather than flat quads, smaller and sparser toward the rim,
  with sprays breaking the outline and a few pieces hanging below.
- More, smaller leaves per card with feathered edges; raise roughness so a
  whole cluster does not flash one highlight.
- Fewer, smaller cards with more leaves each cost more triangles but far
  less overdraw. Report both.

## Custom normals and export

- Custom normals must survive export. Verify by importing the delivered FBX
  and GLB back and comparing per-corner normals with the .blend.
- A .blend saved by Blender 4.0 needs Auto Smooth for custom normals to
  export; the original FableTree FBX had lost its bent normals this way.
- In Unity the model needs Normals: Import or the bent normals are thrown
  away. An alpha-card material needs alpha clipping and both faces rendered;
  a shader that flips normals on back faces will darken cards seen from
  behind. None of this was confirmed in Unity.
