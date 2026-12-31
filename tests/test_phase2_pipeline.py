"""Pixel Match and delighting on a real Blender, looking at the pixels that come out."""

from __future__ import annotations

import struct
import sys
import unittest
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_pipeline import HAS_BLENDER, PipelineCase, read_png  # noqa: E402

RED, GREEN, BLUE, GRAY = (220, 30, 30), (30, 200, 40), (30, 40, 220), (128, 128, 128)


def write_png(path: Path, width: int, height: int, color) -> str:
    """RGBA PNG from a function (x, y) -> color, with y = 0 at the top."""
    rows = b"".join(
        b"\0" + b"".join(bytes((*c, 255) if len(c) == 3 else c) for c in (color(x, y) for x in range(width)))
        for y in range(height)
    )
    chunks = [(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)), (b"IDAT", zlib.compress(rows)), (b"IEND", b"")]
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + b"".join(
        struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d)) for k, d in chunks))
    return str(path)


def near(pixel, color, tolerance: int = 40) -> bool:
    return all(abs(a - b) < tolerance for a, b in zip(pixel, color))


def count(pixels, color, tolerance: int = 40) -> int:
    return sum(near(p, color, tolerance) for p in pixels)


@unittest.skipUnless(HAS_BLENDER, "Blender not found")
class TestPixelMatch(PipelineCase):
    def match(self, reference: str, name: str = "SM_X", **args) -> tuple[dict, list]:
        out = str(self.dir / "T_match.png")
        result = self.call("neural_pixel_match", object_name=name, reference_image=reference, output_path=out,
                           **{"resolution": 128, "blend_strength": 1.0, "license_id": "CC0-1.0", **args})
        return result, read_png(out)[1]

    def test_flat_color_of_the_material_stays_on_the_other_sides(self) -> None:
        self.box("SM_X", [1, 1, 1], [0, 0, 0])
        self.call("material_assign_pbr", object_name="SM_X", base_color=[0.2, 0.2, 0.2])
        self.call("uv_unwrap_and_pack", texture_resolution=128, gutter_px=4)
        _, pixels = self.match(write_png(self.dir / "r.png", 32, 32, lambda x, y: RED))
        # Linear 0.2 is 124 in the sRGB of a PNG. Copying the number gives 51.
        self.assertGreater(count(pixels, (124, 124, 124), 6), 1000)

    def test_old_texture_follows_the_new_layout(self) -> None:
        self.box("SM_X", [1, 1, 1], [0, 0, 0])
        colors = [(200, 60, 60), (60, 200, 60), (60, 60, 200), (200, 200, 60), (60, 200, 200), (200, 60, 200)]
        atlas = write_png(self.dir / "atlas.png", 60, 10, lambda x, y: colors[x // 10])
        # Each face has one color of the atlas, as in the mesh of a generator.
        self.python(
            "o = bpy.data.objects['SM_X']; m = bpy.data.materials.new('M_X'); o.data.materials.append(m)\n"
            f"t = m.node_tree.nodes.new('ShaderNodeTexImage'); t.image = bpy.data.images.load({atlas!r}); t.image.pack()\n"
            "m.node_tree.links.new(t.outputs['Color'], m.node_tree.nodes['Principled BSDF'].inputs['Base Color'])\n"
            "uv = o.data.uv_layers.active or o.data.uv_layers.new(name='UVMap')\n"
            "for p in o.data.polygons:\n"
            "    for i, l in enumerate(p.loop_indices): uv.uv[l].vector = ((p.index + (.2, .8, .8, .2)[i]) / 6, (.2, .2, .8, .8)[i])"
        )
        self.call("uv_unwrap_and_pack", texture_resolution=128, gutter_px=4)
        self.match(write_png(self.dir / "r.png", 32, 32, lambda x, y: (250, 250, 250)))
        self.python(
            f"img = bpy.data.images.load({str(self.dir / 'T_match.png')!r}); px = list(img.pixels); o = bpy.data.objects['SM_X']\n"
            f"colors = {colors!r}; uv = o.data.uv_layers['UVMap']\n"
            "for p in o.data.polygons:\n"
            "    if p.normal.y < -0.5: continue\n"
            "    c = sum((uv.uv[l].vector for l in p.loop_indices), uv.uv[0].vector * 0) / 4\n"
            "    i = (int(c.y * 128) * 128 + int(c.x * 128)) * 4\n"
            "    got = [round(v * 255) for v in px[i:i + 3]]\n"
            "    assert all(abs(a - b) < 12 for a, b in zip(got, colors[p.index])), (p.index, got, colors[p.index])"
        )

    def test_flat_face_takes_the_picture_up_to_the_corners(self) -> None:
        self.box("SM_X", [1, 1, 1], [0, 0, 0])
        self.call("uv_unwrap_and_pack", texture_resolution=128, gutter_px=4)
        result, pixels = self.match(write_png(self.dir / "r.png", 32, 32, lambda x, y: RED))
        self.assertGreater(count(pixels, RED, 8), result["matched_texels"] * 0.98)

    def test_plain_background_is_not_painted_on_the_object(self) -> None:
        self.box("SM_X", [1, 1, 1], [0, 0, 0])
        self.call("uv_unwrap_and_pack", texture_resolution=128, gutter_px=4)
        picture = lambda x, y: RED if 16 <= x < 48 and 16 <= y < 48 else (250, 250, 250)  # noqa: E731
        result, pixels = self.match(write_png(self.dir / "r.png", 64, 64, picture))
        self.assertEqual(count(pixels, (250, 250, 250), 10), 0)
        self.assertGreater(count(pixels, RED, 10), result["matched_texels"] * 0.9)

    def test_picture_of_another_view_is_reported(self) -> None:
        self.box("SM_X", [2, 1, 1], [0, 0, 0])
        self.call("uv_unwrap_and_pack", texture_resolution=128, gutter_px=4)
        clear = (0, 0, 0, 0)
        tall = write_png(self.dir / "r.png", 40, 60, lambda x, y: RED if 10 <= x < 30 else clear)
        self.assertIn("proportion", " ".join(self.match(tall)[0]["warnings"]))
        wide = write_png(self.dir / "w.png", 60, 60, lambda x, y: RED if 20 <= y < 50 else clear)
        self.assertEqual(self.match(wide)[0]["warnings"], [])

    def test_picture_is_not_mirrored_nor_upside_down(self) -> None:
        self.box("SM_X", [1, 1, 1], [0, 0, 0])
        self.call("uv_unwrap_and_pack", texture_resolution=128, gutter_px=4)
        corner = write_png(self.dir / "r.png", 32, 32, lambda x, y: RED if x < 16 and y < 16 else BLUE)
        for view, axis, sign in (("front", "x", 1), ("back", "x", -1), ("right", "y", 1), ("left", "y", -1)):
            with self.subTest(view):
                self.match(corner, view=view)
                self.python(
                    f"img = bpy.data.images.load({str(self.dir / 'T_match.png')!r}); px = list(img.pixels)\n"
                    "o = bpy.data.objects['SM_X']; me = o.data; uv = me.uv_layers['UVMap']\n"
                    f"d = {dict(front=(0, -1), back=(0, 1), right=(1, 0), left=(-1, 0))[view]!r}\n"
                    "p = next(p for p in me.polygons if p.normal.x * d[0] + p.normal.y * d[1] > .5)\n"
                    "l = {i: me.vertices[me.loops[i].vertex_index].co for i in p.loop_indices}\n"
                    "mid = sum((uv.uv[i].vector for i in l), uv.uv[0].vector * 0) / 4\n"
                    "for i, co in l.items():\n"
                    "    c = uv.uv[i].vector.lerp(mid, .3); k = (int(c.y * 128) * 128 + int(c.x * 128)) * 4\n"
                    f"    want = co.z > 0 and co.{axis} * {sign} < 0\n"
                    "    assert (px[k] > px[k + 2]) == want, (tuple(co), px[k:k + 3])"
                )

    def test_only_this_object_changes_and_both_materials_keep_their_metal(self) -> None:
        for name, x in (("SM_X", 0), ("SM_Y", 5)):
            self.box(name, [1, 1, 1], [x, 0, 0])
            self.call("material_assign_pbr", object_name=name, material_name="M_Shared", base_color=[0, 0, 1], metallic=1.0)
        self.python(
            "o = bpy.data.objects['SM_X']; m = bpy.data.materials.new('M_Second'); o.data.materials.append(m)\n"
            "m.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0, 1, 0, 1)\n"
            "for p in o.data.polygons: p.material_index = int(p.normal.x > .5)"
        )
        self.call("uv_unwrap_and_pack", texture_resolution=128, gutter_px=4)
        _, pixels = self.match(write_png(self.dir / "r.png", 32, 32, lambda x, y: RED))
        self.assertGreater(count(pixels, (0, 255, 0), 8), 200)
        self.assertGreater(count(pixels, (0, 0, 255), 8), 200)
        baked = self.call("bake_pbr_maps", low_object="SM_X", output_dir=str(self.dir), resolution=128, samples=1)
        base, orm = (read_png(baked["baked_maps"][k])[1] for k in ("base_color", "orm"))
        self.assertGreater(count(base, (0, 255, 0), 12), 200)
        self.assertGreater(sum(o[2] > 200 for p, o in zip(base, orm) if near(p, (0, 0, 255), 12)), 200)
        other = self.call("bake_pbr_maps", low_object="SM_Y", output_dir=str(self.dir / "y"), resolution=64, samples=1)
        self.assertEqual(count(read_png(other["baked_maps"]["base_color"])[1], RED), 0)

    def test_picture_without_a_license_is_not_cleared(self) -> None:
        self.box("SM_X", [1, 1, 1], [0, 0, 0])
        self.call("uv_unwrap_and_pack", texture_resolution=64, gutter_px=2)
        out = str(self.dir / "t.png")
        result = self.call("neural_pixel_match", object_name="SM_X", output_path=out, resolution=64,
                           reference_image=write_png(self.dir / "r.png", 8, 8, lambda x, y: RED))
        self.assertIn("license", " ".join(result["warnings"]))
        sources = self.call("asset_export", output_path=str(self.dir / "x.glb"))["sources"]
        self.assertEqual([s["license"] for s in sources if s["kind"] == "texture"], ["unknown"])

    def test_linked_copy_hidden_object_and_object_material(self) -> None:
        self.box("SM_X", [1, 1, 1], [0, 0, 0])
        self.python(
            "o = bpy.data.objects['SM_X']; c = o.copy(); c.name = 'SM_Copy'; c.location.x = 5; bpy.context.collection.objects.link(c)\n"
            "m = bpy.data.materials.new('M_Own'); o.data.materials.append(None); o.material_slots[0].link = 'OBJECT'; o.material_slots[0].material = m\n"
            "m.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0, 1, 0, 1)\n"
        )
        self.call("uv_unwrap_and_pack", object_names=["SM_X"], texture_resolution=128, gutter_px=4)
        self.python("o = bpy.data.objects['SM_X']; o.hide_render = True; o.hide_set(True)")
        result, pixels = self.match(write_png(self.dir / "r.png", 32, 32, lambda x, y: RED))
        self.assertGreater(result["matched_texels"], 500)
        self.assertGreater(count(pixels, (0, 255, 0), 8), 1000)
        self.python(
            "x, c = bpy.data.objects['SM_X'], bpy.data.objects['SM_Copy']\n"
            "assert x.hide_render and x.data != c.data and not any(m and any(n.type == 'TEX_IMAGE' for n in m.node_tree.nodes) for m in c.data.materials)\n"
            "assert any(n.type == 'TEX_IMAGE' for n in x.data.materials[0].node_tree.nodes)"
        )

    def test_specks_around_the_subject_do_not_change_the_frame(self) -> None:
        self.box("SM_X", [1, 1, 1], [0, 0, 0])
        self.call("uv_unwrap_and_pack", texture_resolution=128, gutter_px=4)
        def picture(x: int, y: int) -> tuple:
            if (x, y) in ((0, 0), (63, 63)):
                return (0, 0, 0, 40)
            return RED if 20 <= x < 44 and 20 <= y < 44 else (0, 0, 0, 0)
        result, pixels = self.match(write_png(self.dir / "r.png", 64, 64, picture))
        self.assertEqual(result["warnings"], [])
        self.assertGreater(count(pixels, RED, 10), result["matched_texels"] * 0.9)

    def test_layout_outside_the_texture_is_explained(self) -> None:
        self.box("SM_X", [1, 1, 1], [0, 0, 0])
        self.call("uv_unwrap_and_pack", texture_resolution=64, gutter_px=2)
        self.python("for u in bpy.data.objects['SM_X'].data.uv_layers['UVMap'].uv: u.vector.x += 1")
        with self.assertRaisesRegex(RuntimeError, "outside 0-1"):
            self.match(write_png(self.dir / "r.png", 8, 8, lambda x, y: RED))

    def test_license_said_in_the_second_run_counts(self) -> None:
        self.box("SM_X", [1, 1, 1], [0, 0, 0])
        self.call("uv_unwrap_and_pack", texture_resolution=64, gutter_px=2)
        picture = write_png(self.dir / "r.png", 8, 8, lambda x, y: RED)
        self.match(picture, license_id=None, resolution=64)
        self.match(picture, license_id="own-work", resolution=64)
        out = self.call("asset_export", output_path=str(self.dir / "x.glb"))
        self.assertEqual([s["license"] for s in out["sources"]], ["own-work"])

    def test_part_uses_the_frame_of_the_whole_asset(self) -> None:
        self.box("SM_X", [1, 1, 1], [0, 0, 0.5])
        self.box("SM_Lid", [1, 1, 1], [0, 0, 1.5])
        self.call("uv_unwrap_and_pack", texture_resolution=128, gutter_px=4)
        clear = (0, 0, 0, 0)
        picture = write_png(self.dir / "r.png", 60, 40, lambda x, y: clear if not 20 <= x < 40 else GREEN if y < 20 else RED)
        _, pixels = self.match(picture, name="SM_X", frame_objects=["SM_X", "SM_Lid"])
        self.assertGreater(count(pixels, RED), 500)
        self.assertEqual(count(pixels, GREEN), 0)


@unittest.skipUnless(HAS_BLENDER, "Blender not found")
class TestDelight(PipelineCase):
    def test_tones_keep_their_order(self) -> None:
        self.box("SM_X", [1, 1, 0.3], [0, 0, 0])
        ramp = write_png(self.dir / "ramp.png", 256, 4, lambda x, y: (x, x, x))
        self.call("material_from_textures", object_name="SM_X", textures={"base_color": ramp}, tile_size_m=1.0, license_id="own-work")
        self.call("uv_unwrap_and_pack", texture_resolution=256, gutter_px=4)
        args = dict(low_object="SM_X", resolution=256, samples=1, link_textures=False)
        before = self.call("bake_pbr_maps", output_dir=str(self.dir / "a"), **args)["baked_maps"]["base_color"]
        after = self.call("bake_pbr_maps", output_dir=str(self.dir / "b"), delight_albedo=True, delight_strength=1.0, **args)["baked_maps"]["base_color"]
        tone: dict[int, list[int]] = {}
        for a, b in zip(read_png(before)[1], read_png(after)[1]):
            if a[0] > 8:
                tone.setdefault(a[0], []).append(b[0])
        self.assertGreater(len(tone), 100, "the ramp did not reach the bake")
        average = [sum(v) / len(v) for _, v in sorted(tone.items()) if len(v) > 20]
        drops = [round(a - b, 1) for a, b in zip(average, average[1:]) if a - b > 3]
        self.assertEqual(drops, [], "a brighter tone came out darker than its neighbor")
        jumps = [round(b - a, 1) for a, b in zip(average, average[1:]) if b - a > 12]
        self.assertEqual(jumps, [], "a band between two neighbor tones")

    def test_dark_colors_stay_dark(self) -> None:
        self.box("SM_X", [1, 1, 0.3], [0, 0, 0])
        stripes = write_png(self.dir / "s.png", 64, 64, lambda x, y: (0, 0, 60) if x % 32 < 2 else (140, 140, 140))
        self.call("material_from_textures", object_name="SM_X", textures={"base_color": stripes}, tile_size_m=1.0, license_id="own-work")
        self.call("uv_unwrap_and_pack", texture_resolution=256, gutter_px=4)
        baked = self.call("bake_pbr_maps", low_object="SM_X", output_dir=str(self.dir), resolution=256, samples=1, delight_albedo=True)
        pixels = read_png(baked["baked_maps"]["base_color"])[1]
        self.assertLess(max(p[2] for p in pixels if p[0] < 20), 130)


@unittest.skipUnless(HAS_BLENDER, "Blender not found")
class TestPreviewAndUnwrap(PipelineCase):
    def test_wide_preview_does_not_cut_the_object(self) -> None:
        self.box("SM_X", [1, 1, 1], [0, 0, 0])
        views = self.call("render_preview_views", output_dir=str(self.dir / "p"), resolution=[96, 48], angles_deg=[45], samples=1)
        width, pixels = read_png(views["images"][0])
        border = pixels[:width] + pixels[-width:]
        self.assertGreater(count(border, border[0], 20), len(border) * 0.98)
        self.assertGreater(len(pixels) - count(pixels, border[0], 20), 200)

    def test_picture_that_is_not_square_does_not_crush_the_layout(self) -> None:
        self.box("SM_X", [1, 1, 1], [0, 0, 0])
        wide = write_png(self.dir / "w.png", 256, 4, lambda x, y: RED)
        self.call("material_from_textures", object_name="SM_X", textures={"base_color": wide}, license_id="own-work")
        self.call("uv_unwrap_and_pack", texture_resolution=256, gutter_px=4)
        self.assertGreater(self.objects()["SM_X"]["uv_area"], 0.5)


if __name__ == "__main__":
    unittest.main()
