---
name: blender-pipeline-games-pc
description: Builds, repairs, bakes, validates and exports game-ready 3D props with Blender 5.x and the MeshMind MCP server, from a short brief to a .blend plus GLB or FBX with UVs, PBR and ORM textures, LODs, preview renders and a quality report, showing the shape to the user for approval along the way. Use when the user asks to model, generate or create a 3D prop, piece of furniture, door, crate, weapon or modular piece for a game, or to fix, clean, decimate, unwrap, bake, add LODs to, validate or re-export an existing mesh (.blend, .glb, .fbx, .obj, .stl), even if MeshMind is not mentioned. Not for Unity import settings, Mask Maps, lightmaps or Avatars (unity-asset-export), skeletons, skin weights or rig checks (rigging-qa-blender), 3D printing, renders or films, or for choosing an art style.
---

# Game-ready props with MeshMind

Goal: one asset that looks like what the user asked for and that an engine can use as it is. Answer in the language of the user.

UV and bake are slow and have to be redone when the shape changes. So the shape is approved first, on a preview that takes seconds.

## 1. Check the tools

Call `meshmind:blender_status` and `meshmind:sculta_status`.

- **No `meshmind` tools?** This pipeline runs on the MCP server. Say it is not connected and point to the installer (`--com-mcp`) or to "Ligar o servidor MCP" in `docs/installation.md` of the MeshMind repository. Do not replace it with a script of your own: the result would have no gate and no provenance.
- **No Blender?** The shape stage still works with Sculta alone. Say that finishing needs Blender 5.2 LTS.

## 2. Brief

Read `references/brief-defaults.md` and fill in every item with what the user said or with the default. Ask only what would change the shape, in one message, at most 3 questions, each with a suggested answer. Then state the assumptions in 2 or 3 lines and start.

An existing mesh skips to step 4: import it with `meshmind:scene_import_mesh` (`normalize_on_import: true`) and ask where it came from, because the license goes into the record at export.

## 3. Shape rounds

Hard-surface objects (furniture, doors, crates, weapons, machines) start in Sculta. Read `references/shape-rounds.md` before writing the script. For what Sculta cannot describe, use `meshmind:mesh_create_primitive` with `dimensions` plus `meshmind:mesh_apply_modifier`, and preview with `meshmind:render_preview_views` in `clay` mode.

1. Write `<name>.sculta` and call `meshmind:sculta_preview`.
2. Open the PNG and check it with `references/preview-review.md`. Read `warnings`: a list of meshes left out of the scene is a missing part.
3. **Show the picture to the user**, with the measures and the assumptions, and ask: is the shape approved, or what changes?
4. Changes? Edit the script, write the next picture under a new name (`_r2`, `_r3`) and show it beside the previous one.

Stop here until the user approves. After 3 rounds without approval, go back to the brief: something in it is still unsaid. When the user said to go straight to the end, or nobody is there to answer, do one round by yourself and say so at the end.

## 4. Finish in Blender

Every tool reads `blend_in` and writes `blend_out`. Pass both, with the same path, to keep working on one file. Without `blend_out` nothing is saved; without `blend_in` the scene starts empty.

1. `meshmind:sculta_prototype_to_blender`: brings every part, in place, with the pivot at the base. Moving parts (a door in its frame, a drawer): `scope: "parts"`.
2. `meshmind:mesh_join` with the final name (`SM_CoffeeTable`). Parts joined share one atlas and one material. Leave out the parts that move and treat each as its own asset.
3. `meshmind:mesh_repair` with `triangulate: true`. It also welds what the import split at UV seams.
4. Over the budget? `meshmind:mesh_retopo` with `target_tris`.
5. Materials: Sculta brings its own. To change one, call `meshmind:material_assign_pbr` with the name it already has.
6. `meshmind:uv_unwrap_and_pack` with the texture size and the `gutter` from the profile.
7. `meshmind:bake_pbr_maps`. It covers all materials and connects the maps. Detail from a denser mesh goes in `high_object`.
8. `meshmind:render_preview_views` in `lit` and in `culling_magenta`. Open both contact sheets.

**Second stop:** show the `lit` sheet to the user before exporting, unless they asked to go straight to the end.

9. `meshmind:mesh_generate_lods` last. The levels copy the UVs and the material, so LODs made earlier cannot share the texture.

## 5. Export and validate

1. `meshmind:asset_export`. GLB carries LOD0 only, because glTF has no LOD switch; FBX carries every level, but not the ORM map, which goes beside it as a file. Meshes from outside need `license_id`.
2. `meshmind:asset_validate` with `blend_in`, `category` and `glb_path`.
3. An error? Fix the cause, export and validate again, until it passes. Never change the category or a limit to make it pass. A warning is a decision: fix it or explain it.

## 6. Deliver

Before showing it as ready, have someone who did not make it look at it: the `asset-reviewer` subagent, if there is one, with only the pictures and the brief. Without subagents, go through `references/preview-review.md` again.

Then give the user: the contact sheet, the files, and a short table with dimensions, triangles per LOD, materials, texture size and the gate result. Name what was **not** checked (`metrics.checks_not_run`) and that nobody has opened it in the engine yet. A `.glb` opens in Blender with File > Import, not with File > Open.

## References

- `references/brief-defaults.md`: what to decide and the default of each item
- `references/shape-rounds.md`: Sculta scripts, materials and what gets left out
- `references/preview-review.md`: what to look for in each view
- `references/games-pc-standard.md`: budgets, UV, PBR and names; read it when the gate complains
- `scripts/check_glb.py`: measures a GLB without Blender: `uv run scripts/check_glb.py file.glb`
