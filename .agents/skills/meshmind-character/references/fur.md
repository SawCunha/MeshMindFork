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

## Making tufts or cards

[untested] here from start to end.

1. **Paint the guides** on the body: where there is fur, length, direction, and what clothes cover.
2. **Generate hair curves** in Blender with its curve tools, and comb them in clumps. Animals have a direction for each area: back from the nose, down the arms, to the tip of the tail.
3. **Turn into pieces:** tufts from groups of curves; cards from strips on an atlas of 6 to 10 different locks.
4. **Bake** color, normal, roughness and, for cards, alpha, with the root darker than the tip.
5. **Weights:** each piece copies the weight of its root, whole, so that it does not stretch.
6. **Remove what clothes hide**, using the same regions as the skin.
7. **LODs:** all, then half, then only the large tufts, then only the painted fur. Paint the color of the tufts on the body too, so that nothing changes color when they disappear.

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
