# Requisitos do POE2MH

O que o maphack deve fazer. Itens novos ou alterados entram aqui antes do código.

Ao detalhar uma funcionalidade nova, consulte se já existe algo similar no projeto C# em `C:\DEV\workspaceClaude\PoE2-MapRadar`. Ele é só referência: o que existe lá não vira requisito daqui sem confirmação do usuário.

**Status:** Pendente · Concluído

O que o usuário pede e é feito entra direto como Concluído, sem esperar conferência no jogo: se não funcionar, ele avisa.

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

Os nomes são os da lista da comunidade, em inglês e às vezes com a recompensa. Ela não separa chefes de outros pontos, então todos têm a mesma cor, exceto os de recompensa permanente (RF-21). Pontos já concluídos continuam marcados.

O usuário deu RF-17 e RF-18 por concluídos em 15/12/2026.

**Limitações conhecidas:**

- Um ponto dentro de uma sala isolada é marcado na sala, não na entrada dela (Gnawing Alcove, em Apex of Filth).
- Fora das áreas da lista, como cidades e a maioria dos mapas de endgame, não há pontos importantes, salvo o chefe dos mapas (RF-23), e as saídas só aparecem de perto ou se já foram vistas.
- Chefes que faltam na lista não são marcados.
- Ainda não visto no jogo: Temple of Kopec aparecer em Ziggurat Encampment quando a porta for ativada.

## Etapa 7: pontos próprios

| ID | Requisito | Status |
|---|---|---|
| RF-19 | Marcar pontos que faltam na lista da comunidade, guardados em uma lista do projeto. Enquanto não se sabe o que são, levam um nome genérico ("Ponto 1"). | Concluído |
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

Correções (RF-20), pedidas pelo usuário e concluídas em 16/12/2026, salvo outra data na linha:

| Área | Ponto | Problema | Correção |
|---|---|---|---|
| Volcanic Warrens (`G4_1_2`) | Shrine - No loot? | a lista indica o canto (`x:0-y:0`) da peça `ShrineLandmark_01`, de 15 x 15 blocos, a cerca de 240 células do altar e fora do mapa | bloco central (`x:7-y:7`), a cerca de 27 células; ao carregar, a entidade `GoblinShrineCosmetic`, que fica no altar |
| Solitary Confinement (`G4_5_2`) | Boss | a lista indica o canto (`x:0-y:0`) da peça `Maximumprison`, o corredor antes da arena, a cerca de 400 células do centro dela e fora do mapa | bloco central (`x:6-y:6`) da peça `PrisonerArena01`, a arena; ao carregar, a entidade `BossRoomMinimapIcon`, no centro dela |
| Shrike Island (`G4_7`) | Arena | a lista indica o canto (`x:0-y:0`) da peça `ShrikeIslandArena`, de 12 x 12 blocos, a cerca de 180 células do centro da arena e fora do mapa | bloco `x:5-y:6`, no centro da arena |
| Shrike Island (`G4_7`) | Quest - Map piece | a lista indica a peça `Birdnest_Cc_01`, que aparece duas vezes na mesma sala: duas marcas, uma delas na parede | bloco `x:0-y:2` de `BirdNestThickwall_OceanLedgeCliff_X_01`, que só aparece uma vez, a cerca de 14 células do baú; ao carregar, o baú `IslandMapFragment04` |
| Arastas (`G4_8b`) | Bell (Rewards), o do mirante | a peça `TwilightOverlook`, de 12 x 15 blocos, é girada ou espelhada a cada sorteio, e a chave da lista não acompanha o espelho: a marca caiu a cerca de 200 células do sino e fora do mapa | bloco (2, 9) da peça sem giro, com a chave `@`, que vale em qualquer rotação; ao carregar, a entidade `BellExalted` |
| The Hallowed Tombs (`G5_8_1`) | saída Blighted Crypt | a chave da lista não acompanha o espelho da peça `Crypt_Transition_01`, de 12 x 12 blocos: a marca caiu a cerca de 95 células do fim do caminho e fora do mapa | bloco (3, 4) da peça sem giro, com a chave `@`, na ponta do caminho; ao carregar, a porta do jogo |
| Clearfell (`G1_2`) | saída Mud Burrow | a lista indica o fundo da peça `FallenTreeWoods_out`, de 3 x 3 blocos, dentro da parede, a cerca de 36 células do chão e fora do mapa | bloco (0, 1) da peça sem giro, com a chave `@`, na frente da toca; ao carregar, a porta do jogo. Pedida em 17/12/2026. As outras 3 peças que a lista dá para a toca (`FallenTreeWoods_in`, `FallenTreeSlash_in` e `_out`) não apareceram neste mapa e não foram alteradas |
| The Grelwood (`G1_4`) | saída The Red Vale | a lista indica o bloco (2, 4) da peça `redvale_transition_02_oldforest`, de 3 x 9 blocos, dentro da parede, a cerca de 20 células do chão e fora do mapa | bloco (1, 5) da peça sem giro, com a chave `@`, na ponta do caminho; ao carregar, a porta do jogo. Pedida em 17/12/2026 |
| Tomb of the Consort (`G1_9`) | Embattled Trove | a lista indica o canto (4, 7) da peça `Tomb_Landmark_01`, de 5 x 8 blocos, a cerca de 85 células do chão e fora do mapa | bloco (2, 3) da peça sem giro, com a chave `@`, no centro do salão do fundo. Pedida em 17/12/2026 |
| The Undercroft (`G5_12`) | Prison | a lista indica o bloco (1, 3) da peça `Tunnels_PrisonCell_01`, de 4 x 7 blocos, na parede abaixo da cela e fora do mapa | bloco (0, 2) da peça sem giro, com a chave `@`, na cela; ao carregar, a entidade `PrisonMinimapIcon`, que fica nela. Pedida em 18/12/2026 |
| The Undercroft (`G5_12`) | saída Cradle of the Nine | a lista indica um bloco da peça `Tunnels_CradleTransition_02`, de 7 x 9 blocos, que no sorteio visto caiu na parede ao lado do fim do corredor e fora do mapa | bloco (3, 4) da peça sem giro, com a chave `@`, no fim do corredor; ao carregar, a porta do jogo. Pedida em 18/12/2026 |
| Blighted Crypt (`G5_8_2`) | Heart of the Blight (+40 Spirit) | a peça `BlightCore01`, de 5 x 2 blocos, é a parede de uma sala, e a chave da lista não acompanha o espelho: no sorteio visto, a marca caiu na fileira de dentro da parede, fora do mapa | bloco (2, 0) da peça sem giro, com a chave `@`, no meio da fileira do lado da sala. Pedida em 18/12/2026 |

O outro Bell (Rewards) de Arastas, da peça `bell_feature_01`, fica como está: a marca é o bloco central e cai em uma praça. O usuário confirmou no jogo que o sino está lá.

O Blighted nest de Blighted Crypt (`G5_8_2`) também fica como está, por decisão do usuário em 18/12/2026: a marca está a cerca de 17 células do ícone do jogo (`NestLandmarkMinimapIcon`), dentro do ninho, que é um bloco sem chão no meio de um cruzamento de corredores e por isso aparece como parede no overlay.

Outras 94 das 373 peças da lista também são indicadas por `x:0-y:0`; nas peças grandes o erro pode se repetir. O espelho também pode deslocar outros pontos da lista, e não há como corrigir todos: ela não diz em que rotação cada bloco foi anotado. Não usar sempre o centro: pioraria os pontos em que a lista acertou o bloco.

## Etapa 8: recompensas permanentes

| ID | Requisito | Status |
|---|---|---|
| RF-21 | Marcar com cor própria os pontos que dão bônus permanente ao personagem: pontos de passiva, Spirit, resistência e vida. | Concluído |
| RF-22 | Marcar todas as recompensas permanentes da campanha: levantar quais existem, comparar com a lista da comunidade e pôr as que faltam na lista do projeto, com a posição conferida no jogo. | Concluído |

Pedido pelo usuário em 17/12/2026. No RF-21, a recompensa é reconhecida pelo nome do ponto, como "(+2 Passive)", "(+30 Spirit)", "(10% Cold Res)", "(+20 Max Life)" ou "(Permanent Bonus)". Pontos do RF-22 devem seguir esse formato para ganhar a cor. Gemas e itens, como o "Res Ring", não são bônus permanente e ficam com a cor comum.

No RF-22, as recompensas dos atos 1 a 6 foram levantadas em 17/12/2026 em cinco guias da versão 1.0 ou próxima (o mais completo é o [Maxroll](https://maxroll.gg/poe2/getting-started/permanent-stats-from-campaign)). Doze pontos que a lista da comunidade já marcava, sem dizer a recompensa, foram renomeados no `extra_points.json`, sem mudar a posição. "Permanent Bonus" também cobre escolhas e bônus de outros tipos (mana, frascos, defesas, espaço de amuleto).

O usuário confirmou o RF-21 no jogo em 17/12/2026, em Clearfell. Vai jogar com um personagem novo, desde o ato 1, e avisar se algum ponto do RF-22 estiver errado.

Em aberto, ainda sem ponto marcado:

| Ato | Recompensa | Dúvida |
|---|---|---|
| 2 | The Final Letter, em Deshar (+2 passivas) | sem ponto na lista; falta a posição |
| 4 | Dark Mists, em Journey's End: Omniphobia (+2 passivas) | sem ponto na lista; falta a posição |
| 4 | Blind Beast, em Isle of Kin ("Goblin Arena (+2 Passive)") | os guias discordam: +2 passivas, ou só uma poção de +10% Lightning Res, com as passivas passadas para Dark Mists no patch 0.4 |
| 6 | The Beast (+2 passivas) | os guias discordam: o chefe deixa o livro ou Doryani o entrega depois; não marcado |

Os interlúdios ficaram de fora: um guia diz que a versão 1.0 os tirou da campanha.

**Aceite do RF-21:** em uma área com recompensa permanente, como Clearfell (Beira of the Rotten), o ponto dela aparece em verde, e os outros pontos continuam em vermelho-claro.

## Etapa 9: endgame

| ID | Requisito | Status |
|---|---|---|
| RF-23 | Marcar o chefe dos mapas do endgame, de longe, sem depender da lista da comunidade. | Concluído |
| RF-24 | Marcar nos mapas do endgame os pontos que a lista da comunidade tiver para eles. | Concluído |

Pedido pelo usuário em 18/12/2026, ao começar o endgame. A lista da comunidade só tem 5 mapas (Bluff, Lost Towers, Mesa, Swamp Tower e Lost Towers sem chefe), e os mapas não têm áreas vizinhas na tabela do jogo, por isso não têm saídas. Mecânicas de liga ficaram de fora nesse pedido; algumas vieram depois, na Etapa 11.

No RF-23, o chefe é a entidade cujo caminho termina em `/BossLocation`, marcada como "Boss". No Mausoleum (`MapMausoleum`), em 18/12/2026, ela já estava carregada ao entrar, a cerca de 700 células do jogador: `Metadata/Monsters/PrimordialBlightedCore/BossLocation`, no centro da arena. O caminho muda de chefe para chefe, por isso vale o fim dele. Perto dela havia também `BossLeagueContentMarkerMain`, a cerca de 115 células, e uma fileira de `BossArenaBlocker`, na entrada da arena; não são usados. Vale em qualquer área, inclusive na campanha. A marca continua depois que o chefe morre.

Em 18/12/2026, no Sulphuric Caverns (`MapSulphuricCaverns`), o chefe não foi marcado: o mapa não tem `BossLocation`. Corrigido a pedido do usuário, com três fontes para o "Boss", da mais exata para a menos:

1. a entidade `.../BossLocation`;
2. a entidade `Metadata/MiscellaneousObjects/ArenaLocatorGlobalVariable`, no centro da arena; no Sulphuric Caverns, a 2 células do centro da peça;
3. só nos mapas (código começando com `Map`): o centro da peça do terreno com `_Boss` no nome, como `SulphuricCaverns_Boss_01.tdt`, de 18 x 18 blocos. As peças estão na memória desde a entrada, então é a estimativa de longe.

Quando uma das duas entidades aparece, a estimativa da peça some, e o lugar não é trocado por uma fonte menos exata.

Em 18/12/2026, no Slick (`MapSlick`), o chefe também não foi marcado: não há nenhuma das duas entidades, e a peça da arena é `SlickArena01.tdt`, sem `_Boss`. O usuário pediu uma regra genérica para todos os mapas. A única pista dos três mapas examinados é a entidade `Metadata/MiscellaneousObjects/BossLeagueContentMarkerMain`, dentro da arena e fora do centro: a 115 células do chefe no Mausoleum, a 67 no Sulphuric Caverns e a 57 no Slick. No Mausoleum e no Slick ela já estava carregada na entrada, a mais de 1.000 células do jogador. Por isso:

- ela é a terceira fonte, abaixo das duas entidades exatas;
- a peça da arena passa a valer também com `Arena` no nome;
- quando o marcador cai dentro de uma peça da arena, a marca vai para o centro da peça. No Slick, ficou em (1161, 494), no meio da arena; o marcador estava em (1189, 446). No Sulphuric Caverns também havia os próprios chefes (`MastodonBossMAP`, `BoneCultist_NecromancerBossMAP`), `BossLeagueContentMarkerMain` no canto da arena e `Checkpoint_Endgame_Boss` antes dela; não são usados.

O RF-24 já funcionava: a lista é buscada pelo código da área, e os mapas usam o mesmo formato (`MapBluff`).

**Limitação:** foram examinados o Mausoleum, o Sulphuric Caverns e o Slick. Num mapa sem as três entidades e cuja peça da arena não tenha `_Boss` nem `Arena` no nome, o chefe fica sem a marca. Só com o marcador, a marca fica dentro da arena, mas pode estar a cerca de 100 células do centro.

## Etapa 10: monstros

| ID | Requisito | Status |
|---|---|---|
| RF-25 | Marcar no mapa os monstros raros (amarelo) e únicos (laranja), só com o ponto, sem nome, enquanto o jogo os tiver carregados. | Concluído |

Pedido pelo usuário em 18/12/2026 (era a proposta P-05), com a ressalva de não pesar no desempenho. Ele escolheu raros e únicos e só o ponto; monstros normais e mágicos não aparecem.

O jogo só envia os monstros perto do jogador, mais ou menos a área da tela: eles estão na lista de entidades ativas, que no Mausoleum tinha 36 entidades. A lista adormecida (2.277 entidades) não é usada, porque leva 160 ms para ler e as posições dela estão desatualizadas. Por isso os raros não aparecem no mapa inteiro.

Para não pesar: a lista ativa é percorrida a cada 50 ms na thread do `tracker.py`, e cada entidade é classificada uma vez só e guardada em cache. O desenho só relê a posição dos raros e únicos, a cada quadro. Ficam de fora os mortos, os aliados e os modificadores invisíveis que o jogo põe sobre o raro (`/MonsterMods/`, `/Daemon/`).

## Etapa 11: mecânicas dos mapas

| ID | Requisito | Status |
|---|---|---|
| RF-26 | Marcar os Unstable Breaches, com o nome e cor própria, assim que o jogo os carregar, e manter a marca até serem usados. | Concluído |
| RF-27 | Marcar os Strongboxes do mesmo jeito, até serem abertos. | Concluído |
| RF-28 | Marcar os supply chests do mesmo jeito. | Concluído |
| RF-29 | Marcar os monstros de essência do mesmo jeito. | Pendente: identificar no jogo |
| RF-30 | Marcar os Ritual Altars do mesmo jeito, até o ritual terminar. | Concluído |

Pedido pelo usuário em 18/12/2026. A ideia era revelar todos de uma vez, mas o jogo não os tem na memória ao entrar: no Penitentiary (`MapPenitentiary`, 1863 x 1863 células), os monstros só estavam carregados até ~300 células do jogador, os baús até ~250 e o Unstable Breach a 172; só a decoração e os marcadores do chefe cobriam o mapa inteiro. Eles são sorteados, então as peças do terreno também não ajudam. O usuário aceitou o alcance: a marca aparece quando o jogo carrega o objeto, bem antes de ele entrar na tela, e fica depois que o jogador se afasta.

O jogo descarrega esses objetos quando o jogador se afasta, inclusive da lista adormecida (o Unstable Breach sumiu dela a ~540 células). Por isso o maphack guarda os que viu. A marca sai quando o objeto deixa de ser utilizável (`TARGETABLE_ENABLED` zerado: o strongbox aberto e uma garrafa quebrada tinham 0, os baús fechados 1), ou quando some estando perto do jogador, o que só acontece depois de usado.

Identificação, em 18/12/2026:
- Unstable Breach: `Metadata/Monsters/Breach/Spawners/UnstableBrequelSpawner` ("Brequel" é o nome interno do Breach). Não tem `Targetable`; sai só quando some perto do jogador.
- Strongbox: `Metadata/Chests/StrongBoxes/BasicStrongboxHigh`, com o ícone de minimapa "Strongbox". Vale qualquer caminho em `/Chests/StrongBoxes/` ou o ícone.
- Supply chest: no Overlook (`MapOverlook`), do lado de dois fechados, `Metadata/Chests/Conquerors/SuppliesChestCampaign` (ícone "ConquerorsEncounter") e `Metadata/Chests/Conquerors/SmallChest`, com um `GenericGuardWerewolfSpawner` dos guardas. Vale qualquer baú em `/Chests/Conquerors/`, com o nome "Supply Chest", e sai ao ser aberto, como o strongbox. Só estavam carregados perto do jogador. Antes disso, o usuário estava do lado de um strongbox, que não é supply chest.
- Essência: nenhuma por perto. Por enquanto vale o ícone "Essence" ou `/Essence` no caminho, ideia do projeto C#, sem conferência.

O ícone do minimapa não era lido: o jogo guarda o endereço da linha do ícone sem alinhamento, e `mem.pointer` o recusava. Isso também afetava as chaves `minimap:` da lista da comunidade.

RF-30, pedido pelo usuário em 18/12/2026, do lado de um altar no Backwash (`MapBackwash`). O altar é `Metadata/Terrain/Leagues/Ritual/RitualRuneObject`, e ao contrário das outras mecânicas está na lista ativa desde a entrada: os três do mapa estavam lá, um a 859 células do jogador, como o projeto C# também viu. Então ele aparece de longe. No mesmo lugar há a luz (`RitualRuneLight`) e a cópia com ícone (`RitualRuneInteractable`, ícone "RitualRune"), que só carrega perto e não é usada, para não duplicar a marca. O primeiro valor do vetor de estados do `StateMachine` (`STATE_MACHINE_STATES`) é 3 quando o ritual terminou: os dois altares feitos tinham 3, e a cópia de um deles o ícone "RitualRuneFinished"; o altar ainda não feito tinha 1. Altar terminado não é marcado.

**Desempenho:** a verificação entra na passada que já existe a cada ~1 s pelas duas listas de entidades, com o mesmo cache por tipo; só os objetos dessas mecânicas são relidos, uma posição e um byte cada. No Backwash, com 5.042 entidades na lista adormecida, essa passada levava 130 ms, por ler o nó e o tipo de cada entidade; passou a guardar as que não interessam pelo id e endereço, sem reler o tipo, e caiu para 33 ms.

## Restrições

| ID | Restrição |
|---|---|
| RN-01 | Python, com pyMeow para o overlay. |
| RN-02 | Somente leitura: não escreve na memória, não injeta código e não envia comandos ao jogo. |

## Propostas

Ainda **não confirmadas**. Não implementar sem confirmação.

| ID | Proposta |
|---|---|

P-01 a P-04 viraram RF-06, RF-07, RF-09 e RF-10; P-06 virou RF-17, sem as rotas; P-07 virou RF-16; P-05 virou RF-25, só com raros e únicos. RF-18 foi pedido pelo usuário em 15/12/2026.

## Em aberto

- Cor e espessura dos traçados: o usuário deve poder mudar?
- O que mostrar além de saídas, pontos importantes e monstros raros: itens?
