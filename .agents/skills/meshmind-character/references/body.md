# Body

## Start from a body that already bends well

For several characters, model **one body of your own** with good loops, and make each character by deforming it. Everything that depends on the vertices, such as weights, regions and clothes, is then reused. [practice, untested here]

- The base meshes of MakeHuman are CC0 and may be used in closed games. [source] Its code is AGPL and GPL: do not copy it. Files made by its community have their own licenses.
- Muzzle, ears, paws and tail are modeled once per family of animals (dog-like, cat-like, bird, reptile) and joined at fixed loops.
- A generated or scanned mesh serves as the **shape to follow**, not as the final mesh: its triangles do not follow the joints. Fit the body to it by landmarks (about 20: eyes, muzzle, shoulders, elbows, wrists, hips, knees, base of the tail), then shrinkwrap, then smooth. Show the landmarks to the user before fitting.
- A single character that will not be repeated can be retopologized by hand instead.

`meshmind:mesh_retopo` is good for accessories. On a whole character it made 99% regular faces, but refused a dense mesh until it was reduced, and twisted the arms at low counts. [measured]

## Loops

[practice]

- At least 3 loops at elbows, knees and each finger joint; 2 or 3 at the base of the tail and the ears.
- A loop around the shoulder muscle, and rings around eyes and mouth.
- No vertex with 6 or more edges where the mesh bends.
- Lips, eyelids and jaw need an inside: mouth bag, teeth, tongue.

## Kinds of legs

| Legs | Skeleton | Clips |
| :-- | :-- | :-- |
| Whole foot (plantigrade): people, bears, many cartoon animals | Human | Human clips work |
| On the toes (digitigrade): standing dogs, cats, birds | One more joint in the leg | Human clips need correction by IK. The Humanoid of Unity has no place for the extra joint |
| Four legs | Its own | Clips of a similar animal |
| Wings, more arms, no legs | Its own, with the extra limbs outside the human part | Human clips for the human part, own clips for the rest |

Digitigrade and four legs are separate base bodies, not a deformation of the human one.

## Regions

Cut the body so that clothes can hide what is under them: head, torso, arms, hands, legs, feet, tail.

- Cut at a fixed loop, always the same one. Both sides of a border need the **same position, normal and weights**, or a line shows when it bends.
- Keep a strip of skin under each hem, so that no hole appears when the arm rises.
- One name per region: `SK_Fox_Torso`, `SK_Fox_Hands`.

## Rest pose

Model in A-pose, which leaves the shoulder relaxed. [proposal] Unity needs the T-pose to configure a Humanoid. [source] Whatever is chosen, clothes, body and clips share the same one. Feet at the origin, scale applied, facing the front of the engine.
