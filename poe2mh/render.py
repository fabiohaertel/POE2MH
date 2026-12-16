"""Transforma a grade de células em imagem, na projeção isométrica do mapa do jogo."""

import math
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from . import offsets as O

# Cores do PNG da etapa 1, em BGR como o OpenCV espera.
BACKGROUND = (18, 16, 14)
FLOOR = (62, 52, 42)
WALL = (190, 170, 120)
PLAYER = (60, 90, 255)

# Traçado do overlay.
OUTLINE_RGB = (120, 200, 230)
OUTLINE_OPACITY = 0.9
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


def projection(width: int, height: int, scale: float = 1.0) -> np.ndarray:
    """Matriz 2x3 que põe o mapa inteiro em coordenadas positivas."""
    matrix = axes(scale)
    return np.column_stack([matrix, (-height * matrix[0, 1], -(width + height) * matrix[1, 0])])


def outline(walkable: np.ndarray, thickness: int) -> np.ndarray:
    """Células caminháveis a até `thickness` de uma parede. A borda da grade conta como parede."""
    kernel = np.ones((2 * thickness + 1, 2 * thickness + 1), dtype=np.uint8)
    return walkable - cv2.erode(walkable, kernel, borderType=cv2.BORDER_CONSTANT, borderValue=0)


def render_map(grid: np.ndarray, player_cell: tuple[float, float], max_side: int = 4096) -> np.ndarray:
    """Mapa inteiro em uma imagem, para salvar em PNG."""
    height, width = grid.shape
    span_x, span_y = axes(1.0)[0, 0] * (width + height), -axes(1.0)[1, 0] * (width + height)
    scale = min(1.0, max_side / span_x)
    size = (int(span_x * scale), int(span_y * scale))
    matrix = projection(width, height, scale)

    floor = (grid > 0).astype(np.uint8) * 255
    # Contorno mais grosso quando a imagem encolhe, para não sumir.
    walls = outline(floor, math.ceil(1 / scale))

    image = np.full((size[1], size[0], 3), BACKGROUND, dtype=np.uint8)
    for mask, color in ((floor, FLOOR), (walls, WALL)):
        image[cv2.warpAffine(mask, matrix, size, flags=cv2.INTER_LINEAR) > 100] = color

    x, y = matrix @ (*player_cell, 1.0)
    center = (round(x), round(y))
    cv2.circle(image, center, 10, PLAYER, 2, cv2.LINE_AA)
    cv2.circle(image, center, 2, PLAYER, -1, cv2.LINE_AA)
    return image


def save_png(image: np.ndarray, path: Path) -> None:
    ok, data = cv2.imencode(".png", image)
    if not ok:
        raise RuntimeError("Falha ao gerar o PNG.")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data.tobytes())  # cv2.imwrite falha em caminhos com acento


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
                cell: tuple[float, float], center: tuple[float, float]) -> Layer:
    margin = np.array([max(64, screen[0] // 4), max(64, screen[1] // 4)])
    origin = np.asarray(center) - axes(scale) @ cell + margin
    width, height = (int(v) for v in np.array(screen) + 2 * margin)
    mask = outline(walkable, max(1, round(OUTLINE_PIXELS / scale)))
    matrix = np.column_stack([axes(scale), origin])
    alpha = cv2.warpAffine(mask, matrix, (width, height), flags=cv2.INTER_LINEAR)
    return Layer(walkable, scale, screen, margin, origin, alpha,
                 encode_alpha_png(alpha, OUTLINE_RGB, OUTLINE_OPACITY))
