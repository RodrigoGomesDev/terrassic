# Folhas cheias: Better Leaves e Cull Leaves (1.11.3)

Pedido de jogador (01/12/2026): "make your leaves trees compatibles with motschen leaves and cull leaves". Os dois
mods são do Motschen (TeamMidnightDust).

## O que cada mod faz e o que faltava

- **Cull Leaves** (mod, Fabric/Forge/NeoForge): esconde as faces internas entre folhas. Funciona em todo `LeavesBlock`
  (mixin em `LeavesBlock.skipRendering` e em `ModelBlockRenderer`). As nove folhas do Terrassic são `LeavesBlock`
  (`ModBlocks.leaves`), então **já funcionavam sem mudança**. Conferido no cliente com o Cull Leaves 4.1.1.
- **Motschen's Better Leaves** (pacote de recursos, MIT): troca cada textura de folha que ele conhece por uma redonda
  de 32x32 e dá ao bloco quatro modelos cheios. As nossas folhas não estão na lista dele e caíam no modelo antigo
  de reserva (o `minecraft:block/leaves` que ele substitui): cubos quadrados, 38 faces por bloco, no meio de uma mata
  cheia. E o pacote do Cretáceo pinta as folhas vanilla em 16x16: com ele acima do Better Leaves, as texturas
  quadradas iam para baixo dos modelos cheios; abaixo, as folhas perdiam o visual do Cretáceo.

## A solução

Dois pacotes embutidos, gerados por `tools/compat/folhas_cheias.py` (no estilo do Better Leaves Lite, com os modelos
e as máscaras dele em `tools/compat/better_leaves/`, licença MIT e crédito dentro do pacote):

| Pacote | Conteúdo |
|--------|----------|
| `resourcepacks/folhas_cheias` | as 9 folhas do Terrassic redondas, 4 modelos cheios e o modelo do inventário |
| `resourcepacks/folhas_cheias_cretaceo` | as 10 folhas vanilla do pacote do Cretáceo redondas, com o tom do bioma |

Nenhum dos dois aponta para o namespace `betterleaves`: funcionam também sem o Better Leaves. As texturas redondas
ficam num caminho próprio (`terrassic:block/folhas_cheias/...`), então nada que use a textura original quebra.

Os dois ficam **desligados por padrão**. `client/BushyLeavesPacks` (chamado por `mixin/client/OptionsPacksMixin`, no
começo de `Options.loadSelectedResourcePacks`, quando todos os pacotes já são conhecidos e a seleção ainda pode mudar):

- liga `folhas_cheias` **uma vez** quando um pacote do Better Leaves está selecionado (nome com "better leaves");
- liga `folhas_cheias_cretaceo` uma vez quando, além disso, o pacote do Cretáceo está selecionado;
- anota em `config/terrassic-packs.json` (`auto_enabled`): quem desligar continua com o pacote desligado;
- mantém os dois acima do Better Leaves e do Cretáceo, onde precisam estar.

Ids: Fabric `terrassic:folhas_cheias`, Forge `terrassic_folhas_cheias` (`BushyLeavesPacks.id`).

## Teste

`client/dev/LeafShots` (`TERRASSIC_LEAF_SHOTS=1`): monta as 9 árvores do Terrassic e 4 vanilla num mundo plano,
registra os pacotes selecionados e se cada folha tem o modelo cheio (linhas `[folhas]`), fotografa e fecha.
Cull Leaves no cliente de teste: `./gradlew :fabric:runClient -PcullLeaves`; o Better Leaves vai em
`run/resourcepacks/` e na lista `resourcePacks` do `options.txt`.

Resultado (01/12/2026, Better Leaves 9.6, Cull Leaves 4.1.1):

| Rodada | Pacotes | Folhas do Terrassic | Folhas vanilla |
|--------|---------|---------------------|----------------|
| Fabric, antes (pacotes desligados à mão) | Cretáceo + Better Leaves | reserva quadrada, 26+12 faces, textura 16x16 | do Better Leaves, sem o Cretáceo |
| Fabric, depois | os dois ligaram sozinhos, acima | 6+4 faces, textura redonda 32x32 | do Cretáceo, redondas |
| Forge, depois | os dois ligaram sozinhos, acima | 6+4 faces, 32x32 | do Cretáceo, redondas |
| Fabric, sem Better Leaves | nada ligou | cubo normal, 6 faces, 16x16 | normais |

Fotos: `art/compat/folhas_cheias/` (antes em cima, depois embaixo). As folhas cheias ficam um pouco mais escuras que
o modelo de reserva porque o Better Leaves sombreia as faces das folhas dele; ficam iguais às vanilla com o pacote.

## Quando mexer

Folha nova ou textura de folha nova (`tools/spritegen/blocks.py`, `tools/texpack/build.py`): rode
`python3 tools/compat/folhas_cheias.py` (precisa do Pillow); `--check` só confere se os pacotes estão em dia.
