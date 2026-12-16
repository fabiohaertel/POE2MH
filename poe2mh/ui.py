"""Acha o mapa grande na interface do jogo e calcula onde e em que escala ele é desenhado."""

import math
import struct
from dataclasses import dataclass

import numpy as np

from . import offsets as O
from .memory import Memory
from .scan import Pattern

# Resolução de base da interface do jogo (UISettings.xml).
BASE_WIDTH, BASE_HEIGHT = 2560.0, 1600.0
_BASE_DIAGONAL = math.hypot(BASE_WIDTH, BASE_HEIGHT)
# Escala do mapa do jogo: 0,187812 pixel-base por unidade de zoom, dividido por 240.
_ZOOM_FACTOR = 0.187812 / 240.0
_MAX_CHILDREN = 10_000


@dataclass(frozen=True)
class Element:
    address: int
    kind: int  # vtable: igual em elementos do mesmo tipo
    parent: int
    relative: tuple[float, float]
    modifier: tuple[float, float]
    local_scale: float
    flags: int
    scale_index: int
    size: tuple[float, float]
    shift: tuple[float, float]
    default_shift: tuple[float, float]
    zoom: float

    @property
    def visible(self) -> bool:
        return bool(self.flags >> O.UI_FLAG_VISIBLE & 1)

    @property
    def uses_parent_modifier(self) -> bool:
        return bool(self.flags >> O.UI_FLAG_MODIFY_POSITION & 1)

    @property
    def looks_like_large_map(self) -> bool:
        """Zoom plausível e deslocamento padrão de (0, -20). Outro elemento do jogo também passa."""
        return (abs(self.default_shift[0]) < 5 and abs(self.default_shift[1] + 20) < 5
                and 0.05 < self.zoom < 20)


def read_element(mem: Memory, address: int) -> Element | None:
    raw = mem.read(address, O.UI_SPAN)
    # Todo elemento guarda o próprio endereço.
    if raw is None or struct.unpack_from("<Q", raw, O.UI_SELF)[0] != address:
        return None

    def pair(offset: int) -> tuple[float, float]:
        return struct.unpack_from("<2f", raw, offset)

    return Element(
        address=address,
        kind=struct.unpack_from("<Q", raw)[0],
        parent=struct.unpack_from("<Q", raw, O.UI_PARENT)[0],
        relative=pair(O.UI_RELATIVE),
        modifier=pair(O.UI_MODIFIER),
        local_scale=struct.unpack_from("<f", raw, O.UI_LOCAL_SCALE)[0],
        flags=struct.unpack_from("<I", raw, O.UI_FLAGS)[0],
        scale_index=raw[O.UI_SCALE_INDEX],
        size=pair(O.UI_SIZE),
        shift=pair(O.UI_SHIFT),
        default_shift=pair(O.UI_DEFAULT_SHIFT),
        zoom=struct.unpack_from("<f", raw, O.UI_ZOOM)[0],
    )


def read_chain(mem: Memory, address: int) -> list[Element]:
    """O elemento e seus ancestrais, até a raiz."""
    chain, seen = [], set()
    while address and address not in seen and len(chain) < 64:
        seen.add(address)
        element = read_element(mem, address)
        if element is None:
            break
        chain.append(element)
        address = element.parent
    return chain


def _map_candidates(words: np.ndarray, address: int) -> np.ndarray:
    """Índices onde começa um elemento com o deslocamento padrão do mapa grande.

    O jogo tem mais de cem mil elementos; filtrar aqui evita ler um por um.
    """
    count = len(words) - O.UI_SPAN // 8 + 1
    if count <= 0:
        return np.empty(0, dtype=np.int64)
    starts = address + np.arange(count, dtype=np.int64) * 8
    i = np.flatnonzero(words[O.UI_SELF // 8:][:count] == starts)
    shift = words[i + O.UI_DEFAULT_SHIFT // 8].view(np.float32).reshape(-1, 2)
    with np.errstate(invalid="ignore"):  # nos outros elementos estes bytes podem ser qualquer coisa
        return i[(np.abs(shift[:, 0]) < 5) & (np.abs(shift[:, 1] + 20) < 5)]


PATTERN = Pattern(_map_candidates, O.UI_SPAN)


def read_children(mem: Memory, address: int) -> tuple[int, ...]:
    raw = mem.vector(address + O.UI_CHILDREN, 8, _MAX_CHILDREN)
    return struct.unpack(f"<{len(raw) // 8}Q", raw) if raw else ()


def is_live_large_map(mem: Memory, element: Element) -> bool:
    """É o mapa grande em uso, o que o Tab abre?

    Um elemento descartado não consta mais entre os filhos do pai. E só o mapa do Tab tem
    o minimapa, do mesmo tipo, como irmão: há um quase igual a ele que nunca fica visível.
    """
    if not element.looks_like_large_map:
        return False
    siblings = read_children(mem, element.parent)
    return element.address in siblings and any(
        mem.pointer(sibling) == element.kind for sibling in siblings if sibling != element.address)


def is_open(chain: list[Element]) -> bool:
    """O elemento está na tela? Só se ele e todos os ancestrais estiverem visíveis."""
    return bool(chain) and all(element.visible for element in chain)


def find_in_tree(mem: Memory, ancestors: list[int], depth: int = 2) -> int:
    """Procura o mapa grande perto de onde ele estava, do ancestral mais próximo à raiz. 0 se não achar."""
    seen = set()
    for ancestor in ancestors:
        level = [ancestor] if read_element(mem, ancestor) else []
        for _ in range(depth):
            level = [c for parent in level for c in read_children(mem, parent) if c not in seen]
            seen.update(level)
            for address in level:
                element = read_element(mem, address)
                if element and is_live_large_map(mem, element):
                    return address
    return 0


def _scale(element: Element, width: int, height: int) -> tuple[float, float]:
    by_width, by_height = width / BASE_WIDTH, height / BASE_HEIGHT
    x, y = {1: (by_width, by_width), 2: (by_height, by_height),
            3: (by_width, by_height)}.get(element.scale_index, (1.0, 1.0))
    return x * element.local_scale, y * element.local_scale


def map_center(chain: list[Element], width: int, height: int) -> tuple[float, float] | None:
    """Ponto da tela onde o jogo desenha o jogador, repetindo o cálculo do próprio jogo.

    A posição de um elemento não está pronta na memória: sai da soma das posições
    relativas, da raiz até ele, convertendo a escala quando ela muda no caminho.
    """
    if not chain:
        return None
    x, y = chain[-1].relative
    for parent, child in zip(reversed(chain), reversed(chain[:-1])):
        if child.uses_parent_modifier:
            x, y = x + parent.modifier[0], y + parent.modifier[1]
        if (parent.scale_index, parent.local_scale) != (child.scale_index, child.local_scale):
            (px, py), (cx, cy) = _scale(parent, width, height), _scale(child, width, height)
            if not cx or not cy:
                return None
            x, y = x * px / cx, y * py / cy
        x, y = x + child.relative[0], y + child.relative[1]

    element = chain[0]
    sx, sy = _scale(element, width, height)
    # Os dois deslocamentos já estão em pixels da tela; `shift` é o arrasto com as setas.
    center = ((x + element.size[0] / 2) * sx + element.default_shift[0] + element.shift[0],
              (y + element.size[1] / 2) * sy + element.default_shift[1] + element.shift[1])
    return center if all(map(math.isfinite, center)) else None


def map_scale(zoom: float, height: int) -> float:
    """Pixels de tela por célula, antes do cosseno e do seno. Depende só da altura da janela."""
    return _BASE_DIAGONAL * height / BASE_HEIGHT * zoom * _ZOOM_FACTOR
