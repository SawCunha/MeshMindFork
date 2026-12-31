---
description: Política de licenciamento Apache-2.0, isolamento de código GPL/AGPL/CC BY-SA e segurança comercial.
trigger: always_on
---

# Licenciamento e Isolamento (`Apache-2.0`)

1. **Núcleo `Apache-2.0` limpo:** nunca importar `bpy`, `bmesh`, `sand3d` ou `pymeshlab` fora do worker/subprocesso isolado (`src/meshmind/blender_worker/` ou CLI externo).
2. **Sem código copyleft copiado:** não copiar código, diagramas ou textos literais de projetos `GPL`/`AGPL` (`Rigify`, `BlenRig`, `JD Rigging Tools`, `Mets Tools`, `OctoRig Studio`, `CraftsMan3D`, `meshwire`, `MeshLab`) nem de documentação `CC BY-SA 4.0` (`docs.blender.org`, `manual-livre-blender`). Usar apenas conceitos em implementação própria (*clean-room*).
3. **Sculta fixado em `v0.6.0+` (`MIT`):** versões `<= v0.5.1` eram `GPL-3.0-or-later`.
4. **Sem pesos de IA nem datasets no repositório:** modelos neurais (ex.: `Pixal3D`, `TRELLIS.2`, `UniRig`) são baixados sob demanda pelo usuário.
5. **Padrão comercialmente seguro:** manter `.provenance.json` em todo asset exportado (`commercial_safe`, hash SHA-256, backend e `upstream_*`). Backends com restrição (`Hunyuan3D`, `SF3D`) ou removedores não comerciais (`BRIA RMBG-2.0`) nunca entram como padrão.
