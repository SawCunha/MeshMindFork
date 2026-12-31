# Fur, feathers and scales

## Start with the least that works

| Level | What | Use for |
| :-- | :-- | :-- |
| 1. Painted | Direction, clumps and color in the textures | Everywhere, always the first layer |
| 2. Tufts | Small solid pieces on the outline: cheeks, ears, chest, elbows, tail | The usual choice; suits stylized work |
| 3. Cards | Strips with transparency | Mane, chest and tail seen from close |
| 4. Shells | The same surface drawn many times, each a bit larger | Short, dense fur, few characters on screen |
| 5. Strands | Real hairs, simulated | A main character on strong machines |

[practice] Offer 1 with 2, and go up only where the picture asks for it.

- Shells multiply: 10,000 triangles with 16 layers are 160,000.
- Strands of hair cost about 2 ms per frame in Indiana Jones and the Great Circle, and its dogs stayed on cards. [source]

## Making tufts

`meshmind:fur_tufts`, one call for each area, because length and density change: tail, cheeks, chest, elbows.

1. After the texture of the body is final: each tuft takes the color of the skin under its root.
2. `length_m` and `spacing_m` from the size of the animal. A start for 1.8 m: 0.07 and 0.022 on the tail, 0.03 and 0.015 on the cheeks. [proposal]
3. `direction` when the fur does not follow the bone: down on the chest, back on the cheeks.
4. `avoid` with the clothes that cover the area.
5. `lods: [1, 0.5, 0.25]`: fewer and larger tufts. For the last level of the character, leave the fur out: the texture has the color.
6. Render it. Tufts that look like scales need more length or less `lift_deg`.

Nine triangles each: 340 tufts on a tail were 3,060. [measured] Agree on `tris_max` with the user.

**Cards** with transparency have no tool here. The way, for a person: hair curves of Blender, combed; strips on an atlas of 6 to 10 locks; bake of color, normal and alpha with the root darker; weights of the root for the whole piece. [untested]

## Painting fur

- Noise stretched along the direction of the hair, at two or three sizes of clump.
- Dark root, light tip, and a lighter belly and muzzle in many animals.
- Markings are large, with ragged edges that follow the hair. They do not repeat.
- Roughness varies: noses and pads are shiny, dry fur is matte, wet fur is dark and shiny.

## Shaders

ShellFurURP and UnityFurURP are free, MIT, for shells in URP. The first includes parts of others with their own license. Whether they work in Unity 6 was not confirmed. Prefer the material of the engine for levels 1 and 2: nothing to maintain.

## Other coverings

Not researched as deeply. Treat as [practice]:

- **Feathers:** small ones painted; long ones of wings and tail as cards or solid pieces, one bone per group.
- **Scales:** normal map with a mask of size; model only the large plates and the outline.
- **Skin and wet amphibians:** color and roughness do most of it; the skin material of the engine if there is one.
