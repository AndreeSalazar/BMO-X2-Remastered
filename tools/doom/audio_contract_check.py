"""Prueba el anillo PCM y mezclador sin abrir ningun dispositivo."""
from pathlib import Path
import tempfile

from tools.doom.native_c import compiler
from tools.platform.platform_contract import ROOT, run


def main():
    # Los ejecutables del banco son efimeros; la cache Cargo se comparte
    # solo entre las pruebas de audio HOST, separada del invitado.
    with tempfile.TemporaryDirectory(prefix="audio-contract-",dir=ROOT/"build/host") as work:
        folder=Path(work)
        for frames in (48,96,144,192,240):
            exe=folder/f"audio-contract-{frames}.exe"
            run(compiler(),"-O2","-Wall","-Wextra","-Werror",f"-DBMO_AUDIO_FRAMES={frames}",
                ROOT/"ring3/audio/pcm.c",ROOT/"tools/doom/audio_contract_probe.c","-o",exe)
            run(exe)
        run("cargo","test","--offline","--locked","--manifest-path",ROOT/"ring3/Cargo.toml",
            "--target-dir",ROOT/"build/cache/cargo-audio-host","--config","build.incremental=false",
            "-p","bmo-ring3-audio","--features","doom-ffi")
    print("GREEN audio 1 a 5 ms: rango, mezcla, prestamos, silencio y limites del reloj Rust.")


if __name__=="__main__":
    main()
