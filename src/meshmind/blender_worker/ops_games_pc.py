"""Headless Blender 5.2 LTS operations for the MeshMind `games_pc` pipeline.

Notes for Blender 5.2 LTS compatibility:
- Uses `bpy.data` and `bmesh` (always inside `try / finally: bm.free()`).
- Never calls sculpt/paint operators or undo/redo (unsafe in `--background`).
- Never uses deprecated 4.x APIs (`use_auto_smooth`, `calc_normals_split`, `mat.use_nodes`).
- Avoids relying on global `active_object` where explicit object lookup is possible.
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any

import bmesh  # type: ignore[import-not-found]
import bpy  # type: ignore[import-not-found]
from mathutils import Vector  # type: ignore[import-not-found]


def _get_object(name: str) -> Any:
    obj = bpy.data.objects.get(name)
    if obj is None:
        raise ValueError(f"Object '{name}' not found in Blender scene.")
    return obj


def _get_mesh_objects(names: list[str] | None = None) -> list[Any]:
    if names:
        return [_get_object(n) for n in names]
    return [obj for obj in bpy.data.objects if obj.type == "MESH"]


def _mesh_geometry_hash(obj: Any) -> str:
    """Stable hash of vertex positions and polygon indices for pre/post material checks."""
    mesh = obj.data
    digest = hashlib.sha256()
    for v in mesh.vertices:
        digest.update(f"{v.co.x:.5f},{v.co.y:.5f},{v.co.z:.5f};".encode("ascii"))
    for p in mesh.polygons:
        idx = ",".join(str(i) for i in p.vertices)
        digest.update(f"[{idx}]".encode("ascii"))
    return digest.hexdigest()


def _world_bbox(obj: Any) -> tuple[Vector, Vector]:
    corners = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    xs = [c.x for c in corners]
    ys = [c.y for c in corners]
    zs = [c.z for c in corners]
    return Vector((min(xs), min(ys), min(zs))), Vector((max(xs), max(ys), max(zs)))


def _ensure_single_selection(obj: Any) -> None:
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def _set_color_space(image: Any, color_space: str) -> None:
    try:
        image.colorspace_settings.name = color_space
    except (TypeError, ValueError, RuntimeError):
        image.colorspace_settings.name = "Non-Color" if color_space != "sRGB" else "sRGB"


def _pack_orm_images(
    ao_path: Path | None,
    rough_path: Path | None,
    metal_path: Path | None,
    output_path: Path,
    resolution: int,
) -> Path:
    """Pack AO (R), Roughness (G), and Metallic (B) into a single Non-Color PNG."""
    out_img = bpy.data.images.new(
        name=output_path.stem,
        width=resolution,
        height=resolution,
        alpha=False,
        float_buffer=False,
    )
    _set_color_space(out_img, "Non-Color")

    pixel_count = resolution * resolution
    r_vals = [1.0] * pixel_count
    g_vals = [0.5] * pixel_count
    b_vals = [0.0] * pixel_count

    def _load_channel(path: Path | None, default: float) -> list[float]:
        if path is None or not path.is_file():
            return [default] * pixel_count
        img = bpy.data.images.load(str(path), check_existing=True)
        try:
            buf = [0.0] * (img.size[0] * img.size[1] * 4)
            img.pixels.foreach_get(buf)
            return buf[0::4][:pixel_count]
        finally:
            bpy.data.images.remove(img)

    if ao_path:
        r_vals = _load_channel(ao_path, 1.0)
    if rough_path:
        g_vals = _load_channel(rough_path, 0.5)
    if metal_path:
        b_vals = _load_channel(metal_path, 0.0)

    packed = [1.0] * (pixel_count * 4)
    packed[0::4] = r_vals
    packed[1::4] = g_vals
    packed[2::4] = b_vals
    out_img.pixels.foreach_set(packed)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    out_img.filepath_raw = str(output_path)
    out_img.file_format = "PNG"
    out_img.save()
    bpy.data.images.remove(out_img)
    return output_path


def _load_or_reset_blend(blend_path: str | None) -> None:
    if blend_path and Path(blend_path).is_file():
        bpy.ops.wm.open_mainfile(filepath=str(blend_path))
    else:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene = bpy.context.scene
        scene.unit_settings.system = "METRIC"
        scene.unit_settings.scale_length = 1.0


def _save_blend(blend_path: str | None) -> None:
    if blend_path:
        target = Path(blend_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(target))


def op_scene_reset(params: dict[str, Any]) -> dict[str, Any]:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = float(params.get("scale_length", 1.0))
    _save_blend(params.get("blend_out"))
    return {"objects": len(bpy.data.objects), "unit_system": scene.unit_settings.system}


def op_scene_inspect(params: dict[str, Any]) -> dict[str, Any]:
    _load_or_reset_blend(params.get("blend_in"))
    items = []
    for obj in bpy.data.objects:
        entry: dict[str, Any] = {
            "name": obj.name,
            "type": obj.type,
            "location": [round(float(x), 5) for x in obj.location],
            "rotation_euler": [round(float(x), 5) for x in obj.rotation_euler],
            "scale": [round(float(x), 5) for x in obj.scale],
            "materials": [m.name for m in obj.data.materials if m] if obj.type == "MESH" else [],
        }
        if obj.type == "MESH":
            mesh = obj.data
            bm = bmesh.new()
            try:
                bm.from_mesh(mesh)
                ngons = sum(1 for f in bm.faces if len(f.verts) > 4)
                tris = sum(len(f.verts) - 2 for f in bm.faces if len(f.verts) >= 3)
                non_manifold = sum(1 for e in bm.edges if not e.is_manifold)
                zero_area = sum(1 for f in bm.faces if f.calc_area() <= 1e-8)
            finally:
                bm.free()
            bmin, bmax = _world_bbox(obj)
            entry.update(
                {
                    "vertices": len(mesh.vertices),
                    "polygons": len(mesh.polygons),
                    "triangles": tris,
                    "ngons": ngons,
                    "non_manifold_edges": non_manifold,
                    "zero_area_faces": zero_area,
                    "uv_maps": [uv.name for uv in mesh.uv_layers],
                    "bbox_min": [round(float(v), 5) for v in bmin],
                    "bbox_max": [round(float(v), 5) for v in bmax],
                    "geometry_hash": _mesh_geometry_hash(obj),
                }
            )
        items.append(entry)
    return {
        "blender_version": bpy.app.version_string,
        "object_count": len(items),
        "objects": items,
    }


def op_scene_import_mesh(params: dict[str, Any]) -> dict[str, Any]:
    _load_or_reset_blend(params.get("blend_in"))
    src = Path(params["path"])
    if not src.is_file():
        raise FileNotFoundError(f"Mesh file not found: {src}")
    suffix = src.suffix.lower()
    before = set(bpy.data.objects.keys())
    if suffix in {".glb", ".gltf"}:
        bpy.ops.import_scene.gltf(filepath=str(src))
    elif suffix == ".obj":
        bpy.ops.wm.obj_import(filepath=str(src))
    elif suffix == ".fbx":
        bpy.ops.import_scene.fbx(filepath=str(src))
    elif suffix == ".stl":
        bpy.ops.wm.stl_import(filepath=str(src))
    else:
        raise ValueError(f"Unsupported mesh format for import: {suffix}")
    imported = sorted(set(bpy.data.objects.keys()) - before)
    if params.get("normalize_on_import", False):
        pivot = str(params.get("pivot", "bottom_center")).lower()
        for obj_name in imported:
            obj = bpy.data.objects.get(obj_name)
            if obj is None or obj.type != "MESH":
                continue
            _ensure_single_selection(obj)
            bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
            if pivot == "bottom_center":
                bmin, bmax = _world_bbox(obj)
                cx = (bmin.x + bmax.x) * 0.5
                cy = (bmin.y + bmax.y) * 0.5
                offset = Vector((cx, cy, bmin.z))
                mesh = obj.data
                for v in mesh.vertices:
                    v.co -= obj.matrix_world.inverted().to_3x3() @ offset
                obj.location = Vector((0.0, 0.0, 0.0))
                mesh.update()
    _save_blend(params.get("blend_out"))
    return {"imported_objects": imported}


def op_mesh_create_primitive(params: dict[str, Any]) -> dict[str, Any]:
    _load_or_reset_blend(params.get("blend_in"))
    kind = str(params.get("primitive", "cube")).lower()
    name = str(params.get("name", f"SM_{kind.capitalize()}"))
    size = float(params.get("size", 1.0))
    location = tuple(float(x) for x in params.get("location", (0.0, 0.0, 0.0)))

    if kind == "cube":
        bpy.ops.mesh.primitive_cube_add(size=size, location=location)
    elif kind == "cylinder":
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=int(params.get("segments", 24)),
            radius=size * 0.5,
            depth=float(params.get("depth", size)),
            location=location,
        )
    elif kind == "sphere":
        bpy.ops.mesh.primitive_uv_sphere_add(
            segments=int(params.get("segments", 24)),
            ring_count=int(params.get("rings", 16)),
            radius=size * 0.5,
            location=location,
        )
    elif kind == "cone":
        bpy.ops.mesh.primitive_cone_add(
            vertices=int(params.get("segments", 24)),
            radius1=size * 0.5,
            depth=float(params.get("depth", size)),
            location=location,
        )
    elif kind == "plane":
        bpy.ops.mesh.primitive_plane_add(size=size, location=location)
    else:
        raise ValueError(f"Unsupported primitive: {kind}")

    obj = bpy.context.active_object
    obj.name = name
    obj.data.name = f"{name}_Mesh"
    _save_blend(params.get("blend_out"))
    return {"object_name": obj.name, "primitive": kind, "geometry_hash": _mesh_geometry_hash(obj)}


def op_mesh_apply_modifier(params: dict[str, Any]) -> dict[str, Any]:
    _load_or_reset_blend(params.get("blend_in"))
    obj = _get_object(params["object_name"])
    mod_type = str(params["modifier_type"]).upper()
    mod_name = str(params.get("name", mod_type.title()))
    mod = obj.modifiers.new(name=mod_name, type=mod_type)
    for key, value in params.get("settings", {}).items():
        if hasattr(mod, key):
            setattr(mod, key, value)
    if params.get("apply", True):
        _ensure_single_selection(obj)
        bpy.ops.object.modifier_apply(modifier=mod.name)
    _save_blend(params.get("blend_out"))
    return {"object_name": obj.name, "modifier_type": mod_type, "applied": bool(params.get("apply", True))}


def op_material_assign_pbr(params: dict[str, Any]) -> dict[str, Any]:
    _load_or_reset_blend(params.get("blend_in"))
    obj = _get_object(params["object_name"])
    mat_name = str(params.get("material_name", f"M_{obj.name.removeprefix('SM_')}"))
    mat = bpy.data.materials.get(mat_name) or bpy.data.materials.new(name=mat_name)
    if not mat.node_tree:
        # Blender 5.x creates node trees automatically on new materials; guard for older builds.
        mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    output = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
    if output is None:
        output = nt.nodes.new("ShaderNodeOutputMaterial")
    if not output.inputs["Surface"].is_linked:
        nt.links.new(bsdf.outputs["BSDF"], output.inputs["Surface"])

    if "base_color" in params:
        rgba = list(params["base_color"])
        if len(rgba) == 3:
            rgba.append(1.0)
        bsdf.inputs["Base Color"].default_value = rgba
    if "metallic" in params:
        bsdf.inputs["Metallic"].default_value = float(params["metallic"])
    if "roughness" in params:
        bsdf.inputs["Roughness"].default_value = float(params["roughness"])

    if obj.data.materials:
        obj.data.materials[0] = mat
    else:
        obj.data.materials.append(mat)

    _save_blend(params.get("blend_out"))
    return {"object_name": obj.name, "material_name": mat.name, "geometry_hash": _mesh_geometry_hash(obj)}


def op_asset_normalize_transforms(params: dict[str, Any]) -> dict[str, Any]:
    _load_or_reset_blend(params.get("blend_in"))
    objects = _get_mesh_objects(params.get("object_names"))
    pivot = str(params.get("pivot", "bottom_center")).lower()
    results = []
    for obj in objects:
        _ensure_single_selection(obj)
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
        if pivot == "bottom_center":
            bmin, bmax = _world_bbox(obj)
            cx = (bmin.x + bmax.x) * 0.5
            cy = (bmin.y + bmax.y) * 0.5
            offset = Vector((cx, cy, bmin.z))
            mesh = obj.data
            for v in mesh.vertices:
                v.co -= obj.matrix_world.inverted().to_3x3() @ offset
            obj.location = Vector((0.0, 0.0, 0.0))
            mesh.update()
        results.append(obj.name)
    _save_blend(params.get("blend_out"))
    return {"normalized_objects": results, "pivot": pivot}


def op_mesh_repair(params: dict[str, Any]) -> dict[str, Any]:
    _load_or_reset_blend(params.get("blend_in"))
    objects = _get_mesh_objects(params.get("object_names"))
    merge_distance = float(params.get("merge_distance", 1e-4))
    triangulate = bool(params.get("triangulate", False))
    fill_holes_sides = int(params.get("fill_holes_sides", 0))
    summary = []
    for obj in objects:
        bm = bmesh.new()
        try:
            bm.from_mesh(obj.data)
            bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=merge_distance)
            bmesh.ops.dissolve_degenerate(bm, dist=1e-6, edges=bm.edges[:])
            if fill_holes_sides > 0:
                bmesh.ops.holes_fill(bm, edges=[e for e in bm.edges if e.is_boundary], sides=fill_holes_sides)
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
            if triangulate:
                bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])
            bm.to_mesh(obj.data)
            obj.data.update()
            summary.append(
                {
                    "object_name": obj.name,
                    "vertices": len(obj.data.vertices),
                    "polygons": len(obj.data.polygons),
                }
            )
        finally:
            bm.free()
    _save_blend(params.get("blend_out"))
    return {"repaired": summary}


def op_mesh_retopo(params: dict[str, Any]) -> dict[str, Any]:
    _load_or_reset_blend(params.get("blend_in"))
    obj = _get_object(params["object_name"])
    target_tris = int(params.get("target_tris", 2000))
    strategy = str(params.get("strategy", "decimate")).lower()
    if strategy == "decimate":
        current_tris = sum(max(0, len(p.vertices) - 2) for p in obj.data.polygons)
        ratio = min(1.0, max(0.01, target_tris / max(1, current_tris)))
        mod = obj.modifiers.new(name="MeshMind_Decimate", type="DECIMATE")
        mod.ratio = ratio
        _ensure_single_selection(obj)
        bpy.ops.object.modifier_apply(modifier=mod.name)
    elif strategy == "voxel":
        mod = obj.modifiers.new(name="MeshMind_Voxel", type="REMESH")
        mod.mode = "VOXEL"
        mod.voxel_size = float(params.get("voxel_size", 0.05))
        _ensure_single_selection(obj)
        bpy.ops.object.modifier_apply(modifier=mod.name)
    else:
        raise ValueError(f"Unsupported retopo strategy: {strategy}")
    _save_blend(params.get("blend_out"))
    final_tris = sum(max(0, len(p.vertices) - 2) for p in obj.data.polygons)
    return {"object_name": obj.name, "strategy": strategy, "final_tris": final_tris}


def op_mesh_generate_lods(params: dict[str, Any]) -> dict[str, Any]:
    _load_or_reset_blend(params.get("blend_in"))
    obj = _get_object(params["object_name"])
    ratios = [float(r) for r in params.get("ratios", [1.0, 0.5, 0.25])]
    created = []
    for idx, ratio in enumerate(ratios):
        if idx == 0:
            created.append({"name": obj.name, "lod": 0, "ratio": 1.0})
            continue
        dup = obj.copy()
        dup.data = obj.data.copy()
        dup.name = f"{obj.name}_LOD{idx}"
        bpy.context.collection.objects.link(dup)
        mod = dup.modifiers.new(name=f"LOD{idx}_Decimate", type="DECIMATE")
        mod.ratio = max(0.05, min(1.0, ratio))
        _ensure_single_selection(dup)
        bpy.ops.object.modifier_apply(modifier=mod.name)
        created.append({"name": dup.name, "lod": idx, "ratio": ratio})
    _save_blend(params.get("blend_out"))
    return {"lods": created}


def op_uv_unwrap_and_pack(params: dict[str, Any]) -> dict[str, Any]:
    _load_or_reset_blend(params.get("blend_in"))
    objects = _get_mesh_objects(params.get("object_names"))
    resolution = int(params.get("texture_resolution", 2048))
    gutter_px = int(params.get("gutter_px", 16))
    island_margin = gutter_px / max(1, resolution)
    unwrapped = []
    for obj in objects:
        if not obj.data.uv_layers:
            obj.data.uv_layers.new(name="UVMap")
        _ensure_single_selection(obj)
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(angle_limit=math.radians(66.0), island_margin=island_margin)
        bpy.ops.uv.pack_islands(margin=island_margin)
        bpy.ops.object.mode_set(mode="OBJECT")
        unwrapped.append(obj.name)
    _save_blend(params.get("blend_out"))
    return {"unwrapped_objects": unwrapped, "island_margin": round(island_margin, 6)}


def op_bake_pbr_maps(params: dict[str, Any]) -> dict[str, Any]:
    """Bake PBR maps in Cycles and pack ORM (R=AO, G=Roughness, B=Metallic)."""
    _load_or_reset_blend(params.get("blend_in"))
    low_obj = _get_object(params["low_object"])
    high_obj = _get_object(params["high_object"]) if params.get("high_object") else None
    out_dir = Path(params["output_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    res = int(params.get("resolution", 1024))
    cage_extrusion = float(params.get("cage_extrusion", 0.05))
    samples = int(params.get("samples", 16))

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.render.bake.use_selected_to_active = high_obj is not None
    scene.render.bake.cage_extrusion = cage_extrusion
    scene.render.bake.margin = int(params.get("edge_padding_px", 8))
    if hasattr(scene.render.bake, "margin_type"):
        scene.render.bake.margin_type = str(params.get("margin_type", "ADJACENT_FACES"))

    if not low_obj.data.materials:
        mat = bpy.data.materials.new(name=f"M_{low_obj.name}")
        low_obj.data.materials.append(mat)
    mat = low_obj.data.materials[0]
    nt = mat.node_tree
    if next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None) is None:
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        out_node = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None) or nt.nodes.new(
            "ShaderNodeOutputMaterial"
        )
        nt.links.new(bsdf.outputs["BSDF"], out_node.inputs["Surface"])

    outputs: dict[str, str] = {}
    bake_specs = [
        ("base_color", "DIFFUSE", "sRGB", "_BC.png"),
        ("normal", "NORMAL", "Non-Color", "_N.png"),
        ("ao", "AO", "Non-Color", "_AO.png"),
        ("roughness", "ROUGHNESS", "Non-Color", "_R.png"),
    ]
    for key, bake_type, colorspace, suffix in bake_specs:
        img = bpy.data.images.new(name=f"{low_obj.name}{suffix}", width=res, height=res)
        _set_color_space(img, colorspace)
        tex_node = nt.nodes.new("ShaderNodeTexImage")
        tex_node.image = img
        for n in nt.nodes:
            n.select = False
        tex_node.select = True
        nt.nodes.active = tex_node
        bpy.ops.object.select_all(action="DESELECT")
        if high_obj:
            high_obj.select_set(True)
        low_obj.select_set(True)
        bpy.context.view_layer.objects.active = low_obj
        kwargs: dict[str, Any] = {"type": bake_type}
        if bake_type == "DIFFUSE":
            kwargs["pass_filter"] = {"COLOR"}
        result = bpy.ops.object.bake(**kwargs)
        if result != {"FINISHED"}:
            nt.nodes.remove(tex_node)
            bpy.data.images.remove(img)
            raise RuntimeError(f"Cycles bake '{bake_type}' did not finish: {result}")
        target = out_dir / f"T_{low_obj.name}{suffix}"
        img.filepath_raw = str(target)
        img.file_format = "PNG"
        img.save()
        outputs[key] = str(target)
        nt.nodes.remove(tex_node)
        bpy.data.images.remove(img)

    orm_path = out_dir / f"T_{low_obj.name}_ORM.png"
    _pack_orm_images(
        ao_path=Path(outputs["ao"]),
        rough_path=Path(outputs["roughness"]),
        metal_path=None,
        output_path=orm_path,
        resolution=res,
    )
    outputs["orm"] = str(orm_path)
    _save_blend(params.get("blend_out"))
    return {"baked_maps": outputs, "resolution": res}


def _build_preview_override_material(mode: str) -> Any | None:
    """Create a temporary material override for diagnostic preview modes."""
    if mode == "lit":
        return None
    mat = bpy.data.materials.new(name=f"MeshMind_Preview_{mode}")
    nt = mat.node_tree
    nt.nodes.clear()
    out_node = nt.nodes.new("ShaderNodeOutputMaterial")
    if mode == "clay":
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.inputs["Base Color"].default_value = (0.72, 0.72, 0.72, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.65
        nt.links.new(bsdf.outputs["BSDF"], out_node.inputs["Surface"])
    elif mode == "normals":
        geom = nt.nodes.new("ShaderNodeNewGeometry")
        vec_scale = nt.nodes.new("ShaderNodeVectorMath")
        vec_scale.operation = "SCALE"
        vec_scale.inputs["Scale"].default_value = 0.5
        vec_add = nt.nodes.new("ShaderNodeVectorMath")
        vec_add.operation = "ADD"
        vec_add.inputs[1].default_value = (0.5, 0.5, 0.5)
        emit = nt.nodes.new("ShaderNodeEmission")
        nt.links.new(geom.outputs["Normal"], vec_scale.inputs[0])
        nt.links.new(vec_scale.outputs["Vector"], vec_add.inputs[0])
        nt.links.new(vec_add.outputs["Vector"], emit.inputs["Color"])
        nt.links.new(emit.outputs["Emission"], out_node.inputs["Surface"])
    elif mode == "culling_magenta":
        geom = nt.nodes.new("ShaderNodeNewGeometry")
        front = nt.nodes.new("ShaderNodeBsdfPrincipled")
        front.inputs["Base Color"].default_value = (0.65, 0.68, 0.72, 1.0)
        front.inputs["Roughness"].default_value = 0.7
        back = nt.nodes.new("ShaderNodeEmission")
        back.inputs["Color"].default_value = (1.0, 0.0, 1.0, 1.0)
        back.inputs["Strength"].default_value = 1.5
        mix = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(geom.outputs["Backfacing"], mix.inputs["Fac"])
        nt.links.new(front.outputs["BSDF"], mix.inputs[1])
        nt.links.new(back.outputs["Emission"], mix.inputs[2])
        nt.links.new(mix.outputs["Shader"], out_node.inputs["Surface"])
    else:
        bpy.data.materials.remove(mat)
        raise ValueError(f"Unsupported preview mode: {mode}")
    return mat


def _scene_bounds(meshes: list[Any]) -> tuple[Vector, float]:
    if not meshes:
        return Vector((0.0, 0.0, 0.5)), 1.5
    mins = []
    maxs = []
    for obj in meshes:
        bmin, bmax = _world_bbox(obj)
        mins.append(bmin)
        maxs.append(bmax)
    gmin = Vector((min(v.x for v in mins), min(v.y for v in mins), min(v.z for v in mins)))
    gmax = Vector((max(v.x for v in maxs), max(v.y for v in maxs), max(v.z for v in maxs)))
    center = (gmin + gmax) * 0.5
    radius = max(0.25, (gmax - gmin).length * 0.5)
    return center, radius


def op_render_preview_views(params: dict[str, Any]) -> dict[str, Any]:
    _load_or_reset_blend(params.get("blend_in"))
    out_dir = Path(params["output_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    angles = [int(a) for a in params.get("angles_deg", [45, 135, 225, 315])]
    mode = str(params.get("mode", "lit")).lower()
    res_x, res_y = params.get("resolution", [512, 512])
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = int(params.get("samples", 16))
    scene.render.resolution_x = int(res_x)
    scene.render.resolution_y = int(res_y)
    scene.render.image_settings.file_format = "PNG"
    if hasattr(scene.view_settings, "view_transform"):
        scene.view_settings.view_transform = "Standard" if mode in {"normals", "culling_magenta"} else "AgX"

    meshes = _get_mesh_objects()
    target, radius = _scene_bounds(meshes)
    distance = float(params.get("distance", radius * 3.2))

    # Add a neutral studio key light if the scene has no lights.
    if not any(obj.type == "LIGHT" for obj in bpy.data.objects):
        light_data = bpy.data.lights.new(name="MeshMind_KeyLight", type="AREA")
        light_data.energy = max(50.0, radius * radius * 120.0)
        light_data.size = radius * 2.5
        light_obj = bpy.data.objects.new(name="MeshMind_KeyLight", object_data=light_data)
        light_obj.location = target + Vector((radius * 2.5, -radius * 2.2, radius * 3.0))
        direction = target - light_obj.location
        light_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        bpy.context.collection.objects.link(light_obj)

    if scene.world is None:
        scene.world = bpy.data.worlds.new("MeshMind_World")
    if scene.world.node_tree:
        bg = next((n for n in scene.world.node_tree.nodes if n.type == "BACKGROUND"), None)
        if bg:
            bg.inputs["Color"].default_value = (0.14, 0.15, 0.18, 1.0)
            bg.inputs["Strength"].default_value = 0.8

    override_mat = _build_preview_override_material(mode)
    if override_mat is not None:
        bpy.context.view_layer.material_override = override_mat

    cam_data = bpy.data.cameras.new(name="MeshMind_PreviewCam")
    cam_obj = bpy.data.objects.new(name="MeshMind_PreviewCam", object_data=cam_data)
    bpy.context.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    rendered = []
    try:
        for angle in angles:
            rad = math.radians(angle)
            cam_obj.location = target + Vector(
                (math.cos(rad) * distance, math.sin(rad) * distance, distance * 0.55)
            )
            direction = target - cam_obj.location
            cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
            out_path = out_dir / f"preview_{mode}_{angle:03d}.png"
            scene.render.filepath = str(out_path)
            bpy.ops.render.render(write_still=True)
            rendered.append(str(out_path))
    finally:
        if override_mat is not None:
            bpy.context.view_layer.material_override = None
            bpy.data.materials.remove(override_mat)
    return {"images": rendered, "angles_deg": angles, "mode": mode}


def op_asset_export(params: dict[str, Any]) -> dict[str, Any]:
    _load_or_reset_blend(params.get("blend_in"))
    out_path = Path(params["output_path"])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fmt = str(params.get("format", out_path.suffix.lstrip(".") or "glb")).lower()
    warnings: list[str] = []
    if fmt == "glb":
        apply_modifiers = bool(params.get("apply_modifiers", True))
        has_shape_keys = any(
            obj.type == "MESH" and obj.data.shape_keys and len(obj.data.shape_keys.key_blocks) > 0
            for obj in bpy.data.objects
        )
        if apply_modifiers and has_shape_keys:
            apply_modifiers = False
            warnings.append("Disabled export_apply because scene contains Shape Keys.")
        bpy.ops.export_scene.gltf(
            filepath=str(out_path),
            export_format="GLB",
            export_yup=bool(params.get("y_up", True)),
            export_apply=apply_modifiers,
        )
    elif fmt == "fbx":
        bpy.ops.export_scene.fbx(
            filepath=str(out_path),
            use_selection=False,
            apply_scale_options="FBX_SCALE_ALL",
            axis_forward="-Z",
            axis_up="Y",
        )
    else:
        raise ValueError(f"Unsupported export format: {fmt}")
    return {
        "exported_path": str(out_path),
        "format": fmt,
        "size_bytes": out_path.stat().st_size,
        "warnings": warnings,
    }


def op_blender_exec_python(params: dict[str, Any]) -> dict[str, Any]:
    """Opt-in fallback execution inside Blender worker (blocked unless explicitly enabled)."""
    _load_or_reset_blend(params.get("blend_in"))
    code = str(params["code"])
    namespace: dict[str, Any] = {"bpy": bpy, "bmesh": bmesh, "result": None}
    exec(code, namespace, namespace)  # noqa: S102 - explicitly gated opt-in fallback
    _save_blend(params.get("blend_out"))
    return {"result": json.loads(json.dumps(namespace.get("result"), default=str))}


OPERATIONS = {
    "scene_reset": op_scene_reset,
    "scene_inspect": op_scene_inspect,
    "scene_import_mesh": op_scene_import_mesh,
    "mesh_create_primitive": op_mesh_create_primitive,
    "mesh_apply_modifier": op_mesh_apply_modifier,
    "material_assign_pbr": op_material_assign_pbr,
    "asset_normalize_transforms": op_asset_normalize_transforms,
    "mesh_repair": op_mesh_repair,
    "mesh_retopo": op_mesh_retopo,
    "mesh_generate_lods": op_mesh_generate_lods,
    "uv_unwrap_and_pack": op_uv_unwrap_and_pack,
    "bake_pbr_maps": op_bake_pbr_maps,
    "render_preview_views": op_render_preview_views,
    "asset_export": op_asset_export,
    "blender_exec_python": op_blender_exec_python,
}
