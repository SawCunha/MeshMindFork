# Textures: where they come from and how to apply them

| The user wants | Source |
| :-- | :-- |
| Real wood, stone, rust, fabric | A CC0 site: "Download" below |
| A material of their own, with a color or wear to adjust | MaterialCraft: "Create" below |
| A stylized look | Flat colors with good bevels, no texture |
| Relief that follows the shape (a carved emblem) | A dense mesh: `surface-detail.md` |
| Paint that depends on the place (a scratch near the lock) | A person painting in TextureCraft, ArmorPaint or Krita, after the UV |

Phase 1 does not use generative models for textures.

## Download

```
uv run scripts/fetch_texture.py search polyhaven "brown planks"
uv run scripts/fetch_texture.py get polyhaven weathered_brown_planks --res 1k --out textures
```

It writes the maps and a `.json` with the arguments for the tool: files, size, license and page. `search` and `get` also take `ambientcg`. Tell the user which texture was chosen and from where.

| Site | License of the files | By script? |
| :-- | :-- | :-- |
| [Poly Haven](https://polyhaven.com/license) | CC0 | Yes, by its API, crediting it: the script prints the line. A tool that calls the API has to show it; the files need no credit |
| [ambientCG](https://docs.ambientcg.com/license/) | CC0 | Yes, by its API, which promises no stability |
| [3DTextures.me](https://3dtextures.me/about) | CC0 | By hand |
| [TextureCan](https://www.texturecan.com/terms/) | CC0 | By hand: the terms do not mention scripts |
| [ShareTextures](https://www.sharetextures.com/p/license) | CC0 with restrictions of its own | **No.** Bots are forbidden, and so is passing the files on in plugins or collections |
| [Textures.com](https://www.textures.com/terms-of-use) | Proprietary | **No.** Scripts and AI agents are forbidden |
| [FreePBR](https://freepbr.com) | Free only for non-commercial use | No |

Read in December 2026. Terms change: for a site outside the first two rows, open its page before using it. Never go around a refusal; ask the user to download the file and pass the paths.

## Create

**MaterialCraft**, from ArtCraft (free, MIT or Apache-2.0), makes tiling materials from a node graph, without AI, and runs without a window:

```
materialcraft-cli export wood.sbs out --depth 8 --pattern '$(identifier)'
materialcraft-cli render wood.sbs sphere.png --scene sphere
```

- Version 0.5.0 has only basic nodes and no ready wood or metal. The MeshMind repository has two graphs built by script, old boards and wrought iron: https://github.com/mateus-fraga/MeshMind/tree/main/examples/materialcraft. Change the colors there before building one from nothing.
- The normal map is OpenGL. Write `license_id: "own-work"`.
- Look at a 2x2 mosaic: a knot that catches the eye gives the repetition away.

**TextureCraft**, from the same family, puts materials on a GLB that already has UVs, by hand or with its CLI (`--help`). Use it for painting and masks; `meshmind:material_from_textures` is the shorter way for a whole material.

**Material Maker** (free, MIT) comes with ready materials and exports from the command line, but we did not test it without a screen. **Krita** (free) retouches any of the maps. Do not install a program without asking the user.

## Apply

After `mesh_repair` and before the UV, once per material:

`meshmind:material_from_textures` with `object_name`, `material_name` (the name the part already has), `textures`, `tile_size_m`, `license_id` and `source_url`.

- **Look at the image first.** If the grain or the boards run up and down in it, pass `texture_direction: "vertical"`. On the object, the grain follows the longest side of each piece; `along` changes that.
- **Size:** start from the real size in the `.json`. Count the boards in the render: a chest 0.4 m high shows three or four, not twelve.
- **Modeled joints** beside the ones in the image look doubled: move the image with `offset_m`, or choose a texture without boards. Another size for one part needs another `material_name`.
- **Normal map:** OpenGL. For a DirectX file, `normal_convention: "directx"`; files named `nor_dx` or `NormalDX` are DirectX.
- **Metal** needs a metallic map, or `metallic: 1`. A photograph of metal without it looks like gray plastic.
- Give `license_id: "own-work"` when the user made the texture. Without a license the export is recorded as not cleared, even if the mesh is.

Then go on with the UV and the bake: the bake puts everything in the atlas of the asset. Use 2048 when the boards and the nails have to read up close.

Known limits: on a curved surface the image is projected from the nearest axis, so it stretches a little near 45 degrees. The occlusion and height maps of the set are not used.
