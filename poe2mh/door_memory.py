"""Lembra onde estavam as portas já vistas, para mostrá-las antes de o jogo as carregar.

Cidades têm sempre o mesmo terreno: vale a posição exata. Nas áreas sorteadas a cada
visita, vale o bloco da peça do terreno em que a porta estava, desde que ele não se repita.
O bloco é o da peça sem giro: ela pode vir girada ou espelhada em cada sorteio.
"""

import json
import math
import zlib
from collections import Counter
from collections.abc import Iterable
from pathlib import Path

from . import offsets as O
from .exits import UNTURNED, Door, Place, merge

FILE = Path(__file__).resolve().parent.parent / "data" / "doors.json"
Tiles = list[tuple[str, int, int]]


class DoorMemory:
    def __init__(self, path: Path = FILE):
        self._path = path
        self._areas: dict[str, dict] = {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            for area, saved in data.items():
                self._areas[area] = {
                    "layout": int(saved["layout"]),
                    "doors": [[str(name), float(x), float(y)] for name, x, y in saved["doors"]],
                    # As chaves antigas, sem a marca, levavam ao lado errado das peças espelhadas.
                    "tiles": {str(key): str(name) for key, name in saved["tiles"].items() if UNTURNED in key},
                }
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            self._areas = {}  # é só um atalho: sem ele, as portas voltam a ser aprendidas

    def recall(self, area_id: str, tiles: Tiles, blocks: Tiles, listed: Iterable[str] = ()) -> tuple[Place, ...]:
        """Em mapa sorteado de novo, `listed` são as saídas que a nossa lista já põe no bloco certo."""
        saved = self._areas.get(area_id)
        if not saved or not tiles:
            return ()
        if saved["layout"] == _layout(tiles):
            return tuple(Place(name, (x, y)) for name, x, y in saved["doors"])
        half = O.CELLS_PER_TILE / 2
        repeats, listed = Counter(key for key, _, _ in blocks), set(listed)
        return tuple(Place(saved["tiles"][key], (x * O.CELLS_PER_TILE + half, y * O.CELLS_PER_TILE + half))
                     for key, x, y in blocks
                     if key in saved["tiles"] and repeats[key] == 1 and saved["tiles"][key] not in listed)

    def learn(self, area_id: str, tiles: Tiles, blocks: Tiles, seen: Iterable[Door]) -> None:
        """Guarda as portas abertas e esquece as que o jogo desativou."""
        seen = list(seen)
        if not tiles or not seen:
            return
        saved = self._areas.get(area_id, {"layout": None, "doors": [], "tiles": {}})
        layout = _layout(tiles)
        before = [Place(name, (x, y)) for name, x, y in saved["doors"]] if saved["layout"] == layout else []
        doors = merge([*(door.exit for door in seen if door.open), *still_open(before, seen)])
        repeats = Counter(key for key, _, _ in blocks)
        at = {(x, y): key for key, x, y in blocks}
        keys = ((at.get(tuple(int(v // O.CELLS_PER_TILE) for v in door.cell)), door.name) for door in doors)
        new = {
            "layout": layout,
            "doors": [[door.name, *door.cell] for door in doors],
            "tiles": saved["tiles"] | {key: name for key, name in keys if key and repeats[key] == 1},
        }
        if new != saved:
            self._areas[area_id] = new
            self._save()

    def _save(self) -> None:
        try:
            self._path.parent.mkdir(exist_ok=True)
            temporary = self._path.with_suffix(".tmp")
            temporary.write_text(json.dumps(self._areas, ensure_ascii=False, indent=1), encoding="utf-8")
            temporary.replace(self._path)
        except OSError:
            pass  # não conseguir lembrar não pode parar o mapa


def still_open(remembered: Iterable[Place], seen: Iterable[Door]) -> list[Place]:
    """As lembradas, menos as que o jogo mostra desativadas no mesmo lugar."""
    closed = [door.exit for door in seen if not door.open]
    return [item for item in remembered if not any(
        item.name == other.name and math.dist(item.cell, other.cell) < O.CELLS_PER_TILE for other in closed)]


def _layout(tiles: Tiles) -> int:
    return zlib.crc32(repr(tiles).encode())
