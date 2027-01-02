# POE2MH

Maphack do Path of Exile 2 em Python, no estilo do Diablo 2: lê o mapa completo da área na memória do jogo e o desenha.

## Requisitos: leia antes

**Sempre leia [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md) antes de criar ou mudar um requisito, ou de implementar uma funcionalidade.** Ele é a fonte do que o maphack deve fazer.

- Requisito novo ou alterado na conversa: atualize o arquivo antes do código.
- Não promova item de "Propostas" a requisito sem confirmação do usuário.
- Ao concluir um requisito, atualize o status dele.
- O que o usuário pede e é feito (requisito, correção de ponto) entra direto como Concluído. Não deixe "Em validação" nem "falta confirmar no jogo", e não peça para ele conferir: se não funcionar, ele avisa.

## README

**Sempre atualize o [README.md](README.md) na mesma tarefa em que uma funcionalidade for criada, alterada ou removida.** Ele é para quem vai instalar e usar: descreva o que a funcionalidade faz, sem detalhes internos, e confira também os comandos e as limitações. Só entra o que já funciona, não propostas nem itens pendentes.

Mantenha no topo o aviso de que o projeto é para estudo e pode causar banimento.

## Referência: projeto C#

`C:\DEV\workspaceClaude\PoE2-MapRadar` é um projeto C# parecido, em pasta separada deste. **Quando o usuário pedir uma funcionalidade, veja antes se já existe algo similar lá** e aproveite a ideia, as estruturas e os offsets. Comece pelo `README.md`, que lista o que ele faz. Os comentários do código estão em turco.

| Pasta | Conteúdo |
|---|---|
| `MapScan/` | leitura da memória: área, jogador, entidades, saídas, atlas, interface |
| `MapView/` | desenho; cada funcionalidade em um `OverlayForm.*.cs` (monstros, itens, mecânicas, rotas, atlas) |
| `MapOverlay/` | aplicativo da bandeja e telas de configuração |

- É só consulta: não altere nada lá.
- Existir lá não torna a funcionalidade um requisito daqui.
- Confira no jogo o que vier de lá: offsets podem estar desatualizados, e algumas conclusões dele estavam erradas (ver "Fatos que não são óbvios").

## Comandos

Rode na raiz do projeto:

```powershell
python -m pip install -r requirements.txt
python -m poe2mh              # overlay: mapa completo sobre o mapa do jogo (Tab) ou sozinho (Shift+Tab)
.\run                         # atalho (run.bat) para o comando acima
python -m offset_scan         # depois de um patch: acha e grava os offsets em offsets.json
python -m unittest -v         # testes; não precisam do jogo
```

## Bibliotecas

Windows x64, Python 3.11.

| Biblioteca | Uso |
|---|---|
| `ctypes` (padrão) | abrir o processo e ler a memória |
| `psutil` | achar o processo e o executável |
| `numpy` | varredura da memória e grade de células |
| `opencv-python` | contorno e projeção isométrica |
| `pyMeow` | overlay: janela transparente e textura do mapa |

## Código

| Arquivo | Papel |
|---|---|
| `offsets.json` | offsets que mudam a cada patch; gravado pelo `offset_scan` |
| `config.toml` | preferências do usuário, editadas à mão; o maphack só lê |
| `offset_scan/` | programa que acha, valida e grava esses offsets |
| `poe2mh/config.py` | leitura do `config.toml` |
| `poe2mh/known.py` | leitura e gravação do `offsets.json` |
| `poe2mh/offsets.py` | estrutura interna dos objetos do jogo, que raramente muda |
| `poe2mh/game_state.py` | chega à área e ao mapa grande pelos caminhos fixos |
| `poe2mh/memory.py` | processo e leitura de memória |
| `poe2mh/scan.py` | varredura da memória em paralelo, por padrões |
| `poe2mh/search.py` | busca completa da área e do mapa grande; só o `offset_scan` usa |
| `poe2mh/terrain.py` | padrão do terreno e leitura da grade |
| `poe2mh/entities.py` | entidades, componentes e `std::map` |
| `poe2mh/player.py` | jogador, área atual, troca de área e redescoberta de offsets |
| `poe2mh/exits.py` | saídas e pontos importantes: peças do terreno e, quando carregadas, as entidades; também as mecânicas dos mapas (breach, strongbox, supply chest, ritual, delirium mirror e os espelhos menores dele) e os objetos da Trial of the Sekhemas (cristais, saídas das salas, cronômetros, fontes, baús, gotas, alavancas e portas) e os soul cores no chão de Jiquani's Machinarium, guardados até serem usados |
| `poe2mh/extra_points.json` | pontos nossos que faltam na lista da comunidade ou a corrigem, no mesmo formato; nome vazio anula a chave dela; `peça.tdt@x:2-y:9` é o bloco da peça sem giro, para peças sem simetria; `entities:` é como `entity:`, mas marca todas as entidades daquele tipo, não só uma por nome; editável à mão |
| `poe2mh/monsters.py` | monstros raros e únicos da lista de entidades ativas, com cache por entidade |
| `poe2mh/door_memory.py` | lembra as portas já vistas, em `data/doors.json` (fora do git, pode apagar) |
| `data/important_tgt_files.txt` | a lista da comunidade; fora do git, ver abaixo |
| `poe2mh/ui.py` | mapa grande do jogo: centro e zoom |
| `poe2mh/render.py` | camada de traçados do overlay |
| `poe2mh/tracker.py` | thread que mantém o mapa e o elemento de interface atualizados |
| `poe2mh/window.py` | janelas, foco e teclas do Windows |
| `poe2mh/hotkey.py` | Shift+Tab: gancho de teclado, em processo separado, que retém o Tab antes do jogo |
| `poe2mh/overlay.py` | laço de desenho |
| `poe2mh/__main__.py` | linha de comando |
| `tests/fake_game.py` | processo que imita as estruturas do jogo |

Fluxo: processo → caminho fixo → área atual → jogador e terreno → grade → overlay.

No overlay há dois ritmos. Não misture: trabalho lento na thread errada volta a atrasar a troca de área ou a travar o desenho.

- **Desenho** (principal, a cada quadro): lê posição e zoom e posiciona a textura. A camada nova é montada em outra thread; até lá, a atual continua na tela.
- **`tracker.py`** (a cada 50 ms): detecta a troca de área e chega à nova pelo caminho fixo ou, se falhar, pelos ponteiros do jogador. Milissegundos. Também relê os raros e únicos (~1 ms com o cache); o desenho só lê a posição deles.

Se os offsets não levarem ao mapa em 3 s, o overlay só avisa para rodar o `offset_scan` (RF-15). Não faça a busca completa no maphack: foi decisão do usuário.

## Regras

- **Somente leitura.** Abra o jogo só pelo `memory.py`. Não use `pyMeow.open_process`: ele pede acesso total, inclusive de escrita.
- **Offsets só em `offsets.json` e `offsets.py`.** Não espalhe números pelo código. Não edite `offsets.json` à mão: use o `offset_scan`.
- **Nada de confiar em leitura crua.** O jogo muda a memória durante a leitura: valide ponteiros, tamanhos e o dono do componente.
- **Nunca faça commit nem push**, e não ofereça: o usuário cuida do git.
- Identificadores em inglês; comentários, mensagens e documentos em português.

## Fatos que não são óbvios

- Caminho fixo: `[módulo + rva]` é o estado de jogo, um objeto que guarda a área atual e a interface. Só é `confirmed` depois de valer em dois processos do jogo, porque um ponteiro temporário também passa no primeiro; foi assim que a cadeia do projeto C# quebrou.
- A versão do jogo é identificada pelo timestamp e pelo tamanho da imagem no cabeçalho do executável.
- O jogo mantém áreas antigas na memória, então a varredura acha vários terrenos. A área atual é a que o jogador aponta de volta (`ENTITY_AREA`) e cujo mapa de entidades ativas contém o jogador.
- Na troca de área, o jogo pode recriar o jogador e deixar o objeto antigo intacto. As áreas antigas apontam para o novo: é por elas que se detecta e se segue a troca.
- O elemento do mapa grande sobrevive às trocas de área. Uma leitura que falha não significa que ele mudou; procure de novo na árvore da interface.
- `VirtualQueryEx` leva ~1 s em cada uma de duas regiões reservadas de 100 GB do jogo. Por isso a listagem de regiões corre em paralelo com a leitura.
- Cada byte do terreno guarda 2 células, com a primeira nos 4 bits baixos. Em grades de largura ímpar sobra meio byte por linha.
- Na tela: `x = (cx - cy)·cos`, `y = -(cx + cy)·sen`, com 38,7°. A escala sai do zoom e da altura da janela.
- O pyMeow não faz essa projeção, só carrega textura em PNG e não suaviza ao reduzir. Por isso a camada vai pronta, na escala da tela e com folga nas bordas, e só desliza enquanto o jogador anda.
- O mapa do jogo está aberto quando o elemento dele e todos os ancestrais têm o bit `UI_FLAG_VISIBLE` ligado (medido no jogo: muda a cada Tab e continua ligado atrás do inventário e do menu). Não deduza isso das teclas: dessincroniza. O Tab só é contado para o aviso de offsets.
- Há um elemento quase igual ao mapa grande, com tamanho de tela cheia, que nunca fica visível. O de verdade tem tamanho (0, 0) e o minimapa, do mesmo tipo, como irmão.
- `UI_SHIFT` é o arrasto do mapa com as setas, em pixels da tela (medido em capturas do jogo: 1 para 1). O projeto C# concluiu que ele não se aplicava porque lia o elemento gêmeo.
- O jogo só carrega a porta de saída quando o jogador chega perto; as peças do terreno (`.tdt`) estão todas na memória ao entrar. A lista da comunidade indica um bloco qualquer da peça da saída, que pode ter 9 x 9 blocos: serve de estimativa até a entidade da porta aparecer.
- O jogo mantém portas desativadas de outros momentos da história, às vezes várias para o mesmo destino (Ziggurat Encampment tem 3 para Temple of Kopec). `TARGETABLE_ENABLED` as distingue.
- Entidades que só põem um ícone no mapa do jogo não têm `Render`, mas o `Positioned` traz a posição (`POSITIONED_WORLD`, conferido com 61 entidades). Em Apex of Filth elas estavam carregadas com o jogador a mais de 800 células.
- A área aponta para a linha dela na tabela WorldAreas (`AREA_WORLD_AREA`), que traz os nomes oficiais das vizinhas. Os textos da tabela ficam em endereços não alinhados, que `mem.pointer` recusa.
- Breach, strongbox, essência, Delirium Mirror e os monstros só existem na memória até ~300 células do jogador, e o jogo os tira também da lista adormecida ao se afastar; só a decoração, os marcadores do chefe, os altares de Ritual e, na Trial of the Sekhemas, os cristais, as saídas das salas e os cronômetros cobrem o mapa inteiro. Por isso as mecânicas ficam guardadas no `EntityFinder`.
- A lista adormecida passa de 5.000 entidades em mapas grandes (Backwash). Duas leituras por entidade custavam 130 ms a cada segundo na thread do tracker; por isso o `EntityFinder` guarda as que não interessam por (id, endereço) e nem relê o tipo delas.
- O gancho do Shift+Tab (`WH_KEYBOARD_LL`) barra também o Raw Input, que o jogo importa; `RegisterHotKey` não garantiria isso. O Windows espera o gancho a cada tecla, por isso ele fica fora do processo do desenho. Depois de reter o Tab, retenha também as repetições dele até soltar: senão, soltar o Shift antes abre o mapa do jogo.
- Fechado, o elemento do mapa grande guarda o lugar e o zoom, e os ancestrais dele continuam visíveis. É o que o modo só maphack usa.
- Criar a janela do pyMeow rouba o foco; escondê-la em seguida o devolve.

## Lista de saídas e pontos importantes

`data/important_tgt_files.txt` diz que peça do terreno fica em cada lugar. É do plugin Radar do [GameHelper2](https://github.com/Gordin/GameHelper2) (Gordin e Lafko) e, como no projeto C#, não vai para o git. O maphack não acessa a internet: para atualizá-la, baixe de novo de `https://raw.githubusercontent.com/Gordin/GameHelper2/main/Plugins/Radar/important_tgt_files.txt`. Sem ela, as saídas só aparecem quando o jogo carrega a porta, e só aparecem os pontos de `extra_points.json`.

É saída o que a lista chama pelo nome de uma área vizinha segundo o jogo; o resto é ponto importante. A lista não separa chefes de outros pontos. A recompensa permanente (cor própria) é reconhecida pelo nome, em `Place.is_permanent`: ao criar um ponto desses, siga o formato, como "(+2 Passive)". As chaves `entity:` (caminhos de entidade) e `minimap:` (código do ícone) vêm da posição da entidade; os blocos `*` e `Sanctum*` são ignorados. Em 15/12/2026 as saídas cobriam 108 de 159 ligações das áreas listadas; parte do resto não tem porta (waypoint, barco).

## Depois de um patch

Se os offsets antigos não servirem, o maphack mostra um aviso no lugar do mapa. Para atualizar:

1. Entre em uma área e rode `python -m offset_scan`. Ele só grava se tudo passar na conferência.
2. Reinicie o jogo, entre em uma área e rode de novo, para confirmar.
3. Se "Terreno e jogador" falhar, mudaram os offsets de terreno, entidade ou componente em `offsets.py`. Se "Mapa grande" falhar, ou o overlay ficar desalinhado, confira os `UI_*`. O `offset_scan` não redescobre esses, nem os das saídas (`AREA_WORLD_AREA`, `WORLD_AREA_*`, `TILE_*`, inclusive `TILE_TURNS`, `TRANSITION_TARGET`, `TARGETABLE_ENABLED`) dos pontos (`POSITIONED_WORLD`, `MINIMAP_ICON_ROW`) dos monstros (`MAGIC_RARITY`, `LIFE_MAX`, `POSITIONED_REACTION`) e do Ritual, do Delirium Mirror e dos espelhos menores e das portas de alavanca (`STATE_MACHINE_STATES`, `SHARD_BROKEN`) e dos itens no chão (`WORLD_ITEM_ENTITY`).

Para as estruturas, consulte no projeto C# (`C:\DEV\workspaceClaude\PoE2-MapRadar`): `MapScan/AreaLayout.cs`, `LocalPlayer.cs`, `EntityReader.cs`, `TerrainFinder.cs`, `UiFinder.cs` e `MapView/OverlayForm.cs`.
