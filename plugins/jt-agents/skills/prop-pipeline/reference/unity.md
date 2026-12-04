# Unity side

## What a pack contains

Each `packs/<asset>/` folder:

```
<asset>.fbx              <asset>_LOD0/1/2 meshes and UCX_<asset>_NN collision boxes
unity_manifest.json      material list (below)
Textures/                T_<prefix>_BC / _N / _MS / _AO / _E  (+ T_Detail_*_N when a material uses one)
README_Unity.md          size, triangle counts, description
```

Texture channels: `_BC` base colour (sRGB), `_N` normal (OpenGL, Y+), `_MS`
metallic in RGB with smoothness in alpha (URP Lit layout), `_AO` occlusion,
`_E` emission.

## With the importer script

JT's Unity projects that already hold these props have an Editor script,
`Assets/Editor/AncientLibraryImporter.cs`. It acts on any folder containing a
`unity_manifest.json`: sets texture import types, builds one URP Lit material
per manifest entry in `Materials/`, wires emission and detail normals, turns
the `UCX_` boxes into Box Colliders, and builds the LOD Group. Drag the pack
folder into `Assets/` and wait for the import. If a material comes in pink or
empty, select the folder and run Tools > Ancient Library > Rebuild Materials.

The script is not in this repository. For a new project, copy it from one of
JT's projects that has it. If JT asks for it to be rebuilt, the manifest
format below is its whole contract.

## Without the importer: manual checklist

- **Model tab:** Scale Factor 1, Convert Units on, Normals: Import. Generate
  Lightmap UVs on if the prop is static.
- **Materials:** one URP Lit material per name in the manifest. Base Map =
  `_BC`; Normal Map = `_N` (texture type Normal map); Metallic Map = `_MS`
  with Smoothness Source = Metallic Alpha; Occlusion Map = `_AO`. `_MS` and
  `_AO` are imported with sRGB off.
- **Emission:** enable it where the manifest gives `emission` or an `_E`
  texture exists, with the manifest's strength.
- **Transparency:** Surface Type = Transparent where `transparent` is true.
- **LODs:** add an LOD Group using `_LOD0/1/2`, at about 45% / 15% / 3%
  screen height.
- **Collision:** add a Box Collider per `UCX_` object matching its bounds,
  then delete the `UCX_` objects.
- **Check:** against a 1 m cube for size; placed in the scene it should read
  rotation 0,0,0, stand upright and face forward.

A `.unitypackage` can only be made inside Unity: right-click the imported
folder in the Project window > Export Package.

## unity_manifest.json

```json
{
  "asset": "SM_Example",
  "lod": [0.45, 0.15, 0.03],
  "materials": [
    {"name": "M_SM_Example_Wood", "tex": "T_SM_Example_Wood",
     "roughness": 0.0, "metallic": 0.0, "transmission": 0.0,
     "emission_strength": 0.0, "transparent": false,
     "detail_n": "T_Detail_WoodGrain_N", "detail_tiling": 12.0, "detail_scale": 0.45},
    {"name": "M_SM_Example_Flame", "color": [1.0, 0.55, 0.12, 1.0],
     "roughness": 0.5, "metallic": 0.0, "transmission": 0.0,
     "emission": [1.0, 0.55, 0.12], "emission_strength": 8.0, "transparent": false}
  ]
}
```

- `tex` present: textures `<tex>_BC`, `_N`, `_MS`, `_AO` and, if it exists,
  `_E`.
- `tex` absent: a constant-colour material from `color`, `roughness`,
  `metallic`.
- A scalar reads 0 when that input is driven by a texture. That is expected,
  not a fault.
- `transparent` is true when the Blender material's transmission is above
  0.2.

The manifest is generated from the Principled BSDF of each material in the
scene. Set values on the material in the builder; never edit the file by hand.

## Not yet confirmed in Unity

None of the packs built with this kit have been opened in Unity by Rydia.
Record the first confirmed import, and anything that differed from this
file, in `export.md`.

Prove the pipeline in Unity before batching. For a new asset family, or a
new project, deliver ONE representative pack first and have it imported
before building the rest of the set; ten packs with the same mistake are ten
fixes. Report it as a table: name | size (m) | triangles per LOD | materials
| colliders | file.

On JT's PC with the Unity CLI and the Pipeline package installed, you can
check the import yourself instead of handing JT the checklist:
`unity command eval --code '<C#>'` runs C# in the open Editor, so load the
imported prefab or model with `AssetDatabase` and return its renderer bounds
size, its rotation and its material shaders. Compare them with the brief and
record the result in `export.md`. In a cloud session there is no Editor; say
so.
