"""Acha as saídas e os pontos importantes da área inteira, mesmo longe do jogador, e os nomes.

A porta é uma entidade com posição e destino exatos, mas o jogo só a carrega quando o
jogador chega perto. Até lá, o ponto é uma estimativa pelas peças do terreno, que estão
todas na memória ao entrar na área. Duas fontes dizem qual peça é qual saída:
- o jogo: a tabela de áreas traz os nomes oficiais das áreas vizinhas;
- a lista da comunidade (GameHelper2): que peça do terreno fica em cada lugar.
Só vira saída o que a lista chama pelo nome de uma vizinha; o resto são pontos importantes:
chefes, baús etc. Alguns deles a lista identifica por uma entidade, em vez de uma peça.
"""

import difflib
import json
import math
import re
import struct
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from . import offsets as O
from .entities import owned_by, read_entity, read_text, read_wstring, walk_map
from .memory import Memory, looks_like_pointer
from .player import Located, read_position
from .terrain import Terrain

LIST_FILE = Path(__file__).resolve().parent.parent / "data" / "important_tgt_files.txt"
EXTRA_FILE = Path(__file__).resolve().parent / "extra_points.json"  # pontos nossos, no mesmo formato
_MAX_LINKS = 64
_SAME_EXIT_CELLS = 4 * O.CELLS_PER_TILE  # a lista pode ter duas peças da mesma saída

# A estimativa é um bloco qualquer da peça da saída, que pode ter mais de 9 x 9 blocos.
_ESTIMATE_ERROR_CELLS = 14 * O.CELLS_PER_TILE

# Prefixos das chaves da lista que não são peças do terreno.
_ENTITY, _ICON = "entity:", "minimap:"

# Lugar do chefe, em qualquer área e sem a lista, do mais exato para o menos:
# - ".../PrimordialBlightedCore/BossLocation" no Mausoleum, já na entrada; o caminho muda de chefe
#   para chefe, o fim não;
# - o centro da arena no Sulphuric Caverns, que não tem a anterior;
# - nos mapas, antes de as entidades carregarem: o centro da peça do terreno da arena, como
#   "SulphuricCaverns_Boss_01.tdt". No Mausoleum a peça (BlightCore01) não tem esse nome.
_BOSS = "Boss"
_BOSS_SUFFIX = "/BossLocation"
_ARENA_CENTER = "Metadata/MiscellaneousObjects/ArenaLocatorGlobalVariable"
_BOSS_TILE = re.compile(r"_boss[_.\d]", re.IGNORECASE)
_MAP_AREA = "Map"  # código das áreas do endgame

# Só na nossa lista: "peça.tdt@x:2-y:9" é o bloco com a peça sem giro nem espelho. As chaves da
# comunidade não desfazem o espelho: em peças sem simetria, o bloco muda de lugar a cada sorteio.
_UNTURNED = "@"

# Como os nomes dos pontos indicam um bônus permanente ao personagem. "Res Ring" é só um item.
_PERMANENT = re.compile(r"\bpassive\b|\d+ spirit\b|\d+% \w+ res\b|\bmax life\b|\bpermanent bonus\b", re.IGNORECASE)


@dataclass(frozen=True)
class Place:
    """Saída ou ponto importante."""

    name: str
    cell: tuple[float, float]

    @property
    def is_permanent(self) -> bool:
        """Dá passiva, Spirit, resistência ou vida."""
        return bool(_PERMANENT.search(self.name))


@dataclass(frozen=True)
class Door:
    exit: Place
    open: bool  # dá para usar agora


@dataclass(frozen=True)
class AreaInfo:
    """Linha da área na tabela WorldAreas do jogo."""

    id: str
    name: str
    neighbors: tuple[str, ...]  # nomes oficiais
    town: str = ""  # a vizinha que é cidade; a lista às vezes a chama só de "Town"


def load_list(path: Path = LIST_FILE) -> dict[str, dict[str, str]]:
    """{código da área: {peça do terreno: nome}}. Vazio se o arquivo faltar ou for inválido."""
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return {area: dict(tiles) for area, tiles in data.items()}
    except (OSError, ValueError, TypeError, AttributeError):
        return {}


def combine(known: dict[str, dict[str, str]], extra: dict[str, dict[str, str]]) -> dict[str, dict[str, str]]:
    """Soma duas listas; na mesma chave, vale a segunda."""
    return {area: {**known.get(area, {}), **extra.get(area, {})} for area in {**known, **extra}}


def _id_and_name(mem: Memory, row: int) -> tuple[str, str]:
    # Os textos da tabela ficam em endereços não alinhados: `mem.pointer` os recusaria.
    pointers = mem.unpack(row + O.WORLD_AREA_ID, "<Q"), mem.unpack(row + O.WORLD_AREA_NAME, "<Q")
    return tuple(read_text(mem, value[0]) if value else "" for value in pointers)


def read_area_info(mem: Memory, area: int) -> AreaInfo | None:
    row = mem.pointer(area + O.AREA_WORLD_AREA)
    area_id, name = _id_and_name(mem, row) if row else ("", "")
    links = mem.unpack(row + O.WORLD_AREA_LINKS, "<QQ") if row else None
    if not area_id or not name or links is None or links[0] > _MAX_LINKS:
        return None
    raw = mem.read(links[1], links[0] * 8) or b""
    rows = [_id_and_name(mem, link) for (link,) in struct.iter_unpack("<Q", raw)]
    town = next((name for link_id, name in rows if link_id.endswith("_town")), "")
    return AreaInfo(area_id, name, tuple(dict.fromkeys(name for _, name in rows if name)), town)


def match_neighbor(label: str, neighbors: tuple[str, ...]) -> str:
    """Vizinha a que o nome da lista se refere, ou vazio. A lista é escrita à mão e varia um pouco."""
    label = label.lower()
    for name in sorted(neighbors, key=len, reverse=True):
        if name.lower() in label or difflib.SequenceMatcher(None, name.lower(), label).ratio() >= 0.9:
            return name
    return ""


def _read_parts(mem: Memory, terrain: Terrain) -> list[tuple[str, int, int, int, int, int]]:
    """Blocos do terreno: (peça, x e y dentro dela, rotação, x, y). Vazio se a leitura não bater."""
    count = terrain.tiles_x * terrain.tiles_y
    raw = mem.vector(terrain.address + O.TERRAIN_TILES, O.TILE_SIZE, count)
    if raw is None or len(raw) != count * O.TILE_SIZE:
        return []
    paths, tiles = {}, []  # poucas peças diferentes se repetem milhares de vezes
    for i in range(count):
        at = i * O.TILE_SIZE
        file = struct.unpack_from("<Q", raw, at + O.TILE_FILE)[0]
        if file not in paths:
            paths[file] = read_wstring(mem, file + O.TILE_FILE_PATH) if looks_like_pointer(file) else ""
        if paths[file]:
            part = raw[at + O.TILE_PART:at + O.TILE_PART + 3]
            tiles.append((paths[file], *part, i % terrain.tiles_x, i // terrain.tiles_x))
    return tiles


def read_tiles(mem: Memory, terrain: Terrain) -> list[tuple[str, int, int]]:
    """Peças do terreno: (chave no formato da lista, x, y)."""
    return [(f"{path}x:{part_y}-y:{part_x}" if rotation % 2 else f"{path}x:{part_x}-y:{part_y}", x, y)
            for path, part_x, part_y, rotation, x, y in _read_parts(mem, terrain)]


def unturned_tiles(parts: list[tuple[str, int, int, int, int, int]],
                   labels: Iterable[str]) -> list[tuple[str, int, int]]:
    """Os blocos das peças que a nossa lista indica sem giro, com a chave nesse formato."""
    wanted = {key.split(_UNTURNED)[0] for key in labels if _UNTURNED in key}
    parts = [part for part in parts if part[0] in wanted and part[3] < len(O.TILE_TURNS)]
    last = {}  # último bloco da peça em cada rotação
    for path, part_x, part_y, rotation, _, _ in parts:
        old_x, old_y = last.get((path, rotation), (0, 0))
        last[path, rotation] = max(old_x, part_x), max(old_y, part_y)
    tiles = []
    for path, part_x, part_y, rotation, x, y in parts:
        swap, mirror_x, mirror_y = O.TILE_TURNS[rotation]
        last_x, last_y = last[path, rotation]
        block = last_x - part_x if mirror_x else part_x, last_y - part_y if mirror_y else part_y
        block_x, block_y = reversed(block) if swap else block
        tiles.append((f"{path}{_UNTURNED}x:{block_x}-y:{block_y}", x, y))
    return tiles


def read_unturned_tiles(mem: Memory, terrain: Terrain, labels: Iterable[str]) -> list[tuple[str, int, int]]:
    """Quase nenhuma área usa essas chaves; nas outras, nem lê o terreno de novo."""
    labels = [key for key in labels if _UNTURNED in key]
    return unturned_tiles(_read_parts(mem, terrain), labels) if labels else []


def merge(places: list[Place]) -> tuple[Place, ...]:
    """Junta marcas do mesmo lugar; a primeira prevalece."""
    merged: list[Place] = []
    for item in places:
        if not any(item.name == other.name and _near(item, other) for other in merged):
            merged.append(item)
    return tuple(merged)


def _near(a: Place, b: Place) -> bool:
    return abs(a.cell[0] - b.cell[0]) < _SAME_EXIT_CELLS and abs(a.cell[1] - b.cell[1]) < _SAME_EXIT_CELLS


def tile_places(tiles: list[tuple[str, int, int]], info: AreaInfo,
                known: dict[str, dict[str, str]]) -> tuple[tuple[Place, ...], tuple[Place, ...]]:
    """Saídas e pontos importantes que a lista identifica por uma peça do terreno."""
    labels = known.get(info.id, {})
    exits, points = [], []
    half = O.CELLS_PER_TILE / 2
    for key, x, y in tiles:
        if label := labels.get(key, "").strip():
            cell = (x * O.CELLS_PER_TILE + half, y * O.CELLS_PER_TILE + half)
            name = info.town if label.lower() == "town" else match_neighbor(label, info.neighbors)
            (exits if name else points).append(Place(name or label, cell))
    return merge(exits), merge(points)


def entity_labels(info: AreaInfo, known: dict[str, dict[str, str]]) -> dict[str, str]:
    """{chave: nome} dos pontos que a lista identifica por entidade; ela pode dar várias para o mesmo ponto."""
    labels = {}
    for key, label in known.get(info.id, {}).items():
        for prefix in (_ENTITY, _ICON):
            if key.startswith(prefix):
                labels.update((prefix + part, label.strip()) for part in key[len(prefix):].split("|"))
    return labels


class EntityFinder:
    """Portas e pontos importantes entre as entidades carregadas pelo jogo.

    Guarda o tipo das entidades, que são milhares, para reler só as que interessam.
    O chefe é reconhecido em qualquer área, com ou sem lista.
    """

    def __init__(self, labels: dict[str, str] | None = None):
        self._labels = labels or {}
        self._has_icons = any(key.startswith(_ICON) for key in self._labels)
        self._useful: dict[int, bool] = {}
        # O lugar do chefe fica, mesmo que a entidade seja descarregada, e só é trocado por um mais exato.
        self.boss: Place | None = None
        self._boss_rank = len(_BOSS_SOURCES)

    def find(self, mem: Memory, located: Located) -> tuple[list[Door], list[Place]]:
        doors, points = [], []
        for entities in (located.layout.awake_map, located.layout.sleeping_map):
            for address in walk_map(mem, located.area + entities):
                kind = mem.pointer(address + O.ENTITY_DETAILS)  # o mesmo para entidades iguais
                if not kind or self._useful.get(kind) is False:
                    continue
                entity = read_entity(mem, address)
                if entity is None or not entity.components:
                    continue  # leitura no meio de uma alteração do jogo; a próxima resolve
                is_door = "AreaTransition" in entity.components
                label = self._labels.get(_ENTITY + entity.path, "")
                rank = _boss_rank(entity.path)  # como o resto, só testado uma vez por tipo de entidade
                has_icon = self._has_icons and "MinimapIcon" in entity.components
                self._useful[kind] = bool(is_door or label or has_icon or rank is not None)
                if is_door and (door := _read_door(mem, address, entity.components, located.area)):
                    doors.append(door)
                if has_icon and not label:
                    label = self._labels.get(_ICON + _read_icon(mem, address, entity.components), "")
                if label and (cell := _read_cell(mem, address, entity.components, located.terrain)):
                    points.append(Place(label, cell))
                if rank is not None and rank < self._boss_rank and (cell := _read_cell(
                        mem, address, entity.components, located.terrain)):
                    self.boss, self._boss_rank = Place(_BOSS, cell), rank
        return doors, points


def _boss_rank(path: str) -> int | None:
    """Posição da entidade em _BOSS_SOURCES; None se ela não indica o chefe."""
    return next((rank for rank, matches in enumerate(_BOSS_SOURCES) if matches(path)), None)


_BOSS_SOURCES = (lambda path: path.endswith(_BOSS_SUFFIX), lambda path: path == _ARENA_CENTER)


def boss_tiles(tiles: list[tuple[str, int, int]], info: AreaInfo) -> tuple[Place, ...]:
    """Nos mapas, o centro de cada peça da arena do chefe: estimativa até as entidades carregarem."""
    if not info.id.startswith(_MAP_AREA):
        return ()
    blocks = {}  # (x, y) -> peça
    for key, x, y in tiles:
        path = key.split(".tdt", 1)[0]
        if _BOSS_TILE.search(path.rsplit("/", 1)[-1] + ".tdt"):
            blocks[x, y] = path
    places = []
    while blocks:  # uma peça pode aparecer mais de uma vez: blocos vizinhos são a mesma
        start, path = blocks.popitem()
        group, queue = [start], [start]
        while queue:
            x, y = queue.pop()
            for near in ((x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
                if blocks.get(near) == path:
                    del blocks[near]
                    group.append(near)
                    queue.append(near)
        xs, ys = [x for x, _ in group], [y for _, y in group]
        places.append(Place(_BOSS, ((min(xs) + max(xs) + 1) / 2 * O.CELLS_PER_TILE,
                                    (min(ys) + max(ys) + 1) / 2 * O.CELLS_PER_TILE)))
    return tuple(places)


def _read_icon(mem: Memory, address: int, components: dict[str, int]) -> str:
    icon = components["MinimapIcon"]
    row = mem.pointer(icon + O.MINIMAP_ICON_ROW) if owned_by(mem, icon, address) else None
    text = mem.unpack(row, "<Q") if row else None
    return read_text(mem, text[0]) if text else ""


def _read_cell(mem: Memory, address: int, components: dict[str, int],
               terrain: Terrain) -> tuple[float, float] | None:
    positioned = components.get("Positioned", 0)
    if not owned_by(mem, positioned, address):
        return None
    world = mem.unpack(positioned + O.POSITIONED_WORLD, "<2f")
    if world is None:
        return None
    x, y = (value / O.WORLD_PER_CELL for value in world)
    return (x, y) if 0 < x < terrain.width and 0 < y < terrain.height else None


def _read_door(mem: Memory, address: int, components: dict[str, int], area: int) -> Door | None:
    transition, render = components["AreaTransition"], components.get("Render", 0)
    if not owned_by(mem, transition, address) or not owned_by(mem, render, address):
        return None
    target = mem.pointer(transition + O.TRANSITION_TARGET)
    position = read_position(mem, render)
    # Passagens dentro da própria área, como escadas, não são saídas.
    if not target or position is None or target == mem.pointer(area + O.AREA_WORLD_AREA):
        return None
    name = _id_and_name(mem, target)[1]
    if not name:
        return None
    targetable = components.get("Targetable", 0)
    enabled = mem.read(targetable + O.TARGETABLE_ENABLED, 1) if owned_by(mem, targetable, address) else None
    cell = (position[0] / O.WORLD_PER_CELL, position[1] / O.WORLD_PER_CELL)
    return Door(Place(name, cell), enabled != b"\0")  # na dúvida, mostra


def with_doors(estimates: tuple[Place, ...], doors: Iterable[Door]) -> tuple[Place, ...]:
    """Cada porta toma o lugar da estimativa mais próxima de mesmo nome; sem estimativa, é uma saída nova.

    Porta fechada não entra como nova: o jogo deixa portas desativadas de outros momentos da história.
    """
    left, found = list(estimates), []
    for door in sorted(doors, key=lambda door: not door.open):  # as abertas escolhem primeiro
        same = [item for item in left if item.name == door.exit.name]
        nearest = min(same, key=lambda item: math.dist(item.cell, door.exit.cell), default=None)
        if nearest and math.dist(nearest.cell, door.exit.cell) < _ESTIMATE_ERROR_CELLS:
            left.remove(nearest)
        elif not door.open:
            continue
        found.append(door.exit)
    return merge([*found, *left])
