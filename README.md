# POE2MH

Maphack do Path of Exile 2 em Python, no estilo do Diablo 2: lê na memória do jogo o mapa completo da área, inclusive o que não foi explorado, e o desenha sobre o mapa do próprio jogo.

> [!CAUTION]
> **Projeto apenas para estudo. Usá-lo no jogo pode causar o BANIMENTO da sua conta.**
>
> Ferramentas como esta violam os termos de uso do jogo. O Path of Exile 2 roda sempre online, então não há como usá-la sem esse risco. Ela só lê a memória, mas isso **não** a torna segura nem indetectável.
>
> O objetivo é aprender sobre leitura de memória, engenharia reversa e overlays. Não use em uma conta que você não aceite perder. O risco é todo seu.

## Funcionalidades

- **Mapa completo:** mostra os traçados da área inteira assim que você entra nela.
- **Alinhado ao mapa do jogo:** acompanha o movimento do personagem, o zoom e o arrasto com as setas. Aparece e some junto com o mapa grande (Tab).
- **Só o maphack:** Shift+Tab abre e fecha o maphack sozinho, sem o mapa do jogo por baixo. Um ponto branco mostra o seu personagem. Se você abrir o mapa do jogo com Tab, esse modo termina.
- **Opacidade ajustável:** escolha no `config.toml` o quanto os traçados do mapa aparecem.
- **Saídas:** marcadas em amarelo, com o nome da área de destino, mesmo as distantes.
- **Chefes e pontos importantes:** baús, altares, missões e escadas, marcados em vermelho-claro, com o nome. Em The Red Vale, os três Obelisks of Rust da missão são marcados desde a entrada. Em Aggorat, os três ídolos também (Idol 1 a Idol 3). Em The Venom Crypts, o venom da missão e o Vaal Beacon também são marcados, e um lugar ainda não identificado aparece como "Ponto 1". Alguns pontos que a lista da comunidade põe no lugar errado são corrigidos, em Clearfell, The Grelwood, Tomb of the Consort, Hunting Grounds, The Manor Ramparts, Isle of Kin, Volcanic Warrens, Kedge Bay, Journey's End, Whakapanu Island, Abandoned Prison, Solitary Confinement, Shrike Island, Arastas, Blighted Crypt, The Undercroft e Aggorat.
- **Chefe dos mapas do endgame:** marcado como "Boss" assim que você entra no mapa, mesmo longe.
- **Monstros raros e únicos:** um ponto amarelo sobre cada raro e laranja sobre cada único, acompanhando o movimento deles. Somem ao morrer.
- **Unstable Breaches e Strongboxes:** marcados com o nome, em roxo e em laranja, assim que o jogo os carrega, bem antes de entrarem na tela. A marca fica quando você se afasta e some depois que o breach é usado ou o strongbox é aberto.
- **Supply Chests:** marcados como "Supply Chest", em azul, do mesmo jeito que os Strongboxes, até serem abertos.
- **Delirium Mirror:** marcado como "Delirium Mirror", em branco, quando você chega perto. Depois de ativado, continua no mapa, em cinza, como "Delirium Mirror (used)". A marca fica quando você se afasta.
- **Espelhos menores do Delirium:** os que surgem pelo caminho depois de ativar o Delirium Mirror são marcados como "Fracturing Mirror", em lilás, assim que o jogo os cria. A marca some quando o espelho quebra.
- **Soul cores de Jiquani's Machinarium:** os caídos no chão são marcados como "Soul Core", em ciano, a umas 180 células do personagem. A marca fica quando você se afasta e some quando você pega o item.
- **Ritual Altars:** marcados como "Ritual", em vermelho, no mapa inteiro, desde a entrada. Os altares já feitos não aparecem.
- **Cristais da Trial of the Sekhemas:** marcados como "Crystal", em ciano, no andar inteiro, desde a entrada. Os já clicados continuam no mapa, em cinza, como "Crystal (used)".
- **Alavancas da Trial of the Sekhemas:** marcadas como "Lever", em verde-limão, a umas 200 células do personagem. A marca fica quando você se afasta, e as já puxadas viram "Lever (used)", em cinza. As portas que elas abrem aparecem como "Door", em rosa, e viram "Door (open)", em cinza. Uma porta aberta de longe só muda no mapa quando você volta a chegar perto dela.
- **Salas da Trial of the Sekhemas:** a saída de cada sala ("Room Exit", em amarelo) e as salas com cronômetro ("Timer Room", em vermelho) aparecem no andar inteiro. As fontes ("Fountain"), os baús ("Chest") e as gotas de Sacred Water aparecem quando você chega perto e somem depois de usados.
- **Recompensas permanentes:** os pontos que dão um bônus permanente, como passiva, Spirit, resistência ou vida, aparecem em verde, com a recompensa no nome.
- **Troca de área rápida:** o novo mapa aparece em até 0,5 s depois que o jogo carrega a área.
- **Atualização após patches:** o `offset_scan` encontra e valida os novos endereços de memória.
- **Somente leitura:** não escreve na memória, não injeta código e não envia comandos ao jogo. No Shift+Tab, só impede que o Tab chegue a ele.

## Requisitos

- Windows x64
- Python 3.11
- Path of Exile 2

## Instalação

Na raiz do projeto, no PowerShell:

```powershell
python -m pip install -r requirements.txt
```

Baixe também a lista de saídas e pontos importantes, que não acompanha o projeto:

```powershell
New-Item -ItemType Directory -Force data
Invoke-WebRequest https://raw.githubusercontent.com/Gordin/GameHelper2/main/Plugins/Radar/important_tgt_files.txt -OutFile data/important_tgt_files.txt
```

Sem ela, as saídas só aparecem de perto ou se já foram vistas, e quase nenhum ponto importante aparece.

## Uso

Com o jogo aberto e o personagem em uma área:

| Comando | O que faz |
|---|---|
| `python -m poe2mh` | Desenha sobre o mapa do jogo. Abra o mapa com Tab, ou só o maphack com Shift+Tab; Ctrl+C no terminal encerra. |
| `.\run` | Atalho para o comando acima. No Prompt de Comando (cmd), basta `run`. |
| `python -m offset_scan` | Atualiza os endereços de memória depois de um patch. |
| `python -m unittest -v` | Roda os testes, sem precisar do jogo. |

Se o jogo roda como administrador, abra o terminal do mesmo jeito.

### Configuração

Edite o `config.toml`, na raiz do projeto, e depois feche e abra o maphack:

| Opção | O que faz |
|---|---|
| `opacidade` | Opacidade dos traçados do mapa, de 0 (invisível) a 100 (cor cheia). O padrão é 90. As marcas e os monstros não mudam. |

### Depois de um patch

Se aparecer um aviso no lugar do mapa:

1. Entre em uma área e rode `python -m offset_scan`.
2. Reinicie o jogo, entre em uma área e rode de novo, para confirmar.

Se o `offset_scan` falhar, o patch mudou estruturas que ele não redescobre, e o código precisa ser ajustado.

## Limitações

- Com Shift+Tab, o zoom é o último usado no mapa do jogo. Para mudá-lo, abra o mapa do jogo com Tab.
- O Shift continua chegando ao jogo no Shift+Tab. Na versão da Steam, essa é também a tecla padrão do painel dela; se houver conflito, troque-a nas configurações da Steam.
- Antes de você chegar perto, a posição de uma saída é uma estimativa e pode errar um pouco.
- Cidades e a maioria dos mapas de endgame não estão na lista. Nelas não há pontos importantes, e as saídas só aparecem de perto ou se já foram vistas. Nos mapas aparecem o chefe, os Unstable Breaches, os Strongboxes, os Supply Chests, o Delirium Mirror, os espelhos menores do Delirium e os Ritual Altars; as outras mecânicas de liga não são marcadas.
- Em alguns mapas, a marca do chefe fica dentro da arena, mas não no centro exato. Se o mapa não tiver nenhuma das pistas que o maphack usa, o chefe não é marcado; até agora foram conferidos o Mausoleum, o Sulphuric Caverns e o Slick.
- Alguns chefes faltam na lista e não são marcados.
- Em Hunting Grounds, Ogham Farmlands é marcada em dois lugares: um deles é um beco sem saída, e o mapa não diz qual.
- Pontos já concluídos continuam marcados.
- Unstable Breaches, Strongboxes, Supply Chests, o Delirium Mirror e os espelhos menores não aparecem no mapa inteiro ao entrar: o jogo só os informa a umas 200 ou 300 células do personagem. Os que você já passou perto continuam marcados.
- Os soul cores de Jiquani's Machinarium também só aparecem quando você se aproxima: nada no mapa indica de longe onde eles estão.
- Na Trial of the Sekhemas, "Room Exit" e "Timer Room" continuam marcados nas salas já feitas. As alavancas não aparecem de longe. Armadilhas e o chefe do andar não são marcados. Só os dois primeiros andares foram examinados.
- Os monstros raros e únicos só aparecem perto do personagem, mais ou menos na área da tela: o jogo não informa os que estão longe.
- Só ficam em verde as recompensas permanentes já identificadas. Faltam ao menos a carta de Deshar e Dark Mists, em Journey's End.

## Créditos

- Lista de saídas e pontos importantes: plugin Radar do [GameHelper2](https://github.com/Gordin/GameHelper2), de Gordin e Lafko.
- Estruturas de memória: baseadas no projeto C# PoE2 Map Radar Helper.

Projeto independente, sem vínculo com a Grinding Gear Games.
