"""Janelas e teclado do Windows: só consulta o jogo; só altera a janela do overlay."""

import ctypes as C
from ctypes import wintypes as W

VK_TAB = 0x09
VK_SHIFT = 0x10
VK_ALT = 0x12

_SW_HIDE = 0
_HWND_TOPMOST = -1
_SWP_NOSIZE, _SWP_NOMOVE, _SWP_NOACTIVATE, _SWP_SHOWWINDOW = 0x01, 0x02, 0x10, 0x40
_PER_MONITOR_AWARE_V2 = -4

_u32 = C.WinDLL("user32", use_last_error=True)
_EnumCallback = C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
_u32.EnumWindows.argtypes = [_EnumCallback, W.LPARAM]
_u32.GetWindowThreadProcessId.argtypes = [W.HWND, C.POINTER(W.DWORD)]
_u32.IsWindowVisible.argtypes = [W.HWND]
_u32.IsIconic.argtypes = [W.HWND]
_u32.GetClientRect.argtypes = [W.HWND, C.POINTER(W.RECT)]
_u32.ClientToScreen.argtypes = [W.HWND, C.POINTER(W.POINT)]
_u32.GetForegroundWindow.restype = W.HWND
_u32.FindWindowW.argtypes = [W.LPCWSTR, W.LPCWSTR]
_u32.FindWindowW.restype = W.HWND
_u32.ShowWindow.argtypes = [W.HWND, C.c_int]
_u32.SetWindowPos.argtypes = [W.HWND, W.HWND, C.c_int, C.c_int, C.c_int, C.c_int, W.UINT]
_u32.SetProcessDpiAwarenessContext.argtypes = [C.c_void_p]
_u32.GetAsyncKeyState.argtypes = [C.c_int]
_u32.GetAsyncKeyState.restype = C.c_short


def use_real_pixels() -> None:
    """Sem isto, com escala do Windows acima de 100%, as medidas viriam reduzidas."""
    _u32.SetProcessDpiAwarenessContext(_PER_MONITOR_AWARE_V2)


def client_rect(hwnd: int) -> tuple[int, int, int, int] | None:
    """(x, y, largura, altura) da área útil, em pixels da tela. None se minimizada ou fechada."""
    rect, origin = W.RECT(), W.POINT()
    if _u32.IsIconic(hwnd) or not _u32.GetClientRect(hwnd, C.byref(rect)):
        return None
    if rect.right <= 0 or rect.bottom <= 0 or not _u32.ClientToScreen(hwnd, C.byref(origin)):
        return None
    return origin.x, origin.y, rect.right, rect.bottom


def find_process_window(pid: int) -> int:
    """A maior janela visível do processo, ou 0."""
    found = []

    def visit(hwnd, _):
        owner = W.DWORD()
        _u32.GetWindowThreadProcessId(hwnd, C.byref(owner))
        if owner.value == pid and _u32.IsWindowVisible(hwnd) and (rect := client_rect(hwnd)):
            found.append((rect[2] * rect[3], hwnd))
        return True

    _u32.EnumWindows(_EnumCallback(visit), 0)
    return max(found)[1] if found else 0


def find_window(title: str) -> int:
    return _u32.FindWindowW(None, title) or 0


def in_foreground(hwnd: int) -> bool:
    return bool(hwnd) and _u32.GetForegroundWindow() == hwnd


def foreground_pid() -> int:
    """O processo dono da janela em primeiro plano, ou 0."""
    owner = W.DWORD()
    _u32.GetWindowThreadProcessId(_u32.GetForegroundWindow(), C.byref(owner))
    return owner.value


def key_down(key: int) -> bool:
    return bool(_u32.GetAsyncKeyState(key) & 0x8000)


def hide(hwnd: int) -> None:
    _u32.ShowWindow(hwnd, _SW_HIDE)


def show_on_top(hwnd: int) -> None:
    """Mostra acima do jogo sem ativar a janela, para não tirar o foco dele."""
    _u32.SetWindowPos(hwnd, _HWND_TOPMOST, 0, 0, 0, 0,
                      _SWP_NOMOVE | _SWP_NOSIZE | _SWP_NOACTIVATE | _SWP_SHOWWINDOW)
