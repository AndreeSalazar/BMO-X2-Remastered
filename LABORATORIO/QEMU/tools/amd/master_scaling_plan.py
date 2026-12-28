"""Prepara el reparto 5/10/11. No arranca QEMU ni mide el Ryzen."""
import argparse
import itertools
import json
from pathlib import Path

from tools.amd.amd_bench import host_check

WORDS = 256
BLOCKS = 110  # Multiplo comun: cada trabajador recibe la misma cantidad.
WIDTHS = (5, 10, 11)
DEFAULT_EVIDENCE = Path(__file__).resolve().parents[2] / "Reports/amd-mp.json"


def plan(host, bsp):
    host_check(host)
    cores = {}
    for row in host["rows"]:
        cores.setdefault(row["ebx"] & 255, []).append(row["extended"])
    if len(cores) != 6 or any(len(pair) != 2 for pair in cores.values()):
        raise ValueError("se requieren seis nucleos con dos hilos")
    pairs = [sorted(pair) for _, pair in sorted(cores.items())]
    master_pair = next((pair for pair in pairs if bsp in pair), None)
    if master_pair is None:
        raise ValueError("BSP fuera de la topologia")
    sibling = next(apic for apic in master_pair if apic != bsp)
    other_pairs = [pair for pair in pairs if pair != master_pair]
    primary = [pair[0] for pair in other_pairs]
    smt = [pair[1] for pair in other_pairs]
    cases = {}
    # El banco NASM numera los rangos por LAPIC entre los AP admitidos.
    allocations = (primary, primary + smt, primary + smt + [sibling])
    for width, active in zip(WIDTHS, allocations):
        workers = sorted(active)
        cases[str(width)] = [
            {"apic": apic, "rank": rank, "step": width, "blocks": BLOCKS // width,
             "checksum": sum(sum(range(b * WORDS, (b + 1) * WORDS))
                             for b in range(rank, BLOCKS, width))}
            for rank, apic in enumerate(workers)
        ]
    return {"state": "plan", "bsp": bsp, "bsp_sibling": sibling,
            "blocks": BLOCKS, "words_per_block": WORDS, "checksum": sum(range(BLOCKS * WORDS)),
            "orders": list(itertools.permutations(WIDTHS)), "cases": cases}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, default=DEFAULT_EVIDENCE,
                        help="JSON con el bloque host del informe amd-mp")
    parser.add_argument("--bsp", type=int, required=True, help="LAPIC del BSP observado")
    args = parser.parse_args()
    try:
        evidence = json.loads(args.evidence.read_bytes())
        print(json.dumps(plan(evidence["host"], args.bsp), indent=2))
    except (KeyError, TypeError, OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
