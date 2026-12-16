"""Acesso somente leitura à memória do jogo.

Usa ctypes e não pyMeow: o pyMeow abre o processo com acesso total
(PROCESS_ALL_ACCESS) e aqui só precisamos consultar e ler.
"""

import ctypes as C
import struct
from collections.abc import Iterator
from ctypes import wintypes as W
from dataclasses import dataclass

import psutil

PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_VM_READ = 0x0010
MEM_COMMIT = 0x1000
MEM_PRIVATE = 0x20000
PAGE_READWRITE = 0x04
ERROR_ACCESS_DENIED = 5

MIN_ADDRESS = 0x10000
MAX_ADDRESS = 0x7FFFFFFF0000


class GameError(RuntimeError):
    """Erro esperado, com mensagem pronta para mostrar ao usuário."""


class _RegionInfo(C.Structure):
    _fields_ = [
        ("base", C.c_uint64),
        ("allocation_base", C.c_uint64),
        ("allocation_protect", W.DWORD),
        ("partition_id", W.DWORD),
        ("size", C.c_uint64),
        ("state", W.DWORD),
        ("protect", W.DWORD),
        ("type", W.DWORD),
    ]


_k32 = C.WinDLL("kernel32", use_last_error=True)
_k32.OpenProcess.argtypes = [W.DWORD, W.BOOL, W.DWORD]
_k32.OpenProcess.restype = C.c_void_p
_k32.CloseHandle.argtypes = [C.c_void_p]
_k32.VirtualQueryEx.argtypes = [C.c_void_p, C.c_uint64, C.POINTER(_RegionInfo), C.c_size_t]
_k32.VirtualQueryEx.restype = C.c_size_t
_k32.ReadProcessMemory.argtypes = [
    C.c_void_p, C.c_uint64, C.c_void_p, C.c_size_t, C.POINTER(C.c_size_t)]
_k32.ReadProcessMemory.restype = W.BOOL
_psapi = C.WinDLL("psapi", use_last_error=True)
_psapi.EnumProcessModulesEx.argtypes = [C.c_void_p, C.c_void_p, W.DWORD, C.POINTER(W.DWORD), W.DWORD]
_LIST_MODULES_ALL = 3
_SECTION_WRITABLE = 0x80000000


@dataclass(frozen=True)
class Module:
    """O executável do jogo, como foi carregado na memória."""

    base: int
    timestamp: int
    image_size: int
    data: tuple[tuple[int, int], ...]  # (endereço, tamanho) das seções graváveis

    def contains(self, address: int) -> bool:
        return self.base <= address < self.base + self.image_size


def looks_like_pointer(value: int) -> bool:
    return MIN_ADDRESS <= value <= MAX_ADDRESS and value & 7 == 0


def find_game() -> psutil.Process:
    """Processo do jogo. Havendo vários, o cliente real é o que usa mais memória."""
    found = []
    for process in psutil.process_iter(["name", "memory_info"]):
        if (process.info["name"] or "").lower().startswith("pathofexile"):
            memory = process.info["memory_info"]
            found.append((memory.rss if memory else 0, process.pid, process))
    if not found:
        raise GameError("Path of Exile 2 não está rodando.")
    return max(found)[2]


class Memory:
    def __init__(self, pid: int):
        self._handle = _k32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, pid)
        if not self._handle:
            code = C.get_last_error()
            hint = ""
            if code == ERROR_ACCESS_DENIED:
                hint = " Se o jogo roda como administrador, abra este terminal do mesmo jeito."
            raise GameError(f"Não foi possível abrir o processo {pid} (erro {code}).{hint}")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        if self._handle:
            _k32.CloseHandle(self._handle)
            self._handle = None

    def read_into(self, address: int, buffer_address: int, size: int) -> bool:
        """Lê direto para um buffer existente (numpy, ctypes). True só se leu tudo."""
        got = C.c_size_t()
        ok = _k32.ReadProcessMemory(self._handle, address, buffer_address, size, C.byref(got))
        return bool(ok) and got.value == size

    def read(self, address: int, size: int) -> bytes | None:
        if size <= 0 or not MIN_ADDRESS <= address <= MAX_ADDRESS:
            return None
        buffer = C.create_string_buffer(size)
        return buffer.raw if self.read_into(address, C.addressof(buffer), size) else None

    def unpack(self, address: int, fmt: str) -> tuple | None:
        data = self.read(address, struct.calcsize(fmt))
        return struct.unpack(fmt, data) if data else None

    def pointer(self, address: int) -> int:
        """Ponteiro guardado no endereço, ou 0 se não for legível ou plausível."""
        value = self.unpack(address, "<Q")
        return value[0] if value and looks_like_pointer(value[0]) else 0

    def vector(self, address: int, item_size: int, max_items: int) -> bytes | None:
        """Conteúdo de um std::vector; None se vazio, grande demais ou inconsistente."""
        bounds = self.unpack(address, "<QQ")
        if bounds is None:
            return None
        size = bounds[1] - bounds[0]
        if not 0 < size <= item_size * max_items or size % item_size:
            return None
        return self.read(bounds[0], size)

    def module(self) -> Module:
        """Lê o cabeçalho PE do executável. O primeiro módulo da lista é sempre ele."""
        handle, needed = C.c_uint64(), W.DWORD()
        if not _psapi.EnumProcessModulesEx(self._handle, C.byref(handle), C.sizeof(handle),
                                           C.byref(needed), _LIST_MODULES_ALL):
            raise GameError(f"Não foi possível localizar o executável (erro {C.get_last_error()}).")
        base = handle.value
        header = self.read(base, 0x1000)
        if header is None or header[:2] != b"MZ":
            raise GameError("Não foi possível ler o cabeçalho do executável.")
        pe = struct.unpack_from("<I", header, 0x3C)[0]
        section_count, timestamp = struct.unpack_from("<HI", header, pe + 6)
        optional_size = struct.unpack_from("<H", header, pe + 20)[0]
        image_size = struct.unpack_from("<I", header, pe + 24 + 56)[0]

        data = []
        for i in range(section_count):
            section = pe + 24 + optional_size + 40 * i
            size, rva = struct.unpack_from("<II", header, section + 8)
            if struct.unpack_from("<I", header, section + 36)[0] & _SECTION_WRITABLE:
                data.append((base + rva, size))
        return Module(base, timestamp, image_size, tuple(data))

    def heap_regions(self) -> Iterator[tuple[int, int]]:
        """Regiões privadas de leitura/escrita: onde ficam os objetos do jogo."""
        info = _RegionInfo()
        address = MIN_ADDRESS
        while address < MAX_ADDRESS:
            if not _k32.VirtualQueryEx(self._handle, address, C.byref(info), C.sizeof(info)):
                break
            if (info.state == MEM_COMMIT and info.type == MEM_PRIVATE
                    and info.protect == PAGE_READWRITE):
                yield info.base, info.size
            address = info.base + info.size
