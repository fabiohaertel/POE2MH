"""Busca na memória inteira: a área atual e o mapa grande da interface.

Leva segundos e serve só ao `offset_scan`. O maphack chega aos dois pelos caminhos
fixos (`game_state`).
"""

from dataclasses import dataclass

from . import terrain, ui
from .memory import Memory
from .offsets import AreaLayout
from .player import Located, follow, locate
from .scan import scan_heap


@dataclass
class SearchResult:
    located: Located | None = None
    large_map: int = 0


def search(mem: Memory, layout: AreaLayout, want_area: bool = True, want_map: bool = True) -> SearchResult:
    """Uma só passada para os dois alvos, que termina assim que os encontra."""
    result = SearchResult()
    terrains = []
    patterns = [terrain.PATTERN] * want_area + [ui.PATTERN] * want_map

    for hits in scan_heap(mem, patterns):
        for pattern, address in hits:
            if pattern is ui.PATTERN:
                element = ui.read_element(mem, address)
                if not result.large_map and element and ui.is_live_large_map(mem, element):
                    result.large_map = address
            elif found := terrain.read_terrain(mem, address):
                terrains.append(found)
                area = address - layout.terrain
                # Até uma área antiga serve: ela aponta para o jogador, e ele para a atual.
                result.located = result.located or follow(mem, layout, [area])
        if (result.located or not want_area) and (result.large_map or not want_map):
            return result

    if want_area and not result.located:
        result.located = locate(mem, terrains, layout)  # inclui a redescoberta dos offsets
    return result
