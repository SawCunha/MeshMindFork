# Clothes that can be swapped

The method was put together from documentation and practice. [untested] here from start to end: try it on one shirt first.

## One piece

1. Duplicate the region of the body the piece covers.
2. Push it outward: a little for a shirt, more for a coat. Loosen where cloth falls: armpit, waist, back of the knee.
3. Give it thickness only where the edge is seen: collar, cuff, hem.
4. Open the hole of the tail at the same loop as its base, and those of ears or horns in hats.
5. Model what changes the outline: collar, pockets, belt, big folds. Seams and small wrinkles go in the normal map: `fabric.md`.
6. Copy the weights from the body, limit to 4, normalize.
7. List the regions of skin and of fur it hides.

Because it comes from the body, it fits every character made from the same base body.

## Swapping

- **Every piece uses the same skeleton**, same names and same rest pose. Exporting a piece with a cut skeleton is the most common reason it does not follow the body.
- **Layers:** skin, shirt, coat. A piece is made to go over the layer below it. Do not promise that any coat fits over any shirt: list the pairs that were looked at.
- **Hide, do not shrink:** what is covered is turned off, with a strip left under the hem.
- **Record** beside each file, for the programmer:

```json
{
  "piece": "SK_Fox_Coat",
  "layer": 2,
  "skeleton": "SK_Fox",
  "hides_skin": ["torso", "arms"],
  "hides_fur": ["chest", "elbows"],
  "tested_over": ["SK_Fox_Shirt"]
}
```

## Two ways to deliver

| | Separate pieces | Joined outfit |
| :-- | :-- | :-- |
| Good for | Free combinations, equipment | Characters whose clothes do not change, crowds |
| Cost | One more draw for each piece and material | One mesh, one atlas |
| Hidden skin | Turned off in the game | Deleted from the file |

They can be used together: separate for the player, joined for the others.

## Cloth that moves

| Piece | How |
| :-- | :-- |
| Shirt, trousers, tight coat | Only the weights |
| Skirt, scarf, long ears, tail | A chain of bones with springs |
| Cape, long dress | Cloth simulation of the engine, only on the loose part |
| Buckle, armor, bag | Rigid: attached to one bone, or to a socket |

## Triangles

Clothes usually replace skin, so count the dressed character with the hidden skin off. In one character of a commercial game, clothes were about half the total: a secondary source, for scale only.
