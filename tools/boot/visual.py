"""Perfil aislado sobre el ELF ya verificado. Nunca modifica el original."""
import re
import struct
import subprocess

import capstone as cs
from tools.verify import ROOT, sha256

START, END = 2651, 3723
H = 0xffffffff80000000
SOURCE = "kernel/probes/visual.asm"
HHDM = struct.pack("<6Q", 0xc7b1dd30df4c8b88, 0x0a82e883a194f07b,
                   0x48dcf1cb8ad2b852, 0x63984e959a98244b, 0, 0)
CONFIG = (b"timeout: 0\nquiet: yes\n\n/BMO-X2_R - Diagnostico UEFI\n"
          b"    protocol: limine\n    path: boot():/EFI/BMO-X2/entry.elf\n    resolution: 800x600x32\n")


def assemble(directory):
    if not subprocess.check_output(["nasm", "-v"]).startswith(b"NASM version 3.02 "):
        raise ValueError("se requiere NASM 3.02")
    results = []
    for name in ("visual.bin", "repeat.bin"):
        binary = directory / name
        deps = binary.with_suffix(".d")
        subprocess.run(["nasm", "-Wall", "-Werror", "-f", "bin", "-MD", deps, "-MT", name,
                        "-o", binary, SOURCE], check=True, cwd=ROOT)
        if deps.read_text("ascii").split() != [name, ":", SOURCE]:
            raise ValueError("dependencias externas en la sonda")
        results.append(binary.read_bytes())
    if results[0] != results[1] or len(results[0]) != END - START + 6:
        raise ValueError("tamano o repeticion de la sonda incorrectos")
    return results[0]


def compose(base, block):
    # Solo para el mapa fijado por elf_payload y el hash del ELF normal.
    code, data = 4096, 8192
    result = bytearray(base)
    if (base[code+1719:code+1725] != bytes.fromhex("535556574150")
            or any(base[data+272:data+512]) or base[data+537] != 0):
        raise ValueError("mapa incompatible")
    result[code+START:code+END] = block[:-6]
    result[code+1719:code+1725] = block[-6:]
    # Conservar GDT y punteros 176..267. Limine busca peticiones alineadas de 8 en 8.
    result[data+272:data+336] = HHDM + base[data+152:data+168]
    result[data+152:data+168] = bytes(16)
    result[data+537] = 5
    return bytes(result)


def audit(image):
    code = image[4096:4096+3900]
    engine = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_64)
    engine.detail = True
    items = list(engine.disasm(code, 0))
    if sum(i.size for i in items) != 3900:
        raise ValueError("codigo sin decodificar")
    starts = {i.address for i in items}
    writes, special, targets, allowed = [], [], [], set()
    for i in items:
        p = i.address
        local = START <= p < END or 1719 <= p < 1725
        if i.group(cs.CS_GRP_JUMP) or i.mnemonic in ("call", "loop"):
            if i.operands[0].type != cs.CS_OP_IMM or i.operands[0].imm not in starts:
                raise ValueError(f"destino ajeno al contrato en {p}")
            target = i.operands[0].imm
            if local or START <= target < END:
                targets.append(f"{p}>{target}")
        if not local:
            continue
        name = i.mnemonic
        allowed.add(name)
        if (name in ("rep stosd", "stosq", "call", "push") or any(
                arg.type == cs.CS_OP_MEM and arg.access & cs.CS_AC_WRITE for arg in i.operands)):
            writes.append(f"{p} {name} {i.op_str}")
        if name in ("cpuid", "rdtsc", "lfence", "ret", "out", "pop") or "cr3" in i.op_str:
            special.append(f"{p} {name} {i.op_str}".strip())
    if "1719>2944" not in targets or "854>3222" not in targets or "3835>2921" not in targets:
        raise ValueError("entrada visual o desvio de la espera incorrectos")
    if any(i.mnemonic == "call" and i.address >= START and i.address < END
           and (items[n-1].mnemonic != "mov" or items[n-1].op_str not in {f"al, {j}" for j in range(1,8)})
           for n,i in enumerate(items)):
        raise ValueError("indice de marca fuera de contrato")
    halts = {i.address for i in items if i.mnemonic == "hlt" and START <= i.address < END}
    return dict(allowed=sorted(allowed), writes=writes, special=special, targets=targets,
                halt_runs=sorted(p for p in halts if p-1 not in halts), halt_bytes=len(halts))


def contract(base, block, image, config):
    if config != CONFIG or image != compose(base, block):
        raise ValueError("configuracion o delta ELF ajenos al diagnostico")
    return dict(source=SOURCE, includes=[], source_sha256=sha256((ROOT / SOURCE).read_bytes()),
                binary="visual.bin", binary_sha256=sha256(block), bytes=len(block),
                image_sha256=sha256(image), base_sha256=sha256(base), config_sha256=sha256(config),
                evidence="Reports/diagnostic.json", negative="sin HHDM, sin CR3 nuevo y solo la primera marca",
                **audit(image))


def build(directory, base, config, manifest):
    block = assemble(directory)
    image = compose(base, block)
    pin = manifest["visual"]
    if len(block) > 2048 or contract(base, block, image, config) != pin:
        raise ValueError("contrato visual distinto al manifiesto")
    for offset in (4096+1719, 4096+START, 8192+272, 8192+537, 12288):
        bad = bytearray(image)
        bad[offset] ^= 1
        try:
            contract(base, block, bad, config)
        except ValueError:
            continue
        raise ValueError(f"mutacion aceptada en {offset}")
    wrong_jump = bytearray(image)
    wrong_jump[4096+1720] ^= 1
    try:
        audit(wrong_jump)
    except ValueError:
        return image
    raise ValueError("salto al interior aceptado")


def charge(layout, pin):
    # Particion disjunta del texto. El desvio ocupa seis bytes del antiguo modulo time.
    sizes = layout["early_cpu"]["code_bytes"].copy()
    if sizes.pop("domain") + sizes.pop("device_irq") != END-START:
        raise ValueError("la sonda no coincide con el espacio de Q35")
    sizes["time"] -= 6
    sizes["visual"] = pin["bytes"]
    if (sum(sizes.values()) != layout["code_bytes"] or sum(sizes.values()) > 4096
            or any(not 0 < size <= (512 if name == "entry" else 2048) for name,size in sizes.items())
            or layout["data_bytes"] > 57344):
        raise ValueError("presupuesto del diagnostico agotado")
    return sizes


def observe(monitor, case, registers, layout, debug, expected, check_tables, elapsed, seconds):
    def reg(name):
        return int(re.search(rf"\b{name}=([0-9a-fA-F]+)", registers)[1], 16)

    count = 8 if expected == "KP" else 1
    if (debug.decode() != expected or reg("CPL") or reg("RFL") & 512 or "HLT=1" not in registers):
        raise ValueError(f"parada inesperada {debug} en {case}\n{registers[:600]}")
    magic, dims, maximum, raw = (case / "screen.ppm").read_bytes().split(b"\n", 3)
    width, height = map(int, dims.split())
    if (magic, maximum, width, height) != (b"P6", b"255", 800, 600) or len(raw) != width*height*3:
        raise ValueError("resolucion inesperada")
    blocks = []
    for pos in range(8):
        hits = 0
        for y in range(16, 40):
            offset = 3*(y*width+16+64*pos)
            hits += sum(raw[p:p+3] == bytes.fromhex("24e8ce") for p in range(offset, offset+144, 3))
        blocks.append(hits)
    if blocks != [1152]*count + [0]*(8-count):
        raise ValueError(f"marcas inesperadas {blocks}")
    result = dict(debug_marker=expected, pixels=blocks, screenshot_sha256=sha256((case/"screen.png").read_bytes()),
                  rip=hex(reg("RIP")), cpl=0, hlt=True, interrupts=False,
                  qemu_to_observed_hlt_ms=round(elapsed/1e6, 2), host_cpu_seconds=seconds)
    if count == 1:
        if reg("R12") != reg("CR3") or reg("RIP") != H+2804:
            raise ValueError("el rechazo no conservo el mapa")
        return result
    if reg("RIP") != H+864 or reg("RSP") != H+24576-48:
        raise ValueError("pila IST o parada incorrecta")
    mem = monitor.memory
    data = H+4096
    row, stride, physical, pages = [mem(data+i) for i in range(336, 368, 8)]
    if (stride != 3200 or row != H+65536+(16*stride % 4096)
            or pages != ((row & 4095)+23*stride+2048+4095)//4096 or physical & 4095):
        raise ValueError("ventana de pantalla invalida")
    paging = check_tables(monitor, case, registers, layout, (physical, pages))
    result.update(entries_checked=paging["entries_checked"], active_cr3=paging["active_cr3"],
                  guard_pages=paging["guard_pages"], user_pages=paging["user_pages"], framebuffer_pages=pages,
                  framebuffer_bytes=pages*4096, framebuffer_pa=hex(physical), permission="supervisor RW/NX")
    if [mem(data+i) for i in (512, 520, 528)] != [0x400203, 5, H] or mem(data+536,"b") != 14:
        raise ValueError("fallo de usuario incorrecto")
    ticks = [mem(data+i) for i in range(368,424,8)]
    if any(a >= b for a,b in zip(ticks,ticks[1:])) or mem(data+664) < 4096:
        raise ValueError("reloj invalido")
    result.update(stage_tsc_deltas=[b-a for a,b in zip(ticks,ticks[1:])], short_wait_ticks=mem(data+664))
    expected_codes = [-4,-2,-1,-3,0,0,0,-2,-4,-3,-4,-2,-2,-4,-2,-2]
    replies = [(mem(0x402100+16*i), mem(0x402108+16*i)) for i in range(16)]
    if replies != [(n % (1<<64), int(i==5)) for i,n in enumerate(expected_codes)] or mem(0x402fe8) != 0x23424d4f32:
        raise ValueError(f"respuestas inesperadas {replies}")
    result.update(rax=expected_codes, witness=hex(mem(0x402fe8)), fault="CPL3 #PF 5, CR2=kernel")
    return result
