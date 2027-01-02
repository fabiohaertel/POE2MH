import contextlib
import io
import json
import subprocess
import sys
import tempfile
import time
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

import cv2
import numpy as np
import psutil

from offset_scan.__main__ import analyse
from offset_scan.__main__ import run as run_scan
from poe2mh import config, exits, known, window
from poe2mh import offsets as O
from poe2mh.door_memory import DoorMemory
from poe2mh.hotkey import HotkeyListener, ShiftTab
from poe2mh.known import Build, KnownOffsets, StatePath
from poe2mh.memory import GameError, Memory
from poe2mh.offsets import AreaLayout
from poe2mh.overlay import TabToggle, map_to_follow
from poe2mh.monsters import MonsterFinder
from poe2mh.player import follow, read_position
from poe2mh.render import axes, build_layer, encode_alpha_png, outline, to_screen
from poe2mh.search import search
from poe2mh.terrain import read_grid, read_terrain
from poe2mh.tracker import Tracker
from poe2mh.ui import is_open, map_center, read_chain
from tests.fake_game import (BOSS_CELL, CRYSTAL_CELL, DELIRIUM_CELL, DOOR_CELL, ESSENCE_CELL, EXIT_TILE, FAR_CELL,
                             PLAYER_CELL, RARE_CELL, RITUAL_CELL, SHARD_CELL, SUPPLY_CELL, TRIAL_PLACES, UNIQUE_CELL,
                             USED_CRYSTAL_CELL, USED_DELIRIUM_CELL, WORLD_PER_CELL, make_grid)


LAYOUT = AreaLayout(local_player=0x5E8, awake_map=0x750, sleeping_map=0x760, terrain=0x940)


EXIT_CELL = tuple((v + 0.5) * 23 for v in EXIT_TILE)
BOSS = exits.Place("Boss", (EXIT_CELL[0] + 23, EXIT_CELL[1]))  # o que não é vizinha vira ponto
DOOR = exits.Place("The Red Vale", tuple(c + 0.5 for c in DOOR_CELL))
EXIT_LIST = {"G1_4": {"Metadata/Terrain/Door_01.tdtx:1-y:0": "Red Vale Entrance / The Red Vale",
                      "Metadata/Terrain/Door_01.tdtx:0-y:0": "Boss ",
                      "entity:Metadata/Objects/Gone|Metadata/Objects/CampIcon": "Camp",
                      "minimap:Lair": "Parasite's Lair"},
             "G1_5": {"Metadata/Terrain/Floor_01.tdtx:0-y:0": "Clearfell"}}


def offsets_for(mem: Memory, expected: dict, **changes) -> KnownOffsets:
    """Offsets corretos e confirmados para o jogo simulado."""
    module = mem.module()
    path = StatePath(expected["static"] + 0x48 - module.base, 0x290, 0x308)
    return replace(KnownOffsets(Build.of(module), LAYOUT, (path,), True, 1), **changes)


@contextlib.contextmanager
def fake_game(shift: int = 0):
    script = Path(__file__).with_name("fake_game.py")
    with subprocess.Popen([sys.executable, str(script), hex(shift)],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as process:
        try:
            yield process, json.loads(process.stdout.readline())
        finally:
            process.stdin.close()


class SnapshotTest(unittest.TestCase):
    def check(self, shift: int, layout: AreaLayout):
        with fake_game(shift) as (game, expected), Memory(game.pid) as mem:
            found = search(mem, LAYOUT).located
            self.assertIsNotNone(found)
            self.assertEqual(found.area, expected["area"])
            self.assertEqual(found.terrain.address, expected["terrain"])
            self.assertEqual(found.player, expected["player"])
            self.assertEqual(found.layout, layout)
            self.assertTrue(found.on_walkable_cell)
            for value, cell in zip(found.position, PLAYER_CELL):
                self.assertEqual(int(value / WORLD_PER_CELL), cell)
            np.testing.assert_array_equal(read_grid(mem, found.terrain), make_grid())

    def test_known_offsets(self):
        self.check(0, LAYOUT)

    def test_rediscovers_offsets_after_patch(self):
        self.check(0x48, AreaLayout(0x630, 0x798, 0x7A8, 0x988))

class OverlayTest(unittest.TestCase):
    def send(self, game, command: str) -> dict:
        game.stdin.write(command + "\n")
        game.stdin.flush()
        return json.loads(game.stdout.readline())

    def test_finds_large_map_center(self):
        with fake_game() as (game, expected), Memory(game.pid) as mem:
            large_map = search(mem, LAYOUT, want_area=False).large_map
            self.assertEqual(large_map, expected["large_map"])
            center = map_center(read_chain(mem, large_map), 1920, 1129)
            np.testing.assert_allclose(center, (959.65, 544.5), atol=0.01)
            # Arrastado com as setas: valores medidos no jogo, em pixels da tela.
            self.send(game, "pan 129.18 -254.78")
            center = map_center(read_chain(mem, large_map), 1920, 1129)
            np.testing.assert_allclose(center, (1088.83, 289.72), atol=0.01)

    def test_map_is_open_only_when_game_shows_it(self):
        with fake_game() as (game, expected), Memory(game.pid) as mem:
            large_map = search(mem, LAYOUT, want_area=False).large_map
            states = [is_open(read_chain(mem, large_map))]
            for _ in range(3):
                self.send(game, "toggle")
                states.append(is_open(read_chain(mem, large_map)))
            self.assertEqual(states, [False, True, False, True])
            self.assertFalse(is_open([]))

    def test_shift_tab_shows_only_the_maphack(self):
        with fake_game() as (game, expected), Memory(game.pid) as mem:
            large_map = expected["large_map"]

            def follow_map(solo):
                chain, solo = map_to_follow(read_chain(mem, large_map), solo)
                return map_center(chain, 1920, 1129), solo

            self.assertEqual(follow_map(False), (None, False))
            closed, solo = follow_map(True)
            self.assertTrue(solo)
            self.send(game, "pan 129.18 -254.78")  # um arrasto antigo não desloca o mapa
            self.assertEqual(follow_map(True), (closed, True))
            self.send(game, "pan 0 0")
            self.send(game, "toggle")  # Tab: o mapa do jogo abre no mesmo lugar e encerra o modo
            self.assertEqual(follow_map(True), (closed, False))
            self.send(game, "toggle")
            self.assertEqual(follow_map(False), (None, False))

            chain = read_chain(mem, large_map)
            hidden = [chain[0], replace(chain[1], flags=0), *chain[2:]]
            self.assertEqual(map_to_follow(hidden, True), ([], True))  # volta quando a interface voltar
            self.assertEqual(map_to_follow([], True), ([], True))

    def test_follows_player_to_new_area(self):
        with fake_game() as (game, _), Memory(game.pid) as mem:
            found = search(mem, LAYOUT, want_map=False).located
            self.assertEqual(follow(mem, LAYOUT, [], found.player), found)
            expected = self.send(game, "move")
            moved = follow(mem, LAYOUT, [found.area], found.player)
            self.assertEqual((moved.area, moved.player), (expected["area"], expected["player"]))

    def test_finds_rare_and_unique_monsters(self):
        with fake_game() as (game, _), Memory(game.pid) as mem:
            found = search(mem, LAYOUT, want_map=False).located
            finder = MonsterFinder()
            self.assertEqual(finder.find(mem, found), ())
            self.send(game, "monsters")
            for _ in range(2):  # a segunda vez vem do cache
                monsters = finder.find(mem, found)
                # Sem o normal, o morto, o aliado e o modificador; o único por último.
                self.assertEqual([monster.rarity for monster in monsters], [O.RARE, O.UNIQUE])
                for monster, cell in zip(monsters, (RARE_CELL, UNIQUE_CELL)):
                    world = read_position(mem, monster.render)
                    np.testing.assert_allclose([v / WORLD_PER_CELL for v in world[:2]],
                                               [c + 0.5 for c in cell], atol=0.01)

    def test_remembers_mechanics_until_used(self):
        with fake_game() as (game, _), Memory(game.pid) as mem:
            found = search(mem, LAYOUT, want_map=False).located
            finder = exits.EntityFinder()
            self.send(game, "mechanics")
            for _ in range(2):  # a segunda vez vem do cache
                finder.find(mem, found)
                # Sem o strongbox aberto, o altar feito, o espelho menor quebrado, a luz do altar e o modificador; a essência pelo ícone.
                # O cristal clicado e o espelho ativado continuam, com outro nome.
                found_mechanics = sorted((item.name, item.cell) for item in finder.mechanics)
                self.assertEqual([name for name, _ in found_mechanics],
                                 [exits.CRYSTAL, exits.CRYSTAL_USED, exits.DELIRIUM,
                                  exits.DELIRIUM_USED, exits.ESSENCE, exits.SHARD, exits.RITUAL, exits.STRONGBOX,
                                  exits.SUPPLY, exits.BREACH])
                np.testing.assert_allclose([cell for _, cell in found_mechanics],
                                           [[c + 0.5 for c in CRYSTAL_CELL], [c + 0.5 for c in USED_CRYSTAL_CELL],
                                            [c + 0.5 for c in DELIRIUM_CELL], [c + 0.5 for c in USED_DELIRIUM_CELL],
                                            [c + 0.5 for c in ESSENCE_CELL], [c + 0.5 for c in SHARD_CELL],
                                            [c + 0.5 for c in RITUAL_CELL],
                                            [c + 0.5 for c in FAR_CELL], [c + 0.5 for c in SUPPLY_CELL],
                                            [55.5, 45.5]], atol=0.01)
            self.send(game, "unload")
            finder.find(mem, found)
            # Perto do jogador, sumir é ter sido usado; longe, o jogo só o descarregou.
            self.assertEqual(sorted(item.name for item in finder.mechanics),
                             [exits.CRYSTAL, exits.DELIRIUM, exits.DELIRIUM_USED, exits.SHARD, exits.RITUAL,
                              exits.STRONGBOX,
                              exits.SUPPLY])

    def test_marks_soul_cores_on_the_ground(self):
        with fake_game() as (game, _), Memory(game.pid) as mem:
            found = search(mem, LAYOUT, want_map=False).located
            finder = exits.EntityFinder()
            self.send(game, "items")
            for _ in range(2):  # a segunda vez vem do cache; a moeda nunca é marcada
                finder.find(mem, found)
                self.assertEqual([item.name for item in finder.mechanics], [exits.SOUL_CORE] * 2)
            # O de perto foi pego. O endereço do distante passou a outro item, mas a marca dele fica.
            self.send(game, "items reused")
            finder.find(mem, found)
            self.assertEqual([item.name for item in finder.mechanics], [exits.SOUL_CORE])
            np.testing.assert_allclose(finder.mechanics[0].cell, [c + 0.5 for c in FAR_CELL], atol=0.01)

    def test_marks_trial_rooms(self):
        with fake_game() as (game, _), Memory(game.pid) as mem:
            found = search(mem, LAYOUT, want_map=False).located
            finder = exits.EntityFinder()
            self.send(game, "trial")
            finder.find(mem, found)
            cells = {item.name: item.cell for item in finder.mechanics}
            names = [exits.ROOM_EXIT, exits.TIMER, exits.FOUNTAIN, exits.CHEST, exits.WATER, exits.LEVER,
                     exits.LEVER_DOOR]
            self.assertEqual(sorted(cells), sorted(names))
            np.testing.assert_allclose([cells[name] for name in names],
                                       [[c + 0.5 for c in cell] for cell in TRIAL_PLACES.values()], atol=0.01)
            self.send(game, "trial used")
            finder.find(mem, found)
            # A porta reaparece em outro endereço, e a marca antiga não pode sobrar.
            self.assertEqual(sorted(item.name for item in finder.mechanics),
                             sorted([exits.ROOM_EXIT, exits.TIMER, exits.WATER, exits.LEVER_USED,
                                     exits.LEVER_DOOR_OPEN]))

    @contextlib.contextmanager
    def tracking(self, mem: Memory, game, offsets: KnownOffsets):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        memory = DoorMemory(Path(folder.name) / "doors.json")  # nunca a do usuário
        with mock.patch("poe2mh.tracker.DoorMemory", return_value=memory):
            tracker = Tracker(mem, psutil.Process(game.pid), offsets)
        with contextlib.redirect_stdout(io.StringIO()) as output:
            tracker.start()
            try:
                yield tracker, output
            finally:
                tracker.stop()

    def wait(self, tracker: Tracker, condition, seconds: float) -> None:
        deadline = time.monotonic() + seconds
        while not condition():
            self.assertIsNone(tracker.error)
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.01)

    def check_changes(self, tracker: Tracker, game) -> None:
        """Troca de área e mapa recriado são acompanhados."""
        second = self.send(game, "move")
        self.wait(tracker, lambda: tracker.scene and tracker.scene.located.area == second["area"], 0.5)
        third = self.send(game, "remap")
        self.wait(tracker, lambda: tracker.map_element == third["large_map"], 0.5)
        np.testing.assert_array_equal(tracker.scene.walkable > 0, np.flipud(make_grid()) > 0)

    def test_known_offsets_open_fast(self):
        with (fake_game() as (game, first), Memory(game.pid) as mem,
              mock.patch("poe2mh.tracker.load_list", return_value=EXIT_LIST),
              self.tracking(mem, game, offsets_for(mem, first)) as (tracker, _)):
            self.wait(tracker, lambda: tracker.scene and tracker.map_element, 0.5)
            self.wait(tracker, lambda: tracker.scene.exits == (exits.Place("The Red Vale", EXIT_CELL),), 0.5)
            self.assertEqual(tracker.scene.points, (BOSS,))
            self.send(game, "door")
            self.wait(tracker, lambda: [item.name for item in tracker.scene.exits] == [DOOR.name]
                      and np.allclose(tracker.scene.exits[0].cell, DOOR.cell), 2.5)
            points = {item.name: item.cell for item in tracker.scene.points}
            self.assertEqual(set(points), {"Boss", "Camp", "Parasite's Lair"})
            np.testing.assert_allclose(points["Camp"], (20.5, 40.5), atol=0.01)
            np.testing.assert_allclose(points["Parasite's Lair"], (50.5, 60.5), atol=0.01)
            # O chefe vem da entidade mesmo sem a lista, como nos mapas do endgame.
            boss = tuple(c + 0.5 for c in BOSS_CELL)
            self.assertTrue(any(item.name == "Boss" and np.allclose(item.cell, boss, atol=0.01)
                                for item in tracker.scene.points))
            finder = exits.EntityFinder()
            self.assertEqual(finder.find(mem, tracker.scene.located)[1], [])  # o chefe fica à parte
            np.testing.assert_allclose(finder.boss.cell, boss, atol=0.01)
            self.assertEqual(tracker.scene.located.area, first["area"])
            self.assertEqual(tracker.map_element, first["large_map"])
            self.check_changes(tracker, game)

    def test_warns_when_offsets_are_outdated(self):
        # Campos deslocados por um patch: o caminho antigo não leva a nada.
        with (fake_game(0x48) as (game, first), Memory(game.pid) as mem,
              mock.patch("poe2mh.tracker._PATIENCE_SECONDS", 0.2),
              self.tracking(mem, game, offsets_for(mem, first, build=Build(1, 2))) as (tracker, output)):
            self.assertFalse(tracker.needs_scan)
            self.wait(tracker, lambda: tracker.needs_scan, 2)
            time.sleep(0.2)
            self.assertIsNone(tracker.scene)
            self.assertEqual(output.getvalue().count("offset_scan"), 1)

    def test_unknown_version_works_if_offsets_still_hold(self):
        with (fake_game() as (game, first), Memory(game.pid) as mem,
              mock.patch("poe2mh.tracker._PATIENCE_SECONDS", 0.2),
              self.tracking(mem, game, offsets_for(mem, first, build=Build(1, 2))) as (tracker, output)):
            self.wait(tracker, lambda: tracker.scene and tracker.map_element, 0.5)
            time.sleep(0.4)
            self.assertFalse(tracker.needs_scan)
            self.assertNotIn("offset_scan", output.getvalue())

    def test_warning_follows_tab_only_in_game(self):
        toggle, down = TabToggle(), set()

        def step(*keys, in_front=True):
            down.clear()
            down.update(keys)
            return toggle.update(in_front, down.__contains__)

        self.assertFalse(step())
        self.assertTrue(step(window.VK_TAB))
        self.assertTrue(step(window.VK_TAB))  # segurar a tecla não conta de novo
        self.assertTrue(step())
        self.assertTrue(step(window.VK_TAB, in_front=False))
        self.assertTrue(step())
        self.assertTrue(step(window.VK_TAB, window.VK_ALT))
        self.assertTrue(step())
        self.assertFalse(step(window.VK_TAB))


class HotkeyTest(unittest.TestCase):
    def check(self, *steps):
        """Cada passo: Tab apertado, Shift, Alt, jogo na frente e o esperado (reter, novo aperto)."""
        shift_tab = ShiftTab()
        for i, (*event, expected) in enumerate(steps):
            with self.subTest(step=i):
                self.assertEqual(shift_tab.update(*map(bool, event)), expected)

    def test_holds_back_shift_tab_until_released(self):
        self.check((1, 1, 0, 1, (True, True)),
                   (1, 1, 0, 1, (True, False)),  # repetição da tecla segurada
                   (1, 0, 0, 1, (True, False)),  # Shift solto antes do Tab
                   (0, 0, 0, 1, (True, False)),
                   (1, 0, 0, 1, (False, False)),  # Tab normal em seguida
                   (0, 0, 0, 1, (False, False)),
                   (1, 1, 0, 1, (True, True)))

    def test_lets_other_tabs_through(self):
        self.check((1, 0, 0, 1, (False, False)),
                   (1, 1, 0, 1, (False, False)),  # Shift apertado depois do Tab
                   (0, 1, 0, 1, (False, False)),
                   (1, 1, 1, 1, (False, False)),  # Alt+Shift+Tab
                   (0, 1, 1, 1, (False, False)),
                   (1, 1, 0, 0, (False, False)),  # outro programa na frente
                   (0, 1, 0, 0, (False, False)))

    def test_hook_process_ends_with_the_maphack(self):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            listener = HotkeyListener(0)
            process = psutil.Process(listener._process.pid)
            self.assertEqual(listener.take_presses(), 0)
            self.assertTrue(process.is_running())
            listener.stop()
        self.assertEqual(listener._process.returncode, 0)
        self.assertEqual(output.getvalue(), "")


class ExitsTest(unittest.TestCase):
    def test_finds_exit_by_official_name(self):
        with fake_game() as (game, expected), Memory(game.pid) as mem:
            info = exits.read_area_info(mem, expected["area"])
            self.assertEqual(info, exits.AreaInfo("G1_4", "The Grelwood", ("Clearfell", "The Red Vale")))
            tiles = exits.turned_tiles(exits.read_parts(mem, read_terrain(mem, expected["terrain"])))
            self.assertEqual(exits.tile_places(tiles, info, EXIT_LIST),
                             ((exits.Place("The Red Vale", EXIT_CELL),), (BOSS,)))
            self.assertEqual(exits.tile_places(tiles, info, {}), ((), ()))

    def test_town_label_means_the_neighbor_town(self):
        known_places = {"G3_14": {"a": "Town"}}
        info = exits.AreaInfo("G3_14", "Utzaal", ("Ziggurat Encampment",), "Ziggurat Encampment")
        self.assertEqual([item.name for item in exits.tile_places([("a", 1, 1)], info, known_places)[0]],
                         ["Ziggurat Encampment"])
        # Sem cidade vizinha, continua um ponto comum.
        self.assertEqual([item.name for item in exits.tile_places(
            [("a", 1, 1)], replace(info, town=""), known_places)[1]], ["Town"])

    def test_matches_only_neighbors(self):
        neighbors = ("Ogham Manor", "Clearfell", "Clearfell Encampment")
        for label, name in (("Oghams Manor", "Ogham Manor"), ("clearfell encampment", "Clearfell Encampment"),
                            ("Clearfell", "Clearfell"), ("The Corpse Tree (waypoint)", ""), ("Stairs Up", "")):
            self.assertEqual(exits.match_neighbor(label, neighbors), name)

    def test_recognizes_permanent_rewards(self):
        for name in ("Crowbell Arena (+2 Passive)", "Monkeee (Passive)", "Beira of the Rotten (10% Cold Res)",
                     "The King in the Mists (30 Spirit + Spirit Gem Level 4)", "Candlemass (+20 Max Life)",
                     "Corpse-snake Venom (Permanent Bonus)"):
            self.assertTrue(exits.Place(name, (0, 0)).is_permanent, name)
        for name in ("Elemental Offering (Res Ring)", "Bell Chest (Skill Gem Level 6)", "Bell (Rewards)", "Boss"):
            self.assertFalse(exits.Place(name, (0, 0)).is_permanent, name)

    def test_merges_pieces_of_the_same_exit(self):
        a, b, far = (exits.Place("A", cell) for cell in ((10, 10), (40, 10), (500, 10)))
        other = exits.Place("B", (10, 10))
        self.assertEqual(exits.merge([a, b, far, other]), (a, far, other))

    def test_doors_replace_estimates(self):
        estimates = (exits.Place("A", (100, 100)), exits.Place("A", (2000, 100)), exits.Place("B", (100, 100)))
        near, new = exits.Place("A", (214, 265)), exits.Place("C", (5, 5))
        too_far = exits.Place("B", (900, 900))

        def combine(*doors, is_open=True):
            return set(exits.with_doors(estimates, [exits.Door(door, is_open) for door in doors]))

        self.assertEqual(combine(near, new), {estimates[1], estimates[2], near, new})
        self.assertEqual(combine(too_far), {*estimates, too_far})
        # Porta fechada só corrige uma saída já conhecida.
        self.assertEqual(combine(near, new, is_open=False), {estimates[1], estimates[2], near})

    def test_remembers_doors(self):
        floor, piece = "floor@x:0-y:0", "door@x:2-y:1"
        tiles = [(piece if (x, y) == (3, 2) else floor, x, y) for y in range(5) for x in range(5)]
        def seen(*doors, is_open=True):
            return [exits.Door(door, is_open) for door in doors]

        unique, repeated = exits.Place("A", (80.0, 50.0)), exits.Place("B", (5.0, 5.0))
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "data" / "doors.json"
            DoorMemory(file).learn("G1", tiles, tiles, seen(unique))
            DoorMemory(file).learn("G1", tiles, tiles, seen(repeated))  # outra visita soma, não apaga
            memory = DoorMemory(file)
            self.assertEqual(memory.recall("G1", tiles, tiles), (repeated, unique))  # mesmo mapa: posição exata
            memory.learn("G1", tiles, tiles, seen(repeated, is_open=False))
            self.assertEqual(memory.recall("G1", tiles, tiles), (unique,))
            self.assertEqual(memory.recall("G2", tiles, tiles), ())
            # Mapa sorteado de novo: só serve a peça que não se repete.
            other = [(piece if (x, y) == (1, 4) else floor, x, y) for y in range(5) for x in range(5)]
            self.assertEqual(memory.recall("G1", other, other), (exits.Place("A", (1.5 * 23, 4.5 * 23)),))
            self.assertEqual(memory.recall("G1", other, other, {"A"}), ())  # a nossa lista já a indica
            self.assertEqual(memory.recall("G1", tiles, tiles, {"A"}), (unique,))  # mesmo mapa: posição exata
            # Aprender o mapa novo não esquece as peças do antigo.
            memory.learn("G1", other, other, seen(repeated))
            self.assertEqual(DoorMemory(file).recall("G1", tiles, tiles), (exits.Place("A", (3.5 * 23, 2.5 * 23)),))
            file.write_text('{"G1": 3}', encoding="utf-8")
            self.assertEqual(DoorMemory(file).recall("G1", tiles, tiles), ())

    def test_remembered_door_follows_the_mirrored_piece(self):
        def area(rotation, left):  # peça de 2 x 3 blocos; a porta fica no bloco (1, 2) da peça sem giro
            parts = [("door.tdt", x, y, rotation, x + left, y + 20) for y in range(3) for x in range(2)]
            return exits.turned_tiles(parts), exits.unturned_tiles(parts)

        def center(x, y):
            return exits.Place("A", ((x + 0.5) * 23, (y + 0.5) * 23))

        mirrored = O.TILE_TURNS.index((0, 0, 1))
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "doors.json"
            DoorMemory(file).learn("G1", *area(0, 10), [exits.Door(center(11, 22), True)])
            self.assertEqual(DoorMemory(file).recall("G1", *area(mirrored, 30)), (center(31, 20),))
            # Chaves antigas, que não desfaziam o espelho, não valem mais.
            file.write_text('{"G1": {"layout": 0, "doors": [], "tiles": {"door.tdtx:1-y:2": "A"}}}', encoding="utf-8")
            self.assertEqual(DoorMemory(file).recall("G1", *area(mirrored, 30)), ())

    def test_extra_points_add_to_the_list(self):
        known_list = {"A": {"x": "1", "y": "2"}, "B": {"z": "3"}}
        combined = exits.combine(known_list, {"A": {"y": "novo"}, "C": {"w": "4"}})
        self.assertEqual(combined, {"A": {"x": "1", "y": "novo"}, "B": {"z": "3"}, "C": {"w": "4"}})
        self.assertIn("G3_4", exits.load_list(exits.EXTRA_FILE))

    def test_repeated_entities_are_separate_points(self):
        info = exits.AreaInfo("G1_5", "The Red Vale", ())
        labels = exits.entity_labels(info, {"G1_5": {"entities:a/b": "Obelisk", "entity:c|d": "Camp"}})
        self.assertEqual(labels, {"entities:a/b": "Obelisk", "entity:c": "Camp", "entity:d": "Camp"})
        self.assertEqual(exits.EntityFinder(labels).repeated, {"Obelisk"})

    def test_extra_points_move_a_wrong_mark(self):
        moved = exits.combine({"A": {"corner": "Shrine"}}, {"A": {"corner": "", "center": "Shrine"}})
        points = exits.tile_places([("corner", 0, 0), ("center", 7, 7)], exits.AreaInfo("A", "Area", ()), moved)[1]
        self.assertEqual(points, (exits.Place("Shrine", (7.5 * 23, 7.5 * 23)),))

    def test_unturned_block_is_found_in_any_rotation(self):
        blocks = np.arange(12).reshape(3, 4)  # peça de 4 x 3 blocos; o que interessa é x 1, y 2
        self.assertEqual(len(set(O.TILE_TURNS)), 8)
        for rotation, (swap, mirror_x, mirror_y) in enumerate(O.TILE_TURNS):
            turned = blocks.T if swap else blocks
            turned = turned[:, ::-1] if mirror_x else turned
            turned = turned[::-1] if mirror_y else turned
            (y,), (x,) = np.nonzero(turned == blocks[2, 1])
            parts = [("a.tdt", px, py, rotation, px + 10, py + 20) for py, px in np.ndindex(turned.shape)]
            tiles = exits.unturned_tiles(parts)
            self.assertEqual([tile[1:] for tile in tiles if tile[0] == "a.tdt@x:1-y:2"], [(x + 10, y + 20)])

    def test_boss_sources_in_order(self):
        self.assertEqual(exits._boss_rank("Metadata/Monsters/PrimordialBlightedCore/BossLocation"), 0)
        self.assertEqual(exits._boss_rank("Metadata/MiscellaneousObjects/ArenaLocatorGlobalVariable"), 1)
        self.assertEqual(exits._boss_rank("Metadata/MiscellaneousObjects/BossLeagueContentMarkerMain"), 2)
        self.assertIsNone(exits._boss_rank("Metadata/MiscellaneousObjects/BossArenaBlocker"))

    def test_boss_place_from_best_source(self):
        arena = exits.Arena((100, 100), (300, 300))
        finder = exits.EntityFinder()
        self.assertEqual(exits.boss_places(finder, (arena,)), (exits.Place("Boss", (200, 200)),))
        # O marcador dentro da arena vai para o centro dela; fora, fica onde está.
        finder.boss, finder.boss_rank = exits.Place("Boss", (250, 120)), 2
        self.assertEqual(exits.boss_places(finder, (arena,)), (exits.Place("Boss", (200, 200)),))
        self.assertEqual(exits.boss_places(finder, ()), (finder.boss,))
        # As entidades exatas valem como estão.
        finder.boss_rank = 0
        self.assertEqual(exits.boss_places(finder, (arena,)), (finder.boss,))

    def test_boss_tile_center_in_maps(self):
        arena = "Metadata/Terrain/Maps/Caves/SulphuricCaverns_Boss_01.tdt"
        tiles = [(f"{arena}x:{x}-y:{y}", 10 + x, 20 + y) for x in range(3) for y in range(2)]
        tiles += [(f"{arena}x:0-y:0", 40, 40), ("Metadata/Terrain/Maps/Caves/HoltenBossStairs.tdtx:0-y:0", 5, 5)]
        info = exits.AreaInfo("MapSulphuricCaverns", "Sulphuric Caverns", ())
        tiles.append(("Metadata/Terrain/Maps/Slick/SlickArena01.tdtx:0-y:0", 60, 60))
        self.assertEqual(sorted(arena.center.cell for arena in exits.boss_tiles(tiles, info)),
                         [(11.5 * 23, 21 * 23), (40.5 * 23, 40.5 * 23), (60.5 * 23, 60.5 * 23)])
        self.assertEqual(exits.boss_tiles(tiles, replace(info, id="G1_4")), ())  # só nos mapas

    def test_bad_list_is_ignored(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "list.txt"
            self.assertEqual(exits.load_list(file), {})
            for text in ("{", "[]", '{"G1_4": 3}'):
                file.write_text(text, encoding="utf-8")
                self.assertEqual(exits.load_list(file), {})

    def test_marker_lands_on_the_drawn_map(self):
        walkable = np.zeros((400, 400), dtype=np.uint8)
        walkable[200:203, 250:253] = 255
        center = (500.0, 300.0)
        layer = build_layer(walkable, 0.83, (800, 600), (200, 150), center)
        at = layer.place((200, 150), center, 0.83)
        ys, xs = np.nonzero(layer.alpha > 50)
        np.testing.assert_allclose(to_screen((251, 201), (200, 150), center, 0.83),
                                   (xs.mean() + at.x, ys.mean() + at.y), atol=1.5)


class OffsetScanTest(unittest.TestCase):
    def analyse(self, mem: Memory, expected: dict, started: int, old: KnownOffsets) -> KnownOffsets:
        module = replace(mem.module(), data=((expected["static"], 0x100),))
        return analyse(mem, module, started, old, search(mem, old.layout))

    def test_finds_shifted_offsets_then_confirms_after_restart(self):
        unknown = KnownOffsets(Build(1, 2), LAYOUT, (StatePath(0x1000, 0x10, 0x20),), True, 1)
        with fake_game(0x48) as (game, expected), Memory(game.pid) as mem:
            right = StatePath(expected["static"] + 0x48 - mem.module().base, 0x2D8, 0x350)
            new = self.analyse(mem, expected, 100, unknown)
            self.assertEqual(new.paths, (right,))
            self.assertEqual(new.layout, AreaLayout(0x630, 0x798, 0x7A8, 0x988))
            self.assertEqual(new.build, Build.of(mem.module()))
            self.assertFalse(new.confirmed)

            # Rodar de novo no mesmo processo não prova nada.
            self.assertFalse(self.analyse(mem, expected, 100, new).confirmed)

            # Em outro processo, confirma o que sobreviveu e descarta o resto.
            wrong = replace(right, area=right.area + 8)
            again = self.analyse(mem, expected, 200, replace(new, paths=(wrong, right)))
            self.assertTrue(again.confirmed)
            self.assertEqual(again.paths, (right,))

            # Se nada sobreviveu, recomeça sem confirmação.
            restarted = self.analyse(mem, expected, 300, replace(again, paths=(wrong,)))
            self.assertFalse(restarted.confirmed)
            self.assertEqual(restarted.paths, (right,))

    def test_file_round_trip_and_bad_file(self):
        offsets = KnownOffsets(Build(1, 2), LAYOUT, (StatePath(-0x10, 1, 2), StatePath(3, 4, 5)), True, 7)
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "offsets.json"
            known.save(offsets, file)
            self.assertEqual(known.load(file), offsets)
            file.write_text("{}", encoding="utf-8")
            with self.assertRaises(GameError):
                known.load(file)

    def test_shipped_file_is_valid(self):
        known.load()

    def test_failed_scan_writes_nothing(self):
        with fake_game() as (game, _), tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "offsets.json"
            known.save(KnownOffsets(Build(1, 2), LAYOUT), file)
            before = file.read_bytes()
            # Os dados do python.exe não levam ao estado do jogo simulado: não há caminho fixo.
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertFalse(run_scan(psutil.Process(game.pid), file, dry_run=False))
            self.assertIn("FALHA", output.getvalue())
            self.assertEqual(file.read_bytes(), before)


class ConfigTest(unittest.TestCase):
    def load(self, text: str | None) -> tuple[float, str]:
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()) as output:
            path = Path(folder) / "config.toml"
            if text is not None:
                path.write_text(text, encoding="utf-8")
            return config.load(path).opacity, output.getvalue()

    def test_reads_opacity(self):
        for text, opacity in (("opacidade = 0", 0), ("opacidade = 50", 0.5), ("opacidade = 100", 1),
                              ("\ufeffopacidade = 12.5", 0.125), ("", 0.9), (None, 0.9)):
            with self.subTest(text=text):
                self.assertEqual(self.load(text), (opacity, ""))

    def test_warns_and_uses_default_when_invalid(self):
        for value in ("-1", "101", "nan", "true", '"50"', "50%", ""):
            with self.subTest(value=value):
                opacity, output = self.load(f"opacidade = {value}")
                self.assertEqual(opacity, 0.9)
                self.assertIn("config.toml", output)

    def test_opacity_reaches_the_image(self):
        walkable = np.full((300, 400), 255, dtype=np.uint8)
        for opacity in (0, 0.5, 1):
            png = build_layer(walkable, 0.83, (800, 600), (200, 150), (400, 300), opacity).png
            image = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_UNCHANGED)
            self.assertEqual(image[:, :, 3].max(), round(255 * opacity))


class RenderTest(unittest.TestCase):
    def test_outline_is_the_floor_next_to_walls(self):
        floor = np.full((9, 9), 255, dtype=np.uint8)
        floor[4, 4] = 0
        expected = np.zeros((9, 9), dtype=bool)
        expected[[0, -1], :] = expected[:, [0, -1]] = expected[3:6, 3:6] = True
        expected[4, 4] = False
        np.testing.assert_array_equal(outline(floor, 1) > 0, expected)

    def test_layer_keeps_player_cell_at_center(self):
        walkable = np.zeros((400, 400), dtype=np.uint8)
        walkable[100:300, 150:350] = 255
        center = (399.6, 280.5)
        layer = build_layer(walkable, 0.83, (800, 600), (200, 150), center)
        self.assertAlmostEqual(layer.place((200, 150), center, 0.83).slack, 1, delta=0.02)

        for cell, scale in (((200, 150), 0.83), ((260, 170), 0.83), ((260, 170), 1.1), ((200, 150), 0.6)):
            at = layer.place(cell, center, scale)
            # O canto da sala aparece onde a projeção manda, mesmo com a camada esticada.
            corner = np.array(center) + axes(scale) @ np.subtract((150, 100), cell)
            x, y = np.rint((corner - (at.x, at.y)) / at.ratio).astype(int)
            self.assertGreater(layer.alpha[y - 2:y + 3, x - 2:x + 3].max(), 100)

        # A folga cai ao andar e fica negativa quando a camada deixa de cobrir a tela.
        slacks = [layer.place((200 + i, 150), center, 0.83).slack for i in (0, 100, 200, 600)]
        self.assertEqual(slacks, sorted(slacks, reverse=True))
        self.assertTrue(slacks[1] > 0 > slacks[3])

    def test_alpha_png_round_trip(self):
        alpha = np.arange(256, dtype=np.uint8).reshape(8, 32)
        png = encode_alpha_png(alpha, (10, 20, 30), 1.0)
        decoded = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_UNCHANGED)
        np.testing.assert_array_equal(decoded[..., 3], alpha)
        self.assertEqual(decoded[0, 31, :3].tolist(), [30, 20, 10])

    def test_projection_matches_game_directions(self):
        plus_x, plus_y = axes(1.0) @ (1, 0), axes(1.0) @ (0, 1)
        self.assertTrue(plus_x[0] > 0 and plus_x[1] < 0)  # direita e acima
        self.assertTrue(plus_y[0] < 0 and plus_y[1] < 0)  # esquerda e acima


if __name__ == "__main__":
    unittest.main()
