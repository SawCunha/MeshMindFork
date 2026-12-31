# What to look for

Open the picture. A file that exists proves nothing.

**Shape preview (Sculta, four views)**

- Front and side: proportions, heights, thickness. Would a person of 1.75 m use this?
- Top: symmetry, spacing, how far the legs are set back.
- Every part of the brief is there. Nothing floats, nothing is sunk.
- Seen small, is the object still recognizable by its outline?

**`culling_magenta`**: any magenta is a face turned inside out. Run `mesh_repair`; if it stays, the surface has a hole or a thickness of zero.

**`normals`**: colors change smoothly over curves and sharply at hard edges. A stain in the middle of a flat face is bad shading: add a bevel or triangulate.

**`lit`**

- Each material reads as what it is. Black metal or gray plastic means a wrong metallic or roughness.
- No seam, stretch or blurred area where the eye goes first.
- Dark halos where parts meet are ambient occlusion. A whole dark face is not: something was covering it during the bake.

Write down, for each defect: view, place and cause. "It looks strange" cannot be fixed.
