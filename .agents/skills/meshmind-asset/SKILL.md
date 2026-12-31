---
name: meshmind-asset
description: Leads the making of a game-ready 3D prop from a short request to the delivered file with the MeshMind MCP server, taking the brief, running the shape and finishing stages in order, stopping for the approval of the user and handing over the result. Use when the user asks to model, generate or create a new 3D object for a game, such as furniture, a door, a crate, a weapon or a modular piece, or wants a set of assets, or asks to continue an asset that is halfway, even if MeshMind is not mentioned. Not for a mesh that already exists and needs repair, UV, textures, LODs or export (meshmind-finish), a quick look at a shape alone (meshmind-shape), import problems in Unity (meshmind-unity), rigs (meshmind-rig-check), 3D printing, renders or films.
---

# From the request to a game-ready asset

Goal: one asset that looks like what the user asked for and that an engine can use as it is. Answer in the language of the user.

This skill leads. The how of each stage is in the skill of that stage: **load it when the stage starts**, because its order and its traps are not repeated here.

UV and bake are slow and have to be redone when the shape changes. So the shape is approved first, on a preview that takes seconds.

| Stage | Skill | Ends when |
| :-- | :-- | :-- |
| 1. Brief | this one | The assumptions are written |
| 2. Shape | `meshmind-shape` | **The user approved the shape** |
| 3. Finish | `meshmind-finish` | **The user approved the material** and the Quality Gate passed |
| 4. Unity, when it is the engine | `meshmind-unity` | The import list is checked or handed over |
| 5. Deliver | this one | The user has the files and the list of what was not checked |

Halfway through? Look at the files that exist: an approved `.sculta` or `.blend` starts at stage 3, a file that passed the gate at stage 4.

## 1. Brief

Call `meshmind:blender_status` and `meshmind:sculta_status`.

- **No `meshmind` tools?** Say that the MCP server is not connected and point to the installer or to "Ligar o servidor MCP" in `docs/installation.md` of the MeshMind repository. Do not replace it with a script of your own: the result would have no gate and no provenance.
- **No Blender?** The shape stage still works with Sculta alone. Say that finishing needs Blender 5.2 LTS.

Read `references/brief-defaults.md` and fill in every item with what the user said or with the default. Ask only what would change the shape, in one message, at most 3 questions, each with a suggested answer. Then state the assumptions in 2 or 3 lines and start. The format is settled here, because stage 3 already exports: for Unity, the table at the top of `meshmind-unity` decides.

## 2 and 3. The two stops

The approvals belong to this conversation: a subagent cannot ask the user in the middle of its work.

- **Shape:** picture, measures and assumptions shown; wait for the answer.
- **Material:** `lit` contact sheet shown before exporting; wait for the answer.

When the user said to go straight to the end, or nobody is there to answer, do not stop: do one shape round by yourself and say so in the delivery.

After the shape is approved, the `asset-finisher` subagent, if there is one, can do stage 3 while you keep the conversation. Give it the approved file, the name, the category, the texture size, the format and the output folder. It stops before the material approval unless you tell it that the user wants no stops. For several assets, approve all the shapes first, then use one call per asset.

## 5. Deliver

Before showing it as ready, have someone who did not make it look at it: the `asset-reviewer` subagent, if there is one, with only the pictures and the brief. Without subagents, look again yourself and say that nobody else did.

Then give the user: the contact sheet, the files, and a short table with dimensions, triangles per LOD, materials, texture size and the gate result. Name what was **not** checked (`metrics.checks_not_run`) and that nobody has opened it in the engine yet. A `.glb` opens in Blender with File > Import, not with File > Open.
