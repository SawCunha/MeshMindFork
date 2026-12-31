# Shape rounds with Sculta

`npx -y sculta-3d spec` prints the whole language, and `spec --topic scene` or `patterns` go deeper. Read it instead of guessing the syntax.

## A script that arrives complete

```
units("m")
_board = box(1.10,0.60,0.04,z0=0.38) | bevel(all,0.004,segs=3)
top = _board | mat("M_WoodDark",color=(0.16,0.07,0.032),metallic=0,roughness=0.5) | smooth(35)
_leg = box(0.04,0.04,0.38,z0=0) | bevel(all,0.002,segs=3) | mat("M_MetalBrushed",color=(0.55,0.55,0.56),metallic=1,roughness=0.38)
legs = add([_leg | move(x,y,0) for (x,y) in [(0.5,0.25),(-0.5,0.25),(0.5,-0.25),(-0.5,-0.25)]])
```

- Every named part is exported. A name that starts with `_` is a helper and stays out.
- A **list** is not a part and is left out with a warning. Combine it with `add([...])` or `union([...])`.
- `z0=0` rests a box on the ground. Colors in `mat` are linear, from 0 to 1.
- Bevel the edges the light will touch. A perfectly sharp edge gives a realistic prop away.
- Give materials to the parts here: the preview already shows the colors, and Blender receives them.

## Reading the answer of `sculta_preview`

- `FLOATING_SHELL` on four legs in one part is expected: they touch the top, not each other.
- `PART_INTERSECTION` is fine for a leg set slightly into a top. It is not for a drawer in its frame.
- `size=[...]` gives the measure of each part. Compare it with the brief.
- `strict` failing means a hole or a self-intersection. Fix the script; turning `strict` off moves the problem to Blender.

## Surface detail

Flat color with good bevels is enough for a stylized prop. For wood grain or brushed metal there are two ways:

- Model the detail in a second, dense script (boards, grooves, dents), import it into the same `.blend` as `SM_Name_high`, and bake with `high_object`. The low mesh gets it as a normal map.
- Tell the user that a photographic texture is needed, and use one with a known license.

Do not promise grain and deliver a flat color: say which of the two was done.
