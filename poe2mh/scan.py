"""Varredura da memória do jogo, em paralelo, por padrões testados com numpy."""

import queue
import threading
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from typing import NamedTuple

import numpy as np

from .memory import Memory

_BLOCK = 4 << 20
_THREADS = 4  # mais que isso não acelera: o limite passa a ser a memória


class Pattern(NamedTuple):
    # Recebe as palavras de 8 bytes de um bloco e o endereço dele; devolve os índices que servem.
    matcher: Callable[[np.ndarray, int], np.ndarray]
    span: int  # tamanho da estrutura procurada, em bytes


def scan_heap(mem: Memory, patterns: Sequence[Pattern]) -> Iterator[list[tuple[Pattern, int]]]:
    """Lê cada bloco uma vez e entrega os achados dele: (padrão, endereço).

    Entrega conforme lê, e uma lista vazia se não houver nada no bloco. Quem
    chama pode parar no meio; o resto da varredura é cancelado.
    """
    # Blocos vizinhos se sobrepõem para não perder uma estrutura na divisa.
    overlap = max(pattern.span for pattern in patterns)
    results = queue.SimpleQueue()  # listas de achados; no fim, o total de blocos; ou uma exceção
    cancelled = threading.Event()
    local = threading.local()

    def scan(address: int, size: int) -> None:
        if cancelled.is_set():
            return
        try:
            if not hasattr(local, "buffer"):
                local.buffer = np.empty(_BLOCK // 8, dtype=np.int64)
            hits = []
            if mem.read_into(address, local.buffer.ctypes.data, size):
                words = local.buffer[:size // 8]
                hits = [(pattern, address + int(i) * 8)
                        for pattern in patterns for i in pattern.matcher(words, address)]
            results.put(hits)
        except Exception as error:
            results.put(error)

    def submit_blocks() -> None:
        # Em paralelo com a leitura: o Windows leva segundos para descrever certas regiões.
        try:
            count = 0
            for base, size in mem.heap_regions():
                for offset in range(0, size - overlap + 1, _BLOCK - overlap):
                    if cancelled.is_set():
                        return
                    pool.submit(scan, base + offset, min(_BLOCK, size - offset))
                    count += 1
            results.put(count)
        except Exception as error:
            results.put(error)

    pool = ThreadPoolExecutor(_THREADS + 1)
    pool.submit(submit_blocks)
    try:
        done, total = 0, None
        while total is None or done < total:
            item = results.get()
            if isinstance(item, Exception):
                raise item
            if isinstance(item, int):
                total = item
                continue
            done += 1
            yield item
    finally:
        cancelled.set()
        pool.shutdown(wait=False, cancel_futures=True)
