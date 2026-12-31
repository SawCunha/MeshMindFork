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
- Give materials to the parts here: Blender receives them. In the preview the color is only a hint, lighter in the `ISO` view and darker in the others. Judge it in the `lit` render.
- Leave out faces nobody will see, such as the ones between boards that touch. They take texture space from the visible ones.
- For a part that moves, `assert slide_clear(drawer, case, dir=(0,-1,0), dist=0.35)` proves that it opens without hitting anything. `swing_clear` does the same for a hinge.

## Reading the answer of `sculta_preview`

- `FLOATING_SHELL` on four legs in one part is expected: they touch the top, not each other.
- `PART_INTERSECTION` is normal between fixed parts that fit into each other. It is a defect between a part that moves and anything else.
- `size=[...]` gives the measure of each part. Compare it with the brief.
- `strict` failing means a hole or a self-intersection. Fix the script; turning `strict` off moves the problem to Blender.

## Surface detail

Flat color with good bevels is enough for a stylized prop. For wood grain or brushed metal there are two ways:

- **Model the detail in a second, dense script** and bake it onto the asset:
  1. Start from a copy of the first script, so that both have the same size and place. Add the relief: thin sheets with `noise()` just above each face, long in the direction of the grain, 0.5 to 1 mm deep, with small color differences between boards.
  2. `meshmind:sculta_prototype_to_blender` with `blend_in` and `blend_out` on the `.blend` of the asset and `name: "SM_Name_high"`.
  3. `meshmind:bake_pbr_maps` with `high_object: "SM_Name_high"`. `cage_extrusion` has to be larger than the relief and smaller than the gap to the next part: 0.002 to 0.005 for furniture.
  4. Open the `_N.png`. Flat blue means the rays did not reach the detail; stains of another part mean the cage is too large.

  The high mesh stays in the `.blend` and is never exported. In Sculta 0.6.0, `noise()` goes from 0 to 1 and a list holds up to 512 items: split a large surface into several sheets.
- **Use a photographic texture** with a known license, applied by the user or in the engine.

Do not promise grain and deliver a flat color: say which of the two was done.
