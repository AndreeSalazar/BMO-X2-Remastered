"""Construye y comprueba el despertar UEFI experimental en QEMU."""

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from verify import ROOT, elf_payload, read_json, sha256

MARKER = bytes.fromhex("24e8ce")


def run(*args):
    return subprocess.check_output(args, cwd=ROOT, text=True).strip()


def digest(path):
    return sha256(path.read_bytes())


class Monitor:
    def __init__(self, stream):
        self.stream = stream
        if "QMP" not in json.loads(self.stream.readline()):
            raise ValueError("QEMU no inicio QMP")
        self.command("qmp_capabilities")

    def command(self, name, **arguments):
        request = json.dumps({"execute": name, "arguments": arguments})
        self.stream.write(request.encode("ascii") + b"\n")
        self.stream.flush()
        while True:
            reply = json.loads(self.stream.readline())
            if "error" in reply:
                raise ValueError(str(reply["error"]))
            if "return" in reply:
                return reply["return"]

    def memory(self, address, width="g"):
        result = self.command(
            "human-monitor-command", **{"command-line": f"x /1{width}x {address:#x}"}
        )
        return int(re.search(r":\s+0x([0-9a-fA-F]+)", result)[1], 16)


def pixel_count(path):
    magic, dimensions, maximum, pixels = path.read_bytes().split(b"\n", 3)
    width, height = map(int, dimensions.split())
    if (magic, maximum) != (b"P6", b"255") or len(pixels) != width * height * 3:
        raise ValueError("captura PPM invalida")
    if width < 64 or height < 40:
        return 0
    return sum(
        pixels[(row * width + col) * 3:(row * width + col) * 3 + 3] == MARKER
        for row in range(16, 40)
        for col in range(16, 64)
    )


def boot(case, qemu, code, vars_template, efi, config, image, layout, expected, usb_input=False):
    cpu = layout["early_cpu"]
    trap_name = {"KU": "ud", "KG": "gp", "KP": "pf"}.get(expected)
    trap = cpu["traps"][trap_name] if trap_name else None
    error_bytes = 8 if trap and trap["error"] is not None else 0
    boot_dir = case / "esp/EFI/BOOT"
    boot_dir.mkdir(parents=True)
    shutil.copyfile(efi, boot_dir / "BOOTX64.EFI")
    shutil.copyfile(config, case / "esp/limine.conf")
    shutil.copyfile(vars_template, case / "vars.fd")
    (case / "esp/entry.elf").write_bytes(image)
    shutil.copyfile(code, case / "code.fd")
    debug = case / "debug.log"
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        address = probe.getsockname()
    args = [
        qemu, "-machine", "q35,accel=tcg", "-cpu", "qemu64", "-m", "128M",
        "-smp", "1", "-nodefaults", "-device", "VGA", "-display", "none",
        "-no-reboot", "-no-shutdown",
        "-qmp", f"tcp:{address[0]}:{address[1]},server=on,wait=off",
        "-debugcon", "file:debug.log",
        "-drive", "if=pflash,format=raw,readonly=on,file=code.fd",
        "-drive", "if=pflash,format=raw,file=vars.fd",
        "-drive", "if=none,id=esp,format=raw,file=fat:rw:esp",
        "-device", "ide-hd,drive=esp,bootindex=1",
    ]
    if usb_input:
        args += [
            "-device", "qemu-xhci,id=input_xhci",
            "-device", "usb-kbd,bus=input_xhci.0,id=input_keyboard",
            "-device", "usb-mouse,bus=input_xhci.0,id=input_mouse",
        ]
    with (case / "qemu.log").open("w") as log:
        with subprocess.Popen(
            args, cwd=case, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
        ) as process:
            try:
                deadline = time.monotonic() + 5
                while True:
                    try:
                        connection = socket.create_connection(address, timeout=5)
                        break
                    except ConnectionRefusedError:
                        if process.poll() is not None or time.monotonic() > deadline:
                            raise ValueError(f"QEMU no abrio QMP: {case}") from None
                        time.sleep(0.1)
                with connection, connection.makefile("rwb") as stream:
                    monitor = Monitor(stream)
                    deadline = time.monotonic() + 30
                    while not debug.exists() or not debug.stat().st_size:
                        if process.poll() is not None or time.monotonic() >= deadline:
                            raise ValueError(f"QEMU no alcanzo la entrada: {case}")
                        time.sleep(0.1)
                    deadline = time.monotonic() + 5
                    while True:
                        registers = monitor.command(
                            "human-monitor-command", **{"command-line": "info registers"}
                        )
                        if "HLT=1" in registers:
                            break
                        if time.monotonic() >= deadline:
                            raise ValueError(f"QEMU no alcanzo HLT: {case}")
                        time.sleep(0.05)
                    monitor.command("stop")
                    if usb_input:
                        usb_devices = monitor.command(
                            "human-monitor-command", **{"command-line": "info usb"}
                        ).strip().splitlines()
                    monitor.command("screendump", filename="screen.ppm")
                    monitor.command("screendump", filename="screen.png", format="png")
                    rsp = int(re.search(r"RSP=([0-9a-fA-F]+)", registers)[1], 16)
                    saved_rip = monitor.memory(rsp + error_bytes)
                    journal_rip = monitor.memory(cpu["journal"])
                    journal_error = monitor.memory(cpu["journal"] + 8)
                    journal_address = monitor.memory(cpu["journal"] + 16)
                    vector = monitor.memory(cpu["journal"] + 24, "b")
                    if trap:
                        frame_error = monitor.memory(rsp) if error_bytes else None
                        frame_cs = monitor.memory(rsp + error_bytes + 8)
                        frame_rsp = monitor.memory(rsp + error_bytes + 24)
                        tss_access = monitor.memory(cpu["tss_busy_field"], "b")
                marker = debug.read_text(encoding="ascii")
                (case / "registers.txt").write_text(registers, encoding="ascii")
                rip = int(re.search(r"RIP=([0-9a-fA-F]+)", registers)[1], 16)
            finally:
                if process.poll() is None:
                    process.terminate()
    pixels = pixel_count(case / "screen.ppm")
    entry = layout["entry"]
    code_end = entry + layout["code_bytes"]
    frame_bytes = 40 + error_bytes if trap else 8
    stack_bottom, stack_top = (
        (layout["ist_bottom"], layout["ist_top"]) if trap_name == "pf"
        else (layout["stack_bottom"], layout["stack_top"])
    )
    flags = int(re.search(r"RFL=([0-9a-fA-F]+)", registers)[1], 16)
    if (
        marker != expected or "CPL=0" not in registers or "HLT=1" not in registers
        or flags & 0x200
        or not entry <= rip < code_end or rsp != stack_top - frame_bytes
        or not stack_bottom <= rsp < stack_top
        or not entry <= saved_rip < code_end
        or pixels != (48 * 24 if trap else 0)
    ):
        raise ValueError(f"estado de arranque inesperado: {case}")
    result = {
        "image_sha256": sha256(image), "debug_marker": marker, "marker_pixels": pixels,
        "screenshot_sha256": digest(case / "screen.png"),
        "cpl": 0, "hlt": True, "if": False, "rip": hex(rip), "rsp": hex(rsp),
    }
    if usb_input:
        if not all(any(f"ID: {name}" in device for device in usb_devices)
                   for name in ("input_keyboard", "input_mouse")):
            raise ValueError(f"faltan teclado o mouse USB en QEMU: {usb_devices}")
        result["qemu_usb_devices"] = usb_devices
    live_tables = {
        label: [
            int(value, 16)
            for value in re.search(rf"{label}T=\s+([0-9a-fA-F]+)\s+([0-9a-fA-F]+)", registers).groups()
        ]
        for label in ("GD", "ID")
    }
    own_tables = {"GD": cpu["gdtr"], "ID": cpu["idtr"]}
    if trap:
        tr_line = next(line for line in registers.splitlines() if line.startswith("TR "))
        tr = [int(value, 16) for value in tr_line.replace("=", " ").split()[1:4]]
        cr2 = int(re.search(r"CR2=([0-9a-fA-F]+)", registers)[1], 16)
        if (
            live_tables != own_tables
            or tr != cpu["tr"] or tss_access != 0x8b
            or not trap["handler"] <= rip < code_end
            or vector != trap["vector"] or saved_rip != trap["rip"] or journal_rip != saved_rip
            or frame_error != trap["error"] or journal_error != (frame_error or 0)
            or journal_address != trap.get("address", 0)
            or (trap_name == "pf" and cr2 != journal_address)
            or frame_rsp != layout["stack_top"] or frame_cs != 0x28 or "CS =0008" not in registers
        ):
            raise ValueError(f"tablas o marco de excepcion no coinciden: {case}")
        result["exception"] = {
            "vector": vector, "fault_rip": hex(journal_rip), "frame_rip": hex(saved_rip),
            "frame_rsp": hex(frame_rsp), "frame_cs": hex(frame_cs), "handler_cs": "0x8",
            "frame_error": None if frame_error is None else hex(frame_error),
            "journal_error": hex(journal_error), "frame_bytes": frame_bytes,
            "gdtr": live_tables["GD"], "idtr": live_tables["ID"], "tr": tr,
            "tss_access": hex(tss_access), "stack": "ist1" if trap_name == "pf" else "bsp",
        }
        if trap_name == "pf":
            result["exception"]["cr2"] = hex(cr2)
            result["exception"]["journal_address"] = hex(journal_address)
    else:
        if journal_rip or journal_error or journal_address or vector or any(
            live_tables[label] == own_tables[label] for label in own_tables
        ):
            raise ValueError(f"la ruta temprana activo tablas o escribio el diario: {case}")
        result["stack_return_address"] = hex(saved_rip)
        result["installed_early_tables"] = False
        result["journal_empty"] = True
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    programs = Path(os.environ.get("ProgramFiles", "C:/Program Files"))
    parser.add_argument("--nasm", default=shutil.which("nasm") or programs / "NASM/nasm.exe")
    parser.add_argument("--linker", default=programs / "LLVM/bin/ld.lld.exe", type=Path)
    parser.add_argument("--qemu", default=programs / "qemu/qemu-system-x86_64.exe", type=Path)
    parser.add_argument("--efi", type=Path, required=True)
    parser.add_argument("--usb-input", action="store_true", help="conecta teclado y mouse al xHCI emulado")
    args = parser.parse_args()
    efi = args.efi.resolve()
    qemu = args.qemu.resolve()
    firmware = qemu.parent / "share/edk2-x86_64-code.fd"
    variables = qemu.parent / "share/edk2-i386-vars.fd"
    manifest = read_json(ROOT / "kernel/manifest.json")
    module = next(item for item in manifest["modules"] if item["id"] == "entry")
    limine = manifest["bootloader"]
    if digest(efi) != limine["efi_sha256"]:
        raise ValueError("BOOTX64.EFI distinto del manifiesto")
    nasm_version = run(args.nasm, "-v")
    if nasm_version.split()[:3] != ["NASM", "version", "3.02"]:
        raise ValueError(f"se requiere NASM 3.02: {nasm_version}")

    scratch = ROOT / "build/host"
    scratch.mkdir(parents=True, exist_ok=True)
    path = Path(tempfile.mkdtemp(prefix="uefi-", dir=scratch))
    print(f"Artefactos en {path}", flush=True)
    for name in ("entry", "repeat"):
        obj = path / f"{name}.o"
        run(args.nasm, "-Wall", "-Werror", "-w-reloc-rel-dword", "-I", "kernel/",
            "-MD", path / f"{name}.d", "-MT", name, "-f", "elf64", "-o", obj, module["source"])
        run(args.linker, "-T", module["linker_script"], "-z", "max-page-size=4096",
            "--build-id=none", "--strip-all", "-o", path / f"{name}.elf", obj)
    run(sys.executable, "-B", "tools/verify.py", "--profile", "elf64", "--run-dir", path)
    image = (path / "entry.elf").read_bytes()
    if image != (path / "repeat.elf").read_bytes():
        raise ValueError("dos enlaces de entrada produjeron ELF distintos")
    code, layout = elf_payload(image, module)
    layout["code_bytes"] = len(code)
    config = ROOT / "kernel/boot/limine.conf"
    positive = boot(
        path / "normal", qemu, firmware, variables, efi, config, image, layout, "KU", args.usb_input
    )
    # Las variantes conservan el codigo y cambian solo el selector de sonda.
    probe_offset = layout["data_file_offset"] + layout["early_cpu"]["probe_data_offset"]
    traps = {}
    for probe, name, marker in ((1, "general_protection", "KG"), (2, "page_fault", "KP")):
        probe_image = image[:probe_offset] + bytes([probe]) + image[probe_offset + 1:]
        probe_code, probe_layout = elf_payload(probe_image, module, probe=probe)
        probe_layout["code_bytes"] = len(probe_code)
        if probe_code != code or probe_layout != layout:
            raise ValueError(f"la sonda {name} cambio el codigo o el layout")
        traps[name] = boot(path / name, qemu, firmware, variables, efi, config, probe_image, layout, marker)

    # Cambiar solo el ID de la solicitud. Limine deja la respuesta en cero.
    offset = layout["data_file_offset"] + 72
    if image[offset:offset + 8] != (0x9d5827dcd881dd75).to_bytes(8, "little"):
        raise ValueError("ID de framebuffer inesperado")
    negative_image = image[:offset] + b"\0" + image[offset + 1:]
    negative = boot(
        path / "sin-framebuffer", qemu, firmware, variables, efi, config, negative_image, layout, "F"
    )
    report = {
        "schema": 1, "state": "qemu", "nasm": nasm_version,
        "linker": run(args.linker, "--version"), "qemu": run(qemu, "--version").splitlines()[0],
        "machine": "q35,accel=tcg", "cpu": "qemu64", "ram_mib": 128,
        "limine": limine, "config_sha256": digest(config),
        "firmware_sha256": digest(firmware), "vars_template_sha256": digest(variables),
        "reproducible_elf": True, "byte_verification": read_json(path / "entry.json"),
        "normal": positive, **traps, "missing_framebuffer": negative,
    }
    report["byte_verification"]["binary"] = "entry.elf"
    del report["byte_verification"]["generated"]
    (path / "boot.json").write_text(json.dumps(report, indent=2) + "\n", encoding="ascii")
    print(f"GREEN QEMU UEFI: {len(code)} bytes; pila propia; {positive['marker_pixels']} pixeles")


if __name__ == "__main__":
    main()
