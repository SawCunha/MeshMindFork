# Da imagem ao modelo: ligar um gerador

[Voltar ao README](../README.md)

O MeshMind não traz pesos nem gerador. Você instala um deles, e o MeshMind o chama por linha de comando, confere o arquivo e registra a licença.

**Nenhum destes comandos foi rodado por nós com a GPU.** Eles seguem o código de cada repositório em dezembro de 2026. Teste o gerador sozinho antes de ligá-lo.

## Configurar

Duas variáveis por gerador, no `env` do servidor `meshmind` (`.mcp.json`):

| Variável | Para quê |
| :-- | :-- |
| `MESHMIND_<NOME>_CMD` | O comando, como lista JSON |
| `MESHMIND_<NOME>_CWD` | A pasta em que ele roda, quase sempre a do repositório dele |
| `MESHMIND_NEURAL_TIMEOUT` | Limite em segundos (padrão: 600). A primeira vez baixa os pesos: use mais |
| `MESHMIND_REMBG_BIN` | Caminho do `rembg`, quando ele não está no `PATH` |

```json
"env": {
  "MESHMIND_PIXAL3D_CMD": "[\"/caminho/Pixal3D/.venv/bin/python\", \"inference.py\", \"--image\", \"{image}\", \"--output\", \"{output}\", \"--seed\", \"{seed}\", \"--low_vram\"]",
  "MESHMIND_PIXAL3D_CWD": "/caminho/Pixal3D",
  "MESHMIND_NEURAL_TIMEOUT": "3600"
}
```

Reinicie o servidor e confira com `meshmind doctor`.

O comando aceita `{image}`, `{prompt}`, `{seed}`, `{output}` (o `.glb` a escrever), `{output_dir}` (para quem escolhe o nome do arquivo), `{bg_remover}` e `{backend}`. Uma opção sem valor sai do comando, com o nome dela.

## Comandos

| Gerador | Comando, depois do `python` |
| :-- | :-- |
| [Pixal3D](https://github.com/TencentARC/Pixal3D) | `inference.py --image {image} --output {output} --seed {seed}` |
| [TripoSR](https://github.com/VAST-AI-Research/TripoSR) | `run.py {image} --output-dir {output_dir} --model-save-format glb` |
| [PartCrafter](https://github.com/wgsxm/PartCrafter) | `scripts/inference_partcrafter.py --image_path {image} --num_parts 4 --output_dir {output_dir} --tag out --seed {seed}` |
| [SF3D](https://github.com/Stability-AI/stable-fast-3d) | `run.py {image} --output-dir {output_dir}` |
| [TRELLIS.2](https://github.com/microsoft/TRELLIS.2), [Hunyuan3D](https://github.com/Tencent-Hunyuan/Hunyuan3D-2.1) | Não têm linha de comando: escreva um script que leia `{image}` e grave `{output}` |

No TripoSR, não use `--bake-texture`: ele grava OBJ, mesmo com o nome `.glb`.

## Licenças

| Gerador | Licença | Atenção |
| :-- | :-- | :-- |
| Pixal3D | MIT | Remove o fundo com o RMBG-2.0, que é CC BY-NC. Exporta o GLB com o `nvdiffrast`, cuja licença própria só permite uso não comercial. O cartão no Hugging Face está marcado como não disponível na UE |
| TRELLIS.2 | MIT | O mesmo RMBG-2.0 e o mesmo `nvdiffrast`. O DINOv3 tem termos próprios |
| PartCrafter | MIT no repositório | A opção `--rmbg` usa o RMBG-1.4, não comercial |
| TripoSR | MIT, código e modelo | Remove o fundo com o modelo padrão do `rembg`, que nas versões novas é o RMBG-2.0 |
| SF3D | Stability Community | Grátis até US$ 1 milhão de receita por ano, com cadastro para uso comercial |
| Hunyuan3D | Tencent Community | Não vale na UE, no Reino Unido e na Coreia do Sul. Acima de 1 milhão de usuários por mês, precisa de autorização |

O MeshMind não é advogado: leia os termos antes de vender um asset.

### O fundo da imagem

Pedir `birefnet-lite` não muda o que o Pixal3D, o TRELLIS.2 e o TripoSR fazem por dentro: o comando deles não tem essa opção. Eles só pulam o RMBG-2.0 quando a imagem **já tem fundo transparente**. Por isso o MeshMind:

1. usa a imagem como está, se ela já tem transparência;
2. senão, recorta com o [rembg](https://github.com/danielgatis/rembg), se estiver instalado (`pip install "rembg[cpu,cli]"`);
3. senão, recusa esses geradores e explica o motivo.

Com `accept_restricted_license`, ele segue em frente e marca o asset como não comercial.

### A imagem também tem dono

Sem `image_license_id` (ou `license_id`, no Pixel Match), o asset sai com `commercial_safe: false`. Use `own-work` quando a imagem é sua. Esqueceu? Diga na exportação, sem gerar de novo: `source_licenses: {"foto.png": "own-work"}`. A malha gerada ganha um `.sources.json` ao lado, para que a origem não se perca em uma importação futura.

## Medidas de semelhança

`neural_perceptual_check` compara o objeto da imagem com o de uma prévia do mesmo ângulo, sem contar o fundo: silhueta (`silhouette_iou`), estrutura (`structure_ssim`) e cor (`rmse_norm`). Entre malhas, a distância de Chamfer em metros. CLIP e LPIPS não são usados: `perceptual_backends` só diz se estão instalados.

Servem para escolher entre duas tentativas. Não dizem se o resultado é bom.
