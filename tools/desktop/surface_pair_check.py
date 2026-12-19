"""Prueba transiciones, recibos obsoletos y recorte del segundo panel."""
import tempfile
from pathlib import Path

from tools.doom.native_c import compiler
from tools.platform.platform_contract import ROOT, run


def main():
    stage=Path(tempfile.mkdtemp(prefix="surface-pair-",dir=ROOT/"build/host"))
    exe=stage/"surface-pair.exe"
    run(compiler(),"-Wall","-Wextra","-Werror","-O2",
        ROOT/"ring3/desktop/surface/surface_pair.c",ROOT/"tools/desktop/surface_pair_probe.c","-o",exe)
    run(exe)
    print("GREEN superficies: recibo libera, cancelacion conserva, generacion caduca y recorte.")


if __name__=="__main__":
    main()
