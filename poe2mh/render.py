"""Transforma a grade de células na camada de traçados do overlay, na projeção isométrica do mapa do jogo."""

import math
import struct
import zlib
from dataclasses import dataclass

import cv2
import numpy as np

from . import offsets as O

# Traçado do overlay.
OUTLINE_RGB = (120, 200, 230)
OUTLINE_OPACITY = 0.9  # padrão; o config.toml pode mudar
OUTLINE_PIXELS = 1.6


def axes(scale: float) -> np.ndarray:
    """Matriz 2x2 de célula para pixel: x = (cx - cy)·cos, y = -(cx + cy)·sen."""
    angle = math.radians(O.CAMERA_ANGLE_DEG)
    c, s = math.cos(angle) * scale, math.sin(angle) * scale
    return np.array([[c, -c], [-s, -s]])


def to_screen(cell: tuple[float, float], player: tuple[float, float], center: tuple[float, float],
              scale: float) -> tuple[float, float]:
    """Ponto da tela de uma célula, com o jogador desenhado em `center`."""
    x, y = axes(scale) @ np.subtract(cell, player) + center
    return float(x), float(y)


def outline(walkable: np.ndarray, thickness: int) -> np.ndarray:
    """Células caminháveis a até `thickness` de uma parede. A borda da grade conta como parede."""
    kernel = np.ones((2 * thickness + 1, 2 * thickness + 1), dtype=np.uint8)
    return walkable - cv2.erode(walkable, kernel, borderType=cv2.BORDER_CONSTANT, borderValue=0)


def encode_alpha_png(alpha: np.ndarray, rgb: tuple[int, int, int], opacity: float) -> bytes:
    """PNG de uma cor só, em que cada pixel é a transparência.

    O pyMeow só carrega texturas em PNG. Com paleta (1 byte por pixel em vez
    de 4) ele é gerado bem mais rápido do que pelo OpenCV.
    """
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    height, width = alpha.shape
    rows = np.zeros((height, width + 1), dtype=np.uint8)  # 1º byte da linha: sem filtro
    rows[:, 1:] = alpha
    return b"".join((
        b"\x89PNG\r\n\x1a\n",
        chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 3, 0, 0, 0)),
        chunk(b"PLTE", bytes(rgb) * 256),
        chunk(b"tRNS", bytes(round(i * opacity) for i in range(256))),
        chunk(b"IDAT", zlib.compress(rows.tobytes(), 1)),
        chunk(b"IEND", b""),
    ))


@dataclass(frozen=True, eq=False)
class Placement:
    x: float
    y: float
    ratio: float  # quanto esticar a camada; 1 quando o zoom é o mesmo em que ela foi feita
    slack: float  # folga que resta na borda mais próxima: 1 = intacta, negativa = falta mapa na tela


@dataclass(frozen=True, eq=False)
class Layer:
    """Traçado já projetado, maior que a tela, para só deslizar enquanto o jogador anda."""

    walkable: np.ndarray
    scale: float
    screen: tuple[int, int]
    margin: np.ndarray
    origin: np.ndarray  # onde a célula (0, 0) cai na imagem
    alpha: np.ndarray
    png: bytes

    def place(self, cell: tuple[float, float], center: tuple[float, float], scale: float) -> Placement:
        """Onde desenhar a camada para a célula cair em `center`, na escala atual."""
        ratio = scale / self.scale
        position = np.asarray(center) - (axes(self.scale) @ cell + self.origin) * ratio
        if ratio == 1:
            position = np.rint(position)  # com frações de pixel, as linhas finas tremeriam
        end = position + np.array(self.alpha.shape[::-1]) * ratio - self.screen
        slack = min((-position / self.margin).min(), (end / self.margin).min())
        return Placement(float(position[0]), float(position[1]), ratio, float(slack))


def build_layer(walkable: np.ndarray, scale: float, screen: tuple[int, int],
                cell: tuple[float, float], center: tuple[float, float],
                opacity: float = OUTLINE_OPACITY) -> Layer:
    margin = np.array([max(64, screen[0] // 4), max(64, screen[1] // 4)])
    origin = np.asarray(center) - axes(scale) @ cell + margin
    width, height = (int(v) for v in np.array(screen) + 2 * margin)
    mask = outline(walkable, max(1, round(OUTLINE_PIXELS / scale)))
    matrix = np.column_stack([axes(scale), origin])
    alpha = cv2.warpAffine(mask, matrix, (width, height), flags=cv2.INTER_LINEAR)
    return Layer(walkable, scale, screen, margin, origin, alpha,
                 encode_alpha_png(alpha, OUTLINE_RGB, opacity))
