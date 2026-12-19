"""Leitura de entidades: caminho, componentes e o std::map que as guarda."""

import struct
from collections import deque
from collections.abc import Iterator
from dataclasses import dataclass, field

from . import offsets as O
from .memory import Memory, looks_like_pointer

MAX_ENTITIES = 200_000


@dataclass
class Entity:
    address: int
    path: str
    components: dict[str, int] = field(default_factory=dict)


def read_wstring(mem: Memory, address: int) -> str:
    """std::wstring: até 7 caracteres ficam dentro da própria estrutura."""
    raw = mem.read(address, 0x20)
    if raw is None:
        return ""
    length, capacity = struct.unpack_from("<QQ", raw, 0x10)
    if not 0 < length <= 512 or not length <= capacity <= 4096:
        return ""
    if capacity < 8:
        text = raw[:length * 2]
    else:
        text = mem.read(struct.unpack_from("<Q", raw)[0], length * 2)
    return text.decode("utf-16-le", "replace") if text else ""


def read_text(mem: Memory, address: int) -> str:
    """Texto UTF-16 terminado em zero, como nas tabelas de dados do jogo."""
    # Perto do fim de uma região, ler o tamanho todo falharia.
    raw = next(filter(None, (mem.read(address, size) for size in (256, 64, 16))), b"")
    return raw.decode("utf-16-le", "replace").split("\0", 1)[0]


def _read_name(mem: Memory, address: int) -> str:
    raw = mem.read(address, 64)
    name = raw.split(b"\0", 1)[0] if raw else b""
    return name.decode("ascii") if name.isascii() else ""


def read_entity(mem: Memory, address: int) -> Entity | None:
    details = mem.pointer(address + O.ENTITY_DETAILS)
    if not details:
        return None
    path = read_wstring(mem, details + O.DETAILS_PATH)
    if not path.startswith("Metadata/"):
        return None

    entity = Entity(address, path)
    components = mem.vector(address + O.ENTITY_COMPONENTS, 8, 128)
    lookup = mem.pointer(details + O.DETAILS_LOOKUP)
    entries = mem.vector(lookup + O.LOOKUP_ENTRIES, 16, 512) if lookup else None
    if components is None or entries is None:
        return entity

    for name_address, index in struct.iter_unpack("<Qi4x", entries):
        if 0 <= index < len(components) // 8 and (name := _read_name(mem, name_address)):
            entity.components[name] = struct.unpack_from("<Q", components, index * 8)[0]
    return entity


def owned_by(mem: Memory, component: int, entity: int) -> bool:
    """O componente aponta de volta para o dono; confirma que a leitura está certa."""
    return looks_like_pointer(component) and mem.pointer(component + O.COMPONENT_OWNER) == entity


def walk_map(mem: Memory, address: int) -> Iterator[int]:
    """Endereços das entidades de um std::map."""
    return (entity for _, entity in walk_ids(mem, address))


def walk_ids(mem: Memory, address: int) -> Iterator[tuple[int, int]]:
    """(id, endereço) das entidades de um std::map. O id não se repete na mesma área.

    Nó: +0x00 esquerda, +0x08 pai, +0x10 direita, +0x18 cor, +0x19 sentinela,
    +0x20 id, +0x28 entidade. O jogo altera a árvore durante a leitura, então
    nós inconsistentes são ignorados em vez de abortar.
    """
    header = mem.unpack(address, "<Qi")
    if header is None or not looks_like_pointer(header[0]) or not 0 < header[1] <= MAX_ENTITIES:
        return
    head = mem.read(header[0], 0x30)
    if head is None or head[0x19] != 1:
        return

    queue = deque([struct.unpack_from("<Q", head, 0x08)[0]])
    seen = {header[0]}
    while queue and len(seen) <= 2 * header[1] + 2:
        at = queue.popleft()
        if at in seen or not looks_like_pointer(at):
            continue
        seen.add(at)
        node = mem.read(at, 0x30)
        if node is None or node[0x19] != 0 or node[0x18] > 1:
            continue
        left, _, right = struct.unpack_from("<QQQ", node)
        queue.extend((left, right))
        entity_id, entity = struct.unpack_from("<I4xQ", node, 0x20)
        if looks_like_pointer(entity):
            yield entity_id, entity
