"""Linha de comando.

python -m poe2mh       mostra o mapa completo sobre o mapa do jogo (Tab)
python -m poe2mh png   salva o mapa da área atual em PNG
"""

import argparse
import sys
from datetime import datetime
from pathlib import Path

import psutil

from . import known
from . import offsets as O
from .game_state import current_area
from .known import Build, KnownOffsets
from .memory import GameError, Memory, find_game
from .render import render_map, save_png
from .terrain import read_grid
from .tracker import NEEDS_SCAN

DEFAULT_OUT = Path(__file__).resolve().parent.parent / "output"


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


def snapshot(process: psutil.Process, out: Path, offsets: KnownOffsets) -> Path:
    with Memory(process.pid) as mem:
        found = current_area(mem, mem.module(), offsets)
        if found is None:
            raise GameError(" ".join(NEEDS_SCAN))
        grid = read_grid(mem, found.terrain)
        if grid is None:
            raise GameError("A área mudou durante a leitura. Tente de novo.")

    layout = found.layout
    print(f"Offsets:   jogador 0x{layout.local_player:X}, ativas 0x{layout.awake_map:X}, "
          f"inativas 0x{layout.sleeping_map:X}, terreno 0x{layout.terrain:X}")
    x, y, _ = found.position
    cell = (x / O.WORLD_PER_CELL, y / O.WORLD_PER_CELL)
    print(f"Área:      {found.terrain.width} x {found.terrain.height} células")
    print(f"Jogador:   {found.player_path}, célula ({cell[0]:.0f}, {cell[1]:.0f})")
    if not found.on_walkable_cell:
        print("           ATENÇÃO: posição fora do chão caminhável; confira RENDER_POSITION.")

    path = out / f"map_{datetime.now():%Y%m%d_%H%M%S}.png"
    save_png(render_map(grid, cell), path)
    print(f"Mapa:      {path}")
    return path


def main() -> int:
    # Saída redirecionada no Windows usa cp1252 e quebraria com caminhos de outros alfabetos.
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(prog="poe2mh", description="Mapa completo do Path of Exile 2.")
    parser.add_argument("command", nargs="?", choices=("overlay", "png"), default="overlay",
                        help="overlay: desenha sobre o mapa do jogo (padrão); png: salva em arquivo")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="pasta do PNG (padrão: output/)")
    parser.add_argument("--pid", type=int, help="PID do processo, se a detecção automática errar")
    args = parser.parse_args()
    try:
        process = psutil.Process(args.pid) if args.pid else find_game()
        print(f"Processo:  {process.name()} (PID {process.pid})")
        offsets = known.load()
        print_version(process, offsets)
        if args.command == "png":
            snapshot(process, args.out, offsets)
        else:
            from .overlay import run  # só aqui, para o comando png não depender do pyMeow
            print("O mapa aparece e some junto com o do jogo (Tab). Ctrl+C encerra.")
            run(process, offsets)
    except KeyboardInterrupt:
        print("Encerrado.")
    except (GameError, psutil.Error) as error:
        print(f"Erro: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
