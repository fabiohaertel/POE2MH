"""Procura caminhos fixos, a partir dos dados do executável, até o estado de jogo."""

import struct
from collections.abc import Collection

import numpy as np

from poe2mh.known import StatePath
from poe2mh.memory import MAX_ADDRESS, MIN_ADDRESS, Memory, Module

_BLOCK = 1 << 20
_OBJECT_SPANS = (0x1000, 0x800, 0x400)  # o objeto pode terminar perto do fim da memória legível
MAX_PATHS = 5


def _static_pointers(mem: Memory, module: Module) -> dict[int, list[int]]:
    """Ponteiros guardados nos dados do módulo: destino -> onde estão (relativo ao módulo)."""
    found: dict[int, list[int]] = {}
    for start, size in module.data:
        for offset in range(0, size, _BLOCK):
            raw = mem.read(start + offset, min(_BLOCK, size - offset) & ~7)
            if raw is None:
                continue
            words = np.frombuffer(raw, dtype=np.uint64)
            plausible = (words >= MIN_ADDRESS) & (words <= MAX_ADDRESS) & (words & 7 == 0)
            for i in np.flatnonzero(plausible):
                target = int(words[i])
                if not module.contains(target):
                    found.setdefault(target, []).append(start + offset + int(i) * 8 - module.base)
    return found


def find_paths(mem: Memory, module: Module, area: int, ui: Collection[int],
               previous: Collection[StatePath] = ()) -> list[StatePath]:
    """Objetos apontados pelo módulo que guardam a área atual e a interface, o melhor primeiro.

    Guardar as duas coisas é o que separa o estado de jogo de um objeto que só
    aponta para a área no momento.
    """
    candidates = []
    for address, rvas in _static_pointers(mem, module).items():
        raw = next(filter(None, (mem.read(address, span) for span in _OBJECT_SPANS)), None)
        if raw is None:
            continue
        words = struct.unpack(f"<{len(raw) // 8}Q", raw)
        if area not in words:
            continue
        ui_index = next((i for i, word in enumerate(words) if word in ui), None)
        if ui_index is None:
            continue
        has_vtable = module.contains(words[0])
        for rva in rvas:
            candidates.append((has_vtable, StatePath(rva, words.index(area) * 8, ui_index * 8)))

    # Um patch costuma mover o rva e manter o interior do objeto.
    known_shapes = {(path.area, path.ui) for path in previous}
    candidates.sort(key=lambda c: ((c[1].area, c[1].ui) not in known_shapes, not c[0],
                                   c[1].area + c[1].ui, c[1].rva))
    return [path for _, path in candidates[:MAX_PATHS]]
