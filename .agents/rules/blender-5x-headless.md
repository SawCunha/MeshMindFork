---
description: Regras e armadilhas obrigatórias para o worker headless do Blender 5.2 LTS.
trigger: glob
globs: "src/meshmind/blender_worker/**, src/meshmind/blender_bridge.py, tests/**"
---

# Blender 5.x Headless (`blender_worker`)

1. **Invocação determinística e segura:** sempre executar com `--background --factory-startup --disable-autoexec --python-exit-code 1` (use `--enable-autoexec` apenas para `.blend` internos confiáveis).
2. **APIs e performance:** preferir `bpy.data` (`foreach_get`/`foreach_set`) e `bmesh` sempre dentro de `try / finally: bm.free()`. Não depender de `active_object`/seleção global quando houver lookup por nome.
3. **Headless inseguro (não usar):** `undo`/`redo` são desabilitados e operadores de *Sculpt*/*Paint* (`sculpt.face_sets_init`, `paint.mask_flood_fill`, `sculpt.mesh_filter`, etc.) causam crash em `--background`.
4. **Mudanças Blender 4.x → 5.x:**
   - Usar **Bone Collections** (`armature.collections`), nunca `bone_groups`/layers legados.
   - Usar nomes **Principled BSDF v2** (`Subsurface Weight`, `Coat Weight`, `Sheen Weight`, `Transmission Weight`).
   - ID do EEVEE é `BLENDER_EEVEE` (exige GPU; em Linux headless usa EGL/Vulkan). Sem GPU, manter fallback `CYCLES` CPU.
   - Não usar `mesh.use_auto_smooth`, `calc_normals_split()` nem `mat.use_nodes = True` legado.
5. **Export glTF & Bake Cycles:**
   - `bpy.ops.object.bake` exige `CYCLES`, nó `ShaderNodeTexImage` ativo/selecionado, `margin_type = "ADJACENT_FACES"` (com fallback seguro) e salvamento explícito em disco.
   - Não aplicar modificadores (`export_apply` no glTF, `use_mesh_modifiers` no FBX) quando o objeto possuir **Shape Keys**: elas somem sem aviso.
   - Nunca usar o passe `DIFFUSE` como base color: metal não tem parte difusa e sai preto. Assar cada entrada do Principled por `EMIT`.
6. **Segurança MCP:** `blender_exec_python` permanece **desabilitado por padrão (*opt-in*)**.
