"""Captura USB Q35; reproduce palabras en el contrato Rust de escritura (host)."""
import json
import re
import struct
import subprocess
import tempfile
import time
from pathlib import Path

from tools.input.input_bench import boot
from tools.input.input_contract import analyze, assemble, dependencies
from tools.platform.platform_contract import H, PAGE, ROOT, require, sha256

EXPECTED = "\u00a1Hola, Per\u00fa! \u00f1 \u00d1 @ \u00fc\n"
KEYS = (
    "+shift", "equal", "h", "-shift", "o", "l", "a", "comma", "spc",
    "+shift", "p", "-shift", "e", "r", "bracket_left", "u",
    "+shift", "1", "-shift", "spc", "semicolon", "spc",
    "+shift", "semicolon", "-shift", "spc", "+alt_r", "q", "-alt_r", "spc",
    "+shift", "bracket_left", "-shift", "u", "x", "backspace", "ret",
)


def capture(m, case, labels):
    def regs():
        return m.command("human-monitor-command", **{"command-line": "info registers"})

    base = int(re.search(r"CR3=([a-fA-F0-9]+)", regs())[1], 16) - 5 * PAGE
    require(0 < base and base + 23 * PAGE <= 128 * 1024 * 1024 and base % PAGE == 0,
            "base del lector")

    def wait_word(count):
        until = time.monotonic() + 6
        while time.monotonic() < until:
            if f'RIP={H + labels["device_resume"]:016x}' in regs():
                m.command("pmemsave", val=base+20*PAGE, size=PAGE, filename="keys.bin")
                raw = (case/"keys.bin").read_bytes()
                n, = struct.unpack_from("<Q", raw)
                require(n <= count < 128, "indice del diario de entrada")
                if n == count:
                    return struct.unpack_from("<Q", raw, 256+(n-1)*8)[0]
            time.sleep(.01)
        raise ValueError(f"tecla USB no recibida: {count}")

    wait_word(3)
    words = []
    for qcode in KEYS:
        if qcode[0] in "+-":
            edges, qcode = (qcode[0] == "+",), qcode[1:]
        else:
            edges = (True, False)
        for down in edges:
            m.command("input-send-event", events=[dict(
                type="key", data=dict(key=dict(type="qcode", data=qcode), down=down))])
            word = wait_word(4+len(words))
            require(word & ~0x1ff == 0x10000 and bool(word & 0x100) == down, qcode)
            words.append(word)
    count = 3+len(words)
    require(m.memory(H+labels["sent"]) == m.memory(H+labels["received"]) == count,
            "cuenta USB/IPC")
    return words


def main():
    folder = Path(tempfile.mkdtemp(prefix="typing-", dir=ROOT/"build/host"))
    print(folder, flush=True)
    stage = folder/"link"
    stage.mkdir()
    image, clients, labels = assemble(stage)
    pin, sites = analyze(image, clients, labels, dependencies(stage))
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    require(pin == manifest["input_pair"] and sites == (ROOT/pin["sites"]).read_bytes(),
            "perfil USB distinto")
    words = boot(folder/"typing", image, lambda m, c, _: capture(m, c, labels))
    receipt = "".join(f"{word:x}\n" for word in words).encode("ascii")
    text = subprocess.check_output(["cargo", "run", "--locked", "--offline", "--quiet",
        "--manifest-path", "ring3/Cargo.toml", "-p", "bmo-ring3-text", "--example", "replay"],
        input=receipt, cwd=ROOT).decode("utf-8")
    require(text == EXPECTED, f"texto obtenido: {ascii(text)}")
    (folder/"report.json").write_text(json.dumps(dict(
        usb_capture="qemu", text_consumer="host-replay", same_usb_boot=True,
        elf_sha256=sha256(image), words=len(words), text=text), indent=2)+"\n", "ascii")
    print("GREEN",len(words),"flancos USB desde Q35; escritura UTF-8 verificada en host.")


if __name__ == "__main__":
    main()
