"""Casos de foco, cola y raton en el adaptador de Doom."""
import tempfile
from pathlib import Path

from tools.doom.native_c import compiler
from tools.platform.platform_contract import ROOT, run


def main():
    stage=Path(tempfile.mkdtemp(prefix="doom-input-",dir=ROOT/"build/host"))
    exe=stage/"input.exe"
    run(compiler(),"-Wall","-Wextra","-Werror","-O2",
        ROOT/"tools/doom/doom_input.c",ROOT/"tools/doom/doom_input_probe.c","-o",exe)
    run(exe)
    print("GREEN host: foco, aliases, saturacion, botones y cola.")


if __name__=="__main__":
    main()
