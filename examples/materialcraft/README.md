# Madeira e ferro com o MaterialCraft

Texturas procedurais feitas com o [MaterialCraft](https://github.com/storytold/materialcraft), do ArtCraft (MIT ou Apache-2.0). Não usam IA nem fotos.

## Instalar

Baixe a versão do seu sistema em [Releases](https://github.com/storytold/materialcraft/releases) e confira com o `SHA256SUMS.txt`. O pacote do Linux já traz o `materialcraft-cli`.

```bash
v=0.5.0; url=https://github.com/storytold/materialcraft/releases/download/v$v
curl -fsSLO $url/SHA256SUMS.txt
curl -fsSLO $url/materialcraft-$v-linux-x86_64.tar.gz
sha256sum --check --ignore-missing SHA256SUMS.txt
mkdir materialcraft && tar -xzf materialcraft-$v-linux-x86_64.tar.gz -C materialcraft
```

## Gerar

```bash
python build.py wood --cli /caminho/materialcraft-cli --out textures/wood
python build.py iron --cli /caminho/materialcraft-cli --out textures/iron
```

Com `--size 512` a prévia sai em 1 a 2 minutos. Em 1024, a madeira leva cerca de 7 minutos e o ferro, 3, em 2 núcleos.

Saem os mapas, o grafo `.sbs`, que abre no MaterialCraft para ajustar, e um `.json` com os argumentos da ferramenta `material_from_textures`. A cor fica nas linhas de `ramp(...)` do `build.py`.

## Limites

- A versão 0.5.0 não traz materiais prontos, só nós básicos. Por isso o `build.py` monta o grafo.
- A madeira está pronta para uso. O ferro serve para peças pequenas e pode melhorar.
- A normal é OpenGL. Na Unreal, inverta o verde.
- Testado só no Linux.
