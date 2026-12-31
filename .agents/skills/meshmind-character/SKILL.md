---
name: meshmind-character
description: Plans and guides the making of an animated 3D character or creature for any engine and art style, covering body regions, polygon budget as a conversation, fur, feathers or scales, clothes that can be swapped, fabric, skeleton, weights, clips, and moving parts of objects such as doors, wheels and chains, and checks the exported GLB with real numbers. Use when the user wants an anthropomorphic animal, a person, a monster or a mascot for a game, asks how many triangles a character should have, how to make fur, clothing or fabric, which bones a tail, ear, door or vehicle needs, how to split a body into parts, or which animations to use. Not for a static prop from request to delivery (meshmind-asset), finding why an existing rig deforms badly (meshmind-rig-check), UV, bake, LODs and export of a finished mesh (meshmind-finish), or import settings inside Unity (meshmind-unity).
---

# Characters, creatures and parts that move

Goal: a character sheet the user agreed with, parts that follow it, and an exported file whose skeleton, weights and clips were checked. Answer in the language of the user.

It serves any animal or creature, any style and any engine. Those are answers of the user, never defaults of this skill.

## What the tools do, and what they do not

| Step | Today |
| :-- | :-- |
| Repair, reduce, UV, bake, LODs and export of a mesh that already has a skeleton | MeshMind does it. LODs keep the bones, at most 4 per vertex |
| Rigid parts with their own pivot: door, drawer, wheel | MeshMind does it, one object per part |
| Fabric, leather and skin materials | `meshmind:material_from_textures`, and `meshmind:texture_create` for a plain weave |
| Check of skeleton, weights and clips in a GLB | `meshmind:rig_inspect`, also inside `meshmind:asset_validate` |
| Modeling an organic body | A neural backend for a draft, or a person. Sculta is not meant for it |
| Creating the skeleton, painting weights, making clips | **No tool yet.** A person in Blender, or a program from `references/animation-models.md`. None of the generators of MeshMind makes a skeleton |
| Clothes from the body, fur tufts and cards | **No tool yet.** The method is in the references and was not tested here |

Say this before starting, not at the delivery. The user may only want the plan, and that is a complete result.

## Steps

1. **Sheet.** Ask for what is missing with `references/character-sheet.md`, in one message, each question with a suggested answer. Then wait.
2. **Budget.** Talk about it with `references/budget.md`. The numbers there are a start for the conversation. The user decides, and only then a limit exists. Reopen it whenever a part turns out to need more or less.
3. **Parts, in this order,** reading the reference of each when its turn comes:

| Part | Read |
| :-- | :-- |
| Body, regions, loops, kinds of legs | `references/body.md` |
| Skeleton, weights and poses to test | `references/skeleton.md` |
| Clothes and what they hide | `references/clothes.md` |
| Fabric textures | `references/fabric.md` |
| Fur, and notes on feathers and scales | `references/fur.md` |
| Clips, retargeting and loops | `references/animation.md` |
| AI models for skeleton and movement: which fit, which may be sold | `references/animation-models.md` |
| Doors, wheels, drawers, chains | `references/moving-objects.md` |
| What changes between engines | `references/engines.md` |

   The body and the skeleton come first because clothes and fur copy their shape and weights. A change in the body later means redoing both.
4. **Show each part** to the user before the next one, as in any asset.
5. **Check the file.** `meshmind:rig_inspect` on the exported GLB, with `humanoid: true` when human clips will be used and `looping_clips` with the names from the sheet. Then `meshmind:asset_validate` with `glb_path`, and with `tris_max` and `part_limits` copied from the sheet.
6. **Fix the cause.** Never raise a limit to make the gate pass. If the part does need more, that is a question for the user, and the answer goes in the sheet first.
7. **Deliver** with what was not checked. The file does not show how the body bends or whether clothes cross the skin: that takes the poses of `references/skeleton.md` and somebody looking.

FBX is not read by the check. For an FBX delivery, export a GLB of the same scene to a work folder and check that one.

## AI models: one at a time

A skeleton, a clip and a mesh may each come from a different model. They run **one after the other**: look whether one is open, wait for it to end, load yours, save its result, let it close. Two together do not fit in 8 GB of video memory, and can freeze the computer. It makes no difference who opened the first: you, a subagent, another conversation or the user.

- `meshmind:neural_generate_asset` waits its turn. `state: waiting` means that nothing was started: call again with the same arguments.
- Kimodo, UniRig and others have no tool here. Look at `meshmind:gpu_status`, and put its `run_prefix` before their command: it waits for the card and then starts. Run it in the background.
- Close servers and demo pages when done: a model that is open and idle still holds the memory.
- A program of the user has the card and is idle? Ask the user to close it. Never do it yourself.
- Subagents may prepare different parts at the same time, but only one of them may be using a model.

## How sure each statement is

The references mark where each statement comes from. Keep the difference when you tell the user:

- **[source]**: read in the documentation or paper listed in `references/sources.md`.
- **[measured]**: measured by us, on the models named there.
- **[practice]**: common in the trade, not confirmed in a primary source.
- **[proposal]**: our suggestion. A start, to be changed.
- **[untested]**: a method that nobody ran with these tools yet.

A number with no mark is not a rule. For a decision that is expensive to undo, test on one part before doing all.
