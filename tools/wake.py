"""Construye y comprueba el despertar UEFI experimental en QEMU."""

import argparse
import json
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import authority
import fault_contract as faults
from domain_contract import build_driver
from verify import ROOT, elf_payload, read_json, sha256

MARKER = bytes.fromhex("24e8ce")
SENDER_FAULTS = ("sender_fault", *faults.BY_NAME)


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


def observe_paging(monitor, case, registers, layout, strip=None):
    def reg(name):
        return int(re.search(rf"\b{name}=([0-9a-fA-F]+)", registers)[1], 16)

    old, root, base = reg("R12"), reg("CR3"), reg("R14")
    if strip or case.name in ("first_client", "irq_timeout", *SENDER_FAULTS, "authority"):
        # IRETQ entrega registros generales limpios.
        old, base = None, root - 5 * 4096
    elif old == root or root != reg("R13"):
        raise ValueError(f"CR3 no cambio segun el contrato: {case}")
    if root != base + 5 * 4096 or base & 4095 or not 0 < base <= 0xfffed000:
        raise ValueError(f"CR3 fuera de la reserva: {case}")
    # Comparar las 3584 entradas, ignorando solo A/D en entradas presentes.
    nx = 1 << 63
    leaves = {0: base | 1, 1: base + 4096 | nx | 3, 3: base + 3 * 4096 | nx | 3,
              5: base + 2 * 4096 | nx | 3, 7: base + 4 * 4096 | nx | 3,
              11: base + 11 * 4096 | nx | 3}
    if strip:
        physical, pages = strip
        leaves.update({16+i: (physical + i*4096) | nx | 0x1b for i in range(pages)})
    stack_frame = 14 if case.name == "first_client" else 13
    expected = ({511: root + 4096 | 3, 0: base + 9 * 4096 | 7},
                {510: root + 8192 | 3}, {0: root + 12288 | 3}, leaves,
                {0: base + 10 * 4096 | 7}, {2: base + 11 * 4096 | 7},
                {0: base + 12 * 4096 | 5, 2: base + stack_frame * 4096 | nx | 7})
    for level, entries in enumerate(expected):
        filename = f"table-{level}.bin"
        monitor.command("pmemsave", val=root + level * 4096, size=4096, filename=filename)
        table = struct.unpack("<512Q", (case / filename).read_bytes())
        for index, value in enumerate(table):
            if index in entries:
                value &= ~(0x60 if level in (3, 6) else 0x20)
            if value != entries.get(index, 0):
                raise ValueError(f"entrada inesperada en tabla {level}, indice {index}: {case}")
    return {
        "old_cr3": hex(old) if old is not None else None, "active_cr3": hex(root), "image_base": hex(base),
        "owned_table_bytes": layout["page_table_bytes"], "entries_checked": 3584,
        "user_pages": {"0x400000": "RX", "0x401000": "absent", "0x402000": "RW/NX"},
        "guard_pages": [hex(layout[key] - 4096) for key in ("stack_bottom", "ist_bottom", "df_bottom")],
        "supervisor_pages": {
            hex(layout["entry"] + index * 4096): {
                "physical": hex(value & 0x000ffffffffff000), "permissions": "RW/NX" if value & nx else "RX"
            } for index, value in leaves.items()
        },
    }


def observe_clients(monitor, case, paging):
    base = int(paging["image_base"], 16)
    results = []
    for frame, expected in (
        (13, [-4, -2, -1, -3, 0, 0, 0, -2, -4, -3, 0, -2, -2, -4, -2, -2]),
        (14, [-2, -2, -1, -2, -2, -2, -2, -2, -2, -2, -2, 0, -2, -2, -2, -2]),
    ):
        filename = f"client-{frame}.bin"
        monitor.command("pmemsave", val=base + frame * 4096, size=4096, filename=filename)
        stack = (case / filename).read_bytes()
        if case.name in ("irq_timeout", *SENDER_FAULTS):
            if frame == 14:
                if case.name in SENDER_FAULTS:
                    faults.check_stack(case.name, stack)
                else:
                    events = list(struct.unpack_from("<16I", stack, 0x300))
                    cycle = [0x101e1, 0x10104, 0x20100, 0x3ff03, 0x100e1, 0x10004, 0x30100, 0x20000]
                    if events != cycle * 2:
                        raise ValueError(f"eventos HID de CPL3 inesperados: {events}")
                    results.append({"stack_frame": frame, "hid_events": events, "rax_rdx": []})
                continue
            expected[10] = -4 if case.name == "irq_timeout" else -2
        responses = list(struct.iter_unpack("<qQ", stack[0x100:0x200]))
        xmm = struct.unpack_from("<qq", stack, 0x200)
        if xmm != (0, -3 if frame == 13 else -2):
            raise ValueError(f"XMM0 mezclado entre contextos {xmm}")
        witness = struct.unpack_from("<Q", stack, 0xfe8)[0]
        if witness != 0x23424d4f32 or responses != [
            (status, int(frame == 13 and index in (5, 10) and status == 0)) for index, status in enumerate(expected)
        ]:
            raise ValueError(f"respuestas de la pila {frame}: {responses}, CS={witness:#x}")
        results.append({"stack_frame": frame, "witness": hex(witness), "rax_rdx": [list(pair) for pair in responses], "xmm0": list(xmm)})
    return results


def boot(case, qemu, code, vars_template, efi, config, image, layout, expected, usb_input=False, accelerator="tcg", observer=None, cpus=1, idle=None, hpet_msi=False):
    if cpus != 1 and (cpus != 2 or observer is None or case.name != "isolated"):
        raise ValueError("topologia experimental fuera del banco de plataforma")
    whpx = accelerator == "whpx"
    if whpx and (case.name not in faults.BY_NAME or expected != "KP" or usb_input):
        raise ValueError("WHPX solo para el banco adicional del emisor")
    if whpx and image[layout["code_file_offset"]+863:layout["code_file_offset"]+866] != b"\xf4\xeb\xfd":
        raise ValueError("parada de diagnostico distinta del contrato")
    cpu = layout["early_cpu"]
    trap_name = {"KU": "ud", "KG": "gp", "KP": "pf", "KD": "df"}.get(expected)
    if case.name == "stack_overflow":
        trap_name = "overflow"
    policy = case.name == "authority"
    stalled = case.name == "irq_timeout"
    failed = case.name in SENDER_FAULTS
    client = stalled or failed or case.name == "first_client"
    if client:
        trap_name = "client"
    trap = cpu["traps"][trap_name] if trap_name else None
    if policy:
        trap = dict(trap, rip=authority.TRAP)
    error_bytes = 8 if trap and trap["error"] is not None else 0
    isolated = case.name == "isolated"
    boot_dir = case / "esp/EFI" / ("BMO-X2" if isolated else "BOOT")
    boot_dir.mkdir(parents=True)
    payload = boot_dir if isolated else case / "esp"
    if isolated:
        # Solo el banco de OVMF selecciona el fichero. Nunca exportar startup.nsh.
        (case / "esp/startup.nsh").write_bytes(b"fs0:\\EFI\\BMO-X2\\BOOTX64.EFI\r\n")
    shutil.copyfile(efi, boot_dir / "BOOTX64.EFI")
    shutil.copyfile(config, payload / "limine.conf")
    shutil.copyfile(vars_template, case / "vars.fd")
    (payload / "entry.elf").write_bytes(image)
    shutil.copyfile(code, case / "code.fd")
    debug = case / "debug.log"
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        address = probe.getsockname()
    args = [
        qemu, "-machine", f"q35,accel={accelerator}", "-cpu", "qemu64", "-m", "128M",
        "-smp", str(cpus), "-nodefaults", "-device", "VGA", "-display", "none",
        "-no-reboot", "-no-shutdown",
        "-qmp", f"tcp:{address[0]}:{address[1]},server=on,wait=off",
        "-debugcon", "file:debug.log",
        "-drive", "if=pflash,format=raw,readonly=on,file=code.fd",
        "-drive", "if=pflash,format=raw,file=vars.fd",
        "-drive", "if=none,id=esp,format=raw,file=fat:rw:esp",
        "-device", "ide-hd,drive=esp,bootindex=1",
    ]
    if hpet_msi:
        if observer is None or not isolated:
            raise ValueError("HPET MSI solo en plataforma aislada")
        args += ["-global", "hpet.msi=on"]
    if usb_input:
        args += [
            "-device", "qemu-xhci,id=input_xhci",
            "-device", "usb-kbd,bus=input_xhci.0,id=input_keyboard",
            "-device", "usb-mouse,bus=input_xhci.0,id=input_mouse",
        ]
    launched = time.monotonic_ns()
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
                        # WHPX expone RIP despues de HLT con HLT=0 en el monitor.
                        if whpx and f"RIP={layout['entry']+864:016x} " in registers and debug.read_bytes() == b"KP":
                            break
                        if not whpx and "HLT=1" in registers:
                            if idle is None or not int(re.search(r"RFL=([0-9a-fA-F]+)", registers)[1], 16) & 512:
                                break
                            # Reposo interrumpible, no confundirlo con la parada terminal.
                            idle.append(int(re.search(r"RIP=([0-9a-fA-F]+)", registers)[1], 16))
                        if time.monotonic() >= deadline:
                            raise ValueError(f"QEMU no alcanzo HLT: {case}")
                        time.sleep(0.005 if idle is not None else 0.05)
                    elapsed = time.monotonic_ns() - launched
                    monitor.command("stop")
                    if usb_input:
                        usb_devices = monitor.command(
                            "human-monitor-command", **{"command-line": "info usb"}
                        ).strip().splitlines()
                    monitor.command("screendump", filename="screen.ppm")
                    monitor.command("screendump", filename="screen.png", format="png")
                    if observer is not None:
                        return observer(monitor, case, registers, debug.read_bytes(), elapsed)
                    if isolated:
                        from visual import observe
                        from resources import process_seconds
                        return observe(monitor, case, registers, layout, debug.read_bytes(), expected,
                                       observe_paging, elapsed, process_seconds(process))
                    rsp = int(re.search(r"RSP=([0-9a-fA-F]+)", registers)[1], 16)
                    saved_rip = None if expected == "KM" else monitor.memory(rsp + error_bytes)
                    journal_rip = monitor.memory(cpu["journal"])
                    journal_error = monitor.memory(cpu["journal"] + 8)
                    journal_address = monitor.memory(cpu["journal"] + 16)
                    vector = monitor.memory(cpu["journal"] + 24, "b")
                    if trap:
                        frame_error = monitor.memory(rsp) if error_bytes else None
                        frame_cs = monitor.memory(rsp + error_bytes + 8)
                        frame_rsp = monitor.memory(rsp + error_bytes + 24)
                        tss_access = monitor.memory(cpu["tss_busy_field"], "b")
                        if client:
                            witness = monitor.memory(0x402fe8)
                            user_ss = monitor.memory(rsp + 40)
                            if witness != 0x23424d4f32 or user_ss != 0x1b:
                                raise ValueError(f"testigo o SS de usuario invalido: {case}")
                        paging = observe_paging(monitor, case, registers, layout)
                        if policy:
                            if monitor.memory(rsp + 32) != 0x1b:
                                raise ValueError("SS invalido en la prueba de autoridad")
                            evidence = authority.observe(monitor, case, paging)
                        if client:
                            instances = observe_clients(monitor, case, paging)
                            rights = [monitor.memory(cpu["journal"] + delta, "b") for delta in (178, 194, 210)]
                            token = monitor.memory(cpu["journal"] + 168)
                            if token != 0x20001:
                                raise ValueError("generacion local sin rotar")
                            if any(rights):
                                raise ValueError(f"derechos residuales tras el relevo: {rights}")
                            phase = monitor.memory(cpu["journal"] + 29, "b")
                            expired = monitor.memory(cpu["journal"] + 152)
                            signaled = monitor.memory(cpu["journal"] + 160)
                            deadline, count, irq_rip = (monitor.memory(cpu["journal"] + n) for n in (752, 760, 768))
                            if stalled:
                                irq_top = layout["stack_top"] - layout["irq_frame"]["top_below_bsp"]
                                frame = [monitor.memory(irq_top - 40 + i * 8) for i in range(5)]
                                if (count == 0 or irq_rip not in (0x4004a2, 0x4004a4)
                                        or frame[:2] != [irq_rip, 0x23] or not frame[2] & 0x200
                                        or not 0x402400 <= frame[3] < 0x403000 or frame[4] != 0x1b):
                                    raise ValueError(f"IRQ sin marco CPL3 valido {frame}")
                            fault = [monitor.memory(cpu["journal"] + n) for n in (1808, 1816, 1824)]
                            captured = faults.observe(monitor, case.name, cpu["journal"], layout["stack_top"], registers)
                            expected_fault = [0x400203, 5, layout["entry"]] if failed else [0, 0, 0]
                            if captured:
                                expected_fault = [captured["frame"][0], captured["error"] or 0, 0]
                            if fault != expected_fault:
                                raise ValueError(f"diario del emisor inesperado {fault}")
                            timing_ok = (signaled == 0 if failed else
                                         0 < signaled < (1 << 63) and (signaled >= deadline) == stalled)
                            if (deadline != 1000000000 or phase != (5 if failed else 4 if stalled else 3)
                                    or not 4096 <= expired < (1 << 63)
                                    or not timing_ok):
                                raise ValueError(f"tiempo o relevo invalido: {phase}, {expired}, {signaled}")
                marker = debug.read_text(encoding="ascii")
                (case / "registers.txt").write_text(registers, encoding="ascii")
                rip = int(re.search(r"RIP=([0-9a-fA-F]+)", registers)[1], 16)
            finally:
                if process.poll() is None:
                    process.terminate()
    pixels = pixel_count(case / "screen.ppm")
    entry = layout["entry"]
    code_end = entry + layout["code_bytes"]
    frame_bytes = 40 + error_bytes if trap else (0 if expected == "KM" else 8)
    stack_bottom, stack_top = (
        (layout["df_bottom"], layout["df_top"]) if trap_name == "df" else
        (layout["ist_bottom"], layout["ist_top"]) if trap_name in ("pf", "overflow", "client")
        else (layout["stack_bottom"], layout["stack_top"])
    )
    if policy:
        stack_top -= 1536
    flags = int(re.search(r"RFL=([0-9a-fA-F]+)", registers)[1], 16)
    if (
        marker != expected or "CPL=0" not in registers or (not whpx and "HLT=1" not in registers)
        or flags & 0x200
        or not entry <= rip < code_end or rsp != stack_top - frame_bytes
        or not stack_bottom <= rsp <= stack_top
        or (saved_rip is not None and not (client or policy) and trap_name != "df" and not entry <= saved_rip < code_end)
        or pixels != (48 * 24 if trap or expected == "KM" else 0)
    ):
        raise ValueError(f"estado de arranque inesperado: {case}")
    result = {
        "image_sha256": sha256(image), "debug_marker": marker, "marker_pixels": pixels,
        "screenshot_sha256": digest(case / "screen.png"),
        "cpl": 0, "hlt": "HLT=1" in registers, "if": False, "rip": hex(rip), "rsp": hex(rsp),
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
        result["paging"] = paging
        tr_line = next(line for line in registers.splitlines() if line.startswith("TR "))
        tr = [int(value, 16) for value in tr_line.replace("=", " ").split()[1:4]]
        cr2 = int(re.search(r"CR2=([0-9a-fA-F]+)", registers)[1], 16)
        expected_rsp = 0x402ff0 if client or policy else layout["stack_bottom" if trap_name == "overflow" else "stack_top"]
        if (
            live_tables != own_tables
            or tr != cpu["tr"] or tss_access != 0x8b
            or not trap["handler"] <= rip < code_end
            or vector != trap["vector"] or (trap_name != "df" and saved_rip != trap["rip"]) or journal_rip != saved_rip
            or frame_error != trap["error"] or journal_error != (frame_error or 0)
            or journal_address != trap.get("address", 0)
            or (trap_name in ("pf", "overflow", "client") and cr2 != journal_address)
            or frame_rsp != expected_rsp or frame_cs != (0x23 if client or policy else 0x28) or "CS =0008" not in registers
        ):
            raise ValueError(f"tablas o marco de excepcion no coinciden: {case}")
        result["exception"] = {
            "vector": vector, "fault_rip": hex(journal_rip), "frame_rip": hex(saved_rip),
            "frame_rsp": hex(frame_rsp), "frame_cs": hex(frame_cs), "handler_cs": "0x8",
            "frame_error": None if frame_error is None else hex(frame_error),
            "journal_error": hex(journal_error), "frame_bytes": frame_bytes,
            "gdtr": live_tables["GD"], "idtr": live_tables["ID"], "tr": tr,
            "tss_access": hex(tss_access), "stack": {"client": "ist1", "pf": "ist1", "overflow": "ist1", "df": "ist2"}.get(trap_name, "bsp"),
        }
        if policy:
            result["policy"] = evidence
        if client:
            result["timing"] = {"unit": "TSC", "expired_after": expired, "elapsed": None if failed else signaled,
                                "cause": "sender_fault" if failed else "irq_timeout" if stalled else "signal", "irq_count": count,
                                "irq_rip": hex(irq_rip),
                                "timeout": 4096, "signal_deadline": 1000000000, "phase": phase}
            if failed:
                result["sender_fault"] = captured or dict(zip(("rip", "error", "cr2"), map(hex, fault)))
            if stalled:
                result["timing"]["ist3_frame"] = [hex(value) for value in frame]
            result["client"] = {"cpl": 3, "ss": hex(user_ss), "witness": hex(witness), "kernel_read_denied": True, "instances": instances, "final_rights": rights, "retired_token": hex(token)}
        if trap_name in ("pf", "overflow", "client"):
            result["exception"]["cr2"] = hex(cr2)
            result["exception"]["journal_address"] = hex(journal_address)
    else:
        if journal_rip or journal_error or journal_address or vector or any(
            live_tables[label] == own_tables[label] for label in own_tables
        ):
            raise ValueError(f"la ruta temprana activo tablas o escribio el diario: {case}")
        if expected == "KM":
            active = int(re.search(r"CR3=([0-9a-fA-F]+)", registers)[1], 16)
            old = int(re.search(r"R12=([0-9a-fA-F]+)", registers)[1], 16)
            if active != old:
                raise ValueError(f"la ruta sin base de imagen cambio CR3: {case}")
            result["original_cr3_preserved"] = True
        else:
            result["stack_return_address"] = hex(saved_rip)
        result["installed_early_tables"] = False
        result["journal_empty"] = True
    return result


def whpx_faults(folder, report, efi):
    """Repetir las mismas imagenes del emisor en una VM acelerada."""
    qemu = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "qemu/qemu-system-x86_64.exe"
    firmware = qemu.parent / "share/edk2-x86_64-code.fd"
    variables = qemu.parent / "share/edk2-i386-vars.fd"
    config = ROOT / "kernel/boot/limine.conf"
    if (digest(firmware) != report["firmware_sha256"] or digest(variables) != report["vars_template_sha256"]
            or digest(efi) != report["limine"]["efi_sha256"] or digest(config) != report["config_sha256"]):
        raise ValueError("cambio la cadena UEFI entre TCG y WHPX")
    module = next(m for m in read_json(ROOT / "kernel/manifest.json")["modules"] if m["id"] == "entry")
    results = {}
    for probe, trap in faults.CASES.items():
        name = trap.name
        image = (folder / name / "esp/entry.elf").read_bytes()
        code, layout = elf_payload(image, module, probe=probe)
        if sha256(image) != report[name]["image_sha256"] or sha256(code) != module["binary_sha256"]:
            raise ValueError(f"WHPX requiere el mismo ELF verificado de {name}")
        layout["code_bytes"] = len(code)
        result = boot(folder / "whpx" / name, qemu, firmware, variables, efi, config,
                      image, layout, "KP", accelerator="whpx")
        if not result["sender_fault"]["observed"] or result["client"] != report[name]["client"]:
            raise ValueError(f"WHPX sin vector o resultado de A distinto en {name}")
        results[name] = result
        print(f"GREEN WHPX {name} vector {trap.vector}", flush=True)
    return {"machine": "q35,accel=whpx", "state": "qemu", "cases": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    programs = Path(os.environ.get("ProgramFiles", "C:/Program Files"))
    parser.add_argument("--nasm", default=shutil.which("nasm") or programs / "NASM/nasm.exe")
    parser.add_argument("--linker", default=programs / "LLVM/bin/ld.lld.exe", type=Path)
    parser.add_argument("--qemu", default=programs / "qemu/qemu-system-x86_64.exe", type=Path)
    parser.add_argument("--efi", type=Path, required=True)
    parser.add_argument("--usb-input", action="store_true", help="conecta teclado y mouse al xHCI emulado")
    parser.add_argument("--usb-service", action="store_true", help="abrir el servicio persistente en Q35")
    args = parser.parse_args()
    if args.usb_input and args.usb_service:
        parser.error("seleccionar solo una modalidad USB")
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
        client = path / f"{name}-client.o"
        run("rustc", "--edition=2024", "--target", "x86_64-unknown-none", "--crate-type", "lib",
            "--emit=obj", "-C", "opt-level=s", "-C", "panic=abort", "-o", client, module["client"]["source"])
        authority.build_probe(run, args.linker, path, name)
        blob = build_driver(run, args.linker, path, name)
        run(args.linker, "-T", module["linker_script"], "-z", "max-page-size=4096",
            "--build-id=none", "--strip-all", "-o", path / f"{name}.elf", obj, client, blob)
    run(sys.executable, "-B", "tools/verify.py", "--profile", "elf64", "--run-dir", path)
    image = (path / "entry.elf").read_bytes()
    driver = (path / "entry-usb.bin").read_bytes()
    if (driver != (path / "repeat-usb.bin").read_bytes()
            or sha256(driver) != module["usb_driver"]["binary_sha256"]):
        raise ValueError("dos enlaces del servicio Rust distintos o fuera del manifiesto")
    if image != (path / "repeat.elf").read_bytes():
        raise ValueError("dos enlaces de entrada produjeron ELF distintos")
    code, layout = elf_payload(image, module)
    layout["code_bytes"] = len(code)
    config = ROOT / "kernel/boot/limine.conf"
    if args.usb_service:
        # El mismo perfil que prueba el banco, sin inyeccion ni cierre automaticos.
        from usb_bench import controller_args, variant
        live = variant(image, module, 12, driver)
        case = path / "service"
        (case / "esp/EFI/BOOT").mkdir(parents=True)
        shutil.copyfile(efi, case / "esp/EFI/BOOT/BOOTX64.EFI")
        shutil.copyfile(config, case / "esp/limine.conf")
        shutil.copyfile(firmware, case / "code.fd")
        shutil.copyfile(variables, case / "vars.fd")
        (case / "esp/entry.elf").write_bytes(live)
        print(f"Servicio USB Q35, SHA-256 {sha256(live)}", flush=True)
        subprocess.run(controller_args(qemu) + ["-monitor", "stdio"], cwd=case, check=True)
        return
    positive = boot(
        path / "normal", qemu, firmware, variables, efi, config, image, layout, "KU", args.usb_input
    )
    # #DF usa la sonda #GP con la puerta #GP no presente. El codigo es identico.
    probe_offset = layout["data_file_offset"] + layout["early_cpu"]["probe_data_offset"]
    traps = {}
    for probe, name, marker in ((1, "general_protection", "KG"), (2, "page_fault", "KP"),
                                 (3, "stack_overflow", "KP"), (4, "double_fault", "KD"), (5, "first_client", "KP"),
                                 (6, "irq_timeout", "KP"), (7, "sender_fault", "KP")):
        variant = bytearray(image)
        variant[probe_offset] = {4: 1, 6: 5, 7: 5}.get(probe, probe)
        if probe in (6, 7):
            variant[probe_offset + 3] = probe - 5
        if probe == 4:
            variant[layout["data_file_offset"] + module["early_cpu"]["idt"] + 13 * 16 + 5] = 0x0e
        probe_image = bytes(variant)
        probe_code, probe_layout = elf_payload(probe_image, module, probe=probe)
        probe_layout["code_bytes"] = len(probe_code)
        if probe_code != code or probe_layout != layout:
            raise ValueError(f"la sonda {name} cambio el codigo o el layout")
        traps[name] = boot(path / name, qemu, firmware, variables, efi, config, probe_image, layout, marker, args.usb_input)

    for probe, trap in faults.CASES.items():
        name = trap.name
        variant = faults.variant(image, probe, layout)
        if elf_payload(variant, module, probe=probe)[0] != code:
            raise ValueError("el caso de fallo de B cambio el kernel")
        traps[name] = boot(path / name, qemu, firmware, variables, efi, config,
                           variant, layout, "KP", args.usb_input)

    policy = (path / "entry-authority.bin").read_bytes()
    if policy != (path / "repeat-authority.bin").read_bytes():
        raise ValueError("sonda de autoridad no reproducible")
    policy_image = authority.variant(image, policy, layout["data_file_offset"])
    policy_code, policy_layout = elf_payload(policy_image, module, probe=authority.PROBE)
    if policy_code != code:
        raise ValueError("el banco de autoridad cambio el kernel")
    policy_layout["code_bytes"] = len(code)
    traps["authority"] = boot(path / "authority", qemu, firmware, variables, efi, config,
                              policy_image, policy_layout, "KU", args.usb_input)

    # Cambiar solo el ID de la solicitud. Limine deja la respuesta en cero.
    offset = layout["data_file_offset"] + 72
    if image[offset:offset + 8] != (0x9d5827dcd881dd75).to_bytes(8, "little"):
        raise ValueError("ID de framebuffer inesperado")
    negative_image = image[:offset] + b"\0" + image[offset + 1:]
    negative = boot(
        path / "sin-framebuffer", qemu, firmware, variables, efi, config, negative_image, layout, "F", args.usb_input
    )
    image_base_id = layout["data_file_offset"] + 120
    if image[image_base_id:image_base_id + 8] != (0x71ba76863cc55f63).to_bytes(8, "little"):
        raise ValueError("ID de base de imagen inesperado")
    missing_image_base = boot(
        path / "sin-image_base", qemu, firmware, variables, efi, config,
        image[:image_base_id] + b"\0" + image[image_base_id + 1:], layout, "KM", args.usb_input,
    )
    report = {
        "schema": 1, "state": "qemu", "nasm": nasm_version,
        "rustc": run("rustc", "--version"), "linker": run(args.linker, "--version"), "qemu": run(qemu, "--version").splitlines()[0],
        "machine": "q35,accel=tcg", "cpu": "qemu64", "ram_mib": 128,
        "limine": limine, "config_sha256": digest(config),
        "firmware_sha256": digest(firmware), "vars_template_sha256": digest(variables),
        "reproducible_elf": True, "byte_verification": read_json(path / "entry.json"),
        "normal": positive, **traps, "missing_framebuffer": negative, "missing_image_base": missing_image_base,
    }
    report["byte_verification"]["binary"] = "entry.elf"
    del report["byte_verification"]["generated"]
    (path / "boot.json").write_text(json.dumps(report, indent=2) + "\n", encoding="ascii")
    pending = [name for name in faults.BY_NAME if not traps[name]["sender_fault"]["observed"]]
    print(f"QEMU UEFI: {11+len(faults.CASES)} arranques, 2 contextos, {96+16*len(faults.CASES)} llamadas, "
          f"{len(code)} bytes; pila propia; {positive['marker_pixels']} pixeles")
    if pending:
        print("AMARILLO vectores sin observar:", *pending)


if __name__ == "__main__":
    main()
