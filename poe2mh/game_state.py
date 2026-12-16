"""Chega à área atual e ao mapa grande pelos caminhos fixos, em milissegundos.

Nada é aceito só pelo endereço: a área e o mapa passam pelas mesmas validações
da busca completa. Um caminho vencido resulta em "não achei", nunca em mapa errado.
"""

from .known import KnownOffsets, StatePath
from .memory import Memory, Module
from .player import Located, locate_area
from .ui import find_in_tree


def _follow(mem: Memory, module: Module, path: StatePath, member: int) -> int:
    state = mem.pointer(module.base + path.rva)
    return mem.pointer(state + member) if state else 0


def area_at(mem: Memory, module: Module, known: KnownOffsets, path: StatePath) -> Located | None:
    area = _follow(mem, module, path, path.area)
    return locate_area(mem, area, known.layout) if area else None


def large_map_at(mem: Memory, module: Module, path: StatePath) -> int:
    root = _follow(mem, module, path, path.ui)
    return find_in_tree(mem, [root]) if root else 0


def current_area(mem: Memory, module: Module, known: KnownOffsets) -> Located | None:
    """None também quando não há personagem em jogo: menu ou tela de carregamento."""
    return next(filter(None, (area_at(mem, module, known, path) for path in known.paths)), None)


def current_large_map(mem: Memory, module: Module, known: KnownOffsets) -> int:
    return next(filter(None, (large_map_at(mem, module, path) for path in known.paths)), 0)
