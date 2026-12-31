---
name: meshmind-shape
description: Makes the shape of a hard-surface 3D object as a Sculta script, previews it in seconds from four views and changes it in rounds until the user approves, with no UV, texture or export. Use when the user wants only a blockout, a shape draft or a quick look at proportions, asks to change the proportions, parts or measures of a .sculta script, or when meshmind-asset reaches the shape stage. Not for a complete new game asset (meshmind-asset), repairing, texturing or exporting a mesh (meshmind-finish), organic sculpting, characters, 3D printing, or drawing 2D concepts.
---

# Shape rounds

Goal: a shape that the user looked at and approved. Answer in the language of the user.

Came here without a brief? Settle the real size in meters, the parts and what moves. Assume the rest and say what you assumed.

Read `references/sculta-scripts.md` before writing the script. For what Sculta cannot describe, use `meshmind:mesh_create_primitive` with `dimensions` plus `meshmind:mesh_apply_modifier`, and preview with `meshmind:render_preview_views` in `clay` mode.

1. Write `<name>.sculta` and call `meshmind:sculta_preview`.
2. Open the PNG. A file that exists proves nothing. Look for:
   - Front and side: proportions, heights, thickness. Would a person of 1.75 m use this?
   - Top: symmetry, spacing, how far the legs are set back.
   - Every part of the brief is there. Nothing floats, nothing is sunk.
   - Seen small, is the object still recognizable by its outline?
3. Read `warnings`: a list of meshes left out of the scene is a missing part. Fix it before anyone sees the picture.
4. **Show the picture to the user**, with the measures and the assumptions, and ask: is the shape approved, or what changes?
5. Changes? Edit the script, write the next picture under a new name (`_r2`, `_r3`) and show it beside the previous one.

Stop here until the user approves. After 3 rounds without approval, go back to the brief: something in it is still unsaid. When the user said to go straight to the end, or nobody is there to answer, do one round by yourself and say so.

Return the approved `.sculta` or `.blend`, the picture, the measures and the parts that move. The next stage is `meshmind-finish`; do not start it when the user asked only for the shape.
