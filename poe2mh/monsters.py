"""Monstros raros e únicos perto do jogador, para marcar no mapa.

O jogo só tem carregados os monstros perto do jogador, na lista de entidades ativas, que é pequena.
A adormecida é grande e tem posições desatualizadas: não é usada.

Desempenho: o que cada entidade é, e onde estão os componentes, é lido uma vez só e fica em cache.
A cada chamada, só se percorre a lista e se leem raridade e vida de cada monstro, alguns bytes.
A posição fica para o desenho, a cada quadro.
"""

from dataclasses import dataclass

from . import offsets as O
from .entities import owned_by, read_entity, walk_map
from .memory import Memory
from .player import Located

# Modificadores do raro são entidades invisíveis em cima dele, com raridade normal.
_IGNORED = ("/MonsterMods/", "/Daemon/")
_ALLY = 1
_RETRY = object()  # leitura no meio de uma alteração do jogo: não vai para o cache


@dataclass(frozen=True)
class Monster:
    entity: int
    render: int  # componente com a posição
    magic: int   # ObjectMagicProperties, com a raridade
    life: int    # 0 se não tiver
    positioned: int
    rarity: int = 0


class MonsterFinder:
    def __init__(self):
        # entidade -> (tipo, monstro ou None). O tipo muda se o jogo reaproveitar o endereço.
        self._cache: dict[int, tuple[int, Monster | None]] = {}

    def find(self, mem: Memory, located: Located) -> tuple[Monster, ...]:
        """Os raros e únicos vivos; os únicos por último, para ficarem por cima no desenho."""
        found, seen = [], set()
        for address in walk_map(mem, located.area + located.layout.awake_map):
            seen.add(address)
            kind = mem.pointer(address + O.ENTITY_DETAILS)
            cached = self._cache.get(address)
            if cached is None or cached[0] != kind:
                monster = _classify(mem, address) if kind else _RETRY
                if monster is _RETRY:
                    continue
                cached = self._cache[address] = kind, monster
            if cached[1] and (monster := _check(mem, cached[1])):
                found.append(monster)
        if len(self._cache) > 2 * len(seen) + 64:  # esquece as entidades que saíram da lista
            self._cache = {key: value for key, value in self._cache.items() if key in seen}
        return tuple(sorted(found, key=lambda monster: monster.rarity))


def _classify(mem: Memory, address: int):
    """O monstro, None se não for um, ou _RETRY."""
    entity = read_entity(mem, address)
    if entity is None or not entity.components:
        return _RETRY
    if (not entity.path.startswith("Metadata/Monsters/")
            or any(part in entity.path for part in _IGNORED) or "Monster" not in entity.components):
        return None
    get = entity.components.get
    render, magic, life, positioned = get("Render", 0), get("ObjectMagicProperties", 0), get("Life", 0), get("Positioned", 0)
    if not all(owned_by(mem, component, address) for component in (render, magic, positioned)):
        return None
    return Monster(address, render, magic, life if owned_by(mem, life, address) else 0, positioned)


def _check(mem: Memory, monster: Monster) -> Monster | None:
    """O monstro com a raridade, se for raro ou único, vivo e inimigo."""
    rarity = mem.unpack(monster.magic + O.MAGIC_RARITY, "<i")
    if rarity is None or rarity[0] not in (O.RARE, O.UNIQUE) or not owned_by(mem, monster.render, monster.entity):
        return None
    reaction = mem.read(monster.positioned + O.POSITIONED_REACTION, 1)
    if reaction is None or reaction[0] & 0x7F == _ALLY:
        return None
    if monster.life and (life := mem.unpack(monster.life + O.LIFE_MAX, "<ii")) and life[0] > 0 and life[1] <= 0:
        return None
    return Monster(monster.entity, monster.render, monster.magic, monster.life, monster.positioned, rarity[0])
