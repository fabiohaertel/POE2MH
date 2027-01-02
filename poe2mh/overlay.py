"""Etapa 2: desenha os traçados do mapa completo sobre o mapa grande do jogo."""

import os
import time
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import replace

import psutil
import pyMeow as pm

from . import config, window
from . import offsets as O
from .exits import (BREACH, CHEST, CRYSTAL, CRYSTAL_USED, DELIRIUM, DELIRIUM_USED, ESSENCE, FOUNTAIN, LEVER, LEVER_DOOR, LEVER_DOOR_OPEN,
                    LEVER_USED, RITUAL, ROOM_EXIT, SHARD, SOUL_CORE, STRONGBOX, SUPPLY, TIMER, WATER)
from .hotkey import HotkeyListener
from .known import KnownOffsets
from .memory import GameError, Memory
from .player import read_position
from .render import Layer, Placement, build_layer, to_screen
from .tracker import NEEDS_SCAN, Tracker
from .ui import Element, is_open, map_center, map_scale, read_chain

TITLE = "POE2MH"
_HIDDEN_POLL_SECONDS = 0.015
_STAY_ON_TOP_SECONDS = 0.5
_WARNING_FONT = 24
_LABEL_FONT = 18
_EXIT_RGB = (255, 214, 92)
_POINT_RGB = (255, 138, 128)
_PERMANENT_RGB = (120, 255, 120)
_MARKER_RADIUS = 5
_RARE_RGB = (255, 215, 0)
_UNIQUE_RGB = (255, 140, 40)
_MONSTER_RADIUS = 4
_PLAYER_RADIUS = 3
_MECHANIC_RGB = {BREACH: (180, 100, 255), STRONGBOX: (255, 150, 30), ESSENCE: (0, 230, 230), RITUAL: (255, 60, 100),
                 SUPPLY: (110, 190, 255), DELIRIUM: (240, 240, 240), SHARD: (200, 170, 255),
                 DELIRIUM_USED: (170, 170, 170), CRYSTAL: (0, 230, 230), CRYSTAL_USED: (170, 170, 170),
                 LEVER: (190, 255, 60), LEVER_USED: (170, 170, 170),
                 LEVER_DOOR: (255, 120, 220), LEVER_DOOR_OPEN: (170, 170, 170),
                 ROOM_EXIT: _EXIT_RGB, TIMER: (255, 90, 90), FOUNTAIN: (70, 140, 255), CHEST: (255, 150, 30),
                 WATER: (150, 210, 255), SOUL_CORE: (0, 230, 230)}
# A fonte embutida do pyMeow é ilegível neste tamanho.
_FONT_FILE = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "segoeuib.ttf")
_FONT_ID = 1
_REBUILD_SLACK = 0.5  # refaz a camada ao gastar metade da folga, antes que ela acabe


class TabToggle:
    """Alterna a cada Tab no jogo. Só para o aviso: sem offsets não há como saber se o mapa está aberto."""

    def __init__(self):
        self.on = False
        self._was_down = False

    def update(self, game_in_front: bool, key_down=window.key_down) -> bool:
        # Alt+Tab troca de janela, não abre o mapa.
        down = game_in_front and key_down(window.VK_TAB) and not key_down(window.VK_ALT)
        if down and not self._was_down:
            self.on = not self.on
        self._was_down = down
        return self.on


def map_to_follow(chain: list[Element], solo: bool) -> tuple[list[Element], bool]:
    """O mapa a acompanhar (vazio se não for para desenhar) e se o modo só maphack continua ligado.

    Fechado, o mapa do jogo guarda na memória o lugar e o zoom: o modo só maphack usa os mesmos.
    """
    if is_open(chain):
        return chain, False
    if solo and is_open(chain[1:]):  # a interface do jogo está na tela
        return [replace(chain[0], shift=(0.0, 0.0)), *chain[1:]], True  # as setas só arrastam o mapa aberto
    return [], solo


class Overlay:
    def __init__(self, process: psutil.Process, mem: Memory, settings: config.Config,
                 hotkey: HotkeyListener):
        self._process = process
        self._opacity = settings.opacity
        self._mem = mem
        self._warning = TabToggle()
        self._hotkey = hotkey
        self._solo = False  # só o maphack, sem o mapa do jogo (Shift+Tab)
        self._layer: Layer | None = None
        self._building: Future[Layer] | None = None
        self._builder = ThreadPoolExecutor(1)
        self._last_scale = 0.0
        self._texture = None
        self._rect = None
        self._visible = False
        self._next_raise = 0.0

        window.use_real_pixels()
        self._game = window.find_process_window(process.pid)
        # exitKey=0 desliga a tecla de saída global do pyMeow.
        pm.overlay_init(target="Full", fps=0, title=TITLE, logLevel=5, exitKey=0)
        pm.set_fps(pm.get_monitor_refresh_rate() or 60)
        self._hwnd = window.find_window(TITLE)
        window.hide(self._hwnd)  # também devolve o foco que a criação da janela tomou
        self._white = pm.get_color("white")
        self._black = pm.get_color("black")
        self._shade = pm.fade_color(self._black, 0.8)
        self._exit_color = pm.new_color(*_EXIT_RGB, 255)
        self._point_color = pm.new_color(*_POINT_RGB, 255)
        self._permanent_color = pm.new_color(*_PERMANENT_RGB, 255)
        self._mechanic_colors = {name: pm.new_color(*rgb, 255) for name, rgb in _MECHANIC_RGB.items()}
        self._monster_colors = {O.RARE: pm.new_color(*_RARE_RGB, 255), O.UNIQUE: pm.new_color(*_UNIQUE_RGB, 255)}
        pm.load_font(_FONT_FILE, _FONT_ID)
        self._markers: list[tuple[str, float, float, dict]] = []  # nome, ponto da tela e cor
        self._monster_dots: list[tuple[float, float, dict]] = []
        self._player_dot: tuple[float, float] | None = None

    def run(self, tracker: Tracker) -> None:
        try:
            while pm.overlay_loop():
                if tracker.error:
                    raise tracker.error
                if not tracker.is_alive():
                    print("O jogo foi fechado.")
                    return
                self._frame(tracker)
        finally:
            self._builder.shutdown(cancel_futures=True)
            pm.overlay_close()

    def _frame(self, tracker: Tracker) -> None:
        rect = window.client_rect(self._game) if self._game else None
        if rect is None:  # o jogo recria a janela ao mudar o modo de vídeo
            self._game = window.find_process_window(self._process.pid)
        in_front = window.in_foreground(self._game)
        can_show = bool(in_front and rect)
        if self._hotkey.take_presses() % 2:
            self._solo = not self._solo
        placement = self._prepare(tracker, rect) if can_show else None
        asked = self._warning.update(in_front) or self._solo
        warn = asked and can_show and tracker.needs_scan
        show = placement is not None or warn

        if not show and not self._visible:
            time.sleep(_HIDDEN_POLL_SECONDS)
            return
        # Ao sumir, desenha um quadro vazio antes: a janela não reaparece com o mapa antigo.
        if warn:
            self._fit_window(rect)
        pm.begin_drawing()
        if warn:
            self._draw_warning(rect[2], rect[3])
        elif placement:
            pm.draw_texture(self._texture, placement.x, placement.y, self._white, 0, placement.ratio)
            self._draw_player()
            self._draw_monsters()
            self._draw_markers()  # os nomes por cima dos monstros
        pm.end_drawing()
        self._set_visible(show)

    def _fit_window(self, rect: tuple[int, int, int, int]) -> None:
        if rect != self._rect:
            self._rect = rect
            pm.set_window_position(rect[0], rect[1])
            # 1 pixel a menos: do tamanho exato do monitor, a janela OpenGL pode perder a transparência.
            pm.set_window_size(rect[2], rect[3] - 1)

    def _draw_player(self) -> None:
        if self._player_dot:
            pm.draw_circle(*self._player_dot, _PLAYER_RADIUS + 1, self._black)
            pm.draw_circle(*self._player_dot, _PLAYER_RADIUS, self._white)

    def _draw_monsters(self) -> None:
        for x, y, color in self._monster_dots:
            pm.draw_circle(x, y, _MONSTER_RADIUS + 1, self._black)
            pm.draw_circle(x, y, _MONSTER_RADIUS, color)

    def _draw_markers(self) -> None:
        for name, x, y, color in self._markers:
            pm.draw_circle(x, y, _MARKER_RADIUS + 2, self._black)
            pm.draw_circle(x, y, _MARKER_RADIUS, color)
            size = pm.measure_font(_FONT_ID, name, _LABEL_FONT, 0)
            left, top = round(x - size["x"] / 2), round(y - _MARKER_RADIUS - 4 - size["y"])
            pm.draw_rectangle(left - 5, top - 1, size["x"] + 10, size["y"] + 2, self._shade)
            pm.draw_font(_FONT_ID, name, left, top, _LABEL_FONT, 0, color)

    def _draw_warning(self, width: int, height: int) -> None:
        widths = [pm.measure_text(line, _WARNING_FONT) for line in NEEDS_SCAN]
        line_height, margin = _WARNING_FONT * 1.5, _WARNING_FONT
        top = height * 0.2
        pm.draw_rectangle((width - max(widths)) / 2 - margin, top - margin,
                          max(widths) + 2 * margin, len(NEEDS_SCAN) * line_height + 1.5 * margin, self._shade)
        for i, line in enumerate(NEEDS_SCAN):
            pm.draw_text(line, (width - widths[i]) / 2, top + i * line_height, _WARNING_FONT, self._white)

    def _prepare(self, tracker: Tracker, rect: tuple[int, int, int, int]) -> Placement | None:
        """Deixa a textura pronta e devolve onde desenhá-la; None se não for para mostrar o mapa."""
        scene, element = tracker.scene, tracker.map_element
        if scene is None or not element:
            return None
        chain, self._solo = map_to_follow(read_chain(self._mem, element), self._solo)
        if not chain or not chain[0].looks_like_large_map:
            return None
        world = scene.located.current_position(self._mem)
        if world is None:
            return None
        _, _, width, height = rect
        center = map_center(chain, width, height)
        if center is None:
            return None

        self._fit_window(rect)
        self._player_dot = center if self._solo else None  # no mapa do jogo, ele já aparece
        cell = (world[0] / O.WORLD_PER_CELL, world[1] / O.WORLD_PER_CELL)
        scale = map_scale(chain[0].zoom, height)
        # As últimas ficam por cima.
        groups = ((self._point_color, [item for item in scene.points if not item.is_permanent]),
                  (self._permanent_color, [item for item in scene.points if item.is_permanent]),
                  (self._exit_color, scene.exits))
        self._markers = [(item.name, *to_screen(item.cell, cell, center, scale), color)
                         for color, places in groups for item in places]
        self._markers[:0] = [(item.name, *to_screen(item.cell, cell, center, scale),
                              self._mechanic_colors.get(item.name, self._point_color)) for item in scene.mechanics]
        self._monster_dots = self._place_monsters(tracker.monsters, cell, center, scale, width, height)
        return self._place_layer(scene.walkable, scale, (width, height), cell, center)

    def _place_monsters(self, monsters, cell, center, scale, width, height) -> list[tuple[float, float, dict]]:
        """A cada quadro só a posição, 12 bytes por monstro: o tracker já validou o resto."""
        dots = []
        for monster in monsters:
            if (world := read_position(self._mem, monster.render)) is None:
                continue
            x, y = to_screen((world[0] / O.WORLD_PER_CELL, world[1] / O.WORLD_PER_CELL), cell, center, scale)
            if 0 <= x <= width and 0 <= y <= height:
                dots.append((x, y, self._monster_colors[monster.rarity]))
        return dots

    def _place_layer(self, walkable, scale, screen, cell, center) -> Placement | None:
        """Posiciona a camada atual e, se preciso, manda montar outra em segundo plano.

        Até a nova ficar pronta, a atual continua na tela, esticada se o zoom mudou.
        """
        if self._building and self._building.done():
            self._layer, self._building = self._building.result(), None
            self._upload(self._layer.png)

        layer, placement = self._layer, None
        if layer and layer.walkable is walkable and layer.screen == screen:
            placement = layer.place(cell, center, scale)

        # Durante a animação do zoom a escala muda a cada quadro; espera ela parar.
        settled, self._last_scale = scale == self._last_scale, scale
        outdated = placement is None or placement.ratio != 1 or placement.slack < _REBUILD_SLACK
        if outdated and settled and self._building is None:
            self._building = self._builder.submit(build_layer, walkable, scale, screen, cell, center,
                                                   self._opacity)
        return placement

    def _upload(self, png: bytes) -> None:
        if self._texture:
            pm.unload_texture(self._texture)
        self._texture = pm.load_texture_bytes(".png", png)
        if not self._texture["id"]:
            raise GameError("A placa de vídeo recusou a imagem do mapa.")

    def _set_visible(self, visible: bool) -> None:
        now = time.monotonic()
        if visible and (not self._visible or now >= self._next_raise):
            # Repetido de tempos em tempos porque o jogo pode voltar para cima do overlay.
            window.show_on_top(self._hwnd)
            self._next_raise = now + _STAY_ON_TOP_SECONDS
        elif not visible and self._visible:
            window.hide(self._hwnd)
        self._visible = visible


def run(process: psutil.Process, known: KnownOffsets) -> None:
    settings = config.load()
    with Memory(process.pid) as mem:
        tracker = Tracker(mem, process, known)
        hotkey = HotkeyListener(process.pid)
        tracker.start()  # antes da janela, que também demora a abrir
        try:
            Overlay(process, mem, settings, hotkey).run(tracker)
        finally:
            hotkey.stop()
            tracker.stop()  # antes de fechar o acesso à memória, que a thread usa
