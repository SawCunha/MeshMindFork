# Skeleton and weights

## Bones

Numbers are a [proposal]. Take away what the game does not show.

| Group | Bones | Notes |
| :-- | :-- | :-- |
| Human body | 19, with chest, neck and shoulders | Unity Humanoid asks for at least 15 [source] |
| Fingers | 3 each | 1 each, or none, for a distant camera |
| Toes | 1 per foot | |
| Twist | 1 or 2 per forearm, arm and thigh | Only if the wrist shrinks when it turns |
| Tail | 4 to 6; 8 if long | Moved by spring, or by its own clips |
| Ears | 1 or 2 each | Same |
| Jaw, eyes | 1 and 2 | |
| Muzzle, tongue | 0 or 1, 0 to 3 | |
| Wings | Shoulder, elbow, wrist, and 1 per group of feathers | Not researched: treat as a start |

**Face:** about 8 blend shapes do a lot: blink on each side, smile, anger, and four mouths. A full set is 15 mouths for speech, or 52 for face tracking.

**Every bone costs.** Unity measured about 50% more for 15 extra bones on a 30-bone Generic rig. [source]

## Rules for any engine

- One root at the origin, one hierarchy, scale 1 on every bone.
- A name used once, with the side always written the same way: `UpperArm_L` and `UpperArm_R`.
- Every left bone has its right one.
- **At most 4 bones per vertex**, weights adding up to 1, and no vertex without weight.
- Controls and IK helpers stay out of the export.

`meshmind:rig_inspect` checks all of these in the GLB, except the leftover helpers: look for them in `bones_without_weight`.

## Weights

- Automatic weights are a start. Against the weights of an artist, the worst point was 8% of the height away on a person and 13% on a fox. Shoulders, hips and the base of the tail need a hand. [measured]
- **Clothes copy the weights of the body**, from the nearest point, so that both move together. Robust Skin Weights Transfer (MIT) also fills what has no near body. Its defaults are a distance of 5% of the size and an angle of 35 degrees. [source, untested here]
- Buttons, buckles and tufts take **one weight for the whole piece**, copied from its root, or they stretch. [practice]
- Limit to 4 and normalize after any transfer.

## Poses to test

Weights cannot be judged at rest. Go through these, and look at each from front, side and back:

1. Rest and T-pose
2. Arms up; arms crossed
3. Elbow at 90 and at 130 degrees
4. Squat; long step
5. Torso turned 45 degrees; head turned 60
6. Closed hand; open jaw
7. Tail and ears at their extremes

Look for a joint that loses volume, skin through clothes, and a hem that opens. [proposal] for a first line: warn at 15% of volume lost in a joint at 90 degrees, reject at 30%, and look at any crossing above 1% of the vertices. Adjust after two or three characters.

No tool here does it yet: say "not checked" when nobody posed the character.
