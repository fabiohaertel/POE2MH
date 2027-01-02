"""Shift+Tab: avisa o maphack e retém o Tab, para o jogo não abrir o mapa dele.

O gancho de teclado roda em um processo à parte (`python -m poe2mh.hotkey <pid do jogo>`):
o Windows espera por ele a cada tecla, e junto do desenho ele atrasaria o teclado inteiro.
"""

import ctypes as C
import subprocess
import sys
import threading
from ctypes import wintypes as W
from pathlib import Path

from . import window

_READY, _PRESS = "ready", "press"
_STOP_SECONDS = 2

_WH_KEYBOARD_LL = 13
_WM_QUIT = 0x12
_KEY_DOWN = (0x100, 0x104)  # WM_KEYDOWN e WM_SYSKEYDOWN


class ShiftTab:
    """Decide, a cada evento do Tab, se ele é retido e se é um novo aperto de Shift+Tab."""

    def __init__(self):
        self._down = False
        self._held_back = False

    def update(self, down: bool, shift: bool, alt: bool, in_front: bool) -> tuple[bool, bool]:
        """(reter, novo aperto). O destino do Tab é decidido ao apertar e vale até soltar.

        Assim, soltar o Shift antes não deixa a repetição do Tab chegar ao jogo.
        """
        pressed = False
        if down and not self._down:
            pressed = self._held_back = shift and not alt and in_front
        self._down = down
        return self._held_back, pressed


class HotkeyListener:
    """O lado do maphack: abre o processo do gancho e conta os apertos."""

    def __init__(self, game_pid: int):
        self._lock = threading.Lock()
        self._presses = 0
        self._stopping = False
        # Sem console próprio visível e fora do nosso: o Ctrl+C não chega a ele.
        self._process = subprocess.Popen(
            [sys.executable, "-m", __name__, str(game_pid)], cwd=Path(__file__).resolve().parent.parent,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()

    def _read(self) -> None:
        for line in self._process.stdout:
            if line.strip() == _PRESS:
                with self._lock:
                    self._presses += 1
        if not self._stopping:
            print("O Shift+Tab não está disponível: o Windows recusou ou encerrou o gancho de teclado. O Tab continua valendo.")

    def take_presses(self) -> int:
        """Quantos apertos houve desde a última chamada."""
        with self._lock:
            presses, self._presses = self._presses, 0
        return presses

    def stop(self) -> None:
        self._stopping = True
        self._process.stdin.close()  # é o sinal para ele encerrar; vale também se o maphack cair
        try:
            self._process.wait(_STOP_SECONDS)
        except subprocess.TimeoutExpired:
            self._process.kill()
            self._process.wait()
        self._reader.join()
        self._process.stdout.close()


# ------------------------------------------------------------ processo do gancho


class _KeyEvent(C.Structure):
    _fields_ = [("key", W.DWORD), ("scan", W.DWORD), ("flags", W.DWORD), ("time", W.DWORD), ("extra", C.c_size_t)]


_HookProc = C.WINFUNCTYPE(C.c_ssize_t, C.c_int, W.WPARAM, W.LPARAM)


def _run_hook(game_pid: int) -> int:
    u32, k32 = C.WinDLL("user32", use_last_error=True), C.WinDLL("kernel32", use_last_error=True)
    u32.SetWindowsHookExW.argtypes = [C.c_int, _HookProc, W.HINSTANCE, W.DWORD]
    u32.SetWindowsHookExW.restype = W.HHOOK
    u32.CallNextHookEx.argtypes = [W.HHOOK, C.c_int, W.WPARAM, W.LPARAM]
    u32.CallNextHookEx.restype = C.c_ssize_t
    u32.UnhookWindowsHookEx.argtypes = [W.HHOOK]
    u32.GetMessageW.argtypes = [C.POINTER(W.MSG), W.HWND, W.UINT, W.UINT]
    u32.PeekMessageW.argtypes = [C.POINTER(W.MSG), W.HWND, W.UINT, W.UINT, W.UINT]
    u32.PostThreadMessageW.argtypes = [W.DWORD, W.UINT, W.WPARAM, W.LPARAM]
    k32.GetModuleHandleW.argtypes = [W.LPCWSTR]
    k32.GetModuleHandleW.restype = W.HMODULE
    shift_tab = ShiftTab()

    def on_key(code: int, message: int, address: int) -> int:
        if code == 0 and _KeyEvent.from_address(address).key == window.VK_TAB:
            hold, pressed = shift_tab.update(
                message in _KEY_DOWN, window.key_down(window.VK_SHIFT), window.key_down(window.VK_ALT),
                window.foreground_pid() == game_pid)
            if pressed:
                print(_PRESS, flush=True)
            if hold:
                return 1
        return u32.CallNextHookEx(None, code, message, address)

    callback, message = _HookProc(on_key), W.MSG()
    u32.PeekMessageW(C.byref(message), None, 0, 0, 0)  # cria a fila antes que alguém poste nela
    hook = u32.SetWindowsHookExW(_WH_KEYBOARD_LL, callback, k32.GetModuleHandleW(None), 0)
    if not hook:
        return 1
    thread = k32.GetCurrentThreadId()

    def quit_with_parent() -> None:
        sys.stdin.read()
        u32.PostThreadMessageW(thread, _WM_QUIT, 0, 0)

    threading.Thread(target=quit_with_parent, daemon=True).start()
    print(_READY, flush=True)
    while u32.GetMessageW(C.byref(message), None, 0, 0) > 0:
        pass  # o Windows chama o gancho de dentro da espera
    u32.UnhookWindowsHookEx(hook)
    return 0


if __name__ == "__main__":
    sys.exit(_run_hook(int(sys.argv[1])))
