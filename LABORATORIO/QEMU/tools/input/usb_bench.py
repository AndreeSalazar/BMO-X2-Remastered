"""Banco independiente de transporte USB. No acepta un equipo fisico."""
import os
import re
import shutil
import socket
import struct
import subprocess
import time
from pathlib import Path

from tools.verify import ROOT, elf_payload, read_json, sha256
from tools.core.qmp import Monitor
from tools.core.domain_contract import USB_PROBES
from tools.input.usb_session import exercise, sleeping, check_wait
from tools.core.resources import process_seconds, package_snapshot

PAGE = 4096


def require(ok, message):
    if not ok:
        raise ValueError(message)


def variant(image, module, probe, driver):
    code, layout = elf_payload(image, module)
    data = layout["data_file_offset"]
    user = struct.unpack_from("<Q", image, 184)[0]
    out = bytearray(image)
    out[data+537] = 5
    out[data+540] = 3
    struct.pack_into("<Q", out, data+2344, 0 if probe == 10 else 0x10003)
    struct.pack_into("<4Q", out, user+2*PAGE, 0x2000000000000028, 0, 0x3000000100000000, 0x1000)
    out[user:user+PAGE] = driver[:PAGE]
    out[user+PAGE+32] = USB_PROBES[probe]
    result = bytes(out)
    layout.update(client_bytes=len(driver), syscall_returns=[0x403004])
    require(elf_payload(result, module, probe=probe) == (code, layout), "variante USB fuera de perfil")
    return result


def inject(monitor, step):
    if step < 2:
        events = [dict(type="key", data=dict(down=step == 0, key=dict(type="qcode", data="a")))]
    else:
        events = [dict(type="btn", data=dict(down=step == 2, button="left"))]
        if step == 2:
            events.extend(dict(type="rel", data=dict(axis=a, value=b)) for a, b in (("x", 7), ("y", -4)))
    monitor.command("input-send-event", events=events)


def inspect_guest(monitor, case, probe, proc):
    def hmp(cmd):
        return monitor.command("human-monitor-command", **{"command-line": cmd})

    def page(n, name):
        monitor.command("pmemsave", val=base+n*PAGE, size=PAGE, filename=name)
        return (case/name).read_bytes()

    debug = case / "debug.log"
    timeout = time.monotonic()+30
    step = 0
    while time.monotonic() < timeout:
        time.sleep(0.01)
        marker = debug.read_bytes() if debug.exists() else b""
        if len(marker) >= 2:
            break
        if marker == b"K" and probe in (8, 12, 13) and step < 4 and sleeping(monitor):
            try:
                state = monitor.memory(0x402000, "w")
            except TypeError:
                continue  # Antes de CR3 todavia no hay pila de usuario.
            if state == (0x40+step if probe == 8 else 0x90):
                check_wait(monitor)
                if step == 0:
                    base = int(re.search(r"CR3=([0-9a-fA-F]+)", hmp("info registers"))[1], 16) - 5*PAGE
                    active = struct.unpack("<512Q", page(17, "active.bin"))
                    require(active[1] == 0x6000000000000001 | base+18*PAGE and not any(active[:1]+active[2:]),
                            "dominio activo distinto de la unica hoja")
                    nx = 1 << 63
                    expected = {2: nx | base+13*PAGE | 7, 3: base+12*PAGE | 5, 4: base+15*PAGE | 5, 5: nx | base+18*PAGE | 7}
                    expected.update({6+i: nx | 0xc000000000+i*PAGE | 31 for i in range(3)})
                    for i, entry in enumerate(struct.unpack("<512Q", page(11, "user-active.bin"))):
                        require((entry & ~0x60 if i in expected else entry) == expected.get(i, 0),
                                f"permiso de usuario inesperado en PTE {i}")
                if probe in (12, 13):
                    return exercise(monitor, proc, inject, base, page, probe == 13)
                inject(monitor, step)
                step += 1
    else:
        raise ValueError(f"timeout USB en {case}, paso {step}")
    require(marker == (b"K!" if probe == 10 else b"KZ"), f"marca {marker!r}")
    registers = hmp("info registers")
    require("HLT=1" in registers and "CPL=0" in registers, "sin parada final")
    if probe == 10:
        return {"marker": "K!", "grant": "denied"}
    base = int(re.search(r"CR3=([0-9a-fA-F]+)", registers)[1], 16) - 5*PAGE
    meta = page(1, "meta.bin")
    require(meta[536] == 14 and struct.unpack_from("<QQ", meta, 520) == (5, 0xffffffff80000000)
            and not any(meta[2344:2352]), "fallo de cierre o handle residual")
    require(0x403000 <= struct.unpack_from("<Q", meta, 512)[0] < 0x405000, "RIP fuera del driver")
    user = struct.unpack("<512Q", page(11, "pt.bin"))
    require(all((v & ~0x60 == (1 << 63 | base + 13*PAGE | 7)) if i == 2 else v == 0
                for i, v in enumerate(user)), "ventana de usuario residual")
    deny = bytearray(struct.pack("<4Q", 1, 0, 0, 0)*128)
    struct.pack_into("<QQ", deny, 40*32, 0x6000000000000203 | base+17*PAGE, 1)
    require(page(16, "devices.bin") == deny, "tabla de dispositivos inesperada")
    pt = struct.unpack("<512Q", page(17, "dma.bin"))
    require(not any(pt), "hoja DMA no retirada")
    stack = page(13, "stack.bin")
    status = struct.unpack_from("<I", stack)[0]
    reports = list(struct.unpack_from("<4I", stack, 16))
    require(step == (4 if probe == 8 else 0) and status == {8: 0x80, 9: 0xe0000031, 11: 0xe0000038}[probe],
            f"estado USB {status:#x}, pasos {step}")
    require(reports == ([1, 0, 0xfc0701, 0] if probe == 8 else [0]*4), f"informes inesperados {reports}")
    data = page(18, "reports.bin")
    packets = [data[i:i+n].hex() for i, n in ((0xa00, 8), (0xa10, 8), (0xa20, 4), (0xa30, 4))]
    if probe == 8:
        require(struct.unpack_from("<Q", meta, 1272)[0] >= 4, "faltan IRQ10")
        require(packets == ["0000040000000000", "0000000000000000", "0107fc00", "00000000"], str(packets))
    return {"descriptors": [data[i:i+34].hex() for i in (0xb00, 0xb40)],
            "marker": "KZ", "frame": base+18*PAGE, "driver_status": hex(status), "packets": packets,
            "decoded": reports, "events_from_usb": step, "irq10_total": struct.unpack_from("<Q", meta, 1272)[0], "handle_after": 0,
            "dma_leaves_after": 0, "driver_pages_after": 0, "pci_command_mask_6_after": 0, "dma_frame": "quarantine"}


def controller_args(qemu):
    return [qemu, "-machine", "q35,accel=tcg", "-cpu", "qemu64", "-m", "128M", "-smp", "1",
            "-nodefaults", "-device", "VGA", "-no-reboot",
            "-debugcon", "file:debug.log",
            "-drive", "if=pflash,format=raw,readonly=on,file=code.fd",
            "-drive", "if=pflash,format=raw,file=vars.fd", "-drive", "if=none,id=esp,format=raw,file=fat:rw:esp",
            "-device", "ide-hd,drive=esp,bootindex=1", "-device", "amd-iommu,dma-remap=on",
            "-device", "qemu-xhci,msi=off,msix=off,id=input_xhci,addr=05.0", "-device", "usb-kbd,bus=input_xhci.0,id=kbd",
            "-device", "usb-mouse,bus=input_xhci.0,id=mouse"]


def run_case(folder, image, probe):
    case = folder / f"xhci-{probe}"
    case.mkdir()
    shutil.copytree(folder/"normal/esp", case/"esp")
    (case/"esp/entry.elf").write_bytes(image)
    qemu = Path(os.environ.get("ProgramFiles", "C:/Program Files"))/"qemu/qemu-system-x86_64.exe"
    shutil.copyfile(qemu.parent/"share/edk2-i386-vars.fd", case/"vars.fd")
    shutil.copyfile(folder/"normal/code.fd", case/"code.fd")
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        address = listener.getsockname()
    args = controller_args(qemu)
    if probe == 11:
        # El dispositivo del puerto 5 no es el teclado concedido.
        args[-3], args[-1] = args[-1], args[-3]
    args += ["-display", "none", "-no-shutdown", "-trace", "enable=amdvi_*,file=trace",
             "-qmp", f"tcp:127.0.0.1:{address[1]},server=on,wait=off"]
    start = time.perf_counter()
    with subprocess.Popen(args, cwd=case) as proc:
        try:
            while True:
                try:
                    sock = socket.create_connection(address, timeout=5)
                    break
                except ConnectionRefusedError:
                    if proc.poll() is not None or time.perf_counter() - start > 6:
                        raise ValueError(f"QMP no disponible en {case}") from None
                    time.sleep(.1)
            with sock, sock.makefile("rwb") as stream:
                monitor = Monitor(stream)
                result = inspect_guest(monitor, case, probe, proc)
                result["qemu_cpu_seconds"] = process_seconds(proc)
                result["wall_seconds"] = round(time.perf_counter()-start, 4)
                monitor.command("quit")
            proc.wait(timeout=5)
        finally:
            if proc.poll() is None:
                proc.terminate()
    trace = (case/"trace").read_text("ascii")
    faults = re.findall(r"amdvi_page_fault .*?address (0x[0-9a-f]+)", trace)
    translations = re.findall(r"amdvi_translation_result devid: 00:05.0 gpa (0x\w+) hpa (0x\w+)", trace)
    require(faults == (["0x2080", "0x2084", "0x2088", "0x208c"] if probe in (9, 13) else []), str(faults))
    require(("amdvi_devtab_inval" in trace) == (probe != 10), "DTE sin invalidar")
    require(("amdvi_pages_inval" in trace) == (probe not in (10, 12, 13)), "invalidacion DMA ausente")
    require(bool(translations) == (probe != 10), "falta traduccion o DMA sin permiso")
    for io, phys in translations:
        if io in faults:
            require(int(phys, 16) == 0, "traduccion fuera del dominio")
        else:
            require(0x1000 <= int(io, 16) < 0x2000 and int(phys, 16) == result["frame"], "alias DMA")
    if probe == 8:
        require(all(any(int(io, 16) == addr for io, _ in translations)
                    for addr in (0x1a00, 0x1a10, 0x1a20, 0x1a30)), "faltan transferencias HID")
    return dict(result, image_sha256=sha256(image), translations=len(translations), faults=faults)


def bench(folder):
    module = next(m for m in read_json(ROOT/"kernel/manifest.json")["modules"] if m["id"] == "entry")
    image = (folder/"entry.elf").read_bytes()
    require(sha256(image) == module["image_sha256"], "ELF distinto del verificado")
    result = {"state": "qemu", "elf_file_bytes": len(image), "machine": "Q35 TCG qemu64 1 BSP", "controller": "00:05.0",
              "driver": module["usb_driver"], "host_before": package_snapshot()}
    driver = (folder/"entry-usb.bin").read_bytes()
    # Comprobar que la pagina sustituida y la cola tambien estan cubiertas.
    normal = variant(image, module, 12, driver)
    user = struct.unpack_from("<Q", normal, 184)[0]
    for name, delta in (("wait_entry", 2), ("mode", PAGE+32), ("revoke_command", 2*PAGE+16)):
        changed = bytearray(normal)
        changed[user+delta] ^= 1
        try:
            elf_payload(changed, module, probe=12)
        except ValueError as error:
            result.setdefault("rejected", {})[name] = str(error)
        else:
            raise ValueError(f"variante no autorizada {name}")
    for probe, name in ((8, "hid"), (9, "outside_dma"), (10, "missing_handle"), (11, "wrong_device"),
                        (12, "persistent"), (13, "recovery")):
        result[name] = run_case(folder, variant(image, module, 8 if probe == 11 else probe, driver), probe)
        print("GREEN QEMU", name, flush=True)
    result["host_after"] = package_snapshot()
    return result
