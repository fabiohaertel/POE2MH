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
from .entities import owned_by, read_entity, read_text, read_wstring, walk_ids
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
_EACH = "entities:"  # só na nossa lista: cada entidade desse tipo é um ponto, em vez de uma só por nome

# Lugar do chefe, em qualquer área e sem a lista, do mais exato para o menos:
# - ".../PrimordialBlightedCore/BossLocation" no Mausoleum, já na entrada; o caminho muda de chefe
#   para chefe, o fim não;
# - o centro da arena no Sulphuric Caverns, que não tem a anterior;
# - um marcador dentro da arena, fora do centro (50 a 115 células), visto nos três mapas
#   examinados (Mausoleum, Sulphuric Caverns e Slick), já na entrada;
# - nos mapas, antes de as entidades carregarem: o centro da peça do terreno da arena, como
#   "SulphuricCaverns_Boss_01.tdt" ou "SlickArena01.tdt". No Mausoleum a peça (BlightCore01) não tem
#   esse nome. Se o marcador cai dentro de uma delas, vale o centro dela, que é mais exato.
_BOSS = "Boss"
_BOSS_SUFFIX = "/BossLocation"
_ARENA_CENTER = "Metadata/MiscellaneousObjects/ArenaLocatorGlobalVariable"
_ARENA_MARKER = "Metadata/MiscellaneousObjects/BossLeagueContentMarkerMain"
_BOSS_TILE = re.compile(r"_boss[_.\d]|arena", re.IGNORECASE)
_MAP_AREA = "Map"  # código das áreas do endgame

# Mecânicas dos mapas (RF-26 a RF-37): nome, caminho da entidade e ícone do minimapa que as indicam.
# O jogo só as carrega perto do jogador (~170 a 300 células) e as descarrega ao se afastar, por isso
# ficam guardadas. Saem quando deixam de ser utilizáveis, ou quando somem com o jogador perto.
# O altar de Ritual e, na Trial of the Sekhemas, os cristais, as saídas das salas e os cronômetros são
# exceção: estão carregados desde a entrada, em qualquer distância.
BREACH, STRONGBOX, ESSENCE, RITUAL, SUPPLY = "Unstable Breach", "Strongbox", "Essence", "Ritual", "Supply Chest"
DELIRIUM, DELIRIUM_USED = "Delirium Mirror", "Delirium Mirror (used)"
SHARD = "Fracturing Mirror"  # os que surgem pelo caminho depois de ativar o Delirium Mirror
CRYSTAL, LEVER = "Crystal", "Lever"
CRYSTAL_USED, LEVER_USED = "Crystal (used)", "Lever (used)"
_USED = {CRYSTAL: CRYSTAL_USED, LEVER: LEVER_USED}  # depois de usados, continuam no mapa com outra cor
LEVER_DOOR, LEVER_DOOR_OPEN = "Door", "Door (open)"
ROOM_EXIT, TIMER, FOUNTAIN, CHEST, WATER = "Room Exit", "Timer Room", "Fountain", "Chest", "Sacred Water"
_MECHANICS = ((BREACH, re.compile(r"/UnstableBrequel"), ""),
              (RITUAL, re.compile(r"/Leagues/Ritual/RitualRuneObject$"), ""),  # não a luz nem a cópia com ícone
              (DELIRIUM, re.compile(r"/Leagues/Delirium/Objects/DeliriumInitiator$"), "AfflictionInitiator"),
              (SHARD, re.compile(r"/LeagueDelirium/DoodadDaemons/DoodadDaemonShardPack"), ""),
              (CRYSTAL, re.compile(r"/MarakethSanctumTrial/Hazards/HourglassLethal$"), ""),
              (ROOM_EXIT, re.compile(r"/CameraZoom/SanctumPedestal$"), ""),  # ao lado de onde se escolhe a próxima
              (TIMER, re.compile(r"/Sanctum/Objects/SanctumEncounterTimer$"), ""),
              (FOUNTAIN, re.compile(r"/Sanctum/Objects/Rewards/\w*Fountain"), ""),
              (LEVER, re.compile(r"/Sanctum/Objects/SanctumGenericLever$"), ""),
              (LEVER_DOOR, re.compile(r"/Sanctum/Objects/SanctumLogicDoor$"), ""),
              (CHEST, re.compile(r"/Chests/MarakethSanctum/(?!.*(?:Urn|Pot)_)"), ""),  # os vasos não
              (WATER, re.compile(r"/Sanctum/Objects/SanctumMote$"), ""),
              (STRONGBOX, re.compile(r"/Chests/StrongBoxes/", re.IGNORECASE), "Strongbox"),
              (SUPPLY, re.compile(r"/Chests/Conquerors/"), ""),  # o principal e os pequenos em volta
              (ESSENCE, re.compile(r"/Essence", re.IGNORECASE), "Essence"))
# Todo item no chão é a mesma entidade: o que ele é está no item para o qual ela aponta.
SOUL_CORE = "Soul Core"  # RF-38, em Jiquani's Machinarium
_SOUL_CORE_ITEM = re.compile(r"/QuestItems/.*/VaalKeyGem")
_NOT_MECHANIC = ("/MonsterMods/", "/Daemon/")  # modificadores invisíveis sobre os monstros
_GONE_NEAR_CELLS = 150  # bem dentro do alcance em que o jogo mantém as entidades

# Só na nossa lista: "peça.tdt@x:2-y:9" é o bloco com a peça sem giro nem espelho. As chaves da
# comunidade não desfazem o espelho: em peças sem simetria, o bloco muda de lugar a cada sorteio.
UNTURNED = "@"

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


def read_parts(mem: Memory, terrain: Terrain) -> list[tuple[str, int, int, int, int, int]]:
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


def turned_tiles(parts: list[tuple[str, int, int, int, int, int]]) -> list[tuple[str, int, int]]:
    """Peças do terreno: (chave no formato da lista da comunidade, x, y)."""
    return [(f"{path}x:{part_y}-y:{part_x}" if rotation % 2 else f"{path}x:{part_x}-y:{part_y}", x, y)
            for path, part_x, part_y, rotation, x, y in parts]


def unturned_tiles(parts: list[tuple[str, int, int, int, int, int]]) -> list[tuple[str, int, int]]:
    """Os mesmos blocos, com a chave da peça sem giro nem espelho: a mesma em qualquer sorteio."""
    parts = [part for part in parts if part[3] < len(O.TILE_TURNS)]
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
        tiles.append((f"{path}{UNTURNED}x:{block_x}-y:{block_y}", x, y))
    return tiles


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
        for prefix in (_ENTITY, _EACH, _ICON):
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
        self.repeated = {label for key, label in self._labels.items() if key.startswith(_EACH)}
        self._has_icons = any(key.startswith(_ICON) for key in self._labels)
        self._useful: dict[int, bool] = {}
        # Entidades que não interessam, por (id, endereço): nem o tipo delas é relido. São milhares.
        self._skip: set[tuple[int, int]] = set()
        self._mechanic: dict[int, str] = {}  # tipo de entidade -> mecânica, "" se não é uma
        # Mecânicas vistas e ainda não usadas: endereço -> (tipo da entidade, lugar).
        # Se o endereço passa a outra entidade, a chave vira (endereço, célula).
        self._mechanics: dict[int | tuple, tuple[int, Place]] = {}
        # O lugar do chefe fica, mesmo que a entidade seja descarregada, e só é trocado por um mais exato.
        self.boss: Place | None = None
        self.boss_rank = len(_BOSS_SOURCES)

    @property
    def mechanics(self) -> tuple[Place, ...]:
        return tuple(place for _, place in self._mechanics.values())

    def find(self, mem: Memory, located: Located) -> tuple[list[Door], list[Place]]:
        doors, points, listed = [], [], set()
        for entities in (located.layout.awake_map, located.layout.sleeping_map):
            for key in walk_ids(mem, located.area + entities):
                address = key[1]
                listed.add(address)
                if key in self._skip:
                    continue
                kind = mem.pointer(address + O.ENTITY_DETAILS)  # o mesmo para entidades iguais
                if kind and address in self._mechanics and self._mechanics[address][0] != kind:
                    self._detach(address)
                if kind and self._useful.get(kind) is False:
                    self._skip.add(key)
                if not kind or self._useful.get(kind) is False:
                    continue
                entity = read_entity(mem, address)
                if entity is None or not entity.components:
                    continue  # leitura no meio de uma alteração do jogo; a próxima resolve
                if "WorldItem" in entity.components:
                    self._useful[kind], self._mechanic[kind] = True, ""  # cada item é um caso
                    self._see_item(mem, key, kind, entity.components, located.terrain)
                    continue
                is_door = "AreaTransition" in entity.components
                label = self._labels.get(_ENTITY + entity.path) or self._labels.get(_EACH + entity.path, "")
                rank = _boss_rank(entity.path)  # como o resto, só testado uma vez por tipo de entidade
                has_icon = self._has_icons and "MinimapIcon" in entity.components
                if kind not in self._mechanic:
                    self._mechanic[kind] = _mechanic_of(mem, address, entity)
                mechanic = self._mechanic[kind]
                self._useful[kind] = bool(is_door or label or has_icon or rank is not None or mechanic)
                if mechanic:
                    self._see_mechanic(mem, address, kind, mechanic, entity.components, located.terrain)
                if is_door and (door := _read_door(mem, address, entity.components, located.area)):
                    doors.append(door)
                if has_icon and not label:
                    label = self._labels.get(_ICON + _read_icon(mem, address, entity.components), "")
                if label and (cell := _read_cell(mem, address, entity.components, located.terrain)):
                    points.append(Place(label, cell))
                if rank is not None and rank < self.boss_rank and (cell := _read_cell(
                        mem, address, entity.components, located.terrain)):
                    self.boss, self.boss_rank = Place(_BOSS, cell), rank
        self._forget_gone(listed, located.current_position(mem))
        return doors, points

    def _detach(self, address: int) -> None:
        """O endereço passou a outra entidade: a marca fica, como a de qualquer objeto descarregado."""
        kind, place = self._mechanics.pop(address)
        self._mechanics[address, place.cell] = kind, place

    def _see_item(self, mem: Memory, key: tuple[int, int], kind: int, components: dict[str, int],
                  terrain: Terrain) -> None:
        address, world_item = key[1], components["WorldItem"]
        item = mem.pointer(world_item + O.WORLD_ITEM_ENTITY) if owned_by(mem, world_item, address) else None
        item = read_entity(mem, item) if item else None
        cell = _read_cell(mem, address, components, terrain)
        if item is None or cell is None:
            return  # leitura falha; a próxima resolve
        is_core = bool(_SOUL_CORE_ITEM.search(item.path))
        if address in self._mechanics and not (is_core and self._mechanics[address][1].cell == cell):
            self._detach(address)
        if is_core:
            self._see_mechanic(mem, address, kind, SOUL_CORE, components, terrain)
        else:
            self._skip.add(key)

    def _see_mechanic(self, mem: Memory, address: int, kind: int, name: str, components: dict[str, int],
                      terrain: Terrain) -> None:
        if name == SHARD:  # o Targetable dele é sempre 0; quem diz se quebrou é o estado
            broken = _read_state(mem, address, components, O.SHARD_BROKEN)
            if broken is None:
                return  # leitura falha: fica o que já se sabia
            if broken:
                self._mechanics.pop(address, None)
                return
        targetable = components.get("Targetable", 0)
        if name != SHARD and targetable and owned_by(mem, targetable, address) and \
                mem.read(targetable + O.TARGETABLE_ENABLED, 1) == b"\0":
            if name not in _USED:
                self._mechanics.pop(address, None)  # aberto, quebrado ou já ativado
                return
            name = _USED[name]
        state = _read_state(mem, address, components) if name in (RITUAL, LEVER_DOOR, DELIRIUM) else None
        if name == LEVER_DOOR:
            if state is None:
                return  # leitura falha: fica o que já se sabia
            name = LEVER_DOOR if state == O.LOGIC_DOOR_CLOSED else LEVER_DOOR_OPEN
        if name == DELIRIUM and state is not None and state != O.DELIRIUM_READY:
            name = DELIRIUM_USED  # já ativado: continua no mapa, como os cristais clicados
        if name == RITUAL and state == O.RITUAL_DONE:
            self._mechanics.pop(address, None)
        elif cell := _read_cell(mem, address, components, terrain):
            if address not in self._mechanics:
                # O jogo descarregou e recarregou o objeto em outro endereço: a marca antiga pode estar desatualizada.
                for old, (old_kind, place) in list(self._mechanics.items()):
                    if self._mechanic.get(old_kind) == self._mechanic.get(kind) and place.cell == cell:
                        del self._mechanics[old]
            self._mechanics[address] = kind, Place(name, cell)

    def _forget_gone(self, listed: set[int], world: tuple[float, float, float] | None) -> None:
        """Sumiu com o jogador perto: foi usado. Longe, é só o jogo que a descarregou."""
        if world is None:
            return
        player = world[0] / O.WORLD_PER_CELL, world[1] / O.WORLD_PER_CELL
        for address, (_, place) in list(self._mechanics.items()):
            if address not in listed and math.dist(place.cell, player) < _GONE_NEAR_CELLS:
                del self._mechanics[address]


def _read_state(mem: Memory, address: int, components: dict[str, int], index: int = 0) -> int | None:
    machine = components.get("StateMachine", 0)
    states = mem.unpack(machine + O.STATE_MACHINE_STATES, "<QQ") if owned_by(mem, machine, address) else None
    if not states or not looks_like_pointer(states[0]) or not states[0] + 4 * (index + 1) <= states[1] <= states[0] + 0x400:
        return None
    value = mem.unpack(states[0] + 4 * index, "<i")
    return value[0] if value else None


def _mechanic_of(mem: Memory, address: int, entity) -> str:
    """Nome da mecânica que a entidade indica, ou vazio."""
    if any(part in entity.path for part in _NOT_MECHANIC):
        return ""
    icon = _read_icon(mem, address, entity.components) if "MinimapIcon" in entity.components else ""
    return next((name for name, path, prefix in _MECHANICS
                 if path.search(entity.path) or (prefix and icon.startswith(prefix))), "")


def _boss_rank(path: str) -> int | None:
    """Posição da entidade em _BOSS_SOURCES; None se ela não indica o chefe."""
    return next((rank for rank, matches in enumerate(_BOSS_SOURCES) if matches(path)), None)


_BOSS_SOURCES = (lambda path: path.endswith(_BOSS_SUFFIX), lambda path: path == _ARENA_CENTER,
                 lambda path: path == _ARENA_MARKER)
_MARKER_RANK = 2


@dataclass(frozen=True)
class Arena:
    """Peça do terreno da arena do chefe, em células."""

    low: tuple[float, float]
    high: tuple[float, float]

    @property
    def center(self) -> Place:
        return Place(_BOSS, ((self.low[0] + self.high[0]) / 2, (self.low[1] + self.high[1]) / 2))

    def __contains__(self, cell: tuple[float, float]) -> bool:
        return all(low <= value <= high for low, value, high in zip(self.low, cell, self.high))


def boss_places(finder: "EntityFinder", arenas: tuple[Arena, ...]) -> tuple[Place, ...]:
    """O lugar do chefe pela melhor fonte que se tem até agora."""
    if finder.boss is None:
        return tuple(arena.center for arena in arenas)
    if finder.boss_rank == _MARKER_RANK:  # o marcador fica fora do centro da arena
        for arena in arenas:
            if finder.boss.cell in arena:
                return (arena.center,)
    return (finder.boss,)


def boss_tiles(tiles: list[tuple[str, int, int]], info: AreaInfo) -> tuple[Arena, ...]:
    """Nos mapas, as peças da arena do chefe: estimativa até as entidades carregarem."""
    if not info.id.startswith(_MAP_AREA):
        return ()
    blocks = {}  # (x, y) -> peça
    for key, x, y in tiles:
        path = key.split(".tdt", 1)[0]
        if _BOSS_TILE.search(path.rsplit("/", 1)[-1] + ".tdt"):
            blocks[x, y] = path
    arenas = []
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
        arenas.append(Arena((min(xs) * O.CELLS_PER_TILE, min(ys) * O.CELLS_PER_TILE),
                            ((max(xs) + 1) * O.CELLS_PER_TILE, (max(ys) + 1) * O.CELLS_PER_TILE)))
    return tuple(arenas)


def _read_icon(mem: Memory, address: int, components: dict[str, int]) -> str:
    icon = components["MinimapIcon"]
    # A linha fica em endereço não alinhado, que `mem.pointer` recusaria.
    row = mem.unpack(icon + O.MINIMAP_ICON_ROW, "<Q") if owned_by(mem, icon, address) else None
    text = mem.unpack(row[0], "<Q") if row and row[0] else None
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
