# From a picture to a mesh

For what is hard to describe in measures: rocks, statues, creatures, plants, or an object in a picture that has to be copied. A chair or a door comes out better in Sculta: straight, editable and with separate parts.

## Before

1. `meshmind:neural_list_backends`. Use one with `available: true`. None? Say that a generator has to be installed, point to `docs/neural.md` of the MeshMind repository, and do not promise a date or a result.
2. **Whose picture is it?** The license goes in `image_license_id`: `own-work` when the user made it, the license when it came from a site, nothing when nobody knows. Without it the asset is recorded as not cleared for commercial use, until the user says it: `source_licenses` in `asset_export`.
3. **Cut out the background.** The official Pixal3D and TRELLIS.2, and TripoSR, remove it with a model that is not for commercial use, so MeshMind refuses a picture without transparency for them. With `rembg` installed it cuts by itself. Without it, ask the user for a PNG with a transparent background.
4. The whole object has to be in the picture, from the front and a little above, with soft light. What the picture does not show is invented.

The official Pixal3D and TRELLIS.2 also write the GLB with a library that is not for commercial use (`nvdiffrast`), and are refused for it. `commercial_safe_as_configured` in `neural_list_backends` tells which one is installed. The answer is not to accept the license: point the user to the versions without it, in `docs/neural.md` of the MeshMind repository.

`accept_restricted_license` is for the user to decide, after reading what it means: the asset cannot be sold. Never pass it to get past an error.

## Generate

`meshmind:neural_generate_asset` with `image_path`, `output_path`, `backend_id`, `image_license_id`, `seed`, `name` and `blend_out`. It takes minutes, and the first run also downloads gigabytes.

Preview with `meshmind:render_preview_views` in `clay` and in `lit`. The front of the object looks to -Y, which is `angles_deg: [270]`. Look at the back and the underside: that is where it goes wrong. A bad shape is not fixed by finishing: try another `seed`, or a better picture. Three attempts, and then show the best one and say what is wrong.

**One model at a time.** Two AI models together fill the memory of the video card and can freeze the computer.

- Before generating, look at `meshmind:gpu_status`. Another agent, another conversation or the user may already have a model open.
- Taken? `meshmind:neural_generate_asset` waits for the other to end. If it answers `state: waiting`, nothing was started: call again with the same arguments, as many times as needed.
- The other one is a program of the user, such as Ollama or ComfyUI, and it is idle? Ask the user to close it. Never close it yourself.
- Never start a generator by another way to skip the wait. A tool without a MeshMind command goes after the `run_prefix` of `meshmind:gpu_status`, which waits too. That includes `rembg`.

To compare attempts, `meshmind:neural_perceptual_check` between the picture and the render of the same view. Higher `silhouette_iou` is closer. It does not say that the result is good.

The mesh has hundreds of thousands of triangles and light painted into the color. It is a shape to approve, never a delivery.

## A sheet with several props

`meshmind:neural_slice_prop_sheet` with `rows`, `cols` and `names`, one per prop. It skips empty cells and warns when a prop touches the edge, which usually means the wrong grid. Open one or two of the pictures before generating. Then generate each cell: every prop is an asset of its own, with its folder and sheet.
