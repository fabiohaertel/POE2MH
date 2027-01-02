"""Mantém atualizados, em segundo plano, o mapa da área e o elemento do mapa grande.

Usa só os offsets fixos, que levam milissegundos. Se eles não levarem ao mapa, avisa
que é preciso rodar o `offset_scan`; não os procura por conta própria.
"""

import threading
import time
from collections import Counter, deque
from dataclasses import dataclass, replace

import numpy as np
import psutil

from .door_memory import DoorMemory, still_open
from .exits import (EXTRA_FILE, Arena, AreaInfo, Door, EntityFinder, Place, boss_places, boss_tiles, combine,
                    entity_labels, load_list, merge, read_area_info, read_parts, tile_places,
                    turned_tiles, unturned_tiles, with_doors)
from .game_state import current_area, current_large_map
from .known import KnownOffsets
from .memory import Memory
from .monsters import Monster, MonsterFinder
from .player import Located, follow
from .terrain import read_grid
from .ui import find_in_tree, is_live_large_map, read_chain, read_element

_INTERVAL = 0.05
_FULL_CHECK_SECONDS = 1
_PATIENCE_SECONDS = 3  # ao abrir, espera antes de avisar que os offsets não serviram
_MAX_AREAS = 32

# O mesmo sintoma ocorre no menu e no carregamento, e não há como distingui-los com offsets errados.
NEEDS_SCAN = ("Mapa não encontrado. Se você já está em uma área,",
              "os offsets estão desatualizados. Rode: python -m offset_scan")


@dataclass(frozen=True, eq=False)
class Scene:
    """Um mapa pronto para desenhar. Nunca muda; a troca de área cria outro."""

    located: Located
    walkable: np.ndarray  # 255 = chão, 0 = parede
    exits: tuple[Place, ...] = ()
    points: tuple[Place, ...] = ()  # chefes e pontos importantes
    mechanics: tuple[Place, ...] = ()  # breaches, strongboxes etc. ainda não usados


class Tracker(threading.Thread):
    def __init__(self, mem: Memory, process: psutil.Process, known: KnownOffsets):
        super().__init__(daemon=True)
        self.scene: Scene | None = None
        self.monsters: tuple[Monster, ...] = ()  # raros e únicos perto do jogador; trocado inteiro
        self.map_element = 0
        self.needs_scan = False
        self.error: BaseException | None = None
        self._mem = mem
        self._process = process
        self._module = mem.module()
        self._known = known
        self._ready = False
        self._stop_event = threading.Event()

        self._last: Located | None = None
        self._areas = deque(maxlen=_MAX_AREAS)  # o jogo acaba liberando as mais antigas
        self._opened_at = self._area_lost_at = time.monotonic()
        self._next_full_check = 0.0
        self._misses = 0
        self._grid_confirmed = False

        self._map_ancestors: list[int] = []
        self._entity_finder = EntityFinder()
        self._monster_finder = MonsterFinder()
        self._estimates: tuple[Place, ...] = ()
        self._remembered: tuple[Place, ...] = ()  # portas vistas em outras visitas
        self._doors: dict[Place, Door] = {}
        self._tile_points: tuple[Place, ...] = ()
        self._boss_tiles: tuple[Arena, ...] = ()  # arena do chefe nos mapas
        self._entity_points: dict[str | Place, Place] = {}  # por nome; os repetidos, por lugar
        self._info: AreaInfo | None = None
        self._tiles: list[tuple[str, int, int]] = []
        self._blocks: list[tuple[str, int, int]] = []  # os mesmos, com a chave da peça sem giro
        self._memory = DoorMemory()
        self._exit_list = load_list()
        if not self._exit_list:
            print("Sem data/important_tgt_files.txt: as saídas só aparecem ao chegar perto, "
                  "e quase nenhum ponto importante aparece.")
        self._exit_list = combine(self._exit_list, load_list(EXTRA_FILE))

    def stop(self) -> None:
        self._stop_event.set()
        self.join()

    def run(self) -> None:
        try:
            while not self._stop_event.is_set() and self._process.is_running():
                self._update()
                self._stop_event.wait(_INTERVAL)
        except BaseException as error:  # repassado à thread principal, que encerra o programa
            self.error = error

    def _update(self) -> None:
        if self.scene and not self._still_here():
            self.scene = None
            self.monsters = ()
            self._area_lost_at = time.monotonic()
        if self.scene is None:
            found = current_area(self._mem, self._module, self._known)
            if found is None and self._last:
                found = follow(self._mem, self._last.layout, self._areas, self._last.player)
            self._enter(found)
        if self.scene:
            self._check_map_element()
            # A cada tick: a lista ativa é pequena e o resto está em cache (monsters.py).
            self.monsters = self._monster_finder.find(self._mem, self.scene.located)
        self._check_offsets()

    # ------------------------------------------------------------------ área

    def _enter(self, found: Located | None) -> None:
        grid = read_grid(self._mem, found.terrain) if found else None
        if grid is None or found.current_position(self._mem) is None:
            return
        elapsed = f" em {time.monotonic() - self._area_lost_at:.1f} s" if self._last else ""
        if found.area in self._areas:
            self._areas.remove(found.area)
        self._areas.append(found.area)
        self._last = found
        self._misses = 0
        self._grid_confirmed = False
        self._next_full_check = time.monotonic() + _FULL_CHECK_SECONDS
        self._publish(found, grid)
        print(f"Mapa carregado{elapsed}: {found.terrain.width} x {found.terrain.height} células.")
        self._doors, self._entity_points = {}, {}
        self._monster_finder, self.monsters = MonsterFinder(), ()
        self._estimate_places()

    def _publish(self, located: Located, grid: np.ndarray, exits: tuple[Place, ...] = (),
                 points: tuple[Place, ...] = (), mechanics: tuple[Place, ...] = ()) -> None:
        self.scene = Scene(located, (grid > 0).astype(np.uint8) * 255, exits, points, mechanics)

    def _estimate_places(self) -> None:
        """Só depois de publicar o mapa: ele não espera por saídas e pontos."""
        located = self.scene.located
        self._info = read_area_info(self._mem, located.area)
        self._estimates, self._tile_points, self._remembered, self._boss_tiles = (), (), (), ()
        self._entity_finder = EntityFinder(entity_labels(self._info, self._exit_list) if self._info else None)
        if self._info:
            parts = read_parts(self._mem, located.terrain)
            self._tiles, self._blocks = turned_tiles(parts), unturned_tiles(parts)
            self._estimates, self._tile_points = tile_places(self._tiles + self._blocks, self._info, self._exit_list)
            ours, _ = tile_places(self._blocks, self._info, self._exit_list)  # só as chaves sem giro
            self._remembered = self._memory.recall(self._info.id, self._tiles, self._blocks,
                                                   {item.name for item in ours})
            self._boss_tiles = boss_tiles(self._tiles, self._info)
        self._update_places()

    def _update_places(self) -> None:
        """Troca as estimativas pelas portas de verdade e soma os pontos, conforme o jogo os carrega."""
        # As portas já vistas ficam: o jogo pode descarregá-las quando o jogador se afasta.
        before = dict(self._doors)
        found_doors, found_points = self._entity_finder.find(self._mem, self.scene.located)
        for door in found_doors:
            self._doors[door.exit] = door
        for point in found_points:
            # Um monstro pode sair do lugar; a marca, não.
            key = point if point.name in self._entity_finder.repeated else point.name
            self._entity_points.setdefault(key, point)
        doors = self._doors.values()
        if self._info and self._doors != before:
            self._memory.learn(self._info.id, self._tiles, self._blocks, doors)
        remembered = [Door(item, True) for item in still_open(self._remembered, doors)]
        exits = with_doors(with_doors(self._estimates, remembered), doors)
        boss = boss_places(self._entity_finder, self._boss_tiles)
        points = merge([*self._entity_points.values(), *boss, *self._tile_points])  # a entidade corrige a estimativa
        mechanics = self._entity_finder.mechanics
        if (exits, points, mechanics) == (self.scene.exits, self.scene.points, self.scene.mechanics):
            return
        for title, new, old in (("Saídas", exits, self.scene.exits), ("Pontos", points, self.scene.points),
                                ("Mecânicas", mechanics, self.scene.mechanics)):
            names = Counter(item.name for item in new)
            if names != Counter(item.name for item in old):
                print(f"{title}: " + ", ".join(f"{name} ({count})" if count > 1 else name
                                               for name, count in sorted(names.items())))
        self.scene = replace(self.scene, exits=exits, points=points, mechanics=mechanics)

    def _still_here(self) -> bool:
        """O mapa carregado ainda é o da área em que o jogador está?"""
        located = self.scene.located
        if located.current_position(self._mem) is None:
            return False
        if time.monotonic() < self._next_full_check:
            return True
        self._next_full_check = time.monotonic() + _FULL_CHECK_SECONDS

        found = follow(self._mem, located.layout, [], located.player)
        if found is None or found.terrain != located.terrain:
            # Uma falha isolada pode ser só leitura no meio de uma alteração do jogo.
            self._misses += 1
            return self._misses < 2
        self._misses = 0
        if not self._grid_confirmed:
            # O mapa é lido assim que aparece; o jogo ainda podia estar terminando de preenchê-lo.
            grid = read_grid(self._mem, located.terrain)
            if grid is not None:
                self._grid_confirmed = True
                if not np.array_equal(grid > 0, self.scene.walkable > 0):
                    self._publish(located, grid, self.scene.exits, self.scene.points, self.scene.mechanics)
                self._estimate_places()
                return True
        self._update_places()
        return True

    # ------------------------------------------------------------ mapa grande

    def _set_map_element(self, address: int) -> None:
        self.map_element = address
        self._map_ancestors = [e.address for e in read_chain(self._mem, address)[1:]]

    def _check_map_element(self) -> None:
        if self.map_element:
            element = read_element(self._mem, self.map_element)
            if element and is_live_large_map(self._mem, element):
                return
            self.map_element = 0
        # Se o jogo recriou o mapa, o novo costuma estar no mesmo lugar da árvore da interface.
        address = (find_in_tree(self._mem, self._map_ancestors)
                   or current_large_map(self._mem, self._module, self._known))
        if address:
            self._set_map_element(address)

    # ---------------------------------------------------------------- aviso

    def _check_offsets(self) -> None:
        """Avisa se os offsets não levaram ao mapa. Depois que levam uma vez, uma falha é só menu ou carregamento."""
        if self._ready:
            return
        if self.scene and self.map_element:
            self._ready = True
            self.needs_scan = False
            print("Pronto. Aperte Tab no jogo para ver o mapa, ou Shift+Tab para ver só o maphack.")
        elif not self.needs_scan and time.monotonic() - self._opened_at > _PATIENCE_SECONDS:
            self.needs_scan = True
            print(" ".join(NEEDS_SCAN))
