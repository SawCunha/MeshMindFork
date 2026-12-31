# Animation

MeshMind keeps the clips of a file through repair, LODs and export, and checks them. It does not create movement.

## Where clips come from

| Source | Good for | Terms |
| :-- | :-- | :-- |
| Universal Animation Library, Quaternius | People and two-legged animals; over 120 clips, part of them free | CC0 |
| Mixamo | Two legs only | Free in games; the raw files may not be passed on |
| Kimodo, NVIDIA | A **specific movement described in words** | SOMA and G1 models allow commercial use; the SMPL-X one does not. Under 3 GB of video memory with the text part on the processor, about 17 GB otherwise |
| By hand in Blender | Tail, ears, wings, four legs, and anything with personality | Yours |

[source] for the terms, read in December 2026. Open the page again before a commercial release.

From a video, or for animals: `animation-models.md`.

Kimodo was not run here. Its result is a human movement for a human skeleton: it still goes through the steps below.

## Moving a clip to another skeleton

1. Both in the same rest pose.
2. Match bones by role: hips, spine, upper arm. Not by name.
3. Copy rotations. Copy the position only for the hips, scaled by the length of the legs.
4. Correct the feet with IK so that they do not slide or sink.
5. Bake to the bones that will be exported.

Unity (Humanoid) and Unreal (IK Retargeter) do it inside the engine. When the game uses one of them, prefer that.

**A human clip never moves a tail, ears, wings or muzzle.** Give them springs in the engine, or their own clips in a second layer. Without either, they look like wood.

Correct by hand: arms that cross a wide body, hands that miss the muzzle, a tail through the chair.

## Clips

- One action per clip, with a name: `Idle`, `Walk`, `Run_Fast`.
- **Loops:** the last frame equals the first. `meshmind:rig_inspect` compares them for the names in `looping_clips`; without it, for names such as Idle, Walk and Run. A difference in the hips can be the character advancing: ask whether the game moves it (in place) or the clip does (root motion).
- No scale on bones for a Humanoid.
- 30 frames per second is the usual choice. [practice]

Look at the clip playing before saying it is ready. Numbers do not show a movement that looks wrong.
