---
name: prop-pipeline
description: JT's process for building a game prop procedurally in Blender and delivering it to a Unity project. Use when building, exporting or packing a 3D prop or asset for Unity.
---

# Prop pipeline: Blender to Unity

A first draft, written to a common standard. JT corrects it as he uses it.
When he changes a step, Rydia records the change in her memory and proposes the
edit to this file. JT approves before the file changes.

## 1. Pin down the brief

Before building, know these. Ask JT for any that aren't clear from the request
or the project:

- **Prop and purpose:** what it is, and whether the player interacts with it.
- **Target project and folder:** the Unity project, and where props go in it.
  If the project has no convention, use `Assets/Art/Props/<PropName>/`.
- **Real-world size** in metres.
- **Triangle budget:** default 500–2,000 for small props and up to 5,000 for
  hero props, unless the project says otherwise.
- **Art direction:** read the project's notes. Monkey's Paw, for example, is
  painterly with clearly darker painted shadows, and its materials must work
  in both Unity and Maya.
- **LODs and collision:** whether it needs them. Default: LODs only for props
  larger than about 2 m or ones placed many times; a collider only for props
  the player can touch.

## 2. Build it with a script

- Write the prop as a Python (bpy) script, not by hand, so it can be rebuilt
  and varied. Put the adjustable values (size, segment counts, wear amount,
  random seed) at the top.
- The script clears and rebuilds its own collection, named `<PropName>`, so
  running it twice gives the same result.
- Save it in the project as `Tools/Blender/props/<prop_name>.py`, or where
  the project keeps scripts, so JT can rerun it.
- With the Blender MCP connected, run the script in JT's open Blender and take
  a viewport screenshot to check the result. Without it, hand JT the script and
  tell him how to run it (Scripting tab → Open → Run Script).

## 3. Scale, pivot and orientation

- Scene units: Metric, unit scale 1.0, so 1 Blender unit = 1 metre.
- The pivot goes at the bottom centre for anything that sits on the ground, or
  at the hinge or grip for props that rotate or are held.
- The prop's front faces Blender's −Y.
- Apply all transforms (Ctrl+A → All Transforms) before export. Location
  0,0,0, rotation 0, scale 1.

## 4. Mesh clean-up

- Merge by distance to remove duplicate vertices.
- Recalculate normals so they face outward. Check with Face Orientation
  overlay: no red.
- Smooth shading by angle (about 30°), with hard edges marked where the
  silhouette needs them.
- Leave quads. Unity triangulates on import.
- Check the triangle count against the budget.

## 5. UVs and textures

- Every mesh gets a UV map with no overlapping islands, unless the overlap is
  deliberate for mirrored or tiled detail.
- Procedural shader nodes don't survive FBX export. Bake anything procedural to
  image textures.
- Texture names: `T_<PropName>_BaseColor`, `T_<PropName>_Normal`, and for URP
  Lit a `T_<PropName>_MetallicSmoothness` (metallic in red, smoothness in
  alpha). Default 1024×1024 for small props, 2048 for hero props.
- Normal maps are OpenGL-style (Y+), which Unity and Blender share.
- Static props that use baked lighting: let Unity generate lightmap UVs on
  import, so no second UV map is needed in Blender.

## 6. Naming

- Mesh: `SM_<PropName>`. LODs: `SM_<PropName>_LOD0`, `_LOD1`, `_LOD2`. Unity
  builds an LOD Group from these suffixes automatically.
- Collision mesh, when needed: a simple low-poly hull named
  `SM_<PropName>_Collider`. In Unity it gets a Mesh Collider set to Convex,
  with its Mesh Renderer removed. For box-, sphere- or capsule-shaped props,
  skip the mesh and use a primitive collider in Unity instead.
- Material: `M_<PropName>`. One material per prop where possible.

## 7. Export to FBX

File → Export → FBX, with:

- **Limit to:** Selected Objects. **Object Types:** Mesh only (Armature as
  well if rigged).
- **Scale:** 1.00. **Apply Scalings:** FBX All. **Forward:** −Z Forward.
  **Up:** Y Up. **Apply Unit:** on. **Apply Transform:** on.
- **Geometry:** Smoothing: Face. Apply Modifiers: on.
- **Path Mode:** Copy, with Embed Textures off. Textures travel as separate
  files beside the FBX.

Save to `<UnityProject>/Assets/Art/Props/<PropName>/SM_<PropName>.fbx`, with
its textures in the same folder.

## 8. Check it in Unity

When Unity is reachable (Unity MCP), check these. Otherwise give JT the list:

- **Model tab:** Scale Factor 1, Convert Units on. Generate Lightmap UVs on if
  the prop is static.
- **Size:** compare against a default cube (1 m). It should match the brief.
- **Rotation:** placed in the scene, it should read 0,0,0 and stand upright,
  facing forward.
- **Materials tab:** extract the material, assign the URP Lit shader and the
  textures.
- **LODs and collider:** the LOD Group appears and switches as expected, and
  the collider is set up.

## 9. Deliver

"Packed for Unity" means the prop arrives in the project ready to drag into a
scene: the FBX, its textures and its material together in one folder. When JT
asks for a portable package instead, tell him to right-click the folder in
Unity's Project window → Export Package, since a `.unitypackage` can only be
made from inside Unity.

Report in a few lines: the prop, its triangle count, the folder it landed in,
and anything JT should check by eye.

## 10. Remember

- In `props.md`, log the prop type, the approach, and what worked or failed.
- In `export.md`, record any setting that turned out differently from this
  file, and the project where it was confirmed.
