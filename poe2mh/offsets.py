"""Estrutura interna dos objetos do jogo: offsets que raramente mudam em um patch.

Os que sempre mudam ficam em offsets.json (ver known.py), gravados pelo `offset_scan`.

Origem: projeto C# PoE2-MapRadar, em pasta separada (MapScan/AreaLayout.cs,
LocalPlayer.cs, EntityReader.cs, TerrainFinder.cs e UiFinder.cs). Conferidos no jogo em 15/12/2026;
continuaram valendo no patch de 16/12/2026.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class AreaLayout:
    """Offsets a partir do início da área (AreaInstance). Os valores vêm de offsets.json."""

    local_player: int  # ponteiro para a entidade do jogador
    awake_map: int     # std::map das entidades ativas
    sleeping_map: int  # std::map das entidades inativas
    terrain: int       # estrutura do terreno


# Área -> linha dela na tabela WorldAreas
AREA_WORLD_AREA = 0xA8
WORLD_AREA_ID = 0x00       # ponteiro para texto, como o nome
WORLD_AREA_NAME = 0x08
WORLD_AREA_LINKS = 0x16    # quantidade e ponteiro para as linhas das áreas vizinhas

# Terreno
TERRAIN_TILES_X = 0x18
TERRAIN_TILES_Y = 0x20
TERRAIN_TILES = 0x28       # std::vector de peças
TERRAIN_DATA_BEGIN = 0xD0
TERRAIN_DATA_END = 0xD8
TERRAIN_BYTES_PER_ROW = 0x130
TERRAIN_SPAN = 0x138

# Peça do terreno (.tdt), de 23 x 23 células
TILE_SIZE = 0x38
TILE_FILE = 0x08
TILE_FILE_PATH = 0x08      # std::wstring
TILE_PART = 0x34           # 3 bytes: x e y dentro do conjunto de peças, rotação
# Rotação -> (troca x e y, espelha x, espelha y), nessa ordem. Medido em Arastas em 16/12/2026,
# comparando as paredes de peças iguais com rotações diferentes.
TILE_TURNS = ((0, 0, 0), (1, 1, 0), (0, 1, 1), (1, 0, 1), (0, 1, 0), (1, 1, 1), (0, 0, 1), (1, 0, 0))

# Entidade
ENTITY_DETAILS = 0x08
ENTITY_COMPONENTS = 0x10   # std::vector de ponteiros
ENTITY_AREA = 0x78         # área em que a entidade está agora
DETAILS_PATH = 0x08        # std::wstring
DETAILS_LOOKUP = 0x28      # tabela nome -> índice do componente
LOOKUP_ENTRIES = 0x28      # std::vector de {ponteiro do nome, índice}

# Componentes
COMPONENT_OWNER = 0x08
TRANSITION_TARGET = 0x48   # AreaTransition -> linha da área de destino em WorldAreas
TARGETABLE_ENABLED = 0x69  # Targetable: 1 se dá para interagir agora
WORLD_ITEM_ENTITY = 0x28   # WorldItem, o item no chão -> entidade do item em si
RENDER_POSITION = 0x138    # 3 floats: X, Y, altura
POSITIONED_WORLD = 0x4B4   # Positioned: 2 floats, X e Y; existe até em entidades invisíveis, sem Render
MINIMAP_ICON_ROW = 0x20    # MinimapIcon -> linha do ícone, que começa com o ponteiro para o texto dele
MAGIC_RARITY = 0x144       # ObjectMagicProperties: int, 0 normal, 1 mágico, 2 raro, 3 único
LIFE_MAX = 0x1DC           # Life: int; logo depois, a vida atual
STATE_MACHINE_STATES = 0x160  # StateMachine: vetor (início, fim) de int, um por estado
RITUAL_DONE = 3  # primeiro estado do altar de Ritual quando o ritual terminou
DELIRIUM_READY = 0  # primeiro estado do Delirium Mirror antes de ativado; 1 depois
SHARD_BROKEN = 4  # posição do estado que passa de 0 a 1 quando um espelho menor do Delirium quebra
LOGIC_DOOR_CLOSED = 2  # primeiro estado da porta de alavanca da Trial of the Sekhemas; 0 se aberta
POSITIONED_REACTION = 0x1E0  # Positioned: byte; com 0x7F, 1 é aliado (lacaios do jogador)
RARE, UNIQUE = 2, 3

# Elemento de interface. Os campos de mapa (deslocamentos e zoom) só valem no mapa grande.
UI_SELF = 0x08             # o próprio endereço
UI_CHILDREN = 0x10         # std::vector de ponteiros
UI_PARENT = 0xB8
UI_RELATIVE = 0x100        # 2 floats, como todos os pares abaixo
UI_MODIFIER = 0x108
UI_LOCAL_SCALE = 0x118
UI_FLAGS = 0x168
UI_SCALE_INDEX = 0x172
UI_SIZE = 0x270
UI_SHIFT = 0x350          # arrasto com as setas, em pixels da tela
UI_DEFAULT_SHIFT = 0x358
UI_ZOOM = 0x394
UI_SPAN = 0x3A0
UI_FLAG_MODIFY_POSITION = 0x0A  # número do bit em UI_FLAGS
UI_FLAG_VISIBLE = 0x0B

# Geometria
CELLS_PER_TILE = 23
WORLD_PER_CELL = 250 / CELLS_PER_TILE
CAMERA_ANGLE_DEG = 38.7
