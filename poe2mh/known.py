"""Offsets que mudam a cada patch, guardados em offsets.json.

Quem grava o arquivo é o programa `offset_scan`; o maphack só o lê.
"""

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from .memory import GameError, Module
from .offsets import AreaLayout

FILE = Path(__file__).resolve().parent.parent / "offsets.json"


@dataclass(frozen=True)
class Build:
    """Identifica a versão do jogo pelo cabeçalho do executável."""

    timestamp: int
    image_size: int

    @classmethod
    def of(cls, module: Module) -> "Build":
        return cls(module.timestamp, module.image_size)


@dataclass(frozen=True)
class StatePath:
    """Caminho fixo: [módulo + rva] é o estado de jogo, que guarda a área e a interface."""

    rva: int
    area: int
    ui: int


@dataclass(frozen=True)
class KnownOffsets:
    build: Build
    layout: AreaLayout
    paths: tuple[StatePath, ...] = ()  # o melhor primeiro
    confirmed: bool = False            # os caminhos já sobreviveram a um reinício do jogo
    seen_process: int = 0              # hora de início do processo da última análise

    def trusted_for(self, module: Module) -> bool:
        return self.confirmed and bool(self.paths) and self.build == Build.of(module)


def load(path: Path = FILE) -> KnownOffsets:
    def numbers(item: dict) -> dict:
        return {key: int(value, 16) for key, value in item.items()}

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return KnownOffsets(
            build=Build(**numbers(data["build"])),
            layout=AreaLayout(**numbers(data["area_layout"])),
            paths=tuple(StatePath(**numbers(item)) for item in data["paths"]),
            confirmed=bool(data["confirmed"]),
            seen_process=int(data["seen_process"]),
        )
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise GameError(f"Não consegui ler {path} ({error}). Restaure uma versão válida do arquivo.") from error


def save(offsets: KnownOffsets, path: Path = FILE) -> None:
    def line(item) -> str:
        return json.dumps({key: hex(value) for key, value in asdict(item).items()})

    paths = ",\n".join(f"    {line(item)}" for item in offsets.paths)
    text = (
        "{\n"
        f'  "build": {line(offsets.build)},\n'
        f'  "confirmed": {json.dumps(offsets.confirmed)},\n'
        f'  "seen_process": {offsets.seen_process},\n'
        f'  "area_layout": {line(offsets.layout)},\n'
        f'  "paths": [\n{paths}\n  ]\n'
        "}\n"
    )
    # Troca em um só passo: uma interrupção não deixa o arquivo pela metade.
    temporary = path.with_suffix(".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)
