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
- mantém os dois acima do Better Leaves e do Cretáceo, onde precisam estar;
- no NeoForge (1.21.1), põe o `mod_resources` logo abaixo de `folhas_cheias`: lá os recursos dos mods ficam por padrão
  acima de todo pacote e os blockstates das nossas folhas ganhavam do pacote (as 9 continuavam quadradas). O
  `mod_resources` é obrigatório mas não fixo, então a ordem da lista vale. No Forge 1.20.1 ele já fica embaixo e não muda.

Ids: Fabric `terrassic:folhas_cheias`, Forge e NeoForge `terrassic_folhas_cheias` (`BushyLeavesPacks.id`). O formato
do pacote vem do pacote do Cretáceo (15 na `main`, 34 na `mc/1.21.1`).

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
| 1.21.1 Fabric, instalação nova | os dois ligaram, acima do Cretáceo recém-ligado | 6+4 faces, 32x32 | do Cretáceo, redondas |
| 1.21.1 NeoForge, sem mexer no `mod_resources` | ligaram, mas `mod_resources` no topo | reserva quadrada, 26+12 | do Cretáceo, redondas |
| 1.21.1 NeoForge, depois | `mod_resources` logo abaixo de `folhas_cheias` | 6+4 faces, 32x32 | do Cretáceo, redondas |
| Forge 1.20.1, depois da regra do NeoForge | `mod_resources` continua embaixo | 6+4 faces, 32x32 | do Cretáceo, redondas |

Fotos: `art/compat/folhas_cheias/` (antes em cima, depois embaixo). As folhas cheias ficam um pouco mais escuras que
o modelo de reserva porque o Better Leaves sombreia as faces das folhas dele; ficam iguais às vanilla com o pacote.

## Quando mexer

Folha nova ou textura de folha nova (`tools/spritegen/blocks.py`, `tools/texpack/build.py`): rode
`python3 tools/compat/folhas_cheias.py` (precisa do Pillow); `--check` só confere se os pacotes estão em dia.

## Regressão antes da versão

- `main`: bateria completa (`TERRASSIC_BEHAVIOR_SPECIES=regressao`) em 02-03/12, 257 de 261. As quatro falhas repetidas
  sozinhas (`nests,paths,maia`): ninhos e Maiassauro passaram inteiros; em `paths` falhou outro bicho (Edmontossauro em vez
  do T. rex), a fase instável já anotada em `DESEMPENHO_1_11.md`.
- `mc/1.21.1`: a bateria completa não fechou em quatro tentativas (03 a 14/12), todas perdidas com o Mac dormindo (bateria
  no fim ou tampa fechada: "Clamshell Sleep"; medidas de perna e mandíbula vazias). A 1.11.3 saiu sem ela, por decisão do
  Rodrigo (14/12): a mudança é a mesma nas duas branches, só mexe em pacotes de recursos do cliente e na ordem deles, e foi
  conferida no jogo no Fabric e no NeoForge 1.21.1 (13 folhas cheias). Rodar a bateria da 1.21.1 na próxima versão.
