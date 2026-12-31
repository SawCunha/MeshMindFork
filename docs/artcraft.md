# Texturas com o ArtCraft

[Voltar ao README](../README.md)

O [MaterialCraft](https://github.com/storytold/materialcraft) é o programa de materiais do ArtCraft: grátis, MIT ou Apache-2.0, sem IA. O MeshMind o usa para fazer madeira, metal, pedra e tecido na cor pedida.

## Instalar

```bash
meshmind artcraft install
```

Baixa a versão 0.5.0 (cerca de 90 MB), confere o SHA-256 e guarda em `~/.meshmind/tools`. Vale para Linux, macOS e Windows. O agente também pode instalar, depois de perguntar a você.

Já tem o programa? O MeshMind usa o `materialcraft-cli` do `PATH`, ou o caminho em `MESHMIND_MATERIALCRAFT_BIN`. `meshmind doctor` mostra qual encontrou.

## Usar

Peça ao agente: "faz o corpo em madeira escura gasta e as cintas em latão novo". A ferramenta é `texture_create`:

| Campo | O que faz |
| :-- | :-- |
| `material` | `wood`, `metal`, `stone` ou `fabric` |
| `color` | Cor média, como `#7a5230` |
| `wear` | 0 é novo, 1 é muito gasto |
| `seed` | Outro desenho |
| `size` | 512 para a prévia (cerca de 1 minuto), 1024 ou 2048 para o final |
| `graph_path` | O seu próprio material do MaterialCraft (`.sbs` ou `.mcmat`) |

Ela devolve os mapas, uma imagem de prévia e os argumentos de `material_from_textures`, que aplica o material no tamanho real. O `.sbs` fica junto e abre no MaterialCraft para ajustar à mão.

## Limites

- As receitas são do MeshMind, porque a versão 0.5.0 do programa ainda não traz materiais prontos. Ficam em `src/meshmind/artcraft/materials.py`.
- `wood` tem sempre cinco tábuas, e `stone` não tem blocos.
- A normal é OpenGL. Na Unreal, inverta o verde.
- Rodamos só no Linux. Nos outros sistemas, o arquivo e o SHA-256 foram conferidos com a página da versão.
- O ArtCraft principal, que gera imagens com IA, não é usado.
