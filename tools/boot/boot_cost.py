"""Particion del ELF de diagnostico. Los importes cubren tambien el codigo inactivo."""
import struct

import capstone as cs

PAGE = 4096
# Intervalos semiabiertos relativos a .text. El salto de seis bytes pertenece a visual.
RANGES = {
    "entry": [(0, 247)],
    "memory": [(247, 628)],
    "cpu": [(628, 651)],
    "fault": [(651, 866)],
    "abi": [(866, 1576)],
    "time": [(1576, 1719), (1725, 2079)],
    "irq": [(2079, 2372)],
    "fx": [(2372, 2502)],
    "recovery": [(2502, 2651)],
    "visual": [(1719, 1725), (2651, 3723)],
    "sender_exception": [(3723, 3900)],
}
# HLT terminales con salto de vuelta no son relleno. Estos intervalos son los de TIMES.
FILL = [(2806, 2921), (2933, 2944), (3150, 3222), (3224, 3253), (3613, 3663), (3668, 3723)]


def split_code(code, charges, ranges=RANGES):
    cpu = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_64)
    cpu.detail = True
    items = list(cpu.disasm(code, 0))
    starts = {i.address for i in items}
    if sum(i.size for i in items) != len(code) or set(ranges) != set(charges):
        raise ValueError("texto incompleto")
    cursor = 0
    for lo, hi in sorted(pair for pairs in ranges.values() for pair in pairs):
        if lo != cursor or lo not in starts or hi <= lo:
            raise ValueError("hueco, solapamiento o corte de instruccion")
        cursor = hi
    if cursor != len(code) or len(code) > PAGE:
        raise ValueError("fin de codigo sin propietario")
    padding = {p for lo, hi in FILL for p in range(lo, hi)}
    if any(code[p] != 0xf4 for p in padding):
        raise ValueError("relleno ejecutable alterado")
    for i in items:
        if i.group(cs.CS_GRP_JUMP) or i.mnemonic in ("call", "loop"):
            arg = i.operands[0]
            if arg.type != cs.CS_OP_IMM or arg.imm not in starts or arg.imm in padding:
                raise ValueError("destino sin instruccion util")
        if (i.address not in padding and i.address+i.size in padding
                and i.mnemonic not in ("jmp", "ret", "iretq")):
            raise ValueError("caida sobre relleno")
    result = {}
    for name, pairs in ranges.items():
        owned = [i for i in items if any(lo <= i.address < hi for lo, hi in pairs)]
        size = sum(i.size for i in owned)
        if size != charges[name] or size > (512 if name == "entry" else 2048):
            raise ValueError(f"coste incorrecto de {name}")
        fill = sum(i.address in padding for i in owned)
        result[name] = dict(ranges=pairs, rx_bytes=size, fill_bytes=fill,
                            instructions_excluding_fill=len(owned)-fill,
                            port_io_sites=[i.address for i in owned if i.mnemonic in ("out", "in")])
    return result


def account(image, charges):
    # Este perfil no admite PT_LOAD nuevos ni superpuestos. Contrastar siempre con elf_payload.
    if len(image) < 4*PAGE or struct.unpack_from("<Q", image, 32)[0] != 64 or (
            struct.unpack_from("<HHH", image, 52) != (64, 56, 4)):
        raise ValueError("cabecera ELF inesperada")
    cursor, base = 288, 0xffffffff80000000
    parts = {"headers": cursor}
    memory = {}
    for n, (name, flags, disk, ram) in enumerate((
            ("kernel_rx", 5, 3900, 3900), ("kernel_rw", 6, 3040, 11*PAGE),
            ("client_reserve", 4, 4*PAGE, 4*PAGE), ("domain_reserve", 6, 3*PAGE, 3*PAGE))):
        kind, perms, pos, va, pa, size, mem, align = struct.unpack_from("<II6Q", image, 64+n*56)
        if ((kind, perms, va, pa, size, mem, align) != (1, flags, base, base, disk, ram, PAGE)
                or pos != (cursor+PAGE-1)//PAGE*PAGE or pos+size > len(image)
                or any(image[cursor:pos])):
            raise ValueError(f"segmento o relleno inesperado en {name}")
        parts[name+"_alignment"] = pos-cursor
        parts[name] = size
        cursor = pos+size
        memory[name] = (mem+PAGE-1)//PAGE*PAGE
        base += memory[name]
    parts["non_load_tail"] = len(image)-cursor
    if sum(parts.values()) != len(image) or sum(memory.values()) != 19*PAGE:
        raise ValueError("suma ELF incoherente")
    modules = split_code(image[PAGE:PAGE+3900], charges)
    return dict(file_bytes=parts, reserved_page_bytes=memory, modules=modules,
                rx_page_slack=PAGE-3900, zero_fill_rw=11*PAGE-3040,
                reserved_bytes=sum(memory.values()), file_total=len(image),
                rx_fill=sum(m["fill_bytes"] for m in modules.values()))


def trap_legacy_io(image, ledger):
    # Solo para QEMU. Sustitucion 1:1 por UD2 sin tocar el puerto de depuracion.
    sites = [p for m in ledger["modules"].values() for p in m["port_io_sites"]]
    probe = bytearray(image)
    trapped = []
    for site in sorted(sites):
        at = PAGE+site
        op, port = image[at:at+2]
        if op != 0xe6 or port not in (0xe9, 0x20, 0x21, 0xa0, 0xa1, 0x40, 0x43):
            raise ValueError("E/S no clasificada")
        if port != 0xe9:
            probe[at:at+2] = bytes.fromhex("0f0b")
            trapped.append(site)
    if len(trapped) != 19 or len(sites) != 25:
        raise ValueError("cambio en la superficie de E/S")
    return bytes(probe), trapped
