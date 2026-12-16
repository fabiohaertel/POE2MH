"""python -m offset_scan: encontra, valida e grava os offsets da versão do jogo em execução.

Rode com o personagem dentro de uma área. Depois reinicie o jogo e rode de novo:
só um caminho que sobrevive ao reinício é confirmado.
"""

import argparse
import sys
from pathlib import Path

import psutil

from poe2mh import known
from poe2mh.game_state import area_at, large_map_at
from poe2mh.known import Build, KnownOffsets
from poe2mh.memory import GameError, Memory, Module, find_game
from poe2mh.search import SearchResult, search
from poe2mh.ui import read_chain

from .paths import find_paths


def analyse(mem: Memory, module: Module, started: int, old: KnownOffsets,
            result: SearchResult) -> KnownOffsets:
    """Offsets novos, dado o que a busca completa encontrou."""
    located = result.located
    candidate = KnownOffsets(Build.of(module), located.layout, old.paths, False, started)

    def works(path) -> bool:
        found = area_at(mem, module, candidate, path)
        return (found is not None and found.area == located.area
                and large_map_at(mem, module, path) == result.large_map)

    surviving = [path for path in old.paths if works(path)] if old.build == candidate.build else []
    if surviving:
        restarted = old.seen_process not in (0, started)
        paths, confirmed = surviving, old.confirmed or restarted
    else:
        # A interface é um ancestral próximo do mapa grande, de onde `find_in_tree` o alcança.
        ancestors = [e.address for e in read_chain(mem, result.large_map)[1:3]]
        paths = [p for p in find_paths(mem, module, located.area, ancestors, old.paths) if works(p)]
        confirmed = False
    return KnownOffsets(candidate.build, located.layout, tuple(paths), confirmed, started)


def report(old: KnownOffsets, new: KnownOffsets) -> None:
    def show(name: str, before, after) -> None:
        print(f"  {name:<22}{after}" + ("" if before == after else f"   (antes: {before})"))

    print("\nOffsets:")
    for name in ("local_player", "awake_map", "sleeping_map", "terrain"):
        show(name, hex(getattr(old.layout, name)), hex(getattr(new.layout, name)))
    for i, path in enumerate(new.paths):
        text = f"módulo+{path.rva:#x}  área +{path.area:#x}  interface +{path.ui:#x}"
        print(f"  caminho {i + 1:<14}{text}" + ("" if path in old.paths else "   (novo)"))


def run(process: psutil.Process, file: Path, dry_run: bool) -> bool:
    old = known.load(file)
    started = int(process.create_time())
    with Memory(process.pid) as mem:
        module = mem.module()
        build = Build.of(module)
        print(f"Versão:    {build.timestamp:#x} / {build.image_size:#x}, "
              + ("a mesma do arquivo" if build == old.build else "diferente da do arquivo"))
        print("Procurando na memória do jogo (leva alguns segundos)...")
        result = search(mem, old.layout)
        located = result.located
        new = analyse(mem, module, started, old, result) if located and result.large_map else None

    checks = [
        ("Terreno e jogador", located is not None),
        ("Posição no chão", located is not None and located.on_walkable_cell),
        ("Mapa grande", bool(result.large_map)),
        ("Caminho fixo", new is not None and bool(new.paths)),
    ]
    print("\nConferência:")
    for name, ok in checks:
        print(f"  {name:<22}{'OK' if ok else 'FALHA'}")
    if not all(ok for _, ok in checks):
        print("\nNada foi gravado. Confira se o personagem está dentro de uma área, fora da tela de "
              "carregamento, e rode de novo.\nSe continuar falhando, o patch mudou os offsets de "
              "poe2mh/offsets.py, que este programa não redescobre.")
        return False

    report(old, new)
    if dry_run:
        print("\nNada foi gravado (--dry-run).")
        return True
    known.save(new, file)
    print(f"\nGravado em {file}")
    if new.confirmed:
        print("Confirmado: os offsets continuaram valendo depois de reiniciar o jogo.")
    else:
        print("Falta confirmar: reinicie o jogo, entre em uma área e rode este programa de novo.")
    return True


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(prog="offset_scan", description="Atualiza os offsets depois de um patch.")
    parser.add_argument("--dry-run", action="store_true", help="só mostra, sem gravar")
    parser.add_argument("--pid", type=int, help="PID do processo, se a detecção automática errar")
    args = parser.parse_args()
    try:
        process = psutil.Process(args.pid) if args.pid else find_game()
        print(f"Processo:  {process.name()} (PID {process.pid})")
        return 0 if run(process, known.FILE, args.dry_run) else 1
    except KeyboardInterrupt:
        print("Interrompido; nada foi gravado.")
        return 1
    except (GameError, psutil.Error) as error:
        print(f"Erro: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
