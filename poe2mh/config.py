"""Preferências do usuário, no config.toml. O arquivo é editado à mão; o maphack só o lê."""

import tomllib
from dataclasses import dataclass
from pathlib import Path

from .render import OUTLINE_OPACITY

FILE = Path(__file__).resolve().parent.parent / "config.toml"


@dataclass(frozen=True)
class Config:
    opacity: float = OUTLINE_OPACITY  # dos traçados, de 0 a 1


def load(path: Path = FILE) -> Config:
    """Um arquivo com erro não impede o mapa de abrir: avisa e usa o padrão."""
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8-sig"))  # o Bloco de Notas pode gravar BOM
    except FileNotFoundError:
        return Config()
    except (OSError, ValueError) as error:
        print(f"Não consegui ler {path.name} ({error}). Usando a configuração padrão.")
        return Config()
    percent = data.get("opacidade", OUTLINE_OPACITY * 100)
    if type(percent) not in (int, float) or not 0 <= percent <= 100:
        print(f"{path.name}: opacidade deve ser um número de 0 a 100. Usando {OUTLINE_OPACITY * 100:.0f}.")
        return Config()
    return Config(percent / 100)
