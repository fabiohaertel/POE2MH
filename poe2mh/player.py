"""Acha o jogador e, por meio dele, qual dos terrenos é o da área atual."""

import math
import struct
from collections.abc import Iterable
from dataclasses import dataclass

from . import offsets as O
from .entities import owned_by, read_entity, walk_map
from .memory import Memory, looks_like_pointer
from .offsets import AreaLayout
from .terrain import Terrain, is_walkable, read_terrain

# Distância máxima antes do terreno em que a redescoberta procura o jogador.
_SEARCH_SPAN = 0x2000


@dataclass(frozen=True)
class Located:
    terrain: Terrain
    layout: AreaLayout
    area: int
    player: int
    render: int  # componente que guarda a posição
    player_path: str
    position: tuple[float, float, float]
    on_walkable_cell: bool

    def current_position(self, mem: Memory) -> tuple[float, float, float] | None:
        """Posição de agora; None se o jogador saiu desta área ou o objeto dele foi recriado."""
        # Se o jogador foi recriado, o objeto antigo segue intacto, mas a área já aponta para o novo.
        if (mem.pointer(self.area + self.layout.local_player) != self.player
                or mem.pointer(self.player + O.ENTITY_AREA) != self.area
                or not owned_by(mem, self.render, self.player)):
            return None
        return read_position(mem, self.render)


def read_position(mem: Memory, render: int) -> tuple[float, float, float] | None:
    position = mem.unpack(render + O.RENDER_POSITION, "<3f")
    if position is None or not all(map(math.isfinite, position)):
        return None
    x, y, _ = position
    return position if 0 < x <= 500_000 and 0 < y <= 500_000 else None


def _check(mem: Memory, terrain: Terrain, layout: AreaLayout) -> Located | None:
    """Aceita o terreno só se for o da área em que o jogador está agora."""
    area = terrain.address - layout.terrain
    player = mem.pointer(area + layout.local_player)
    # Áreas antigas também apontam para o jogador, mas ele só aponta para a atual.
    if not player or mem.pointer(player + O.ENTITY_AREA) != area:
        return None
    entity = read_entity(mem, player)
    if entity is None or not entity.path.startswith("Metadata/Characters/"):
        return None
    render = entity.components.get("Render", 0)
    if not owned_by(mem, render, player):
        return None
    if player not in walk_map(mem, area + layout.awake_map):
        return None
    position = read_position(mem, render)
    if position is None:
        return None
    walkable = is_walkable(mem, terrain, position[0], position[1])
    return Located(terrain, layout, area, player, render, entity.path, position, walkable)


def _discover_layout(mem: Memory, terrain: Terrain, known: AreaLayout) -> AreaLayout | None:
    """Recalcula os offsets da área depois de um patch.

    Antes do terreno, na mesma área, há um ponteiro para o jogador. O jogador
    aponta para o início da área, e daí saem os demais offsets.
    """
    for back in range(8, _SEARCH_SPAN + 1, 8):
        player = mem.pointer(terrain.address - back)
        if not player:
            continue
        area = mem.pointer(player + O.ENTITY_AREA)
        terrain_offset = terrain.address - area
        if not back <= terrain_offset <= _SEARCH_SPAN:
            continue
        entity = read_entity(mem, player)
        if entity is None or not entity.path.startswith("Metadata/Characters/"):
            continue
        raw = mem.read(area, terrain_offset)
        if raw is None:
            continue

        words = struct.unpack(f"<{terrain_offset // 8}Q", raw)
        for index, word in enumerate(words):
            if looks_like_pointer(word) and player in walk_map(mem, area + index * 8):
                return AreaLayout(
                    local_player=words.index(player) * 8,
                    awake_map=index * 8,
                    # Os dois mapas andaram juntos em todos os patches registrados.
                    sleeping_map=index * 8 + known.sleeping_map - known.awake_map,
                    terrain=terrain_offset,
                )
    return None


def locate_area(mem: Memory, area: int, layout: AreaLayout) -> Located | None:
    """Lê a área neste endereço, se for a atual e já estiver carregada."""
    terrain = read_terrain(mem, area + layout.terrain)
    return _check(mem, terrain, layout) if terrain else None


def follow(mem: Memory, layout: AreaLayout, areas: Iterable[int], player: int = 0) -> Located | None:
    """Área atual sem varrer a memória, a partir do jogador ou de áreas já conhecidas.

    Áreas antigas continuam apontando para o jogador de agora, mesmo que ele tenha
    sido recriado na troca. Devolve None durante o carregamento.
    """
    players = dict.fromkeys([player, *(mem.pointer(area + layout.local_player) for area in areas)])
    for candidate in filter(None, players):
        area = mem.pointer(candidate + O.ENTITY_AREA)
        if area and (found := locate_area(mem, area, layout)):
            return found
    return None


def locate(mem: Memory, terrains: list[Terrain], known: AreaLayout) -> Located | None:
    """Tenta os offsets conhecidos; se nenhum terreno servir, redescobre-os."""
    for terrain in terrains:
        if found := _check(mem, terrain, known):
            return found
    for terrain in terrains:
        layout = _discover_layout(mem, terrain, known)
        if layout and (found := _check(mem, terrain, layout)):
            return found
    return None
