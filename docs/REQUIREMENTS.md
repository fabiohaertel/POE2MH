# Requisitos do POE2MH

O que o maphack deve fazer. Itens novos ou alterados entram aqui antes do código.

Ao detalhar uma funcionalidade nova, consulte se já existe algo similar no projeto C# em `C:\DEV\workspaceClaude\PoE2-MapRadar`. Ele é só referência: o que existe lá não vira requisito daqui sem confirmação do usuário.

**Status:** Pendente · Em validação (feito, falta confirmar no jogo) · Concluído

## Objetivo

Mostrar o mapa completo da área do Path of Exile 2, inclusive o que não foi explorado, como o maphack do Diablo 2.

## Etapa 1: ler o mapa

| ID | Requisito | Status |
|---|---|---|
| RF-01 | Encontrar o Path of Exile 2 que está rodando e avisar se não houver nenhum. | Concluído |
| RF-02 | Ler o jogo em execução com os offsets conhecidos. Redescobrir os da área é papel do `offset_scan` (RF-14). | Concluído |
| RF-03 | Ler o mapa completo da área atual, explorado ou não. | Concluído |
| RF-04 | Identificar a posição do jogador no mapa. | Concluído |

RF-05 (salvar o mapa em PNG) foi removido a pedido do usuário em 15/12/2026. A leitura do mapa passou a ser conferida no overlay (Etapa 2).

## Etapa 2: mapa sobre o jogo

| ID | Requisito | Status |
|---|---|---|
| RF-06 | Desenhar o mapa completo sobre o mapa grande do próprio jogo, alinhado a ele. | Concluído |
| RF-07 | Aparecer quando o mapa do jogo é aberto e sumir quando ele é fechado, lendo esse estado do próprio jogo, sem contar teclas. | Concluído |
| RF-08 | Desenhar somente os traçados (paredes): sem chão, jogador ou monstros. Saídas e pontos importantes entraram depois (RF-17 e RF-18). | Concluído |
| RF-09 | Acompanhar o movimento do jogador e o zoom do mapa do jogo. | Concluído |
| RF-10 | Carregar o novo mapa sozinho ao trocar de área. | Concluído |
| RF-11 | Aparecer só com o jogo em primeiro plano, sem roubar o foco nem interceptar o mouse. | Concluído |
| RF-12 | Trocar de mapa rápido: o novo aparece em até 0,5 s depois que o jogo termina de carregar a área, sem travar o desenho. | Concluído |

RF-09 a RF-11 não foram pedidos literalmente: são o necessário para RF-06 e RF-07 funcionarem durante o jogo.

O usuário confirmou RF-06 a RF-11 no jogo em 15/12/2026 e pediu mais velocidade na troca de área (RF-12; o limite de 0,5 s foi proposto por nós).

RF-07 foi refeito em 15/12/2026 e confirmado pelo usuário no jogo: o usuário viu o overlay invertido em relação ao mapa do jogo, porque o estado era deduzido do Tab.

**Aceite:** com `python -m poe2mh` rodando, apertar Tab mostra os traçados coincidindo com o mapa do jogo, e apertar de novo os esconde. O alinhamento se mantém ao andar, ao mudar o zoom e depois de trocar de área.

## Etapa 3: offsets fixos

| ID | Requisito | Status |
|---|---|---|
| RF-13 | Abrir pronto em até 0,5 s quando os offsets da versão do jogo são conhecidos, sem varrer a memória. | Concluído |
| RF-14 | Ter um programa separado, `offset_scan`, que encontra, valida e grava os offsets depois de um patch. | Concluído |
| RF-15 | Se os offsets não levarem ao mapa, só avisar que é preciso rodar o `offset_scan`: no console e, ao apertar Tab, na tela. O maphack não busca nem grava offsets sozinho. | Concluído |

**Aceite:** os offsets gravados continuam valendo depois de trocar de área e de reiniciar o jogo.

RF-15 (decisão do usuário em 15/12/2026, no lugar da busca completa automática) e a redescoberta de offsets do RF-14 só foram testados com o jogo simulado. O usuário deu o RF-15 por concluído em 15/12/2026; conferir os dois no próximo patch. No patch de 16/12/2026 (versão `0x6b22295d`), o `offset_scan` achou os caminhos fixos novos e os confirmou depois de reiniciar o jogo, e o usuário deu a mudança de offsets por validada. Os offsets da área não mudaram, então a redescoberta deles segue testada só com o jogo simulado; o aviso do RF-15 não foi conferido nesse patch.

## Etapa 4: mapa arrastado

| ID | Requisito | Status |
|---|---|---|
| RF-16 | Acompanhar o mapa do jogo quando ele é arrastado com as setas do teclado, inclusive quando ele volta a se centralizar. | Concluído |

**Aceite:** com o mapa aberto, segurar qualquer seta move os traçados junto com o mapa do jogo, sem desalinhar.

## Etapa 5: saídas

| ID | Requisito | Status |
|---|---|---|
| RF-17 | Marcar no mapa as saídas para outras áreas, com o nome da área de destino em cima, mesmo as distantes. Sem rotas até elas. | Concluído |

**Aceite:** ao entrar em uma área da campanha e abrir o mapa, as saídas aparecem no lugar certo, com o nome que o jogo usa.

O jogo só carrega a porta quando o jogador chega perto. Antes disso, o ponto é uma estimativa que pode errar alguns blocos do terreno, ou a saída ainda não aparece, se faltar na lista da comunidade. Ao carregar, vale a posição exata da porta, que fica lembrada para as próximas visitas. Portas desativadas pelo jogo só corrigem a posição de uma saída já conhecida; sozinhas, não são marcadas.

## Etapa 6: pontos importantes

| ID | Requisito | Status |
|---|---|---|
| RF-18 | Marcar no mapa os chefes e pontos importantes da área (baús, altares, missões, escadas), com o nome em cima e em cor diferente das saídas. | Concluído |

**Aceite:** ao entrar em uma área que esteja na lista da comunidade e abrir o mapa, os pontos dela aparecem no lugar certo.

Os nomes são os da lista da comunidade, em inglês e às vezes com a recompensa. Ela não separa chefes de outros pontos, então todos têm a mesma cor. Pontos já concluídos continuam marcados.

O usuário deu RF-17 e RF-18 por concluídos em 15/12/2026.

**Limitações conhecidas:**

- Um ponto dentro de uma sala isolada é marcado na sala, não na entrada dela (Gnawing Alcove, em Apex of Filth).
- Fora das áreas da lista, como cidades e a maioria dos mapas de endgame, não há pontos importantes, e as saídas só aparecem de perto ou se já foram vistas.
- Chefes que faltam na lista não são marcados.
- Ainda não visto no jogo: Temple of Kopec aparecer em Ziggurat Encampment quando a porta for ativada.

## Etapa 7: pontos próprios

| ID | Requisito | Status |
|---|---|---|
| RF-19 | Marcar pontos que faltam na lista da comunidade, guardados em uma lista do projeto. Enquanto não se sabe o que são, levam um nome genérico ("Ponto 1"). | Em validação |
| RF-20 | Corrigir, na lista do projeto, pontos que a lista da comunidade marca no lugar errado. Caso a caso, sem regra geral. | Concluído |

Pedido pelo usuário em 15/12/2026 para The Venom Crypts (`G3_4`). Trocar os nomes quando ele disser o que há em cada um:

| Marca | Lugar | Suspeita |
|---|---|---|
| Ponto 1 | sala com o ícone `SecretRoomMinimapIcon` | Priesthood Crypt |
| Corpse-snake Venom (Permanent Bonus) (era Ponto 2) | baú `SnakeLadyPotionChest`; até ele carregar, estimativa na ponta da peça `Machinarium_Entrance_01` | identificado pelo usuário em 15/12/2026: venom da missão The Slithering Dead |
| saída Jungle Ruins | centro da mesma peça | segunda saída da área, ao lado do venom; conferida com a porta do jogo |
| (removido, era Ponto 3) | sala fechada com sarcófago | o arco quebrável que a indicava também existe em outras salas, como a do venom |
| Vaal Beacon (era Ponto 4) | peça `WaygateDeviceVaalInterior` | identificado pelo usuário em 15/12/2026; o pedestal `IncursionPedestalEncounter` fica no centro da peça |

Pedido pelo usuário em 16/12/2026 para Estate of the High Templar (`G5_11`) e confirmado no jogo no mesmo dia: marcar os 4 bustos (Bust 1 a Bust 4), pelas entidades `KeyBustDispenser1` a `KeyBustDispenser4`. Eles só aparecem depois que o jogo os carrega, ao chegar perto. Nos dois quadrantes já visitados havia 3 salas candidatas (entidades `Key_*`), com o busto em uma delas; as peças do terreno não dizem em qual, então não há estimativa de longe.

Correções (RF-20), pedidas e confirmadas no jogo em 16/12/2026:

| Área | Ponto | Problema | Correção |
|---|---|---|---|
| Volcanic Warrens (`G4_1_2`) | Shrine - No loot? | a lista indica o canto (`x:0-y:0`) da peça `ShrineLandmark_01`, de 15 x 15 blocos, a cerca de 240 células do altar e fora do mapa | bloco central (`x:7-y:7`), a cerca de 27 células; ao carregar, a entidade `GoblinShrineCosmetic`, que fica no altar |
| Solitary Confinement (`G4_5_2`) | Boss | a lista indica o canto (`x:0-y:0`) da peça `Maximumprison`, o corredor antes da arena, a cerca de 400 células do centro dela e fora do mapa | bloco central (`x:6-y:6`) da peça `PrisonerArena01`, a arena; ao carregar, a entidade `BossRoomMinimapIcon`, no centro dela |
| Shrike Island (`G4_7`) | Arena | a lista indica o canto (`x:0-y:0`) da peça `ShrikeIslandArena`, de 12 x 12 blocos, a cerca de 180 células do centro da arena e fora do mapa | bloco `x:5-y:6`, no centro da arena |
| Shrike Island (`G4_7`) | Quest - Map piece | a lista indica a peça `Birdnest_Cc_01`, que aparece duas vezes na mesma sala: duas marcas, uma delas na parede | bloco `x:0-y:2` de `BirdNestThickwall_OceanLedgeCliff_X_01`, que só aparece uma vez, a cerca de 14 células do baú; ao carregar, o baú `IslandMapFragment04` |
| Arastas (`G4_8b`) | Bell (Rewards), o do mirante | a peça `TwilightOverlook`, de 12 x 15 blocos, é girada ou espelhada a cada sorteio, e a chave da lista não acompanha o espelho: a marca caiu a cerca de 200 células do sino e fora do mapa | bloco (2, 9) da peça sem giro, com a chave `@`, que vale em qualquer rotação; ao carregar, a entidade `BellExalted` |
| The Hallowed Tombs (`G5_8_1`) | saída Blighted Crypt | a chave da lista não acompanha o espelho da peça `Crypt_Transition_01`, de 12 x 12 blocos: a marca caiu a cerca de 95 células do fim do caminho e fora do mapa | bloco (3, 4) da peça sem giro, com a chave `@`, na ponta do caminho; ao carregar, a porta do jogo |

O outro Bell (Rewards) de Arastas, da peça `bell_feature_01`, fica como está: a marca é o bloco central e cai em uma praça. O usuário confirmou no jogo que o sino está lá.

Outras 94 das 373 peças da lista também são indicadas por `x:0-y:0`; nas peças grandes o erro pode se repetir. O espelho também pode deslocar outros pontos da lista, e não há como corrigir todos: ela não diz em que rotação cada bloco foi anotado. Não usar sempre o centro: pioraria os pontos em que a lista acertou o bloco.

## Restrições

| ID | Restrição |
|---|---|
| RN-01 | Python, com pyMeow para o overlay. |
| RN-02 | Somente leitura: não escreve na memória, não injeta código e não envia comandos ao jogo. |

## Propostas

Ainda **não confirmadas**. Não implementar sem confirmação.

| ID | Proposta |
|---|---|
| P-05 | Monstros por raridade. |

P-01 a P-04 viraram RF-06, RF-07, RF-09 e RF-10; P-06 virou RF-17, sem as rotas; P-07 virou RF-16. RF-18 foi pedido pelo usuário em 15/12/2026.

## Em aberto

- Cor e espessura dos traçados: o usuário deve poder mudar?
- O que mostrar além de saídas e pontos importantes: monstros, itens?
