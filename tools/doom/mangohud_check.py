"""Integridad de la fuente fijada y controles del contrato de telemetria."""
import json
import tempfile
from pathlib import Path

from tools.doom.native_c import compiler
from tools.platform.platform_contract import ROOT, require, run, sha256


def main():
    origin=ROOT/"third_party/mangohud"
    pin=json.loads((origin/"UPSTREAM.json").read_bytes())
    for name,digest in pin["files"].items():
        require(sha256((origin/name).read_bytes())==digest,"archivo MangoHud distinto: "+name)
    stage=Path(tempfile.mkdtemp(prefix="mango-contract-",dir=ROOT/"build/host"))
    exe=stage/"mangohud-check.exe"
    run(compiler(),"-Wall","-Wextra","-Werror","-O2",
        ROOT/"ring3/telemetry/mango_contract.c",ROOT/"ring3/telemetry/mango_overlay.c",
        ROOT/"tools/doom/mangohud_probe.c","-o",exe)
    run(exe)
    print("GREEN MangoHud: fuente fijada, FPS/p95/p99, ventana, recibos y recorte RGB.")


if __name__=="__main__":
    main()
