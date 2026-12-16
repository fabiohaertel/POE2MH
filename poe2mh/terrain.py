"""Localiza o terreno pela estrutura, sem endereço fixo, e lê a grade de células.

A estrutura se valida sozinha: número de tiles, bytes por linha e tamanho dos
dados precisam bater entre si, o que não acontece por acaso na memória.
"""

from dataclasses import dataclass

import numpy as np

from . import offsets as O
from .memory import Memory, looks_like_pointer
from .scan import Pattern

MAX_TILES = 4000
_WORDS = O.TERRAIN_SPAN // 8


@dataclass(frozen=True)
class Terrain:
    address: int
    tiles_x: int
    tiles_y: int
    bytes_per_row: int
    data: int

    @property
    def width(self) -> int:
        return self.tiles_x * O.CELLS_PER_TILE

    @property
    def height(self) -> int:
        return self.tiles_y * O.CELLS_PER_TILE

    @property
    def data_size(self) -> int:
        return self.bytes_per_row * self.height


def _matches(words: np.ndarray, _address: int) -> np.ndarray:
    """Índices (em palavras de 8 bytes) onde começa uma estrutura de terreno."""
    count = len(words) - _WORDS + 1
    if count <= 0:
        return np.empty(0, dtype=np.int64)
    tiles_x = words[O.TERRAIN_TILES_X // 8:][:count]
    i = np.flatnonzero((tiles_x >= 1) & (tiles_x <= MAX_TILES))
    tiles_y = words[i + O.TERRAIN_TILES_Y // 8]
    i = i[(tiles_y >= 1) & (tiles_y <= MAX_TILES)]

    width = words[i + O.TERRAIN_TILES_X // 8] * O.CELLS_PER_TILE
    height = words[i + O.TERRAIN_TILES_Y // 8] * O.CELLS_PER_TILE
    row = words[i + O.TERRAIN_BYTES_PER_ROW // 8] & 0xFFFFFFFF
    length = words[i + O.TERRAIN_DATA_END // 8] - words[i + O.TERRAIN_DATA_BEGIN // 8]
    return i[(row == (width + 1) // 2) & (length == row * height)]


def read_terrain(mem: Memory, address: int) -> Terrain | None:
    """Valida e lê o terreno em um endereço conhecido."""
    raw = mem.read(address, O.TERRAIN_SPAN)
    if raw is None:
        return None
    words = np.frombuffer(raw, dtype=np.int64)
    if len(_matches(words, address)) == 0:
        return None
    data = int(words[O.TERRAIN_DATA_BEGIN // 8])
    if not looks_like_pointer(data) or mem.read(data, 8) is None:
        return None
    return Terrain(
        address=address,
        tiles_x=int(words[O.TERRAIN_TILES_X // 8]),
        tiles_y=int(words[O.TERRAIN_TILES_Y // 8]),
        bytes_per_row=int(words[O.TERRAIN_BYTES_PER_ROW // 8]) & 0xFFFFFFFF,
        data=data,
    )


PATTERN = Pattern(_matches, O.TERRAIN_SPAN)


def read_grid(mem: Memory, terrain: Terrain) -> np.ndarray | None:
    """Grade [y, x]: 0 = parede; 1 a 5 = caminhável (5 = longe das paredes)."""
    raw = mem.read(terrain.data, terrain.data_size)
    if raw is None:
        return None
    packed = np.frombuffer(raw, dtype=np.uint8).reshape(terrain.height, terrain.bytes_per_row)
    grid = np.empty((terrain.height, terrain.bytes_per_row * 2), dtype=np.uint8)
    grid[:, 0::2] = packed & 0x0F
    grid[:, 1::2] = packed >> 4
    return grid[:, :terrain.width]  # largura ímpar deixa meio byte sobrando por linha


def is_walkable(mem: Memory, terrain: Terrain, x: float, y: float) -> bool:
    """A posição do mundo cai em uma célula caminhável deste terreno?"""
    cell_x, cell_y = int(x / O.WORLD_PER_CELL), int(y / O.WORLD_PER_CELL)
    if not (0 <= cell_x < terrain.width and 0 <= cell_y < terrain.height):
        return False
    byte = mem.read(terrain.data + cell_y * terrain.bytes_per_row + cell_x // 2, 1)
    return byte is not None and (byte[0] >> (4 * (cell_x & 1))) & 0x0F > 0
