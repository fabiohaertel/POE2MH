"""Processo que imita na memória as estruturas do jogo, para testar sem ele.

Uso: python fake_game.py DESLOCAMENTO
O deslocamento (hex) empurra os campos da área, como um patch faria.
Uma linha "move" na entrada leva o jogador para outra área, e "remap" recria o mapa
grande da interface, "toggle" o abre ou fecha, e "pan X Y" o arrasta; "door"
carrega a porta da saída. A resposta é como a inicial.
Os offsets estão escritos aqui de propósito, sem importar poe2mh.offsets.
"""

import ctypes
import json
import re
import struct
import sys

import numpy as np

TILES = (9, 7)  # 207 x 161 células: largura ímpar, com meio byte de sobra por linha
PLAYER_CELL = (50, 40)
EXIT_TILE = (6, 5)
DOOR_CELL = (60, 130)  # longe da peça que a lista indica
BOSS_CELL = (120, 30)  # lugar do chefe, longe do "Boss" da lista
RARE_CELL, UNIQUE_CELL = (70, 20), (90, 25)
FAR_CELL, ESSENCE_CELL = (200, 150), (80, 30)  # a mais de 150 células do jogador e perto dele
RITUAL_CELL = (205, 5)  # a mais de 150 células do jogador
SUPPLY_CELL = (190, 140)  # idem
ITEM_DETAILS: list[int] = []  # o tipo, o mesmo para todo item no chão
DELIRIUM_CELL = (195, 100)  # idem
USED_DELIRIUM_CELL = (195, 120)  # idem
SHARD_CELL = (195, 80)  # idem
CRYSTAL_CELL = (205, 60)  # idem
USED_CRYSTAL_CELL = (35, 45)
TRIAL_PLACES = {  # Trial of the Sekhemas: caminho -> célula; os sem Targetable não são objetos de clicar
    "Metadata/MiscellaneousObjects/CameraZoom/SanctumPedestal": (20, 20),
    "Metadata/Terrain/Gallows/Leagues/Sanctum/Objects/SanctumEncounterTimer": (22, 24),
    "Metadata/Terrain/Gallows/Leagues/Sanctum/Objects/Rewards/SanctumMinorWaterFountain": (24, 28),
    "Metadata/Chests/MarakethSanctum/SmallChests/BurialChamberSmallChest_03": (26, 32),
    "Metadata/Terrain/Leagues/Sanctum/Objects/SanctumMote": (28, 36),
    "Metadata/Terrain/Gallows/Leagues/Sanctum/Objects/SanctumGenericLever": (30, 40),
    "Metadata/Terrain/Gallows/Leagues/Sanctum/Objects/SanctumLogicDoor": (205, 60)}
WORLD_PER_CELL = 250 / 23
MAP_KIND = 0x393E728
_keep = []


def make_grid() -> np.ndarray:
    grid = np.zeros((TILES[1] * 23, TILES[0] * 23), dtype=np.uint8)
    grid[20:60, 20:120] = 5
    grid[60:140, 90:110] = 3
    grid[110:150, 30:190] = 5
    return grid


def alloc(size: int) -> int:
    buffer = ctypes.create_string_buffer(size + 16)
    _keep.append(buffer)
    return (ctypes.addressof(buffer) + 15) & ~15


def put(address: int, fmt: str, *values) -> None:
    data = struct.pack(fmt, *values)
    ctypes.memmove(address, data, len(data))


def put_bytes(data: bytes) -> int:
    address = alloc(len(data))
    ctypes.memmove(address, data, len(data))
    return address


def make_player(area: int) -> int:
    entity, details, lookup, render = alloc(0x100), alloc(0x80), alloc(0x80), alloc(0x200)
    path = "Metadata/Characters/Dex/DexFourb"
    put(details + 0x08, "<QQQQ", put_bytes(path.encode("utf-16-le")), 0, len(path), len(path))
    put(details + 0x28, "<Q", lookup)
    names = [put_bytes(name.ljust(64, b"\0")) for name in (b"Life", b"Render")]
    entries = put_bytes(struct.pack("<Qi4xQi4x", names[0], 0, names[1], 1))
    put(lookup + 0x28, "<QQ", entries, entries + 32)
    components = put_bytes(struct.pack("<QQ", alloc(0x200), render))
    put(entity + 0x08, "<QQQ", details, components, components + 16)
    put(entity + 0x78, "<Q", area)
    put(render + 0x08, "<Q", entity)
    put(render + 0x138, "<3f", *((c + 0.5) * WORLD_PER_CELL for c in PLAYER_CELL), 10.0)
    return entity


def make_door(area: int, target: int, cell: tuple[int, int], enabled: bool = True) -> int:
    """Porta da saída: entidade com a posição exata e a área de destino."""
    entity, details, lookup = alloc(0x100), alloc(0x80), alloc(0x80)
    transition, render, targetable = alloc(0x100), alloc(0x200), alloc(0x90)
    path = "Metadata/MiscellaneousObjects/AreaTransition"
    put(details + 0x08, "<QQQQ", put_bytes(path.encode("utf-16-le")), 0, len(path), len(path))
    put(details + 0x28, "<Q", lookup)
    names = [put_bytes(name.ljust(64, b"\0")) for name in (b"AreaTransition", b"Render", b"Targetable")]
    entries = put_bytes(b"".join(struct.pack("<Qi4x", name, i) for i, name in enumerate(names)))
    put(lookup + 0x28, "<QQ", entries, entries + 48)
    components = put_bytes(struct.pack("<QQQ", transition, render, targetable))
    put(entity + 0x08, "<QQQ", details, components, components + 24)
    put(entity + 0x78, "<Q", area)
    for component in (transition, render, targetable):
        put(component + 0x08, "<Q", entity)
    put(transition + 0x48, "<Q", target)
    put(render + 0x138, "<3f", *((c + 0.5) * WORLD_PER_CELL for c in cell), 10.0)
    put(targetable + 0x69, "<B", enabled)
    return entity


def make_monster(area: int, path: str, rarity: int, cell: tuple[int, int],
                 life: tuple[int, int] = (100, 100), reaction: int = 0) -> int:
    """Monstro: posição no Render, raridade, vida e reação (1 = aliado)."""
    entity, details, lookup = alloc(0x100), alloc(0x80), alloc(0x80)
    parts = {b"Monster": alloc(0x40), b"Render": alloc(0x200), b"ObjectMagicProperties": alloc(0x200),
             b"Life": alloc(0x300), b"Positioned": alloc(0x500)}
    put(details + 0x08, "<QQQQ", put_bytes(path.encode("utf-16-le")), 0, len(path), len(path))
    put(details + 0x28, "<Q", lookup)
    names = [put_bytes(name.ljust(64, b"\0")) for name in parts]
    entries = put_bytes(b"".join(struct.pack("<Qi4x", name, i) for i, name in enumerate(names)))
    put(lookup + 0x28, "<QQ", entries, entries + 16 * len(names))
    components = put_bytes(struct.pack(f"<{len(parts)}Q", *parts.values()))
    put(entity + 0x08, "<QQQ", details, components, components + 8 * len(parts))
    put(entity + 0x78, "<Q", area)
    for component in parts.values():
        put(component + 0x08, "<Q", entity)
    put(parts[b"Render"] + 0x138, "<3f", *((c + 0.5) * WORLD_PER_CELL for c in cell), 10.0)
    put(parts[b"ObjectMagicProperties"] + 0x144, "<i", rarity)
    put(parts[b"Life"] + 0x1DC, "<ii", *life)
    put(parts[b"Positioned"] + 0x1E0, "<B", reaction)
    return entity


def make_landmark(area: int, path: str, icon_id: str, cell: tuple[int, int], enabled: bool | None = None,
                  state: int | None = None, broken: int = 0) -> int:
    """Entidade invisível que só põe um ícone no mapa: sem Render, com a posição no Positioned.

    Com `enabled`, tem também Targetable, como os baús: 0 depois de aberto. Com `state`,
    StateMachine, com esse valor no primeiro estado, como o altar de Ritual: 3 depois de feito.
    `broken` é o quinto estado, dos espelhos menores do Delirium.
    """
    entity, details, lookup = alloc(0x100), alloc(0x80), alloc(0x80)
    parts = {b"MinimapIcon": alloc(0x100), b"Positioned": alloc(0x500)}
    if enabled is not None:
        parts[b"Targetable"] = alloc(0x90)
    if state is not None:
        parts[b"StateMachine"] = alloc(0x180)
    icon, positioned = parts[b"MinimapIcon"], parts[b"Positioned"]
    put(details + 0x08, "<QQQQ", put_bytes(path.encode("utf-16-le")), 0, len(path), len(path))
    put(details + 0x28, "<Q", lookup)
    names = [put_bytes(name.ljust(64, b"\0")) for name in parts]
    entries = put_bytes(b"".join(struct.pack("<Qi4x", name, i) for i, name in enumerate(names)))
    put(lookup + 0x28, "<QQ", entries, entries + 16 * len(names))
    components = put_bytes(struct.pack(f"<{len(parts)}Q", *parts.values()))
    put(entity + 0x08, "<QQQ", details, components, components + 8 * len(parts))
    for component in parts.values():
        put(component + 0x08, "<Q", entity)
    if enabled is not None:
        put(parts[b"Targetable"] + 0x69, "<B", enabled)
    if state is not None:
        states = put_bytes(struct.pack("<5i", state, 0, 0, 0, broken))
        put(parts[b"StateMachine"] + 0x160, "<QQ", states, states + 20)
    row = alloc(0x40) + 2  # o jogo a deixa em endereço não alinhado
    put(row, "<Q", put_bytes(icon_id.encode("utf-16-le") + b"\0" * 256))
    put(icon + 0x20, "<Q", row)
    put(positioned + 0x4B4, "<2f", *((c + 0.5) * WORLD_PER_CELL for c in cell))
    return entity


def make_map(header: int, entities: list[int]) -> None:
    head = alloc(0x30)
    nodes = [alloc(0x30) for _ in entities]
    put(head, "<QQQBB", head, nodes[0] if nodes else head, head, 1, 1)
    for i, (node, entity) in enumerate(zip(nodes, entities)):  # só filhos à direita
        right = nodes[i + 1] if i + 1 < len(nodes) else head
        put(node, "<QQQBB", head, head, right, 1, 0)
        put(node + 0x20, "<I4xQ", i + 1, entity)
    put(header, "<Qi", head, len(nodes))


def make_tile_file(path: str) -> int:
    file = alloc(0x40)
    put(file + 0x08, "<QQQQ", put_bytes(path.encode("utf-16-le")), 0, len(path), len(path))
    return file


def make_world_area(area_id: str, name: str, links: tuple | list = ()) -> int:
    row = alloc(0x80)
    # No jogo os textos ficam em endereços ímpares de palavra: aqui também.
    texts = [put_bytes(b"\0\0" + text.encode("utf-16-le") + b"\0" * 256) + 2 for text in (area_id, name)]
    put(row, "<QQ", *texts)
    put(row + 0x16, "<QQ", len(links), put_bytes(struct.pack(f"<{len(links)}Q", *links)) if links else 0)
    return row


def make_area(shift: int, grid: np.ndarray) -> tuple[int, int]:
    area = alloc(0x1400)
    row = (grid.shape[1] + 1) // 2
    padded = np.pad(grid, ((0, 0), (0, row * 2 - grid.shape[1])))
    data = put_bytes((padded[:, 0::2] | padded[:, 1::2] << 4).tobytes())
    terrain = area + 0x940 + shift
    put(terrain + 0x18, "<qq", *TILES)
    put(terrain + 0xD0, "<QQ", data, data + row * grid.shape[0])
    put(terrain + 0x130, "<i", row)

    tiles = alloc(0x38 * TILES[0] * TILES[1])
    floor, door = make_tile_file("Metadata/Terrain/Floor_01.tdt"), make_tile_file("Metadata/Terrain/Door_01.tdt")
    for i in range(TILES[0] * TILES[1]):
        put(tiles + 0x38 * i + 0x08, "<Q", floor)
    # A saída ocupa duas peças; só a de chave x:1-y:0 (girada) está na lista dos testes.
    for x, part in ((EXIT_TILE[0], (0, 1, 1)), (EXIT_TILE[0] + 1, (0, 0, 1))):
        at = tiles + 0x38 * (x + EXIT_TILE[1] * TILES[0])
        put(at + 0x08, "<Q", door)
        put(at + 0x34, "<3B", *part)
    put(terrain + 0x28, "<QQ", tiles, tiles + 0x38 * TILES[0] * TILES[1])
    put(area + 0xA8, "<Q", make_world_area("G1_4", "The Grelwood", [
        make_world_area("G1_2", "Clearfell"), make_world_area("G1_5", "The Red Vale")]))
    return area, terrain


def make_state(area: int, container: int, shift: int) -> tuple[int, int]:
    """Estado de jogo e a região que faz o papel dos dados do executável.

    Na região há também um objeto que só aponta para a área: não pode ser escolhido.
    """
    ctypes.windll.kernel32.GetModuleHandleW.restype = ctypes.c_uint64
    state, other, static = alloc(0x1000), alloc(0x1000), alloc(0x100)
    put(state, "<Q", ctypes.windll.kernel32.GetModuleHandleW(None) + 0x1000)
    put(state + 0x290 + shift, "<Q", area)
    put(state + 0x308 + shift, "<Q", container)
    put(other + 0x40, "<Q", area)
    put(static + 0x20, "<Q", other)
    put(static + 0x48, "<Q", state)
    return state, static


def make_large_map() -> tuple[int, int, int]:
    """Mapa grande (fechado), o pai dele e a raiz da interface, com os valores do jogo real em 15/12/2026."""
    def element(parent, relative, size, scale_index, flags, kind=0x3448628):
        address = alloc(0x3A0)
        put(address, "<Q", kind)
        put(address + 0x08, "<Q", address)
        put(address + 0xB8, "<Q", parent)
        put(address + 0x100, "<2f", *relative)
        put(address + 0x118, "<f", 1.0)
        put(address + 0x168, "<I", flags)
        put(address + 0x172, "<B", scale_index)
        put(address + 0x270, "<2f", *size)
        return address

    def map_element(*args, shift):
        address = element(*args, kind=MAP_KIND)
        put(address + 0x358, "<2f", 0, shift)
        put(address + 0x394, "<f", 0.5)
        return address

    root = element(0, (0, 0), (2560, 1600), 3, 0x502EF4)
    # Quase igual ao mapa grande, mas em um contêiner que nunca aparece: não pode ser escolhido.
    hidden = element(root, (0, 0), (2560, 1600), 3, 0x5426F1)
    twin = map_element(hidden, (400, 200), (1920, 1200), 2, 0x502EF1, shift=-20)
    container = element(root, (0, 0), (2720, 1600), 2, 0x502EF1)
    large_map = map_element(container, (1360, 800), (0, 0), 2, 0x5026F1, shift=-20)
    minimap = map_element(container, (2309, 10), (402, 402), 2, 0x502EF1, shift=0)
    set_children(root, [hidden, container])
    set_children(hidden, [twin])
    set_children(container, [large_map, minimap])
    return large_map, container, root


def make_item(area: int, item_path: str, cell: tuple[int, int]) -> int:
    """Item no chão: a entidade é igual para todos e aponta para o item em si."""
    item, item_details = alloc(0x100), alloc(0x80)
    put(item_details + 0x08, "<QQQQ", put_bytes(item_path.encode("utf-16-le")), 0, len(item_path), len(item_path))
    put(item + 0x08, "<Q", item_details)
    entity, lookup = alloc(0x100), alloc(0x80)
    parts = {b"WorldItem": alloc(0x100), b"Positioned": alloc(0x500)}
    names = [put_bytes(name.ljust(64, b"\0")) for name in parts]
    entries = put_bytes(b"".join(struct.pack("<Qi4x", name, i) for i, name in enumerate(names)))
    put(lookup + 0x28, "<QQ", entries, entries + 16 * len(names))
    if not ITEM_DETAILS:
        path = "Metadata/MiscellaneousObjects/WorldItem"
        ITEM_DETAILS.append(alloc(0x80))
        put(ITEM_DETAILS[0] + 0x08, "<QQQQ", put_bytes(path.encode("utf-16-le")), 0, len(path), len(path))
        put(ITEM_DETAILS[0] + 0x28, "<Q", lookup)
    components = put_bytes(struct.pack("<2Q", *parts.values()))
    put(entity + 0x08, "<QQQ", ITEM_DETAILS[0], components, components + 16)
    put(entity + 0x78, "<Q", area)
    for component in parts.values():
        put(component + 0x08, "<Q", entity)
    put(parts[b"WorldItem"] + 0x28, "<Q", item)
    put(parts[b"Positioned"] + 0x4B4, "<2f", *((c + 0.5) * WORLD_PER_CELL for c in cell))
    return entity


def set_children(element: int, children: list[int]) -> None:
    data = put_bytes(struct.pack(f"<{len(children)}Q", *children))
    put(element + 0x10, "<QQ", data, data + 8 * len(children))


def children_data(element: int) -> int:
    return struct.unpack("<Q", ctypes.string_at(element + 0x10, 8))[0]


def remake_large_map(old: int, container: int) -> int:
    new = put_bytes(ctypes.string_at(old, 0x3A0))
    put(new + 0x08, "<Q", new)
    (minimap,) = struct.unpack("<Q", ctypes.string_at(children_data(container) + 8, 8))
    set_children(container, [new, minimap])  # o antigo continua na memória, solto da árvore
    return new


def main() -> None:
    shift = int(sys.argv[1], 16)
    grid = make_grid()
    area, terrain = make_area(shift, grid)
    old_area, _ = make_area(shift, grid)  # área antiga: aponta para o jogador, mapa vazio
    player = make_player(area)
    for address in (area, old_area):
        put(address + 0x5E8 + shift, "<Q", player)
    make_map(area + 0x750 + shift, [alloc(0x100), player, alloc(0x100)])
    make_map(area + 0x760 + shift, [alloc(0x100)])
    make_map(old_area + 0x750 + shift, [])
    large_map, container, root = make_large_map()
    state, static = make_state(area, root, shift)

    def report(area: int, terrain: int, player: int) -> None:
        print(json.dumps({"area": area, "terrain": terrain, "player": player,
                          "large_map": large_map, "static": static}), flush=True)

    report(area, terrain, player)
    for line in sys.stdin:  # vive até o teste fechar a entrada
        if line.strip() == "move":
            new_area, new_terrain = make_area(shift, np.flipud(grid))
            player = make_player(new_area)  # o jogo pode recriar o jogador na troca
            make_map(new_area + 0x750 + shift, [player])
            make_map(area + 0x750 + shift, [])
            for address in (new_area, area):
                put(address + 0x5E8 + shift, "<Q", player)
            area, terrain = new_area, new_terrain
            put(state + 0x290 + shift, "<Q", area)
        elif line.strip() == "door":
            own = struct.unpack("<Q", ctypes.string_at(area + 0xA8, 8))[0]
            make_map(area + 0x760 + shift, [
                alloc(0x100),
                make_door(area, own, (100, 100)),  # passagem interna: não é saída
                make_door(area, make_world_area("G1_2", "Clearfell"), (30, 30), enabled=False),
                make_door(area, make_world_area("G1_5", "The Red Vale"), DOOR_CELL),
                make_landmark(area, "Metadata/Objects/CampIcon", "Camp", (20, 40)),
                make_landmark(area, "Metadata/Objects/Icon", "Lair", (50, 60)),
                make_landmark(area, "Metadata/Objects/Icon", "Other", (70, 80)),
                make_landmark(area, "Metadata/Monsters/Ghost/BossLocation", "", BOSS_CELL),
                make_landmark(area, "Metadata/Objects/CampIcon", "Camp", (0, 9999))])  # posição inválida
        elif line.strip() == "monsters":
            make_map(area + 0x750 + shift, [
                player, alloc(0x100),
                make_monster(area, "Metadata/Monsters/Rat/Rat", 0, (10, 10)),
                make_monster(area, "Metadata/Monsters/Unique/Boss", 3, UNIQUE_CELL),
                make_monster(area, "Metadata/Monsters/Rat/Rat", 2, RARE_CELL),
                make_monster(area, "Metadata/Monsters/Rat/Rat", 2, (30, 30), life=(100, 0)),  # morto
                make_monster(area, "Metadata/Monsters/Rat/Rat", 2, (40, 40), reaction=0x81),  # aliado
                make_monster(area, "Metadata/Monsters/MonsterMods/Aura", 2, RARE_CELL)])
        elif line.strip() in ("mechanics", "unload"):
            # "unload": o jogo descarrega tudo; o breach estava perto do jogador, o strongbox longe.
            make_map(area + 0x760 + shift, [] if line.strip() == "unload" else [
                alloc(0x100),
                make_landmark(area, "Metadata/Chests/StrongBoxes/ArcanistStrongbox", "", FAR_CELL, True),
                make_landmark(area, "Metadata/Chests/StrongBoxes/BasicStrongbox", "Strongbox", (60, 50), False),
                make_landmark(area, "Metadata/Monsters/Breach/Spawners/UnstableBrequelSpawner", "", (55, 45)),
                make_landmark(area, "Metadata/Chests/Conquerors/SuppliesChestCampaign", "ConquerorsEncounter",
                              SUPPLY_CELL, True),
                make_landmark(area, "Metadata/Chests/Conquerors/SmallChest", "", (45, 35), False),  # aberto
                make_landmark(area, "Metadata/Objects/Monolith", "EssenceMonolith", ESSENCE_CELL),
                make_landmark(area, "Metadata/Terrain/Leagues/Ritual/RitualRuneObject", "", RITUAL_CELL, state=1),
                make_landmark(area, "Metadata/Terrain/Leagues/Ritual/RitualRuneObject", "", (40, 50), state=3),
                make_landmark(area, "Metadata/Terrain/Leagues/Ritual/RitualRuneLight", "", RITUAL_CELL, state=1),
                make_landmark(area, "Metadata/Terrain/Gallows/Leagues/Delirium/Objects/DeliriumInitiator",
                              "AfflictionInitiator", DELIRIUM_CELL, state=0),
                make_landmark(area, "Metadata/Terrain/Gallows/Leagues/Delirium/Objects/DeliriumInitiator",
                              "AfflictionInitiator", USED_DELIRIUM_CELL, state=1),  # já ativado
                make_landmark(area, "Metadata/Monsters/LeagueDelirium/DoodadDaemons/DoodadDaemonShardPack1@71", "",
                              SHARD_CELL, False, state=1),
                make_landmark(area, "Metadata/Monsters/LeagueDelirium/DoodadDaemons/DoodadDaemonShardPack1@71", "",
                              (65, 45), False, state=1, broken=1),  # já quebrado
                make_landmark(area, "Metadata/Monsters/MarakethSanctumTrial/Hazards/HourglassLethal",
                              "SanctumFountain", CRYSTAL_CELL, True),
                make_landmark(area, "Metadata/Monsters/MarakethSanctumTrial/Hazards/HourglassLethal",
                              "SanctumFountain", USED_CRYSTAL_CELL, False),  # já clicado
                make_landmark(area, "Metadata/Monsters/MonsterMods/EssenceAura", "", (30, 30))])
        elif line.strip() in ("trial", "trial used"):
            # "trial used": a fonte foi usada, o baú, aberto e a alavanca, puxada;
            # a porta, longe do jogador, abriu. Tudo está em endereços novos.
            make_map(area + 0x760 + shift, [
                make_landmark(area, path, "", cell,
                              None if re.search("Pedestal|Timer|LogicDoor", path) else
                              "Mote" in path or line.strip() == "trial",
                              state=(2 if line.strip() == "trial" else 0) if "LogicDoor" in path else None)
                for path, cell in TRIAL_PLACES.items()] + [
                make_landmark(area, "Metadata/Chests/MarakethSanctum/SmallChests/BurialChamberUrn_02", "",
                              (32, 44), True)])  # vaso: não é baú
        elif line.strip() == "items":
            core = "Metadata/Items/QuestItems/Gallows/Act3/VaalKeyGem2"
            items = [make_item(area, "Metadata/Items/Currency/GoldCoin", (30, 30)),
                     make_item(area, core, (55, 45)), make_item(area, core, FAR_CELL)]
            make_map(area + 0x760 + shift, items)
        elif line.strip() == "items reused":  # o do soul core distante agora é uma moeda perto do jogador
            coin = make_item(area, "Metadata/Items/Currency/GoldCoin", (50, 45))
            ctypes.memmove(items[2], coin, 0x100)
            for (component,) in struct.iter_unpack("<Q", ctypes.string_at(
                    struct.unpack("<Q", ctypes.string_at(coin + 0x10, 8))[0], 16)):
                put(component + 0x08, "<Q", items[2])
            make_map(area + 0x760 + shift, [alloc(0x100), alloc(0x100), alloc(0x100), items[2]])
        elif line.strip() == "remap":
            large_map = remake_large_map(large_map, container)
        elif line.strip() == "toggle":
            flags = struct.unpack("<I", ctypes.string_at(large_map + 0x168, 4))[0]
            put(large_map + 0x168, "<I", flags ^ 0x800)
        elif line.startswith("pan "):
            put(large_map + 0x350, "<2f", *map(float, line.split()[1:]))
        report(area, terrain, player)


if __name__ == "__main__":
    main()
