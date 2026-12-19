"""Prueba el anillo PCM y mezclador sin abrir ningun dispositivo."""
from pathlib import Path
import tempfile

from tools.doom.native_c import compiler
from tools.platform.platform_contract import ROOT, run


def main():
    folder=Path(tempfile.mkdtemp(prefix="audio-contract-",dir=ROOT/"build/host"))
    exe=folder/"audio-contract.exe"
    run(compiler(),"-O2","-Wall","-Wextra","-Werror",ROOT/"ring3/audio/pcm.c",
        ROOT/"tools/doom/audio_contract_probe.c","-o",exe)
    run(exe)
    print("GREEN audio: saturacion, paneo, remuestreo, cola llena, ticket y silencio contado.")


if __name__=="__main__":
    main()
