---
name: rigging-qa-blender
description: Checklist de auditoria e boas práticas de game rig no Blender 5.x (DEF-/ORG-/MCH-/CTL_, Bone Collections, Slotted Actions, bone roll, pole angles IK, drivers e skin weights <= 4).
---

# Rigging QA no Blender 5.x (Games)

Use esta skill ao criar, inspecionar ou validar personagens, *armatures*, *skin weights* e animações no **MeshMind**.

## Dependências
- **Obrigatórias:** `blender` (5.2/5.3 LTS, worker *headless*).
- **Opcional (Fase 2):** `UniRig` (`MIT`, código e pesos) em subprocesso isolado (NVIDIA CUDA ≥ 8 GB VRAM) — nunca commitar pesos no repositório.

## Checklist de Auditoria (Clean-Room)

1. **Segurança e carregamento:**
   - Abrir `.blend` externos com `--disable-autoexec` (`-Y`) primeiro.
   - Auditar se há *registered text blocks* ou *drivers* com expressões Python completas (separar de *Simple Expressions*) antes de habilitar execução confiável.
2. **Hierarquia e APIs Blender 4.x/5.x:**
   - Usar **Bone Collections** (`armature.collections`), nunca `bone_groups`/layers legados.
   - Em animações Blender 4.4+/5.x, auditar **Slotted Actions** (uma Action pode ter múltiplos slots para rig, *shape keys* e materiais).
   - Separar papéis de ossos por prefixo: **`DEF-`** (deformação, exportado), **`ORG-`** (estrutural), **`MCH-`** (mecanismos internos), **`CTL_`** (controles).
   - Apenas ossos `DEF-` devem deformar a malha / carregar grupos de vértices.
3. **Transforms, Roll e Simetria:**
   - Malha e *armature* devem ter `Scale = (1, 1, 1)` e `Rotation = (0, 0, 0)` aplicados antes do *bind*.
   - Alinhar controles raiz (`root`, `main`) aos eixos do mundo.
   - Verificar *bone roll* consistente e simetria `.L`/`.R`.
4. **IK, Constraints e Drivers:**
   - Validar *pole angles* de IK para evitar inversão (*flip*) entre *rest pose* e *evaluated pose*.
   - Checar constraints (`Action`, `Transform`, `IK`) para alvos ausentes, *frame ranges* quebrados ou espaços local/world inconsistentes.
   - Fazer *refresh* do *depsgraph* ao auditar *drivers* para evitar falsos positivos.
5. **Skin Weights e Shape Keys:**
   - Garantir pesos normalizados e **máximo de 4 influências por vértice** (`max_influences_per_vertex = 4`).
   - Detectar vértices sem peso, grupos de vértices órfãos e *vertex groups* zerados.
   - Desativar `Apply Modifiers` no export `GLB` quando houver **Shape Keys**.
6. **Backend recomendado no worker isolado:**
   - **Procedural:** `Rigify` nativo embutido no Blender (exportar somente hierarquia `DEF-`).
   - **Neural (Fase 2, *opt-in*):** `UniRig` (`MIT`, CLI *headless* → `GLB`).
   - **Evitar:** `Blender-RigNet` (depreciado, `GPLv3` em código e pesos).
