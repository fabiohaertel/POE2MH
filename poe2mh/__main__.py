"""python -m poe2mh: mostra o mapa completo sobre o mapa do jogo (Tab) ou sozinho (Shift+Tab)."""

import argparse
import sys

import psutil

from . import known
from .known import Build, KnownOffsets
from .memory import GameError, Memory, find_game
from .overlay import run


def print_version(process: psutil.Process, offsets: KnownOffsets) -> None:
    with Memory(process.pid) as mem:
        module = mem.module()
    if offsets.trusted_for(module):
        note = "offsets confirmados"
    elif offsets.build == Build.of(module):
        note = "offsets ainda não confirmados; veja python -m offset_scan"
    else:
        note = "desconhecida; se o mapa não aparecer, rode python -m offset_scan"
    print(f"Versão:    {module.timestamp:#x}, {note}")


def main() -> int:
    # Saída redirecionada no Windows usa cp1252 e quebraria com caminhos de outros alfabetos.
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(prog="poe2mh", description="Mapa completo do Path of Exile 2.")
    parser.add_argument("--pid", type=int, help="PID do processo, se a detecção automática errar")
    args = parser.parse_args()
    try:
        process = psutil.Process(args.pid) if args.pid else find_game()
        print(f"Processo:  {process.name()} (PID {process.pid})")
        offsets = known.load()
        print_version(process, offsets)
        print("O mapa aparece e some junto com o do jogo (Tab). Shift+Tab abre e fecha só o maphack. Ctrl+C encerra.")
        run(process, offsets)
    except KeyboardInterrupt:
        print("Encerrado.")
    except (GameError, psutil.Error) as error:
        print(f"Erro: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
