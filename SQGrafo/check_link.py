"""Probar ambos limites del enlace de usb13 sin arrancar las variantes."""
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import tempfile

from SQGrafo.budget import ROOT, PAGE, budgets
from tools.input.input_contract import assemble
from tools.platform.platform_contract import LLVM


def main():
    margin = budgets()["usb13"]
    host = ROOT/"build/host"
    host.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=host, prefix="budget-") as tmp:
        folder = Path(tmp)
        image, _, _ = assemble(folder, probe12=True, probe13=True)
        pin = json.loads((ROOT/"kernel/manifest.json").read_bytes())["usb13"]
        if hashlib.sha256(image).hexdigest() != pin["image_sha256"]:
            raise ValueError("ELF usb13 distinto del manifiesto")
        source, obj, elf = (folder/name for name in ("pad.asm", "pad.o", "trial.elf"))
        for section, index, label, free in ((".text", 0, "critico", margin["critical_free"]),
                                            (".aux", 5, "auxiliar", margin["aux_free"])):
            for count in (free, free+1):
                # Relleno solo para el enlace. Nunca ejecutar ni guardar como candidato.
                source.write_text(f"section {section} progbits alloc exec nowrite align=1\n"
                                  f"times {count} db 0xcc\n", encoding="ascii")
                subprocess.run(["nasm", "-f", "elf64", source, "-o", obj], check=True)
                result = subprocess.run([LLVM/"ld.lld.exe", "-T", "kernel/input/boot.ld",
                    "-z", "max-page-size=4096", "--build-id=none", folder/"kernel.o",
                    obj, "--strip-all", "-o", elf], capture_output=True, text=True)
                if count == free:
                    result.check_returncode()
                    # p_filesz y p_memsz de la carga RX ensayada.
                    if struct.unpack_from("<QQ", elf.read_bytes(), 64+56*index+32) != (PAGE, PAGE):
                        raise ValueError("La carga no alcanzo el limite")
                elif result.returncode == 0 or "error: "+label not in result.stderr:
                    raise ValueError(f"Falta rechazo de {section}: {result.stderr}")
                print("usb13", section, f"+{count} B", "rechazado" if result.returncode else "enlazado")


if __name__ == "__main__":
    main()
