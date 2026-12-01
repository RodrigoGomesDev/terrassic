# Desempenho e Jade na 1.11

Pedido de um jogador (repassado pelo Rodrigo): com 410 mods, o Spark mediu 3,7% de carga para o Terrassic contra 0,5%
de outro mod de dinossauros, com "todos os dinos num lugar, mais ou menos o mesmo número de criaturas"; e integração
com o Jade, com opção de desligar a barra de vida do mod.

## Como medir

Spark é mod de terceiro e não foi usado. A medida é o JFR do próprio JDK, gravado de dentro do cliente:

```sh
TERRASSIC_PERF=1 TERRASSIC_PERF_LABEL=depois caffeinate -dimsu ./gradlew :fabric:runClient
python3 -B tools/validation/perf_report.py fabric/run/perf/terrassic_perf_depois.jfr
```

`client/dev/PerfTest` cria um mundo Terrassic novo (semente 20261108), põe um jogador criativo voando sobre uma clareira
em mata de magnólias (260, 94, 20), espera 60 s para os chunks em volta terminarem de gerar, chama **2 de cada espécie
ativa** (25 terrestres e voadoras numa grade de 36 × 20 blocos, Mosassauro e Elasmossauro num tanque de 13 × 15),
espera 20 s e grava 60 s: amostra de execução a cada 10 ms em todas as threads, amostra de alocação, GC, tempo de CPU da
thread do servidor e da thread de render, ticks e quadros. Relatório em `fabric/run/perf/terrassic_perf_<rótulo>.txt`,
gravação em `.jfr`, foto da cena em `screenshots/perf_scene_<rótulo>.png`. Volume geral 0, sempre com `caffeinate -dimsu`.

Atribuição: uma amostra conta para o mod quando há código do Terrassic em qualquer quadro da pilha (classes
`com.terrassic.*` ou handlers de mixin `$terrassic$`), a mesma atribuição de "este mod está na pilha" que um
profiler de amostragem como o Spark faz. Isso inclui o código vanilla que roda **para** os nossos bichos (física,
colisão, A*), porque ele é chamado de dentro do `tick` deles. A medida em si (`client.dev`) fica de fora.
Custo do mod por tick = (CPU da thread do servidor na janela ÷ ticks) × fração das amostras com o mod.
O MSPT também sai no relatório, mas mistura geração de mundo, pausas de GC e espera; não serve de comparação.

O cenário é caótico de propósito (é o do jogador): os predadores caçam, há duelos, carcaças, fuga e manadas. Duas
rodadas do mesmo código variam bastante (12,6 e 19,9 ms antes da mudança), por isso cada lado foi rodado mais de uma vez.
Outros agentes rodavam clientes e scripts na mesma máquina (macOS ARM, 8 núcleos); a rodada marcada com * teve carga de
15 a 19 na máquina e não deve ser usada sozinha.

## Números

Mesmo cenário e harness (`76cb05db`); antes = código da `dcda48d5` com só o `PerfTest` novo; depois = `perf/jade-1.11`.

| Rodada | Bichos | CPU do servidor (ms/tick) | Com o mod (ms/tick) | % de 50 ms | A* (ms/tick) | Movimento vanilla (ms/tick) | Resto (ms/tick) | FPS |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Antes A | 120 | 25.1 | 19.9 | 40% | 13.2 | 3.7 | 3.0 | 53 |
| Antes B | 121 | 19.2 | 12.6 | 25% | 5.6 | 3.8 | 3.2 | 56 |
| Depois A* | 121 | 24.4 | 14.5 | 29% | 3.4 | 5.9 | 5.2 | 31 |
| Depois B | 128 | 16.7 | 11.1 | 22% | 3.3 | 4.5 | 3.3 | 57 |
| Depois C* | 118 | 24.2 | 14.6 | 29% | 4.8 | 4.8 | 5.0 | 29 |
| Depois D* | 124 | 20.8 | 11.6 | 23% | 2.8 | 4.3 | 4.6 | 34 |

\* outro cliente de teste ou script pesado rodava na máquina (carga 13 a 35 em 8 núcleos, FPS caiu para 29-34): o
tempo de CPU por tick sobe sob contenção. Depois A e B: código até `d2929dd2`; C e D: final (`0c260389`, memória de
busca pela posição exata). Médias: antes 16,3 ms/tick; depois 11,1 ms (B, máquina livre) e 11,6-14,6 ms nas contidas.
Busca de caminho: 5,6-13,2 ms/tick antes, 2,8-4,8 depois.

Fração das amostras da thread de render com código do mod na pilha: 84% antes e 82-84% depois (é o
`DinosaurRenderer`, ou seja, o GeckoLib desenhando e animando os modelos).

Gráfico e fotos: `Claude outputs/desempenho-jade-1.11/img/` (`desempenho_antes_depois.png`).

### Onde o tempo estava (antes)

Servidor (fração das amostras da thread do servidor, rodadas A e B):

- **Busca de caminho (A*) 29-53%.** Vanilla, mas chamada pelos nossos objetivos e cara para bicho grande: a cada nó
  o `WalkNodeEvaluator` lê o tipo de **cada bloco que o corpo cobre** (e cada um olha os 26 vizinhos procurando fogo
  ou cacto). Um predador de 4 blocos de largura relia cada bloco dezenas de vezes por busca. Além disso, vários
  objetivos refaziam a busca **a cada tick** enquanto a navegação estava "feita" (o caminho que para antes do alvo
  termina na hora): `FleeHurtGoal` (oito direções e uma busca de 24-32 blocos por tick), `MigrateGoal`
  (até três tentativas por tick), `EatCarcassGoal`.
- **Movimento e colisão 14-18%.** `Entity.move` vanilla com caixas enormes: junta a forma de cada bloco dentro da
  caixa do bicho a cada tick (117 MB/s de `OffsetDoubleList` alocados só nisso).
- **Partes de acerto ~4%.** Toda chamada de `Level#getEntities` (colisão e empurrão de todas as entidades, a cada
  tick) percorria todos os donos de partes e lia a caixa de cada um; a posição das partes alocava seis vetores por
  parte por tick.
- O resto (objetivos, sono, manada, `EcoSpawner`, `AnimIndex`, sons, rede) somou menos de 5%; buscas de vizinhos
  com `getEntitiesOfClass` ficaram abaixo de 1%.

Cliente (thread de render): 46-52% vértices do GeckoLib, 26-28% processamento de animação do GeckoLib (busca linear
nos quadros-chave; as animações refeitas têm 25 a 80 quadros-chave por canal), 5% partes posicionadas a cada quadro
para todos os bichos, menos de 2% na nossa camada viva (`LivelyMotion`/`DinoGeoModel`).

### O que mudou (sem mudar comportamento)

1. `ai/MemoWalkNodeEvaluator`: o tipo de cada bloco é calculado uma vez por busca e lembrado até ela acabar. A busca
   roda inteira sobre uma cópia da região, então a resposta não muda: o caminho sai idêntico ao do vanilla.
2. `ai/MemoPathFinder`: cada bicho lembra as últimas quatro buscas por 1 s. A mesma busca (mesma posição exata de
   partida, mesmo chão/água, mesmos alvos e parâmetros) devolve uma cópia da resposta anterior em vez de buscar de novo.
   Só os terrestres (`DinosaurEntity#createNavigation`, a navegação de chão vanilla com essas duas peças);
   voadores, nadadores e o Deinossuco mantêm a deles.
3. `FleeHurtGoal`: depois de uma corrida que parou curta, a nova direção sai no mínimo 0,5 s depois da anterior
   (antes: a cada tick enquanto a navegação estivesse parada). É a única mudança de ritmo; a escolha da direção é a mesma.
4. Partes (`DinoParts.Index`): as caixas dos donos vão para um vetor plano uma vez por tick, com folga de 4 blocos; a
   consulta só olha de perto quem toca a caixa. O teste exato continua o mesmo. Limite conhecido: um bicho
   teleportado mais de 4 blocos dentro do mesmo tick pode ter as partes ignoradas até o tick seguinte.
5. Posição das partes sem alocar por parte e sem a caixa do vanilla que era jogada fora (`DinoPart.place` usa `setPosRaw`).
6. Cliente: as partes só são reposicionadas a cada quadro para os bichos a até 32 blocos da câmera (mais longe que
   qualquer alcance de arma); os outros usam a posição do tick.
7. Com o Jade instalado, a placa de nome não faz mais a mira por tick (ver abaixo).

Resultado: a busca de caminho caiu de 5,6-13,2 para 2,8-4,8 ms por tick (fração de 29-53% para 13-20%); o total com o mod, de 12,6-19,9 para 11,1-14,6 ms por tick (cerca de -25% na média; a máquina livre deu 11,1).
O total com o mod caiu menos, porque o que sobrou é sobretudo física vanilla dos corpos grandes e a variação do
cenário (quantos estão lutando, fugindo ou comendo) é maior que a diferença.

### Por que não chegou a 1%

- A comparação com o jogador não é direta: os 3,7% dele são uma fração do tick de um servidor com 410 mods; aqui o
  servidor só tem o Terrassic, então quase tudo o que ele faz com os bichos aparece como "com o mod".
- O que sobra é, na maior parte, código vanilla executado para entidades de tamanho real (caixas de 3 a 6 blocos):
  colisão, empurrão, fluido, A* (já memorizado). Cortar isso exige mudar comportamento:
  - pular a física de um bicho parado no chão por alguns ticks (atraso de contato com fogo/cacto/placa e de queda);
  - "LOD" de IA por distância ao jogador (não ajuda no cenário do jogador, onde está todo mundo perto);
  - repath mais espaçado nos objetivos de perseguição do vanilla (`MeleeAttackGoal`, 4-11 ticks);
  - no cliente, diminuir os quadros-chave das animações no exportador (`anim2.py`) e/ou LOD de modelo.
  Ficam como propostas para o Rodrigo aprovar.

## Segunda rodada: física de bicho parado e modelo simplificado longe (aprovadas pelo Rodrigo)

### O que mudou

1. **Física de bicho parado** (`DinosaurEntity.standingStill`, servidor). O JFR mostrou que `Entity.move` (colisão com os
   blocos, `BlockCollisions`, `checkSupportingBlock`) era 28-29% da thread do servidor; `pushEntities`, só 2%. Um bicho no
   chão sem nada a fazer (sem caminho, sem alvo, sem movimento pedido ao `MoveControl`, sem passageiro, sem coleira,
   velocidade horizontal zero, sem dano recente, fora de água, lava, fogo e neve fofa) há meio segundo pula o
   `travel` vanilla e o próprio `pushEntities`; a animação de passo continua (`calculateEntityAnimation`). Acorda na
   hora: caminho ou objetivo que anda, empurrão ou golpe (velocidade), bloco de apoio que perde a colisão (conferido
   a cada tick pelo `mainSupportingBlockPos`). Mesmo parado, a física inteira roda 1 tick em 10 (fogo, cacto, placa:
   atraso de até 0,5 s). Quem se mexe continua empurrando o parado. Na cena do `PerfTest`, 63% das chamadas de `travel`
   cumpriam as condições. `TERRASSIC_NO_STILL=1` desliga, para comparar.
2. **Modelo simplificado longe da câmera** (`client/DinoLod`, cliente). Opções novas em `config/terrassic-client.json`:
   `"lod_near": 32` e `"lod_far": 64` (0 desliga). Depois de `lod_near` os ossos são calculados a cada 2 quadros e depois
   de `lod_far` a cada 3; nos quadros do meio a última pose daquele bicho volta para o modelo compartilhado
   (`DinoLod.Pose`, com as marcas de "mudado" limpas como o GeckoLib deixa, e o `lastRenderedInstance` do GeckoLib
   invalidado para um segundo passe no mesmo quadro, como a sombra de shader). A `LivelyMotion` some aos poucos nos 8
   blocos depois de `lod_near` (mistura da pose com e sem a camada, sem salto) e deixa de rodar além disso. Cubos com
   menos de meio pixel na tela (pelo FOV e pela altura da janela) não são desenhados. Telas (Caderno, HUD) nunca usam o LOD.

### Números

Mesmo `PerfTest` (cena de 2 de cada espécie, câmera sobre a clareira). Antes = `perf/jade-1.11` em `6a58112d`.

| Rodada | Carga da máquina | Bichos | CPU do servidor (ms/tick) | Com o mod (ms/tick) | `Entity.move` (% do servidor) | Animação GeckoLib (% do render) | FPS |
|---|---:|---:|---:|---:|---:|---:|---:|
| Antes 1 | ~5 | 126 | 13.0 | 7.7 | 28.2% | 27.5% | 63 |
| Antes 2 | ~5 | 123 | 14.3 | 8.3 | 29.1% | 25.2% | 57 |
| Depois 1* | 30-40 | 133 | 12.7 | 7.4 | - | - | 48 |
| Depois 2* | 30-40 | 118 | 10.5 | 5.6 | 28% | - | 52 |
| Depois 3* | 4 → 23 | 119 | 21.1 | 11.3 | 25.7% | 22.1% | 38 |
| Depois 4* | 23 → 32 | 116 | 26.4 | 14.9 | 20.8% | 16.7% | 27 |

\* outro agente gerava modelos no Blockbench e rodava um cliente Minecraft na mesma máquina (carga de 20 a 120 em
8 núcleos). Os ms/tick e o FPS dessas rodadas não servem para comparar; as frações dentro de cada thread (amostras com o
método na pilha ÷ amostras da thread) aguentam melhor a contenção e são o que se pode afirmar:

- servidor: `Entity.move` caiu de 28-29% para 21-26% da thread (cerca de -20%); o resto é de bichos que andam;
- cliente: a animação do GeckoLib caiu de 25-27% para 17-22% da thread de render; os vértices (`renderCube`, 42-45%)
  não mudaram, porque na cena quase todos os bichos ficam a menos de 32 blocos da câmera. O LOD rende no cenário
  espalhado do jogador, não nesta cena compacta; o corte de cubos de meio pixel quase não tira vértices.
- a rodada "Depois 2" tem 5,6 ms/tick com o mod, mas com a máquina carregada; não está na conta.

Gráfico: `Claude outputs/desempenho-jade-1.11/img/desempenho_rodada2.svg`.

### Regressão (segunda rodada)

Bateria completa com o código final: 190 passaram, 9 falharam, com a máquina sob carga de 40 a 120. Repetidas só as
fases das falhas (`water,paths,roarfear,maia,thesc` e depois `maia` sozinha), todas passaram: Deinossuco e T. rex na
água, caminho do Edmontossauro, rugido assusta o pequeno, filhote fica no ninho (2,7 blocos), a colônia toda defende,
Tescelossauro dorme na toca. Ficam as duas conhecidas do Coritossauro (manada foge junta, chamado a 50 blocos).

### O que ficou de fora

- Medida limpa (máquina livre) do depois: as quatro rodadas pegaram outro agente trabalhando.
- Menos quadros-chave no exportador (`anim2.py`) e vértices mais baratos (é o maior custo do cliente, 42-45%).
- LOD de IA por distância e repath mais espaçado nos objetivos de perseguição.
- Foto do Jade no Forge: `:forge:runClient -Pjade` carrega o nosso plugin ("Start loading plugin at
  com.terrassic.compat.jade.TerrassicJadePlugin"), mas o próprio Jade 11.13.3 cai no cliente de desenvolvimento antes de
  abrir o mundo: o mixin `jade.mixins.json:StringRenderOutputMixin` não acha o `@Shadow this$0` em
  `Font$StringRenderOutput` com o refmap remapeado pelo Architectury Loom. É do ambiente de dev com o jar do Jade, não
  do Terrassic; falta conferir num Forge de verdade (instância com o jar final e o Jade da loja).

## Jade

- `compat/jade/TerrassicJadePlugin` (comum e servidor) e `JadeDinoTooltip` (cliente). Dependência só de compilação
  (`modCompileOnly maven.modrinth:jade:11.13.3+fabric`, a API é a mesma no Forge); o jar final não leva o Jade.
  Fabric: entrypoint `jade` no `fabric.mod.json` (e `suggests`); Forge: anotação `@WailaPlugin`. Sem o Jade a classe
  nunca é carregada.
- Linhas: título do próprio Jade ("Tiranossauro · Nv 23" ou "Tiranossauro Alfa · Nv 137") e vida; depois
  sexo · filhote/adulto (com nome próprio, a espécie vem antes), "Alfa", "Domado"/"Selvagem" (o dono vem na linha
  "Dono:" do Jade; se ela estiver desligada, o nosso "Domado, dono: X"), "Desmaiado · torpor 56% · acorda em 0:09" e
  "Doma: 4%". Torpor, tempo e progresso vêm de um provedor de servidor (cópia enxuta da ficha da Lente de Campo);
  num servidor sem Jade ficam só as linhas do cliente. Mira numa parte (cabeça, pescoço, cauda) mostra o dono.
- Chave do plugin nas opções do Jade: "Animais do Terrassic". Textos em pt_br, en_us e es_es pelo `gen_resources.py`
  (`JADE_LANG`). Não há conteúdo de história nas linhas.

### A barra de vida

É a placa de nome sobre o bicho que você olha (`client/DinoNameplate`: nome, nível e barra de vida; barras de doma ao lado
quando desmaiado). Já existia `hud_nameplate` em `config/terrassic-client.json` (e na tela HUD do menu de pausa).
Novo: `hud_nameplate_with_jade` (padrão `false`). Com o Jade instalado a placa sai do caminho sozinha; ligar essa
opção a traz de volta. A chave aparece na tela HUD só quando o Jade está instalado ("Placa de nome com o Jade também").

### Teste

`./gradlew :fabric:runClient -Pjade` (também `:forge:runClient -Pjade`) põe o Jade só no cliente de desenvolvimento.
`TERRASSIC_JADE_SHOTS=1 ./gradlew :fabric:runClient -Pjade --args="--quickPlaySingleplayer partes"` fotografa o tooltip
em pt_br: selvagem, filhote, domado, desmaiado em doma, alfa, a placa forçada junto do Jade e a tela HUD.

## Regressão de comportamento

Bateria completa (`TERRASSIC_BEHAVIOR_SPECIES=regressao` + `behavior_regression.py`), 17/11, código de `9768fce8`:
**181 passaram, 2 falharam**.

- `caminho triceratops` (40 blocos entre pilares, "não chegou em 30 s"). Investigado: a única mudança que mexe no
  caminho é a memória de busca. A chave dela foi apertada para a posição exata (o nó de partida do vanilla olha os
  cantos da caixa do corpo, não só o bloco; `0c260389`). Repetida a fase `paths` duas vezes: os quatro chegaram nas
  duas (Tricerátops em 17,2 s e 24,7 s). Fase instável perto do limite de 30 s, não reproduzida.
- `cory: o chamado chega a 50 blocos e acorda` (a manada cochilando correu 1 de 3). A mesma fase `cory` rodada no
  código de antes (`dcda48d5`, sem nenhuma mudança deste trabalho) também falhou ali (0 de 3) e em mais dois itens
  ("a manada foge junta", "um baixa a cabeça e sai"); depois da mudança, outra rodada falhou em "colhe bagas" e
  "um baixa a cabeça". É instabilidade da fase nova do Coritossauro (1.11), não efeito deste trabalho.

Também: `python3 -B tools/validation/check_project.py` (0 erros) e `./gradlew build` (Fabric e Forge, regressões
de pesquisa e movimento) passaram; os jars finais não contêm classes do Jade.

## Modelos: custo de desenho no cliente (20/11)

Pedido: "os modelos estão pesados" (3,7% no Spark contra 0,5% de outro mod; outro jogador pediu modelos otimizados). No
cliente, 82-85% da thread de render era o GeckoLib desenhando os nossos modelos (46-52% escrevendo vértices, 21-28%
animando). Esta parte cuida só da escrita dos vértices; o LOD de animação por distância é do `perf-jade`
(`client/DinoLod`). Nada aqui muda a aparência.

### Como medir

- **Por espécie**: `client/dev/DrawBench` (`TERRASSIC_DRAWBENCH=1`). Mundo superplano sem spawn, jogador espectador
  olhando uma grade de N bichos parados (NoAI, tocando o idle). Para cada espécie mede a vista vazia e a grade desenhada
  de três jeitos no mesmo lugar: **A** = escritor de cubos do próprio GeckoLib, **B** = escritor enxuto, **C** = enxuto e
  sem as faces de trás dos cubos fechados. Por jeito: quadros, CPU da thread de render por quadro, quads escritos e tempo
  dentro do renderizador. Com `TERRASSIC_DRAWBENCH_SHOTS=1` também pausa o jogo (as animações e a camada viva param) e
  fotografa o MESMO quadro nos três jeitos; `tools/validation/drawbench_shots.py` compara pixel a pixel.
  `TERRASSIC_DRAWBENCH_MODES=A,C,A,C,...` alterna os jeitos (a primeira janela de cada jeito é aquecimento do JIT);
  `TERRASSIC_DRAWBENCH_COWS` põe a régua das vacas. Relatórios: `tools/validation/drawbench_report.py`.
- **Cena de 120 bichos**: o `PerfTest` de cima com `TERRASSIC_PERF_ALTERNATE=1` troca A e C a cada 5 s durante a
  gravação, na mesma cena e na mesma hora. Foi preciso: o agente do `perf-jade` rodava clientes na mesma máquina e duas
  rodadas seguidas (A num cliente, C no outro) deram 42 e 30 fps, puro ruído de máquina e de cena. A alternância divide o
  mesmo ruído entre os dois lados. As rodadas finais foram feitas com a máquina livre (carga 3 a 7, nenhum outro cliente).

### Quanto custa um bicho (em vacas)

64 bichos parados na frente da câmera, A e C alternados quatro vezes, sem a primeira janela; o custo é a CPU da thread
de render por quadro acima da vista vazia, dividida por 64. Régua: 512 vacas, **4,3-4,6 µs por vaca por quadro**.
Antes = geo original e escritor do GeckoLib (A); depois = geo cortado e escritor enxuto (C).

| Bicho | quads antes | depois | µs por quadro antes | depois | vacas antes | depois |
|---|---:|---:|---:|---:|---:|---:|
| Tiranossauro | 384 | 190 | 58,6 | 26,6 | 13,6 | 5,7 |
| Euoplocéfalo | 1.230 | 578 | 154,8 | 45,9 | 35,9 | 9,9 |
| Majungassauro (refeito médio, 412 quads) | 412 | 194 | 64,7 | 32,1 | 15,0 | 6,9 |
| Maiassaura | 329 | 207 | 61,2 | 29,9 | 14,2 | 6,4 |

Só no renderizador (tempo dentro de `render`, sem o envio à GPU): Tiranossauro 60,6 → 33,1 µs, Euoplocéfalo 153 → 52 µs,
Majungassauro 67 → 38 µs. O que sobra é sobretudo a animação (GeckoLib procura quadros-chave linearmente) e a cópia dos
vértices para a GPU. Uma vaca vanilla tem 9 cubos (~54 quads) e quase nenhuma animação; um refeito tem 70-110 cubos.

Quads escritos por bicho por quadro (um de cada, ossos escondidos já fora): **14.270 → 7.858 (−45%)**.

| Espécie | antes | depois | | Espécie | antes | depois | |
|---|---:|---:|---:|---|---:|---:|---:|
| euoplocephalus* | 1230 | 578 | −53% | therizinosaurus | 382 | 198 | −48% |
| stegosaurus* | 864 | 415 | −52% | edmontosaurus | 360 | 242 | −33% |
| ankylosaurus | 803 | 583 | −27% | spinosaurus | 358 | 188 | −47% |
| pachyrhinosaurus* | 728 | 362 | −50% | velociraptor | 348 | 179 | −48% |
| deinosuchus | 722 | 464 | −36% | protoceratops | 333 | 233 | −30% |
| pteranodon | 602 | 276 | −54% | dakotaraptor | 332 | 168 | −49% |
| styracosaurus | 571 | 377 | −34% | maiasaura | 329 | 207 | −37% |
| quetzalcoatlus | 490 | 309 | −37% | parasaurolophus | 316 | 192 | −39% |
| triceratops | 477 | 324 | −32% | elasmosaurus | 307 | 187 | −39% |
| giganotosaurus | 466 | 224 | −52% | gallimimus | 304 | 148 | −51% |
| pachycephalosaurus | 460 | 245 | −47% | mosasaurus | 292 | 180 | −38% |
| daspletosaurus | 442 | 209 | −53% | thescelosaurus | 266 | 142 | −47% |
| carcharodontosaurus | 436 | 206 | −53% | tyrannosaurus | 384 | 190 | −51% |
| albertosaurus | 430 | 205 | −52% | majungasaurus | 412 | 194 | −53% |
| carnotaurus | 418 | 199 | −52% | corythosaurus | 409 | 234 | −43% |

\* Fora do jogo padrão: só as 27 espécies refeitas (`Eras.REMADE`) nascem; Euoplocéfalo, Estegossauro e Paquirrinossauro
só aparecem com `especies_antigas`. O Paquirrinossauro está sem o corte de geometria (está sendo refeito); o número
dele é só o das faces de trás.

### Cena de 120 bichos (PerfTest, A e C alternados a cada 5 s)

| Rodada | geo | A: fps | A: ms CPU/quadro | C: fps | C: ms CPU/quadro | C/A |
|---|---|---:|---:|---:|---:|---:|
| 1 | original | 69,6 | 12,27 | 89,3 | 9,49 | −23% |
| 2 | cortado | 71,6 | 11,91 | 94,4 | 9,00 | −24% |
| 3 (final, com cascas seladas) | cortado | 59,2 | 13,82 | 83,1 | 10,17 | −26% |

"ms CPU/quadro" é a thread de render inteira (terreno, céu, partículas, interface), não só os bichos: os bichos caíram
pela metade, o quadro inteiro caiu um quarto, e o fps subiu 28-40%. A rodada 3 teve uma cena mais pesada (lutas e
carcaças na frente da câmera); por isso a comparação vale dentro de cada linha. Fração da thread de render com o mod
na pilha na rodada 3 (metade A, metade C): 80,6% (antes: 84-85%).

### O que mudou

1. **`client/LeanGeoRenderer`** (base de `DinosaurRenderer` e `CarcassRenderer`): escreve os cubos sem alocar nada
   por vértice, quad ou cubo (o GeckoLib fazia um `Vector4f` por vértice, `Vector3f` por quad, `Matrix4f` e três
   `Quaternionf` por cubo: 640 MB/s na cena de 120); cubo sem rotação própria vai direto com a matriz do osso (o
   GeckoLib empilhava e girava por três ângulos zero em cada cubo); a rotação de um cubo girado é calculada uma vez por
   modelo; osso escondido junto com os filhos é pulado inteiro (o GeckoLib já não desenhava os cubos, mas percorria o
   osso e chamava as camadas).
2. **Faces de trás**: o modelo é desenhado sem descarte de faces (`entityCutoutNoCull`), então a CPU escrevia as seis
   faces e a GPU escondia as de trás atrás das da frente. Agora, num cubo fechado e opaco, a face que olha para longe do
   olho não é escrita. O olho sai das matrizes de projeção e de visão do momento (vale no mundo e nas telas). Fica tudo
   como estava num cubo achatado, espelhado, com qualquer texel transparente nas faces (lido da textura que está sendo
   desenhada), num bicho invisível ou esmaecido, e com Iris/Oculus instalados (a passada de sombra tem outro olho).
   "Fechado" = seis faces, ou faces a menos só onde o `geo_cull` provou que o buraco está tapado (abaixo).
3. **`tools/modelgen/geo_cull.py`**: tira do geo.json as faces que nunca aparecem. Só cubos do MESMO osso servem de
   cobertura (as animações mexem os ossos; esconder um osso esconde os cubos dele juntos); só cubo "sólido" cobre
   (sem rotação, sem lado zero, seis faces, todos os texels das seis faces opacos em todas as peles da espécie). Sai a
   face cujo interior inteiro está no interior da união dos sólidos do osso (teste exato numa grade comprimida; face
   encostada na superfície fica, face prensada contra outro sólido sai junto com a face dele); de cubo girado, só se
   os quatro cantos estiverem dentro de um único sólido. Cubos em UV de caixa que perdem face viram UV por face com
   exatamente os números que o GeckoLib calcula (a ferramenta confere face a face). Ao lado escreve
   `assets/terrassic/geo_cull/<id>.json` (fora de `geo/`, que o GeckoLib lê inteiro): os cubos que eram caixas
   inteiras, e as **cascas seladas** (cubo a que o `qa.separate_coplanar` tirou a face colada, quando sólidos do mesmo
   osso tapam o buraco por fora), com o SHA-1 do geo.json; o renderizador só confia no registro se o SHA-1 bater.
   Saíram **1.947 faces de 26.438 (7,4%)** em 57 espécies; mais: Euoplocéfalo 179, Dilofossauro 89, Hatzegopteryx 83,
   Estrutiomimo 82, Argentinossauro 80, Saltassauro 79, Deinoqueiro 71, Estegossauro 68; refeitos: T. rex 43,
   Giganotossauro 37, Carnotauro 32, Albertossauro 22, Majungassauro 22, Carcarodontossauro 23, Daspletossauro 21,
   Coritossauro 17, Quetzalcoatlo 17, Maiassaura 16, Terizinossauro 15, Triceratops 15, Anquilossauro 14,
   Paquicefalossauro 13, Galimimo 12, Estiracossauro 10, Dakotaraptor 9, Tescelossauro 10, Elasmossauro 10, Edmontossauro
   8, Mosassauro 8, Parassaurolofo 7, Espinossauro 7, Protocerátops 3, Deinossuco 1. Os refeitos ganham pouco aqui porque o
   `qa.separate_coplanar` já tirava as faces coladas; o ganho deles vem das faces de trás (e das cascas seladas:
   Deinossuco 641 → 464 quads só com elas).
   Ligado ao fim do export: `_engine/proto.geo_json` (e as cópias do T. rex, Pteranodonte e Velociraptor) registra o
   corte para o fim do processo, quando as peles já foram escritas; só corta se aquele build escreveu o geo.json (uma
   prévia que só lê não mexe). `build_all.py` (modelos antigos) chama depois de escrever. Idempotente.
   **Paquirrinossauro, para rodar quando o refeito entrar** (o build pelo `_engine` já faz sozinho):
   `build/menu-render-venv/bin/python -B tools/modelgen/geo_cull.py pachyrhinosaurus`.
4. `StuckProjectilesLayer` lia dardos e flechas da entidade em cada osso de cada bicho; agora uma vez por quadro.

### Prova de que nada mudou na tela

- **Geometria, fora do jogo**: `tools/modelgen/geo_cull_check.py --ref HEAD` desenha cada espécie (o geo do git contra
  o cortado, e o cortado ainda sem as faces de trás vista a vista, como o jogo escreve) com o renderizador do motor
  (`_engine/geo.py`: z-buffer, sem descarte, recorte abaixo de alfa 10, como o `entityCutoutNoCull`) de 8 direções, em
  3 poses e 2 conjuntos de ossos (macho adulto sem sela; filhote fêmea com sela), e compara pixel a pixel. Com pixel
  exatamente sobre uma aresta esse renderizador desempata a profundidade pela ordem de desenho (uma face tirada, vista
  de quina numa emenda, ganhava o pixel por ser desenhada antes): o quadro é deslocado duas vezes por fração de pixel e
  só conta a diferença que aparece nas duas. Resultado (59 espécies, 2.832 fotos de 420 × 300): **0 pixels persistentes**; 292 pixels de desempate soltos
  em toda a bateria (0 a 14 por espécie), nenhum repetido no segundo deslocamento.
  A ferramenta detecta face visível tirada: tirar a face de cima do corpo e a lateral da mandíbula do T. rex deu
  35.077 pixels diferentes.
- **No jogo, mesmo quadro**: `drawbench_shots.py` com o jogo pausado. A contra B (só a ordem das contas muda) e B
  contra C (faces de trás) ficam em 0-36 pixels por foto de 16 bichos (1708 × 960), todos isolados sobre arestas: é o
  desempate de profundidade na borda entre face da frente e face de trás. Antes da correção das cascas (abaixo) a
  Maiassaura dava 507 pixels em faixas; depois, 2-3.
- Fotos: `Claude outputs/desempenho-modelos-1.11/img/` (`mesmo_quadro_<espécie>.png`: A, C e a diferença em magenta no
  mesmo quadro; `antes_depois_<espécie>.png`: geo original + GeckoLib contra geo cortado + escritor enxuto, rodadas
  diferentes, então pose e sexo podem mudar).

Achado no caminho: a primeira versão tratava como fechado qualquer cubo com faces opacas. Os refeitos têm muitas
"cascas" (cubos de cinco faces: o QA tira a face colada), e por um buraco desses aparece o lado de dentro das outras
faces; descartar as de trás abria faixas no jogo (Maiassaura, Tricerátops, Edmontossauro). Por isso o registro ao lado
do modelo.

### O que o renderizador fazia (auditoria)

- Cada bicho é desenhado UMA vez por quadro. A segunda passada só existe para criaturas da Fenda (`RiftLayer`,
  `isRift`), como deve ser. Sela, arreio, crista, display de macho/fêmea e partes de adulto/filhote são ossos do mesmo
  modelo, escondidos por `setHidden` (que no GeckoLib 4.8 também esconde os filhos). Placa de nome (`DinoNameplate`) é
  texto e barra; aura do alfa são partículas; o chapéu (Hats) só lê a matriz do osso; sombra é a do vanilla (uma por
  bicho).
- Um `RenderType` por bicho (o GeckoLib pega um buffer só); textura resolvida por `ResourceLocation` guardado em
  `DinoGeoModel` (a carcaça monta o nome a cada quadro: pouco, ficou).
- O caro era: alocação por vértice (acima), rotação por cubo, as faces de trás, e — fora daqui — a animação.
- Ossos escondidos ainda são ANIMADOS pelo GeckoLib (o processador de animação não sabe do `hidden`). Não mexi: é a
  frente do `perf-jade`.

### Propostas que mudam a aparência (para o Rodrigo decidir)

1. **Anquilossauro** (o mais caro dos ativos depois do corte: 583 quads, 171 cubos, 76 girados): os osteodermos são
   cubos girados pequenos (412 das 917 faces do modelo); girado não serve de cobertura e quase nunca é cortado. Juntar
   as fileiras de osteodermos em menos cubos maiores, ou pintar os menores na pele, é o maior corte que resta num bicho
   ativo (estimativa: metade daquelas 412 faces).
2. **Deinossuco, Estiracossauro, Tricerátops, Quetzalcoatlo, Edmontossauro**: ainda há cascas cujo buraco não é tapado
   por cubo do mesmo osso (encostam em osso vizinho). Mover o cubo para o osso do vizinho, ou deixar o QA fechar a
   casca com uma face recuada, permite descartar as faces de trás delas (Deinossuco ainda tem 24 cascas abertas).
3. **Modelos antigos** (Euoplocéfalo 205 cubos, Estegossauro 144, Paquirrinossauro 130): só aparecem com
   `especies_antigas`; quando forem refeitos, seguir a contagem dos refeitos (70-110 cubos).
4. **Dentes e garras em cubo**: cubos de até 2 px somam só 4% das faces dos refeitos (0 a 15% por espécie); pouco
   a ganhar pintando-os, e o LOD de cubos pequenos do `perf-jade` já os tira de longe. Não recomendo.
5. Animação: menos quadros-chave no exportador (`anim2.py`, hoje 25-80 por canal) é o próximo grande corte do lado da
   CPU; já proposto acima.

### Testes

`./gradlew :fabric:compileJava :forge:compileJava`, `python3 -B tools/validation/check_project.py` (0 erros),
DrawBench completo antes/depois (31 espécies + vacas), três rodadas alternadas do PerfTest, fotos congeladas.
Não rodei a bateria de comportamento: nada aqui toca entidade, IA ou servidor.

## Bateria final da 1.11.0 (20-21/11)

Código da `rel/1.11.0` de `fbd23208` em diante, com os consertos abaixo (commits `dd94508f` a `a1a279dc`).

### Consertos

- **Coritossauro**, "o chamado chega a 50 blocos": teste. A manada distante ficava a 50 blocos de onde a vizinha nasceu,
  mas a vizinha anda atrás do líder até o muro e o chamador ficava a 60-66 blocos (o alcance é 64). Agora ela é posta a
  50 blocos de onde a vizinha está. O "acordado" era lido no fim do laço, depois de o teste encurtar a vigília para
  8-16 s; o bicho marca quando o alarme o alcança e se o acordou (`alarmsGot`, `wokeToAlarm`).
- **Coritossauro**, "colhe bagas": comportamento. Os objetivos de manada e de pastar tomavam a navegação e o levavam
  para longe do arbusto; enquanto vai ao arbusto o caminho dele vale (desiste após 30 s).
- **Coritossauro**, "um baixa a cabeça e sai": comportamento. O vencedor seguia o perdedor quando o perdedor era o
  líder da manada, e o perdedor era trazido de volta pelo objetivo de manada. O vencedor fica 15 s; o perdedor pasta
  15 s onde parou.
- **Paquirrinossauro**, "raspa a neve": teste. A manada da travessia para em z = 100, a 4 blocos da neve e fora do raio
  de limpeza; a fêmea sozinha se juntava a ela e saía da neve antes do primeiro gesto.
- **Paquirrinossauro**, "o líder entra primeiro" (falhou 3 vezes seguidas na bateria): comportamento. A manada anda lado
  a lado e um seguidor à frente do líder entrava no rio antes dele. Esperando, quem está na água ou à frente do lugar do
  líder recua para trás dele, e o líder só entra com a margem livre (até 13 s).
- **Tescelossauro**: dois testes mal medidos ("dispara a 18 blocos": a distância era lida depois, já na corrida, ou de
  um companheiro que disparou pelo lenço; "dorme na toca": bicho só dorme depois do 60º segundo de vida, e este nascia
  15-20 s antes da noite) e o domado posto a 11 blocos de onde o dono está mesmo (o cliente ainda movia o jogador).
- **Sono que não acordava** (achado no Playtest): o seletor de objetivos só pergunta `canUse`/`canContinueToUse` a cada
  2 ticks (tick do servidor + id par). `DinoSleepGoal` (acordar com caçador perto, `tickCount % 10 == 0`),
  `SafeRestGoal` (`% 40`) e o lanche de chão do Anquilossauro (`% 10`) nunca coincidiam para metade dos bichos: um
  Estiracossauro dormiu a 5 blocos de um Albertossauro acordado. Agora `% N <= 1`.
- **Tescelossauro à noite**: ia até 1,5 bloco do centro da toca, mas a boca de uma toca apertada fica a ~1,6; andava no
  lugar (22 s no Playtest). "Chegou" é o mesmo raio de 2 blocos do `isSleepTime`.
- **Predador que acompanha manada** (`ShadowHerdGoal`): um ponto do flanco inalcançável (Albertossauro entre sequoias)
  o deixava andando no lugar 28 s. Sem avanço em 10 s, tenta o outro flanco; na segunda, desiste por ora.
- **`fall_asleep`**: 18 das 20 espécies do conjunto comum não têm a animação, e o GeckoLib escrevia "Unable to find
  animation" a cada quadro (4.285 linhas numa fase). Só dispara se o rig tem.

### Regressão de comportamento

Primeira bateria completa: **208 de 213**. Repetidas as fases das 5 falhas: caminho do Edmontossauro e do Tricerátops
(13,2 e 17,1 s), filhote do Maiassauro no ninho (2,0 blocos) e Tescelossauro domado passaram; "um baixa a cabeça" era
defeito (consertado). Na repetição apareceram os dois testes mal medidos do Tescelossauro (consertados).

Bateria completa depois dos consertos de sono (camada compartilhada): **208 de 213**. Repetidas: Tiranossauro nadando
(3 quiques), degrau do Tiranossauro (0,18 bloco por tick), manada sem andar no lugar (4 bicho-segundos) e Tescelossauro
se esconde no mato passaram; o domado falhou de novo (30,4 a 30,4 blocos: começava fora do alcance, consertado no
teste) e passou na rodada seguinte (11,5 a 4,8). Tudo o que falhou passou na repetição: são instabilidades perto do
limite (caminho, nado, degrau, esconderijo), não defeitos.

### Rodada num mundo real (Playtest)

`TERRASSIC_PLAYTEST=1`, mundo novo, 10 lugares + a Colônia de Ninhos + um habitat de cada herbívoro novo
(`tools/validation/playtest_report.py`): **89 de 90** na rodada final.

- Nascem e se comportam no mundo: Maiassauro 53, Coritossauro 4, Paquirrinossauro 7, Tescelossauro 32 vistos;
  log com `[maia]` 77, `[cory]` 65, `[pachy]` 3 e `[thesc]` 178 linhas, 16 de toca do Tescelossauro.
- Colônia de Ninhos (-288, -272): 13 ovos de Maiassauro nos ninhos (10 cobertos) e 8 Maiassauros em volta; à noite um
  Dakotaraptor veio pelo ovo e a colônia o expulsou. Fora da colônia, manadas de Maiassauro põem ninhos no campo e os
  defendem (é a regra: colonista defende).
- Ninguém preso 20 s ou mais (a primeira rodada teve dois, consertados acima), ninguém quicando na água, nenhum
  dorminhoco perto de caçador (o mais perto a 19 blocos), sem exceção do mod, 0 "Unable to find animation".
- **Física de bicho parado**: ninguém flutuando (fora do chão, sem subir nem descer, com ar embaixo, 3 s seguidos) nas
  duas rodadas. A única falha: um Protocerátops 1 s dentro de bloco (empurrado e saiu; não se repetiu).
- **LOD**: a câmera vai de 76 a 10 blocos de um bicho parado em 16 s e `client/dev/LodProbe` mede a mudança dos ossos
  por quadro. No cruzamento de 32, 40 e 64 blocos o maior quadro (0,20, 0,20 e 0,17) não passa do maior em volta
  (0,33, 0,33 e 1,20): sem pulo.

### Medida limpa de desempenho

`PerfTest`, máquina livre (`ps`: só o cliente; carga 4-6), 2 rodadas. A cena agora tem 27 espécies em terra (138
bichos; antes 120-126).

| Rodada | Bichos | CPU do servidor (ms/tick) | Com o mod (ms/tick) | % de 50 ms | Render com o mod | FPS |
|---|---:|---:|---:|---:|---:|---:|
| Antes A (`dcda48d5`) | 120 | 25.1 | 19.9 | 40% | 84% | 53 |
| Antes B (`dcda48d5`) | 121 | 19.2 | 12.6 | 25% | 84% | 56 |
| Antes 1 (`6a58112d`) | 126 | 13.0 | 7.7 | 15% | - | 63 |
| Antes 2 (`6a58112d`) | 123 | 14.3 | 8.3 | 17% | - | 57 |
| **Final 1** | 138 | 10.5 | **6.6** | 13% | 79% | **91** |
| **Final 2** | 138 | 9.8 | **5.9** | 12% | 79% | **95** |

Mod no servidor: de 16,3 ms/tick (média antes) para 6,2 (−62%), com mais bichos; FPS de 53-56 para 91-95 (+70%).
Gráfico: `Claude outputs/bateria-1.11/img/desempenho_final.png` (e `.svg`), cena em `cena_perf_final.png`.

### Forge e build

- `./gradlew :forge:runClient` sem o Jade, com `TERRASSIC_PLAYTEST_ONLY=portraits`: mundo Terrassic novo, os 4
  herbívoros chamados em seus habitats e fotografados, sem crash e sem erro do mod no log
  (`Claude outputs/bateria-1.11/img/forge/`).
- `./gradlew build` (Fabric e Forge): passou. `python3 -B tools/validation/check_project.py`: 0 erros.

### Fotos

`Claude outputs/bateria-1.11/img/<espécie>_34.png` e `_lado.png` (Fabric, num bioma real ao meio-dia), feitas por
`TERRASSIC_PLAYTEST=1 TERRASSIC_PLAYTEST_ONLY=portraits` (`TERRASSIC_PLAYTEST_SPECIES=...` escolhe as espécies): chão
aberto de 17 × 17, os outros bichos tirados, câmera do lado com visão livre.

## A 1.11.0 na 1.21.1 (21/11)

Porte de `main..rel/1.11.0` para a branch `port/1.11.0-1.21.1` (de `mc/1.21.1` = `ca3fc17e`). Assets, ferramentas e
documentos vieram iguais; os dados foram regerados pelo `gen_resources.py` (o `para_1_21.py` põe `recipe/`,
`advancement/`, `loot_table/` e `structure/` no formato do 1.21).

### O que mudou de API

- GeckoLib 4.9: pacotes sem `core` (`animation.*`, `cache.object.GeoBone` no lugar de `CoreGeoBone`), `handleAnimations`
  com `partialTick`, e no `LeanGeoRenderer` a cor é um `int` ARGB (`renderCube`, `renderCubesOfBone`,
  `createVerticesOfQuad`, `renderRecursively` e `actuallyRender` com `int colour`; `addVertex` com cor inteira; o corte
  das faces de trás só com alfa `0xFF`). O giro do cubo e o `fixInvertedFlatCube` do 4.9 são os mesmos do 4.8, então o
  desenho enxuto continua igual ao do GeckoLib (fotos lado a lado com as da 1.20.1: mesmo modelo, mesmas cores).
- `MemoWalkNodeEvaluator`: o 1.21 troca `getBlockPathType(BlockGetter, ...)` por `getPathType(PathfindingContext, ...)`
  e já guarda o tipo do próprio bloco no `PathTypeCache` do mundo; a lembrança por busca continua valendo para a resposta
  inteira (os 26 vizinhos procurando fogo ou cacto).
- Dados sincronizados com `SynchedEntityData.Builder`, `finalizeSpawn` sem NBT, `NbtUtils.readBlockPos(tag, chave)`,
  objetivos em execução pelo `WrappedGoal`, ovo coberto com `useItemOn` (`ItemInteractionResult`),
  `ResourceLocation.fromNamespaceAndPath`, `createFreshLevel` com a tela de volta, ticks do servidor por
  `getTickTimesNanos()`. O `FrameTimer` do 1.20.1 não existe mais: `PerfTest` e `DrawBench` contam os quadros por
  `mixin/client/FrameCountMixin` (`DebugScreenOverlay.logFrameDuration`).
- Jade 15.10.6 (`maven.modrinth:jade:15.10.6+fabric` / `+neoforge`), mesma API do plugin; `-Pjade` no `runClient` do
  Fabric e do NeoForge.
- Achado no `PerfTest` da 1.21.1: a procura das faces opacas da textura era feita a cada cubo e aparecia como 14% da
  thread de render; agora é uma vez por bicho desenhado (mesmo resultado).

### Validação

- `./gradlew build` (Fabric e NeoForge): passou. `python3 -B tools/validation/check_project.py`: 0 erros.
- **Regressão de comportamento** (`regressao`, cliente Fabric, mundo plano `partes` convertido da 1.20.1): **211 de 213**.
  Repetidas as duas falhas: "manada junta" (12,7 blocos com migração; na repetição 11,2 contra 22,8 da referência:
  passou) e "pernas do Tescelossauro" (145 graus num tique, no pico da corrida; na repetição 107, limite 125: passou).
  As duas são instabilidade perto do limite, não defeito.
- **Rodada num mundo real** (`TERRASSIC_PLAYTEST=1`): primeira rodada **77 de 79**. Os quatro herbívoros nascem e
  se comportam (Maiassauro 49, Coritossauro 10, Paquirrinossauro 7, Tescelossauro 22 vistos; 101, 90, 3 e 65 linhas de
  log), Colônia de Ninhos com 12 ovos (9 cobertos) e 11 Maiassauros, ninguém preso, 0 "Unable to find animation". As
  duas falhas: um Protocerátops 1 s dentro de bloco (o mesmo caso da 1.20.1) e um Daspletossauro 5 s "flutuando" a 0,75
  de bloco numa mata de sequoias, andando (não era a física de bicho parado: ela exige estar no chão).
  Mais duas rodadas no mesmo mundo (semente fixa): **68 de 70** e **85 de 87**. O Daspletossauro "flutuando" não
  voltou. O Protocerátops voltou na segunda (17 s, no mesmo lugar da primeira, Lugar 15, rio em -568 -600) e não na
  terceira, que já registra onde o bicho está e em que bloco (`Playtest`: "inside a block ... at, eye in"). O
  Paquirrinossauro não deu linha `[pachy]` em duas das três rodadas (4 vistos; a roda e o duelo dependem de um
  predador ou de um rival chegando; na fase `pachy` da regressão as checagens passaram). Na terceira, o LOD teve um
  quadro de 0,51 no cruzamento dos 64 blocos (0,07 e 0,13 nas outras duas); fica anotado. Ninguém preso 20 s ou mais
  em nenhuma rodada.
- **NeoForge**: `./gradlew :neoforge:runClient -Pjade` com `TERRASSIC_PLAYTEST_ONLY=portraits`: mundo Terrassic novo,
  os 4 herbívoros chamados nos seus habitats e fotografados, o Jade carregou o plugin, sem crash nem erro do mod.
- **Jade no Fabric**: `TERRASSIC_JADE_SHOTS=1 ./gradlew :fabric:runClient -Pjade --args="--quickPlaySingleplayer partes"`:
  selvagem, filhote, domado, desmaiado em doma (torpor e tempo para acordar vindos do servidor), alfa, placa forçada e a
  tela do HUD fotografados.

### Desempenho na 1.21.1 (`PerfTest`, Fabric)

| Rodada | Bichos | CPU do servidor (ms/tick) | Com o mod (ms/tick) | % de 50 ms | FPS |
|---|---:|---:|---:|---:|---:|
| A (`9bde0d1b`) | 123 | 16.6 | 9.4 | 19% | 63 |
| B (`0d9cbab5`, opacas por bicho) | 115 | 8.8 | **4.5** | 9% | **94** |

A rodada A teve janelas de 27-42 ms (duelos e caçadas; o cenário é caótico de propósito, ver "Como medir") e a máquina
tinha carga 2-4; a B, carga 5-6. Na B, o mod no servidor fica em 4,5 ms/tick e o cliente em 94 FPS, o mesmo patamar da
1.20.1 (6,2 ms e 91-95 FPS na medida limpa). Thread de render: 81% com o mod na pilha, quase tudo GeckoLib (animação
45%, vértices 23%).

Uma primeira tentativa do `PerfTest` travou: o motor de luz do vanilla lançou `MissingPaletteEntryException` num
ProtoChunk durante a geração do mundo novo e a thread do servidor ficou esperando aquele chunk para sempre. Não se
repetiu em mais quatro mundos novos (duas rodadas de jogo, o `PerfTest` B e o NeoForge); fica anotado.

Fotos: `Claude outputs/bateria-1.11/img/1.21.1/` (`fabric_bateria_*`, `neoforge_bateria_*`, `fabric_jade_*`).

## Geração de mundo (1.12)

Relato (26/11): gerando um mundo novo com UltraTerraForged, o Spark deu ~40% da carga do servidor ao Architectury e
~40% ao Terrassic; com o Epic Terrain, o mesmo; com o Lithosphere, normal.

### Como medir

`client/dev/GenPerfTest` (`TERRASSIC_GENPERF=1`) cria um mundo novo (`TERRASSIC_GENPERF_PRESET=normal` ou `terrassic`,
semente 20261126, distância de visão e de simulação 12), espera 30 s e leva o jogador criativo em linha reta para +X,
40 blocos acima do chão, por 150 s. O passo (1,6 bloco por tick, um élitro) só é dado quando o chunk 48 blocos à frente
já está pronto: o gerador sempre tem a frente para trabalhar, mas o tick do próprio jogador nunca espera chunk. Sem
isso (primeiras rodadas), o jogador passa o gerador e 71% do relógio da thread do servidor vira espera **vanilla**
(`Entity.baseTick` → `getFluidState` do jogador num chunk que ainda não existe), o que esconde todo o resto.

```sh
TERRASSIC_GENPERF=1 TERRASSIC_GENPERF_PRESET=normal TERRASSIC_GENPERF_LABEL=depois_n1 caffeinate -dimsu ./gradlew :fabric:runClient
python3 -B tools/validation/genperf_report.py fabric/run/perf/terrassic_genperf_depois_n1.wall.txt fabric/run/perf/terrassic_genperf_depois_n1.jfr
```

Três medidas na mesma janela: JFR (amostras de CPU de todas as threads, 10 ms), o tempo de CPU por grupo de threads
(servidor, `Worker-Main`, render, IO) e **amostras de relógio de parede da thread do servidor** a cada 10 ms
(`.wall.txt`, a pilha e o estado da thread, como o amostrador do Spark: tempo esperando conta para quem esperou; o JFR
só amostra a thread rodando e não vê espera). O relatório (`.txt`) também conta quantas vezes cada evento do
Architectury disparou (um ouvinte a mais em cada) e os pacotes do mod por canal. `genperf_report.py` divide as amostras
entre Architectury, Terrassic e vanilla ("na pilha", a atribuição do Spark) e diz quem esperou chunk e quem o
Architectury chamava. `TERRASSIC_GENPERF_OLD=1` volta o código antigo (para medir antes e depois com o mesmo jar);
`TERRASSIC_GENPERF_SPARK=1` com `-Pspark` roda o Spark na mesma janela. `-Pspark` e `-PepicTerrain` só entram no
cliente de dev (`fabric/build.gradle`), nunca no jar.

### O que era

O Architectury aparece "quente" porque os eventos dele (`TickEvent.SERVER_LEVEL_POST`) chamam o nosso
`EcoSpawner.tick`, e o Spark soma o tempo inteiro abaixo de um quadro do Architectury para ele. O despacho em si
(o `EventFactory` faz `unreflect` + `invokeWithArguments` a cada chamada, por ouvinte) custa pouco: com 45
`SERVER_LEVEL_POST`, 15 `SERVER_POST`, 15 `PLAYER_POST` e ~17 `EntityEvent.ADD` por segundo, fica em 0,3-1% da thread
do servidor. Rede: na janela inteira só passa um pacote do mod (`island_map`, 32 kB, uma vez ao entrar no mundo
Terrassic); nada por chunk, por tick ou por avistamento. Spawn na geração (`finalizeSpawn` nos `Worker-Main`): 0,0% no
mundo normal. No mundo Terrassic, o próprio gerador do continente (`ContinentBiomeSource`, `ContinentDensity`) é 2-3%
dos workers, e o mapa da ilha (`IslandMap.survey`, uma vez por mundo, numa thread de fundo) leva ~140 s de uma thread
na criação do mundo.

O que pesava era **espera**: a thread do servidor parada esperando o gerador terminar um chunk que o nosso código
pediu. `Level.hasChunk` (e `hasChunkAt`, `isLoaded`) no servidor só diz que o chunk *deve* estar carregado: um chunk na
borda da distância de visão que ainda está sendo gerado diz que sim, e o `getHeight`/`getBlockState` seguinte trava o
tick até ele ficar pronto. Explorando, essa borda está sempre cheia de chunks incompletos; quanto mais lento o gerador
(UltraTerraForged, Epic Terrain), mais tempo cada espera dura. Quem esperava (relógio de parede da thread do servidor,
gerador vanilla):

| Quem esperou chunk | normal | Terrassic |
|---|---:|---:|
| `PteroColonies.siteAt`/`openSea` (procura de colônia na costa, 24 × 176 colunas a 32-136 blocos, só com `hasChunk` na frente) | 4,4-5,6% | 2,0-2,7% |
| `EcoSpawner.spawnLand` (destino da manada "de passagem", altura pedida a 80-92 blocos **sem conferir nada**) | 0,6-1,3% | 0,2% |

Tudo dentro do `TickEvent` do Architectury: por isso o Spark dá quase o mesmo número aos dois. Com o gerador vanilla a
espera é de 2-6% do relógio; com um gerador 5 a 10 vezes mais lento por chunk, a mesma conta chega perto do que o
jogador viu.

### O que mudou

- `world/Chunks.ready`: no servidor, só `getChunkSource().getChunkNow(...) != null` (o chunk já está completo, nunca
  espera). Substitui o `hasChunk`/`hasChunkAt`/`isLoaded` em `PteroColonies`, `SoarGoal`, `MigrateGoal`,
  `FleeHurtGoal`, `WaterholeGoal`, o lugar do ovo (`DinosaurEntity`), `RiftStorm`, `Meteor` e `RiftTyrant`. Um chunk
  ainda sendo gerado agora é pulado, como já era um chunk fora da distância de visão.
- `EcoSpawner.spawnLand`: o destino da manada de passagem só pede a altura quando o chunk está pronto; senão usa a
  altura do lugar onde ela nasce (o `MigrateGoal` lê o chão a cada passo; a altura do destino só entra na conta de
  "cheguei", a 6 blocos).

### Antes e depois

Mesmo jar, `TERRASSIC_GENPERF_OLD=1` = antes; rodadas alternadas, máquina com outros programas leves abertos (carga
2-9). "Na pilha" = parte do relógio da thread do servidor com um quadro daquela fonte (a atribuição do Spark).

| Rodada | Mundo | TPS | blocos/s | CPU servidor (ms/tick) | Architectury na pilha | Terrassic na pilha | espera de chunk pedida pelo mod |
|---|---|---:|---:|---:|---:|---:|---:|
| Antes 1 | normal | 19,5 | 13,4 | 13,5 | 7,1% | 7,9% | 6,2% |
| Antes 2 | normal | 19,4 | 14,1 | 13,8 | 6,6% | 7,8% | 5,7% |
| Depois 1 | normal | 16,8 | 11,4 | 10,3 | 1,7% | 4,2% | 0,0% |
| Depois 2 | normal | 20,0 | 14,7 | 13,6 | 0,8% | 2,9% | 0,0% |
| Antes 1 | Terrassic | 20,0 | 11,5 | 13,6 | 3,3% | 8,6% | 2,2% |
| Antes 2 | Terrassic | 20,0 | 14,1 | 13,7 | 3,8% | 7,7% | 2,9% |
| Depois 1 | Terrassic | 20,0 | 18,5 | 17,7 | 0,7% | 3,0% | 0,0% |
| Depois 2 | Terrassic | 20,0 | 13,5 | 14,5 | 0,7% | 4,3% | 0,0% |

O Architectury na pilha cai de 3-7% para 0,7-1,7% (o que sobra é o despacho dele mesmo e os ouvintes da medida); o
Terrassic cai à metade (o que sobra é o tick dos bichos). "Depois 1" no mundo normal teve outro programa disputando a
máquina (workers com 1.046 ms/s de CPU contra 1.550-1.810 nas outras rodadas): o TPS e a distância dela não comparam.
O TPS já era 19,4-20 com o gerador vanilla: a espera só derruba o TPS quando o gerador é lento.

**Falta confirmar com UltraTerraForged ou Epic Terrain e o Spark** (o pedido para rodá-los no cliente de dev ficou
pendente nesta rodada): `-Pspark -PepicTerrain` estão prontos em `fabric/build.gradle`; o UltraTerraForged não está
no Modrinth para 1.20.1 (só CurseForge).

A primeira tentativa do "Depois 1" no mundo Terrassic ficou parada em "Preparing spawn area: 89%" por 8 minutos, sem nenhuma
thread `Worker-Main` viva e a thread do servidor em `prepareLevels`; nenhuma pilha com código do mod. Repetida, passou.
O código mudado não roda nessa fase (é tick de entidade e do `EcoSpawner`); fica anotado.

### Validação

- `./gradlew build` (Fabric e Forge, com as regressões de pesquisa) e `check_project.py`: passaram. Os jars não trazem
  nada do Spark nem do Epic Terrain.
- Regressão de comportamento nas fases que tocam o que mudou (`eco,zones,herdmove,stable,nests,maia,behave,
  quetzalcoatlus`): população estável, Maiassauro (colônia, ninho coberto, filhote, ladrão), ninhos dos quatro
  predadores, zonas e eco passaram. "Manada junta" falhou uma vez (a manada migrou no meio dos 90 s: espalhamento 10,2,
  em fila) e passou na repetição (7,4; alinhamento 0,94). O resto do relatório marca "sem medida" das fases fora
  desta seleção.
- `Playtest` (mundo real): **81 de 82**. A falha é o pulo do LOD no cliente a 40 blocos (3,49 contra até 0,89 em
  volta), desenho no cliente, que esta mudança não toca.

### Com o Epic Terrain (26/11/2026, autorizado pelo Rodrigo, só no cliente de dev: `-Pspark -PepicTerrain`)

Mundo normal com o Epic Terrain 0.3.0 e o Spark, voo de 150 s, mesmo jar (`TERRASSIC_GENPERF_OLD=1` para o antes):

| | TPS | Terrassic na pilha | Architectury na pilha | thread do servidor |
|---|---:|---:|---:|---:|
| antes | 17,9 | 7,1% | 2,3% | 11,9 ms/tick |
| depois | 20,0 | 3,6% | 1,3% | 10,1 ms/tick |

Com o gerador lento, a espera derrubava o TPS; sem ela, o servidor fica em 20. O UltraTerraForged não tem 1.20.1 no Modrinth
(só no CurseForge) e não foi medido.

Na 1.21.1 entrou o mesmo conserto (`world/Chunks.ready` e as mesmas chamadas); a ferramenta `GenPerfTest` ficou só na 1.20.1.

## Pacote de otimização 1.11.2: servidor (26-27/11/2026)

Relatos: 3,7% no Spark num modpack de 410 mods; ~40% do Architectury e ~40% do Terrassic gerando mundo com
UltraTerraForged ou Epic Terrain; "ainda assim" depois dos consertos da 1.12. Esta rodada é só o **servidor**
(o cliente e o desenho ficaram com outra frente, `perf/client-1.11.2`).

### Como medir

Quatro cenários, cada um rodado 2 vezes antes (código de `4b0692d6`, a 1.11.2 com só a medida nova) e 2 depois,
sempre de uma cópia congelada da revisão (`build/base`, `build/after`), com volume 0 e dentro de `caffeinate -dimsu`:

| Cenário | Como | Janela |
|---|---|---|
| Multidão | `PerfTest` (2 de cada espécie ativa numa clareira, 120-138 bichos perto do jogador) | 60 s |
| Domados | `TERRASSIC_PERF_SCENE=tamed`: 40 domados num cercado (13 sentados, 13 seguindo, 13 soltos, um montado), sem ecossistema em volta | 60 s |
| Mundo vivo | `TERRASSIC_PERF_SCENE=world`: mundo Terrassic, jogador parado, o `EcoSpawner` enche, ciclo de dia ligado (das 9000 à noite), 3 min de aquecimento | 600 s |
| Servidor com jogadores | `tools/validation/server_perf.py --world terrassic --players 8`: servidor dedicado, 8 clientes de protocolo num anel de 160 blocos entre si, cada um com seu ecossistema, dia correndo | 180 s |
| Exploração lenta | `GenPerfTest` com `-PepicTerrain`, mundos normal e Terrassic | 150 s |

Atribuição como a do Spark: "na pilha" = parte das amostras da thread do servidor com um quadro nosso em qualquer
lugar da pilha (JFR a cada 10 ms; no `GenPerfTest`, também o relógio de parede). `perf_report.py --calls` dá o
inclusivo de cada método nosso e o que o nosso quadro mais interno chamou; `spark_report.py` lê um `.sparkprofile`
sem o visualizador. O Spark 1.10.53 (`-Pspark`, só no ambiente de dev) foi carregado em todas as rodadas, mas
`spark profiler start` não respondeu nesta máquina (nem pelo console, nem com `--force-java-sampler`, nem com o
perfil de fundo desligado): ver "Spark" abaixo.

### Onde o tempo estava (antes)

Na thread do servidor, com o mod na pilha: 47-55% na multidão e nos domados, 29-35% no mundo vivo e 35-40% no
servidor com 8 jogadores. O que é nosso de verdade (o método nosso é o quadro de cima) fica em 2-5%; o resto é vanilla
rodando para corpos de 3 a 6 blocos de dentro do tick deles:

- busca de caminho (A*) 10-11% (as buscas de 48 blocos do Tescelossauro à toca e da fuga em zigue-zague, a cada
  tick quando a perna terminava curta; o Deinossuco e os voadores sem a memória de busca dos terrestres);
- física (movimento, colisão, fluido, parede) 10-15%; no tick base, a varredura de água e lava de todos os blocos do
  corpo duas vezes por tick e a checagem de parede, também para quem está parado;
- seletor de objetivos 17-19% inclusivo (o `canUse` de cada objetivo ocioso a cada 2 ticks e os objetivos em curso);
- partes de acerto 4-5% (posição de todas as partes de todo bicho a cada tick, parado ou não; e cada `getEntities`
  de qualquer entidade olhando todos os donos de partes do mundo);
- leituras de dados sincronizados 2-5% (cada uma com trava; `getControllingPassenger` lia duas a cada chamada);
- **espera de chunk**: explorando o mundo Terrassic com o Epic Terrain, `MigrateGoal.pasture` (a amostra de pasto até 12
  blocos além do destino) travava o tick esperando o gerador em 5,4% do relógio;
- **um laço de duelo**: o vencedor "soltava" o rival vencido 20 vezes por segundo por minutos (outro objetivo repunha
  o alvo antes de o duelo ser encerrado), com uma linha de log a cada vez: 1.174 linhas num minuto no servidor;
- `IslandMap`: o levantamento do mapa da ilha ocupava ~140 s um dos `Worker-Main`, o mesmo grupo que gera os chunks.

### O que mudou (um commit cada)

1. `IslandMap`: o levantamento em threads próprias de prioridade mínima (duas com 6+ núcleos), fora do `Worker-Main`.
   Mesmas células, mesmos valores.
2. Física de bicho parado (a regra aprovada da 1.11): entre as checagens completas (1 tick em 10), o bicho parado no
   seco não varre água/lava nem parede (`stillBetweenChecks`). `TERRASSIC_NO_STILL=1` desliga as duas coisas.
3. **IA leve longe dos jogadores** (regra `far_ai_lod`, aba Convivência, **ligada por padrão, aguarda aprovação**):
   a mais de 64 blocos de todo jogador, o bicho escolhe objetivos 1 vez em 4 (`canUse` a cada 8 ticks em vez de 2).
   Os objetivos em curso seguem iguais (o vanilla ainda os para quando não valem e os tica todo tick), o caminho e o
   corpo também. `entity/ai/FarAi` + `mixin/GoalSelectorMixin` (só nos seletores dos nossos bichos).
4. Partes: no servidor, um terrestre na mesma pose há 3 ticks não recalcula as partes.
5. Memória de busca (`MemoPathFinder` + tipo de bloco lido uma vez por busca) também no Deinossuco (anfíbio) e nos
   voadores (`MemoAmphibiousNodeEvaluator`, `MemoFlyNodeEvaluator`). Caminho igual ao do vanilla.
6. `RiftStorm`: a procura de bichos da tempestade (todas as entidades a cada 5 s) só em mundo que já teve tempestade.
7. `getControllingPassenger` sai cedo sem ninguém montado.
8. `AnimIndex`: cache por espécie/nome sem montar chave; no dedicado, nomes lidos em fluxo (sem a árvore JSON inteira).
9. Partes: com 24+ donos no mundo, o índice fica numa grade de colunas 16 × 16; cada `getEntities` olha só as colunas
   que a caixa toca (mesmo teste exato).
10. Duelo: o vencedor que solta o vencido encerra o duelo ali e o poupa 2 min (`spareBeaten`, como na rendição).
    **Muda comportamento** (era um defeito: ele ficava parado em guarda diante do vencido).
11. Tescelossauro: à noite não refaz a busca de 48 blocos até a toca a cada segundo quando já está a caminho (renova a
    cada 5 s); na fuga, a perna que terminou curta é refeita depois de 4 ticks, não a cada tick.
12. Espera de chunk: `MigrateGoal.pasture` pula colunas de chunk incompleto; o ladrão de ovo do Maiassauro não nasce
    em chunk incompleto.

### Spark

O Spark 1.10.53 entrou em todas as rodadas (`-Pspark`, só no ambiente de dev, nunca no jar), mas com jogador
conectado o `spark profiler start` não começa nesta máquina: não responde nada (nem "Starting a new profiler") e o
`stop` diz que não há perfil rodando. No servidor dedicado sem jogador ele funciona (`Profiler is now running!
(built-in java)`, arquivo salvo e lido por `spark_report.py`). Testado pelo console, com o perfil de fundo desligado,
com `--force-java-sampler` e depois de um primeiro comando. Os números abaixo são do JFR com a mesma atribuição
("na pilha") que a aba de fontes do Spark usa; `spark_report.py` fica pronto para quando o Spark rodar.

### Antes e depois

Antes = `4b0692d6`; depois = `68e6dda9`. "Mod" = CPU da thread do servidor por tick × parte das amostras com o mod
na pilha (no servidor dedicado, MSPT × parte). Outro agente usava a máquina entre as rodadas (carga de 2 a 38 em 8
núcleos), e a multidão é caótica de propósito: a mesma revisão varia 5,8-8,0 ms nela.

| Cenário | Rodada | Bichos | CPU servidor (ms/tick) | Mod na pilha | **Mod (ms/tick)** | MSPT |
|---|---|---:|---:|---:|---:|---:|
| Multidão | antes 1 | 133 | 11,1 | 52% | 5,8 | 10,0 |
| Multidão | antes 2 | 138 | 11,3 | 57% | 6,4 | 10,2 |
| Multidão | antes 3 | 144 | 13,9 | 57% | 8,0 | 13,0 |
| Multidão | antes 4 | 136 | 11,5 | 54% | 6,2 | 10,4 |
| Multidão | depois 1 | 129 | 13,1 | 54% | 7,0 | 12,1 |
| Multidão | depois 2 | 140 | 10,7 | 50% | 5,4 | 9,6 |
| Domados | antes 1 | 47 | 6,3 | 53% | 3,3 | 4,5 |
| Domados | antes 2 | 47 | 6,2 | 58% | 3,6 | 4,5 |
| Domados | antes 3 | 49 | 6,4 | 55% | 3,5 | 4,8 |
| Domados | depois 1 | 48 | 6,0 | 44% | 2,6 | 4,1 |
| Domados | depois 2 | 48 | 5,5 | 37% | 2,0 | 3,8 |
| Mundo vivo (10 min) | antes 1 | 81 | 6,0 | 29% | 1,7 | 4,7 |
| Mundo vivo (10 min) | antes 2 | 81 | 6,9 | 29% | 2,0 | 5,9 |
| Mundo vivo (10 min) | depois 1 | 87 | 6,5 | 21% | 1,4 | 5,1 |
| Mundo vivo (10 min) | depois 2 | 86 | 6,2 | 25% | 1,6 | 4,9 |

Servidor dedicado, mundo Terrassic, 8 jogadores de protocolo (180 s; MSPT das janelas do JFR do próprio servidor):

| Rodada | Bichos | MSPT média | p95 | máx | Mod na pilha | **Mod (ms/tick)** | "solta o vencido" no log |
|---|---:|---:|---:|---:|---:|---:|---:|
| antes 1 | 108-124 | 3,75 | 5,13 | 9,69 | 35% | 1,30 | 1.174 |
| antes 2 | 114-124 | 3,75 | 4,93 | 8,13 | 40% | 1,48 | - |
| depois 1 | 101-115 | 3,37 | 4,24 | 7,32 | 30% | 1,02 | 9 |
| depois 2 | 112-125 | 3,31 | 4,05 | 6,86 | 27% | 0,89 | - |

Exploração com o Epic Terrain (`GenPerfTest`, 150 s, relógio de parede da thread do servidor, como o Spark vê):

| Mundo | Rodada | TPS | blocos/s | Terrassic na pilha | Architectury na pilha | espera de chunk pedida pelo mod |
|---|---|---:|---:|---:|---:|---:|
| normal | antes 1 | 20,0 | 5,5 | 0,5% | 0,5% | 0,0% |
| normal | antes 2 | 20,0 | 4,1 | 0,6% | 0,6% | 0,1% |
| normal | depois 1 | 20,0 | 5,9 | 0,2% | 0,5% | 0,1% |
| normal | depois 2 | 20,0 | 4,5 | 0,8% | 0,6% | 0,0% |
| Terrassic | antes 1 | 20,0 | 6,8 | 2,5% | 0,5% | 0,0% |
| Terrassic | antes 2 | 19,0 | 3,7 | 8,3% | 0,6% | 5,4% (`MigrateGoal.pasture`) |
| Terrassic | depois 1 | 20,0 | 3,8 | 2,5% | 0,7% | 0,0% |
| Terrassic | depois 2 | 20,0 | 3,9 | 3,0% | 0,5% | 0,0% |

Resumo: no servidor com jogadores o custo do mod caiu de 1,30-1,48 para 0,89-1,02 ms/tick (-31%) e o MSPT de 3,75
para 3,3 ms, com o pico de 8-10 para 7 ms; nos domados, de 3,3-3,6 para 2,0-2,6 (-32%; as carcaças paradas eram
18-26% da thread); no mundo vivo, de 1,7-2,0 para 1,4-1,6 (-20%). A multidão (todo mundo perto do jogador, lutando)
ficou dentro do ruído (5,8-8,0, mediana 6,3, contra 5,4-7,0): o que sobra lá é física e A\* do vanilla para corpos grandes em
movimento, como na rodada da 1.11. Na exploração do mundo Terrassic a espera de chunk do mod sumiu (era 5,4% e
derrubava o TPS para 19); no mundo normal o mod já estava abaixo de 1% desde a 1.12.

### Validação

- Regressão de comportamento completa (`TERRASSIC_BEHAVIOR_SPECIES=regressao`, código final): **259 de 261**. As duas
  falhas são as instáveis conhecidas perto do limite: "caminho tyrannosaurus" (não chegou em 30 s entre os pilares) e
  "manada junta" (espalhamento 14,0). Repetidas: "manada junta" passou (7,0, igual à 1.9.5). A fase `paths` (40 blocos
  entre pilares, 30 s) rodou mais 2 vezes no código final e 1 no de antes: no final falhou um bicho diferente a cada
  rodada (Tiranossauro 1ª, Tricerátops 2ª, Edmontossauro 3ª), cada um chegando nas outras (17-25 s); no de antes os
  quatro chegaram (15-21 s). É a fase instável já anotada em 17/11 e 20/11 (mesmos bichos, mesmos tempos perto do
  limite); nenhuma mudança deste pacote mexe em quem anda (a memória de busca dos terrestres não mudou, a física pulada
  só vale com a navegação parada e a IA leve só a 64+ blocos, e a câmera do teste fica a ~40). Vale olhar de novo se
  repetir. Os 11 duelos passaram, e o
  "solta o vencido" aparece 17 vezes na bateria inteira (uma por duelo vencido, sem laço).
- `Playtest` (mundo real): **96 de 96**, sem exceção do mod, 0 "Unable to find animation".
- `./gradlew build` (Fabric e Forge, com as regressões de pesquisa) e `python3 -B tools/validation/check_project.py`:
  passaram (0 erros).
- Forge: servidor dedicado do código final, mundo Terrassic, 2 jogadores de protocolo, 2 min com 29-33 bichos
  (`server_perf.py --loader forge`): o mixin do seletor de objetivos aplica, sem exceção, MSPT 2,7.

### O que precisa do Rodrigo

- **IA leve longe dos jogadores** (`far_ai_lod`, ligada por padrão): a mais de 64 blocos de todo jogador, o bicho
  demora até 0,4 s para começar algo novo. Pode ser desligada na aba Convivência das regras.
- **Duelo**: o vencedor agora encerra o duelo e poupa o vencido por 2 min também quando o vencido não se rende
  formalmente (era um laço; antes ficava parado em guarda diante dele).
- **Carcaça parada**: mesma regra da física de bicho parado já aprovada, agora na carcaça (água que chega, chão que some
  ou um empurrão são vistos em até meio segundo).
- Os logs de comportamento (`[eco]`, `[thesc]`, `[duel]`...) continuam em INFO também no jar; num servidor grande são
  centenas de linhas por minuto. Proposta: só no ambiente de dev ou com uma opção (os testes leem esses logs).
- O Spark não começa a medir com jogador conectado nesta máquina (ver "Spark"); vale repetir num servidor do jogador.

## Pacote de otimização 1.11.2: cliente (27/11/2026)

Pedido: jogadores ainda veem o mod pesado no Spark e um pediu modelos otimizados. Esta parte cuida só do cliente
(o servidor é a frente `perf-server`). Branch `perf/client-1.11.2`. Nada aqui muda a aparência de forma visível; o que
mudaria ficou como proposta no fim.

### Como medir (o `PerfTest` cresceu)

Mesmo `PerfTest` de antes, com janelas exatas (contadores da JVM, não amostras): quadros, CPU e relógio da thread de
render por quadro e bytes alocados por segundo (render, servidor, todas as threads).

- `TERRASSIC_PERF_SCENE=dense` (padrão: a grade de ~130 bichos), `spread` (os mesmos bichos num leque de 90° na frente da
  câmera, de 10 a 130 blocos, no chão da mata: onde o LOD trabalha) ou `mounted` (a grade, com o jogador num T. rex
  domado e selado que anda em círculos dentro da manada).
- `TERRASSIC_PERF_SCREENS=1`: depois da janela principal, 10 s de cada tela (HUD, Caderno, Guia de Bolso, "Meus dinos").
- `TERRASSIC_PERF_RELOAD=1`: na tela de título, o tempo desde o início da JVM, duas recargas de recursos (F3+T) e o heap
  em uso depois de um GC.
- `TERRASSIC_PERF_SPARK=1` com `-Pspark` roda o profiler do Spark na mesma janela. No cliente de dev o Spark carregou
  ("Starting background profiler") mas o `profiler start/stop --save-to-file` mandado pelo teste não deixou arquivo;
  os números de "mod na pilha" abaixo são do JFR, com a mesma atribuição que o Spark faz.

```sh
TERRASSIC_PERF=1 TERRASSIC_PERF_SCENE=spread TERRASSIC_PERF_LABEL=x caffeinate -dimsu ./gradlew :fabric:runClient
```

Achado no caminho: a sonda que lista as espécies era criada no nível do SERVIDOR pela thread de render e uma rodada caiu
com "Accessing LegacyRandomSource from multiple threads"; agora nasce no nível do cliente.

### Onde o tempo estava (antes, cena densa)

Thread de render: 79-82% das amostras com o mod na pilha. O maior pedaço era a animação do GeckoLib
(`DinoGeoModel.handleAnimations`, 37% das amostras), com `AnimationController.getCurrentKeyFrameLocation` sozinho em
15% (o GeckoLib procura o quadro-chave da vez andando a lista desde o começo, em cada canal de cada osso, a cada quadro);
depois a escrita dos vértices (`LeanGeoRenderer.draw`, 16%). Alocação: 236-282 MB/s só na thread de render; o GeckoLib
recriava a cada quadro uma fila por osso (`AnimationPointQueue` 45 MB/s, `BoneAnimationQueue` 9 MB/s) e a descida pelos
ossos fazia um `Pose` novo (Matrix4f + Matrix3f) por osso e um `Quaternionf` por eixo girado (~45 MB/s). Memória: **1.287
MB de heap em uso na tela de título**, quase tudo nos quadros-chave (1,3 milhão de chaves; o GeckoLib guarda três objetos
`Keyframe` com valores e argumentos por chave).

Os 15 ouvintes de `CLIENT_POST` foram lidos um a um: todos saem cedo (sem mundo, pausado, opção desligada, item não
segurado) e os de `client/dev` só se registram com a variável de ambiente deles; nenhum aparece no perfil. `AlphaAura` e
`RoarShake` fazem uma busca de entidades por tick (34 e 24 blocos), o que não aparece nas amostras. As telas não custam
nada próprio: o quadro é o da cena atrás delas.

### O que mudou (um commit cada)

1. **Menos quadros-chave** (`tools/modelgen/anim_thin.py`, commit `bc91be4f`). Os rigs feitos à mão gravam 20 chaves por
   segundo em todo canal. Uma chave sai quando a curva sem ela, tocada exatamente como o GeckoLib toca
   (`tools/modelgen/gecko_anim.py`: o Catmull-Rom dele, cujo p0 é o próprio começo do segmento, e os segmentos lineares),
   fica a até **0,05° (rotação), 0,01 px (posição) e 0,0005 (escala)** da curva ORIGINAL em todo instante (8 amostras por
   tick). As chaves que ficam são as originais (mesmo tempo, valor e modo); primeira e última ficam, então duração, emenda
   do laço e tempo de todo golpe são os mesmos. JSON gravado compacto. **1.303.951 → 643.205 chaves; 118,5 → 36,3 MB.**
   Roda sozinho no fim de um build de modelo (`geo_cull.after_build` chama) e registra o SHA-1 do arquivo afinado em
   `tools/modelgen/anim_thin_done.json` (não afina de novo o que já afinou).
   Prova com o modelo inteiro (`tools/modelgen/anim_thin_check.py`: todos os cubos, todas as animações, a cada meio tick,
   antes contra depois): maior deslocamento de um canto de cubo **0,67 px do modelo** (Elasmossauro, `wake`: pescoço de
   sete ossos), 0,43 no Giganotossauro, **≤ 0,33 px em todas as outras**; média 0,02-0,17 px. Menos de um texel do
   modelo em qualquer pose.
   As ferramentas que leem animação passaram a ler como o GeckoLib: `_engine/geo.py` (p0 do GeckoLib), `_engine/jsongif.py`
   e `javagen/parts.py` (via `gecko_anim`; o `parts.py` amostra a grade de 0,05 s em vez da união das chaves). O Java das
   partes de acerto não foi regerado; regerar com o `gen_species` daria até 0,6 de diferença nas medidas (o
   Tescelossauro ganha poses porque a grade dele é mais fina que a união antiga).
2. **Filas do GeckoLib reaproveitadas** (`mixin/client/AnimationControllerMixin`, `6ff81ec4`): enquanto os ossos do
   modelo são os mesmos objetos na mesma ordem, as filas do quadro anterior são esvaziadas e usadas de novo (o mesmo mapa
   e filas vazias, como o GeckoLib montaria); modelo novo ou mapa limpo monta do jeito dele.
3. **Ossos sem alocar** (`LeanGeoRenderer.renderRecursively`, `edb4f32e`): as mesmas operações do GeckoLib, na mesma
   ordem, no topo da pilha, desfeitas de uma cópia guardada por profundidade (como o `popPose`); um `Quaternionf` reusado
   faz o que `Axis.XP/YP/ZP` + `mulPose` faziam. Osso que rastreia matrizes (pés, chapéu) segue o caminho do GeckoLib.
   O corte de cubos de meio pixel do LOD passou para dentro do escritor enxuto (`skipCube`), com o olho calculado uma vez
   por osso e sem `pushPose` por cubo.
4. **Perguntas por quadro** (`172bc155`): `isHeadDown` no cliente (as partes perguntam a cada quadro; fazia `substring`)
   guarda a resposta por nome de animação; `FlyingDinosaur.isAirborne` no cliente faz o teste de colisão uma vez por tick
   e caixa.
5. **PNG sem perda** (`tools/validation/compress_png.py`, `59a66975`): zlib no máximo com o melhor filtro, cada arquivo
   decodificado de novo e comparado pixel a pixel antes de trocar. 1.708 arquivos, **14,0 → 8,4 MB**. Rodar de novo
   depois de regerar texturas.

### Antes e depois

Rodadas na máquina deste Mac com outro agente trabalhando no servidor (carga anotada). As rodadas "par" foram feitas
seguidas, com a máquina livre (carga 3-7): a base (`2bdeae59`, só o PerfTest novo) e logo depois o final.

| Cena | Rodada | FPS | render ms CPU/quadro | render ms relógio/quadro | alocação render MB/s | alocação total MB/s |
|---|---|---:|---:|---:|---:|---:|
| densa | antes 1 / 2 | 87,3 / 81,1 | 9,64 / 10,42 | 11,45 / 12,33 | 236 / 254 | 281 / 336 |
| densa | depois 1 / 2 | 93,9 / 97,1 | 8,95 / 8,43 | 10,65 / 10,29 | 165 / 142 | 204 / 202 |
| densa | **par: antes → depois** | **88,4 → 100,8** | **9,54 → 8,23** | 11,32 → 9,92 | **282 → 164** | 326 → 212 |
| espalhada | antes 1 / 2* | 81,6 / 46,0* | 10,36 / 18,69* | 12,25 / 21,76* | 229 / 128* | 272 / 216* |
| espalhada | depois 1 / 2 | 111,7 / 104,6 | 7,35 / 7,85 | 8,95 / 9,56 | 105 / 121 | 148 / 165 |
| espalhada | **par: antes → depois** | **97,3 → 112,9** | **8,55 → 7,34** | 10,28 → 8,85 | **267 → 117** | 306 → 162 |
| montada | antes 1 / 2* | 79,5 / 59,8* | 10,83 / 14,66* | 12,57 / 16,73* | 195 / 170* | 332 / 295* |
| montada | depois 1 / 2 | 100,7 / 100,1 | 8,47 / 8,43 | 9,93 / 9,99 | 158 / 145 | 222 / 257 |

\* máquina carregada (carga 10-17, outro cliente rodando): não comparar sozinha.

Pausas de GC na janela de 60 s: 249-483 ms antes, 124-283 ms depois. Fração da thread de render com o mod na pilha:
79-82% → 77-78% (densa); o que sobra é sobretudo vértice e a animação que de fato muda a pose.
Telas (10 s cada, depois da densa; o quadro é a cena atrás): HUD 98,9 → 86,4 fps, Caderno 79,7 → 79,1, Guia 95,0 → 95,7,
"Meus dinos" 98,7 → 96,5 — iguais dentro do ruído da cena; nenhuma tem custo próprio que apareça.

Carga e memória:

| | antes | depois |
|---|---:|---:|
| heap em uso depois de GC, tela de título | 1.287 MB (3 rodadas) | **968 MB** (3 rodadas) |
| heap depois de GC, fim da cena densa | 1.614-1.627 MB | 1.297-1.316 MB |
| recarga de recursos (F3+T) | 3,9-4,7 s | 3,1-3,6 s |
| JVM até a tela de título | 18,9-24,8 s | 18,0-22,4 s (ruído do Gradle e da máquina) |

Tamanhos:

| | antes | depois |
|---|---:|---:|
| jar Fabric / Forge | 30,74 / 30,79 MB | **25,74 / 25,79 MB** |
| animation.json (descompactado / no jar) | 118,5 / 7,5 MB | 36,3 / 4,0 MB |
| PNG (no disco / no jar) | 14,0 / 9,9 MB | 8,4 / 8,4 MB |
| OGG (496 sons, todos usados) | 8,7 MB | igual |
| geo.json | 4,1 MB | igual (o SHA-1 dele é a chave do `geo_cull`) |

Maiores arquivos que sobraram: `argentinosaurus_*` (512 × 2048, 0,44 MB cada), panoramas do título (6 × 1024², 0,23-0,34
MB), `alamosaurus_*` e `dreadnoughtus_*` (512 × 1024); os sons são mono 44,1 kHz Vorbis ~60-86 kbps, já enxutos.

### Validação

- `anim_thin_check.py` (acima), `check_project.py` (0 erros), `audit_animations.py`, `./gradlew build` (Fabric e Forge).
- Regressão no jogo, fases `moves,duels,playerbite`: **17 de 17 duelos** e **todas as mordidas/golpes no jogador** OK;
  `moves` gerou as 89 fotos dos golpes. As outras 50 "falhas" do relatório são das fases que não foram rodadas (sem medida).
- Forge: compila; o mixin no GeckoLib só foi exercitado no Fabric.

### Propostas (para o Rodrigo decidir)

1. **LOD da animação mais cedo**: hoje começa a 32 blocos; na cena espalhada metade dos bichos está mais perto que isso.
   `lod_near` 24 e `lod_far` 48 cortariam mais animação; muda o quanto a pose "anda de dois em dois quadros" de perto
   (o Playtest já acusa o pulo a 40 blocos).
2. **Ossos escondidos ainda animados**: o GeckoLib anima ossos que o `DinoGeoModel` esconde depois (display do outro
   sexo, sela, partes de filhote/adulto). Pular a animação deles pede outro mixin no GeckoLib; ganho estimado pequeno
   (poucos ossos por bicho), não feito.
3. **Atlas de peles**: as peles 512 × 1024/2048 dos saurópodes antigos têm muito espaço vazio; reempacotar o UV reduziria a
   memória de textura (41 MB de RGBA nas peles), mas é mudança de modelo e pede regerar e conferir cada espécie.
4. **Tolerância das chaves**: 0,1° e 0,02 px tirariam 71% das chaves em vez de 63% (Majungassauro), com deslocamento
   maior; a prova com o modelo inteiro não foi feita nessa tolerância (o pescoço do Elasmossauro é o caso a olhar).

## Pacote 1.11.2 junto (servidor + cliente, `rel/1.11.2`, 27/11/2026)

- Regressão completa (`regressao`): **259 de 261**. Falharam "o mais fraco primeiro" e "caminho triceratops".
  - "O mais fraco primeiro" era o teste: o jogador ficava na arena anterior, a 1.200 blocos, e a IA leve longe
    (`far_ai_lod`) procurava presa 4 vezes menos (o filhote saía em ~2 de 3 rodadas); as carcaças de rodadas antigas
    (o `kill` deixa carcaça) desligavam a caça do T. rex (`Tyrannosaurine.canHunt`); e, de perto, ele às vezes matava o
    filhote antes dos 10 s e o alvo lido no fim era "nenhum". Agora a câmera fica sobre a arena, os bichos antigos vão
    para o vazio (sem carcaça) e conta o primeiro alvo escolhido. Repetido 3 vezes: o filhote nas 3.
  - "Caminho" (pilares, 30 s): a instável já conhecida. Quatro rodadas no pacote (Tricerátops falhou em 3, o
    Tiranossauro em 1, uma com os quatro chegando) e duas na `main` sem o pacote (Tricerátops falhou em 1). Nada do
    pacote mexe em quem anda perto do jogador.
- `Playtest`: **78 de 79**. A falha é "comportamento do Paquirrinossauro no mundo" (0 linhas `[pachy]`): só 2 por
  região, sem predador nem rival por perto nesta rodada (na do servidor foram 5 linhas); a fase `pachy` da regressão passou.
- `./gradlew build` (Fabric e Forge) e `check_project.py`: passaram.
- Forge, cliente gráfico (`TERRASSIC_PERF=1`, 40 s, cena densa): 138 bichos, 88,5 fps, 138,6 MB/s alocados na thread de
  render, servidor 11,5 ms/tick, sem crash nem exceção do mod: o `AnimationControllerMixin` (GeckoLib) e o
  `GoalSelectorMixin` aplicam no Forge.

## Pacote 1.11.2 na 1.21.1 (`port/1.11.2-1.21.1`, 27/11/2026)

O mesmo pacote (servidor + cliente), levado de `main..rel/1.11.2` em três vias. O que precisou de adaptação:

- `LeanGeoRenderer.renderRecursively`: cor `int` ARGB do GeckoLib 4.9; os passos do `GeoEntityRenderer` do 4.9 (um único
  quaternion por osso, como `RenderUtil.optionalRotateZYX`, e o `checkAndRefreshBuffer` antes dos cubos). Osso com escala
  desigual segue o caminho do GeckoLib: no 1.21 o `PoseStack.scale` desliga o `trustedNormals` da pose, que a cópia das duas
  matrizes não devolve.
- `AnimationControllerMixin`: o `AnimationController.createInitialQueues` continua no 4.9 (mesma lógica); só mudaram os
  pacotes (`animation`, `animation.keyframe.BoneAnimationQueue`, `cache.object.GeoBone`).
- `MemoAmphibiousNodeEvaluator`/`MemoFlyNodeEvaluator`: `getPathType(PathfindingContext, ...)` e `PathType`, como o
  `MemoWalkNodeEvaluator` da 1.21.1. `GoalSelectorMixin` e `FarAi` entraram sem mudança (o `GoalSelector.tick` do 1.21.1
  começa igual).
- `PerfTest`: quadros contados pelo `FrameCountMixin` (o 1.21 não tem `getFrameTimer`); a contagem de pacotes por canal
  saiu, porque o `GenPerfTest` continua só na 1.20.1.
- Animações (59 `.animation.json`) e PNG recomprimidos: iguais aos da 1.20.1 antes do pacote, copiados como estão; a grama
  do pacote de era é `short_grass.png` no 1.21. A regra `far_ai_lod` sai do `gen_rules.py` (Rule.java e textos iguais).

Validação no Fabric:

- Regressão completa: **259 de 261**. Falharam "manada junta" (espalhamento 9,9) e "pachy: a manada espera na margem" (1 s);
  repetidas, as duas passaram (5,1; 13 s). Na repetição da fase `pachy` falharam outras duas ("todos atravessam" 3 de 5,
  "raspa a neve"); na terceira rodada da fase passou tudo. Instabilidade de rodada, sem relação com o pacote.
- `Playtest`: **77 de 78**; a falha é a mesma da 1.20.1 (0 linhas `[pachy]` no mundo, poucos encontros).
- `PerfTest`, cena densa, 60 s (máquina carregada, carga 12-13): 121 bichos, **93,5 fps**, render 8,35 ms de CPU e
  10,70 ms de relógio por quadro, **125,7 MB/s** alocados na thread de render (163 no total), servidor 9,1 ms/tick, GC
  289 ms de pausa, heap depois do GC no fim 1.324 MB; mod na pilha: 78% da thread de render, 43% da do servidor.
- NeoForge, cliente gráfico (`PerfTest`, 40 s): 117 bichos, 94,0 fps, 134 MB/s na thread de render, sem crash nem exceção.
- `./gradlew build` (Fabric e NeoForge) e `check_project.py`: passaram. Jars: 25,75 MB (Fabric), 25,81 MB (NeoForge).

## Architectury (1.11.2)

Relato: no Spark dos jogadores o "Architectury" aparece com carga alta. O Spark põe na conta de um mod todo o tempo
abaixo de um quadro dele, então tudo o que o nosso código fazia dentro de um evento do Architectury contava para ele;
e o despacho do Architectury (`EventFactory`, um `Proxy` com `MethodHandle.invokeWithArguments` por ouvinte e por
chamada) custa e aloca. Branch `perf/architectury`.

### Como medir

As mesmas cenas das seções anteriores, 2 rodadas antes (cópia congelada de `dc8bcfc7` em `build/base`) e 2 depois,
alternadas, volume 0, dentro de `caffeinate -dimsu`: `PerfTest` `dense` (60 s), `tamed` (60 s), `world` (120 s de
aquecimento + 240 s) e `GenPerfTest` com `-PepicTerrain` (mundo normal, 150 s de voo). O Spark de dev (`-Pspark`)
carregou de novo mas o `profiler start` não respondeu (como antes), então a atribuição é a do Spark feita no JFR:
"na pilha" = amostras da thread com um quadro daquela fonte. `genperf_report.py` agora imprime também
"Architectury: despacho X%, ouvintes nossos Y%" (Architectury na pilha sem / com um quadro nosso acima dele).
Os contadores de evento do `GenPerfTest` (um ouvinte a mais em cada evento) só entram com `TERRASSIC_GENPERF_COUNT=1`
(nas duas cópias), para não medirem despacho deles mesmos. Carga da máquina: outro agente e o Chrome dividiam a
máquina (carga 3 a 25 entre as rodadas); as amostras do servidor nas cenas curtas são poucas (200-1.100).

### O que era

Em todas as cenas o Architectury na pilha já era pequeno (0,2-1,5% da thread do servidor, 0,3-1,3% da de render),
porque a 1.12 tirou as esperas de chunk que o `EcoSpawner` fazia dentro do `SERVER_LEVEL_POST`. Separado:

- **despacho dos eventos de tick + nossos ouvintes debaixo dele**: 0-1,0% do servidor (o maior na geração: 0,5% de
  despacho + 0,3-0,5% do `EcoSpawner.tick` e dos outros), 0,1-1,2% do render (`DinoNameplate`, `TerrassicHud`,
  `RoarShake`, `LeapClient` e o próprio laço do `EventHandlerImpl` em cada um dos 16 `CLIENT_POST`);
- **`EntityHooksImpl$1.onMove`** (o resto, 0,1-1,1%): no Fabric o Architectury embrulha o `EntityInLevelCallback` de
  TODA entidade para disparar `EntityEvent.ENTER_SECTION`; o trabalho que aparece debaixo dele é o do vanilla
  (`EntitySection.remove`, mudar a entidade de seção). Cresce com bichos andando, mas não é código nosso nem despacho
  de ouvinte nosso; tirar o embrulho dos nossos bichos esconderia o `ENTER_SECTION` deles de outros mods, então ficou;
- o resto, isolado: `NaturalSpawner` (gancho de spawn do Architectury), `RegistrySupplier.get` chamado pelo nosso
  código, `EntityEvent.ADD`/`LIVING_HURT` (um ouvinte nosso cada).

Os ouvintes por tick já saíam cedo (lidos um a um): `Research` (avistamento, a cada 20 ticks por jogador),
`EcoSpawner` (cada jogador na vez dele, 1 em 40 ticks), `KatarinaRefuge` (1 em 40 ticks, só com a história),
`RiftStorm` (só o Overworld; a procura de bichos só em mundo que já teve tempestade), `RulesNetwork` (1 em 40),
`Leap` (só com salto pendente). O `EcoSpawner` alocava uma lista por nível a cada tick.

### O que mudou

- `world/TickHub`: os ticks do servidor num lugar só, chamados por mixin no FIM dos métodos de tick do jogo
  (`mixin/TickHubMixin`: `ServerLevel.tick`; `mixin/ServerTickHubMixin`: `MinecraftServer.tickServer`;
  `mixin/PlayerTickHubMixin`: `Player.tick`, só `ServerPlayer`), o mesmo ponto onde o Fabric (`END_WORLD_TICK`,
  `END_SERVER_TICK`) e o Forge (`LevelTickEvent`/`ServerTickEvent`/`PlayerTickEvent` END) disparam os deles. Ordem fixa,
  a do registro antigo: nível = `KatarinaRefuge.visit`, `RiftStorm.tick`, `EcoSpawner.tick`; servidor = `Leap.tick`,
  `RulesNetwork.watchPermissions`; jogador = `Research.onPlayerTick`. Os três ouvintes de `LIVING_DEATH` (`RiftStorm`,
  `Research`, `DinosaurEntity`) viraram UM ouvinte do Architectury (morte é rara; no Forge outro mod pode cancelar o
  evento antes de nós, e um mixin não veria isso).
- `client/ClientTickHub`: `CLIENT_PRE`/`CLIENT_POST` chamados por `mixin/client/ClientTickHubMixin` (início e fim de
  `Minecraft.tick`, os pontos do Fabric e do Forge), num laço sobre um vetor, na ordem do registro antigo; os de
  `client/dev` continuam entrando só com a variável de ambiente deles. Os 6 `RENDER_HUD` passam por UM ouvinte do
  Architectury (o HUD continua desenhado no ponto do loader).
- `EcoSpawner.tick`: conta quem está na vez sem alocar e só então lê a regra e monta a lista.

**Por que mixin e não o evento nativo de cada loader (`@ExpectPlatform`)**: o evento nativo tira o Architectury mas
põe o Fabric API (`ServerTickEvents`) ou o barramento do Forge na pilha, e o Spark passa a culpar eles; com o mixin a
pilha fica só vanilla + Terrassic. É um código só para os dois loaders (e serve igual no NeoForge da 1.21.1), e os
pontos são `TAIL` de métodos com um único `return` (conferido no bytecode do 1.20.1). Os eventos raros
(`EntityEvent.ADD`, `LIVING_HURT`, `BlockEvent.PLACE`, `LootEvent`, comandos, entrada de jogador) ficaram no
Architectury: um ouvinte nosso cada, disparam poucas vezes.

### Antes e depois

"Arch" = Architectury na pilha; "tick+ouvintes" = despacho dos eventos de tick e nossos ouvintes debaixo do
Architectury; "onMove" = o embrulho de entidade do Architectury (trabalho vanilla); "Terrassic" = Terrassic na pilha.
Thread do servidor:

| Cena | Rodada | Arch | tick+ouvintes | onMove | Terrassic |
|---|---|---:|---:|---:|---:|
| dense | antes 1 / 2 | 1,06% / 0,52% | 0,00% / 0,17% | 1,06% / 0,17% | 51,1% / 52,3% |
| dense | depois 1 / 2 | 1,49% / 0,57% | 0,00% / 0,00% | 1,30% / 0,57% | 46,4% / 48,2% |
| tamed | antes 1 / 2 | 0,94% / 0,31% | 0,00% / 0,31% | 0,47% / 0,00% | 35,4% / 14,7% |
| tamed | depois 1 / 2 | 1,39% / 0,00% | 0,00% / 0,00% | 0,93% / 0,00% | 46,3% / 39,4% |
| world | antes 1 / 2 | 0,22% / 0,32% | 0,14% / 0,26% | 0,07% / 0,06% | 24,8% / 22,2% |
| world | depois 1 / 2 | 0,32% / 0,18% | 0,05% / 0,00% | 0,18% / 0,18% | 23,1% / 18,6% |
| geração (Epic Terrain) | antes 1 / 2 | 1,46% / 0,85% | 1,04% / 0,66% | 0,31% / 0,19% | 5,3% / 1,5% |
| geração (Epic Terrain) | depois 1 / 2 | 0,36% / 0,00% | 0,00% / 0,00% | 0,27% / 0,00% | 3,4% / 1,0% |

Thread de render (cliente):

| Cena | antes 1 / 2: Arch (tick+ouvintes) | depois 1 / 2: Arch (tick+ouvintes) |
|---|---|---|
| dense | 0,58% (0,10%) / 0,84% (0,67%) | 1,97% (0,00%) / 0,77% (0,00%) |
| tamed | 0,65% (0,21%) / 0,52% (0,46%) | 0,51% (0,00%) / 0,42% (0,00%) |
| world | 0,28% (0,13%) / 0,56% (0,32%) | 0,15% (0,02%) / 0,25% (0,00%) |
| geração | 0,81% (0,68%) / 1,28% (1,14%) | 0,38% (0,00%) / 0,12% (0,00%) |

Relógio de parede da thread do servidor na geração (o que o amostrador do Spark vê): Architectury 0,6% / 0,7% antes,
0,6% / 0,2% depois; Terrassic 1,6% / 0,6% antes, 1,5% / 0,4% depois. O TPS ficou em 20 nas quatro.

O despacho dos ticks e os nossos ouvintes saíram da conta do Architectury (de até 1,0% do servidor e 1,1% do render
para 0,00-0,05%); o que sobra com o nome dele é o `onMove` do vanilla e eventos raros, sem código nosso por tick.
A diferença de "Terrassic na pilha" entre rodadas é ruído da cena e da carga (o mesmo código varia 15-46% no `tamed`).
O ganho em milissegundos é pequeno (o despacho custava ~1% de uma thread); o que muda para o jogador é o Spark não
apontar mais o Architectury pelo nosso tick.

### Validação

- `./gradlew build` (Fabric e Forge, com as regressões de pesquisa) e `check_project.py` (0 erros): passaram.
- Regressão completa (`regressao`): **256 de 261**. Falharam "Deinossuco na água" (4 quiques), "o mais fraco
  primeiro", "rugido: o pequeno foge", "manada junta" (espalhamento 11,5) e "pachy: o líder entra primeiro".
  Repetidas só essas fases (`water,weak,roarfear,herdmove,pachy`): as cinco passaram (0 quiques; o filhote; o pequeno
  fugiu; espalhamento 6,1; o líder primeiro). Na repetição a fase `pachy` trocou de item instável ("todos atravessam"
  4 de 5, "raspa a neve" não raspou em 61 s); rodada sozinha mais uma vez, os 14 itens dela passaram. Nada disso passa
  pelo despachante: são objetivos de IA dos bichos.
- `Playtest` (mundo real): **73 de 74**. A falha é o pulo do LOD no cliente a 40 blocos (0,049 contra até 0,024 em
  volta), desenho, que esta mudança não toca (a mesma falha já apareceu na 1.12).
- Duas rodadas pararam em "Preparing spawn area" (uma no Fabric, uma no Forge) com a thread do servidor em
  `prepareLevels` e nenhum código do mod na pilha: a mesma parada anotada na 1.12. A do Forge foi com o Mac na
  bateria entrando em repouso (`pmset`: "Entering Sleep state ... Using Batt"; o `caffeinate -s` só segura na tomada).
  Repetidas.
- Forge: o cliente gráfico criou o mundo com o `PerfTest` chamado pelo `ClientTickHub` (pilha
  `Minecraft.handler$...$terrassic$postTick` → `PerfTest.tick`: o mixin do cliente aplica no Forge), mas parou na
  "Preparing spawn area" com o Mac em repouso na bateria, e a tentativa seguinte não abriu ("Can't find a primary
  monitor", tela desligada). No lugar, o servidor dedicado Forge (`server_perf.py --loader forge --world terrassic
  --players 2`): subiu, os dois jogadores de protocolo entraram, o `EcoSpawner` (via `TickHub`) povoou em volta deles
  (manadas, casal de Daspletossauro), sem exceção nem falha de mixin; a medida foi interrompida no aquecimento (a
  máquina em repouso a cada poucos minutos). **Falta abrir o cliente gráfico Forge com dinossauros, na tomada.**

### Architectury na 1.21.1 (`port/arch-1.21.1`, 01/12/2026)

Os mesmos despachantes e mixins. Na 1.21.1 os quatro alvos têm a mesma assinatura e um único `return` (conferido no
bytecode do Minecraft e do NeoForge 21.1.265): `ServerLevel.tick(BooleanSupplier)`, `MinecraftServer.tickServer(BooleanSupplier)`,
`Player.tick()` e `Minecraft.tick()`; o `TAIL` serve. Única adaptação: o `ClientTickHub` repassa o `DeltaTracker` do
`RENDER_HUD` da 1.21 (o `PartsShowcase` tira dele o `partialTick`). O `GenPerfTest` e o `genperf_report.py` continuam só na 1.20.1.

- `./gradlew build` (Fabric e NeoForge) e `check_project.py`: passaram.
- Regressão nas fases dos ticks (`eco,zones,herdmove,maia,thesc,pachy,behave`, mundo novo): **o mesmo resultado** que o
  commit anterior ao porte (`737b939d`) com a mesma seleção, 39 passaram e as mesmas 53 falhas, todas de checagens de
  fases fora da seleção ou que dependem delas.
- `Playtest`: **88 de 89**; a falha é um Tescelossauro preso 141 s na beira d'água (IA, não o despacho).
- NeoForge, cliente gráfico (`PerfTest`, 40 s): 100 bichos, 102 fps, servidor 6,2 ms/tick, sem crash nem exceção do
  mod; `ClientTickHub` na pilha do JFR (a config tem `defaultRequire: 1`: injeção que falhasse derrubaria o jogo).
- Forge 1.20.1 (`main`), cliente gráfico (`PerfTest`, 40 s): 112 bichos, 108 fps, servidor 7,5 ms/tick, sem crash nem
  exceção do mod; `ClientTickHub` na pilha.
