"""Valida la imagen ELF y las tablas de entrada del supervisor."""
from __future__ import annotations

import hashlib
import struct

from capstone import CS_ARCH_X86, CS_MODE_64, Cs
from tools.core import authority
from tools.core import domain_contract as dma
from tools.core import fault_contract as faults

PAGE_SIZE = 4096
EARLY_CPU_FIELDS = (
    "gdt", "idt", "journal", "tss", "paging", "install", "trigger", "ud_trigger", "ud_handler",
    "gp_trigger", "gp_handler", "pf_trigger", "pf_handler", "df_handler", "client_entry", "replace", "launch", "dispatch", "time", "irq", "timer_handler", "fx", "recovery",
)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def verify_early_cpu(code, data, entry, data_va, cpu, probe, ist_top):
    gdt, idt, journal, tss, paging, install, trigger, ud, ud_handler, gp, gp_handler, pf, pf_handler, df_handler, client_entry, replace, launch, dispatch, timing, irq, timer_handler, fx, recovery = (
        cpu[field] for field in EARLY_CPU_FIELDS
    )
    gdt_size, idt_size = 9 * 8, 43 * 16
    if (
        not 168 <= gdt < gdt + gdt_size + 20 <= journal < tss < 728 <= idt == 2352
        or journal + 31 > tss or data[journal+30] != faults.EMPTY or cpu.get("sender_exception") != 3723
        or code[837:846] != bytes.fromhex("80fa0e0f853d0b0000")
        or code[2442:2447] != bytes.fromhex("e960050000")
        or code[3723:] != bytes.fromhex(
            "80fa00742780fa06742280fa10741d80fa13741880fa0c740a80fa11740580fa0d753c488d3d1b2b"
            "0000eb07488d3d1a2b00004839fc752748833d152b000023751d803d46030000017514803d40030000"
            "01750b881539030000e9f4faffffe96cf4ffff0f20c0480d200004000f22c0e969fcffffba00450000"
            "eb0cba104d0000eb05ba1358000031c931f6488b0424e9fdf3ffffba0c530000eb05ba1141000031"
            "f6488b0c24488b442408e9e1f3ffff")
        or tss + 104 > len(data) or (gdt | idt | journal | tss) & 15
        or not 0 < paging < install < trigger < ud < ud_handler < gp < gp_handler < pf < pf_handler < df_handler < client_entry < replace < launch < dispatch < timing < irq < timer_handler < fx < recovery < len(code)
        or paging > 512 or max(install - paging, trigger - install, client_entry - trigger, timing - client_entry, irq - timing, fx - irq, recovery - fx, dma.DOMAIN - recovery, dma.IRQ - dma.DOMAIN, len(code) - dma.IRQ) > 2048
        or code[paging + 44:paging + 51] != b"\xb9\x80\x00\x00\xc0\x0f\x32"
        or code[paging + 152:paging + 169] != bytes.fromhex("488d3d6a4e000031c0b9000e0000f348ab")
        or code[paging + 227:paging + 232] != bytes.fromhex("480fbae83f")
        or code[launch:dispatch] != bytes.fromhex(
            "6a1b68f82f40006a026a23680000400031c031db31c931d231f631ff31ed"
            "4531c04531c94531d24531db4531e44531ed4531f64531ff48cf")
        or code[client_entry + 37:replace] != bytes.fromhex(
            "b9810000c031c0ba080000000f30b9820000c0488d05910000004889c248c1ea20"
            "0f30b9840000c0b80047040031d20f30b9800000c00f320fbae8000f30eb33")
        or client_entry + 63 + struct.unpack_from("<i", code, client_entry + 59)[0] != dispatch
        or code[dispatch:dispatch + 17] != bytes.fromhex("4989e3488d25c43b00004981fbf02f4000")
        or code[dispatch + 179:dispatch + 217] != bytes.fromhex("803d2e0d00000074144881ec00020000803d210d0000010f84850300006a1b41536a026a2351")
        or any(code[timing + n:timing + n + 18] != bytes.fromhex("535556574150415141524154415541564157")
               for n in (143, 267))
        or code[timing + 421:timing + 439] != bytes.fromhex("415f415e415d415c415a415941585f5e5d5b")
        or code[timing + 357:timing + 364] != bytes.fromhex("488d25ec370000")
        or code[timing + 410:timing + 417] != bytes.fromhex("488d25b7350000")
        or code[timing + 90:timing + 95] != bytes.fromhex("b900000100")
        or any(code[timing + n:timing + n + 15] != bytes.fromhex("0faee80f310faee848c1e2204809d0")
               for n in (59, 95, 285))
        or len(data) != 3040 or any(data[728:1264]) or any(data[2320:2344])
        or int.from_bytes(data[2344:2352], "little") != (0x10003 if probe in (8, 9, 12, 13) else 0) or any(data[1264:1296])
        or data[1296:2320] != (struct.pack("<H22xI484x", 0x37f, 0x1f80) * 2)
        or code[fx:fx + 62] != bytes.fromhex(
            "b8010000000fa281e20000000781fa000000070f85c4fcffff0f20c0a90c000000"
            "0f85b6fcffff0f20e0a9000004000f85a8fcffff480d000600000f22e0")
        or any(data[656:680])
        or data[680:728] != b"".join(struct.pack("<QBBB5x", *grant) for grant in (
            (0x10001, 0, 1, 7), (0x10002, 0, 2, 1), (0x20002, 1, 2, 2)))
        or any(code[end - 5:end + 2] != bytes.fromhex("31c94531db48cf") for end in (1524, 1567, 2056, 2077))
        or code[irq + 7:irq + 61] != bytes.fromhex(
            "b0ffe621e6a1b011e620e6a0b020e621b028e6a1b004e621b002e6a1b001e621e6a1"
            "b0ffe6a1b034e643b09ce640b02ee640b0fee621")
        or code[irq + 61:timer_handler] != bytes.fromhex(
            "6a1b68f82f400068020200006a23803dab09000000750a6800004000e98dfbffff"
            "6810024000e93f0100006a1b415368020200006a2351e973fcffff")
        or code[timer_handler:timer_handler + 9] != bytes.fromhex("fc505248837c241823")
        or code[timer_handler + 71:timer_handler + 75] != bytes.fromhex("b020e620")
        or code[timer_handler + 106:timer_handler + 110] != bytes.fromhex("5a5848cf")
        or code[recovery + 13:recovery + 19] != bytes.fromhex("586803024000")
        or code[2024:2032] != bytes.fromhex("48813c2443014000")
        or code[2058:2066] != bytes.fromhex("48813c2466014000")
        or code[2310:2340] != bytes.fromhex("48890593090000b0ffe621c6050509000004c605b309000000e949feffff")
        or code[2447:2484] != bytes.fromhex(
            "480fae05790b0000480fae0d710d0000e97bfeffff480fae05640d0000480fae0d5c0b0000")
        or code[install:install + 3] != b"\x0f\x01\x15"
        or code[install + 14:install + 21] != b"\x66\xb8\x38\x00\x0f\x00\xd8"
        or code[ud:ud_handler] != b"\x0f\x0b"
        or code[gp - 4:gp + 2] != b"\x66\xb8\x48\x00\x8e\xd8"
        or code[pf - 7:pf + 3] != bytes.fromhex("488d05052d0000488b00")
        or code[ud - 9:ud - 2] != bytes.fromhex("488d25462d0000")
    ):
        raise ValueError("tablas tempranas fuera de contrato")
    code_desc, data_desc = 0x00af9b000000ffff, 0x00cf93000000ffff
    if struct.unpack_from("<7Q", data, gdt) != (0, code_desc, data_desc, 0x00cff3000000ffff, 0x00affb000000ffff, code_desc, faults.SS_TEST if probe == 18 else data_desc):
        raise ValueError("GDT temprana distinta del contrato")
    pointers = struct.unpack_from("<HQHQ", data, gdt + gdt_size)
    if pointers != (gdt_size - 1, data_va + gdt, idt_size - 1, data_va + idt):
        raise ValueError("punteros de GDT o IDT invalidos")
    tss_va = data_va + tss
    desc = struct.pack(
        "<HHBBBBII", 103, tss_va & 0xffff, (tss_va >> 16) & 0xff,
        0x89, 0, (tss_va >> 24) & 0xff, tss_va >> 32, 0,
    )
    tss_body = bytes(4) + struct.pack("<Q", entry + 4 * PAGE_SIZE - 1536) + bytes(24) + struct.pack("<QQQ", ist_top, entry + 8 * PAGE_SIZE, entry + 4 * PAGE_SIZE - 1024) + bytes(42) + struct.pack("<H", 104)
    if data[gdt + 56:gdt + gdt_size] != desc or data[tss:tss + 104] != tss_body:
        raise ValueError("descriptor TSS o puntero IST1/IST2 fuera de contrato")
    handlers = {6: ud_handler, 8: df_handler, 13: gp_handler, 14: pf_handler, 32: timer_handler, 42: dma.HANDLER, **faults.HANDLERS}
    for vector in range(43):
        gate = data[idt + vector * 16:idt + (vector + 1) * 16]
        if vector not in handlers:
            if any(gate):
                raise ValueError(f"vector {vector} reservado en la IDT")
            continue
        low, selector, ist, attributes, mid, high, reserved = struct.unpack("<HHBBHII", gate)
        target = low | mid << 16 | high << 32
        # Variante exclusiva del banco. #GP no presente durante su propia entrega.
        attr = 0x0e if probe == 4 and vector == 13 else 0x8e
        if (selector, ist, attributes, reserved) != (8, {8: 2, 14: 1, 32: 3, 42: 3}.get(vector, 0), attr, 0) or target != entry + handlers[vector]:
            raise ValueError(f"puerta de vector {vector} distinta del contrato DPL0")
    if (any(data[journal:journal + 25]) or any(data[journal + 26:journal + 28])
            or data[journal + 28] != {6: 1, 7: 2, 8: 3, 9: 3, 10: 3, 12: 3, 13: 3, **dict.fromkeys(faults.CASES, 1)}.get(probe, 0) or data[journal + 29]
            or data[journal + 25] != {4: 1, 6: 5, 7: 5, 8: 5, 9: 5, 10: 5, 12: 5, 13: 5, authority.PROBE: 5, **dict.fromkeys(faults.CASES, 5)}.get(probe, probe)):
        raise ValueError("diario o selector de sonda distinto del contrato")
    return {
        "gdtr": [data_va + gdt, gdt_size - 1], "idtr": [data_va + idt, idt_size - 1],
        "journal": data_va + journal, "probe_data_offset": journal + 25,
        "tr": [0x38, tss_va, 103], "tss_busy_field": data_va + gdt + 56 + 5,
        "traps": {
            "ud": {"rip": entry + ud, "handler": entry + ud_handler, "vector": 6, "error": None},
            "gp": {"rip": entry + gp, "handler": entry + gp_handler, "vector": 13, "error": 0x48},
            "pf": {"rip": entry + pf, "handler": entry + pf_handler, "vector": 14,
                   "error": 0, "address": entry + 3 * PAGE_SIZE - 8},
            "client": {"rip": 0x400203, "handler": entry + pf_handler, "vector": 14,
                       "error": 5, "address": entry},
            "overflow": {"rip": entry + gp, "handler": entry + pf_handler, "vector": 14,
                         "error": 2, "address": entry + 3 * PAGE_SIZE - 8},
            "df": {"handler": entry + df_handler, "vector": 8, "error": 0},
        },
        "code_bytes": {"entry": paging, "memory": install - paging,
                       "cpu": trigger - install, "fault": client_entry - trigger, "abi": timing - client_entry, "time": irq - timing, "irq": fx - irq, "fx": recovery - fx, "recovery": dma.DOMAIN - recovery, "domain": dma.IRQ - dma.DOMAIN, "device_irq": 3723 - dma.IRQ, "sender_exception": len(code) - 3723},
    }


def elf_payload(image, module, *, probe=0):
    if probe not in (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 13, authority.PROBE, *faults.CASES):
        raise ValueError("selector de sonda fuera de contrato")
    header = struct.Struct("<16sHHIQQQIHHHHHH")
    ph = struct.Struct("<II6Q")
    if len(image) < header.size + 4 * ph.size:
        raise ValueError("ELF truncado")
    ident, kind, machine, version, entry, phoff, _, flags, ehsize, phsize, phnum, *_ = (
        header.unpack_from(image)
    )
    if (
        ident[:7] != b"\x7fELF\x02\x01\x01"
        or (kind, machine, version, flags) != (2, 62, 1, 0)
        or (ehsize, phoff, phsize, phnum) != (header.size, header.size, ph.size, 4)
    ):
        raise ValueError("formato de entrada ELF64 invalido")
    code, data, user, domain = (ph.unpack_from(image, phoff + index * phsize) for index in range(phnum))
    page = PAGE_SIZE
    for segment, required_flags in zip((code, data, user, domain), (5, 6, 4, 6)):
        kind, permissions, offset, address, physical, size, memory, alignment = segment
        if (kind, permissions) != (1, required_flags):
            raise ValueError("segmentos esperados RX, RW/NX, R/NX y RW/NX")
        if (
            not 0 < size <= memory
            or offset < page
            or offset + size > len(image)
            or offset % page
            or address % page
            or address != physical
            or alignment != page
        ):
            raise ValueError("segmento ELF fuera de contrato")
    _, _, code_off, code_va, _, code_size, code_mem, _ = code
    _, _, data_off, data_va, _, data_size, data_mem, _ = data
    if (
        entry != code_va
        or code_va != 0xffffffff80000000
        or code_size != code_mem
        or data_va != code_va + page
        or code_mem > page
        or code_off + code_size > data_off
    ):
        raise ValueError("entrada o mapa virtual fuera de contrato")
    _, _, user_off, user_va, _, user_size, user_mem, _ = user
    client = image[user_off:user_off + user_size]
    # Perfil cerrado del cliente Rust. La pila y el resto de la pagina RX llegan a cero.
    if (user_va != data_va + data_mem or user_off < data_off + data_size
            or user_size != 4 * page or user_mem != user_size):
        raise ValueError("reserva del cliente fuera de contrato")
    client_bytes = 2041
    if probe == authority.PROBE:
        authority.check_client(client[:page], module, image[code_off:code_off+code_size])
        continuations = [authority.RETURN]
        client_bytes = authority.SIZE
    elif probe in dma.USB_PROBES:
        client_bytes = module["usb_driver"]["bytes"]
        continuations = [0x403004]
    else:
        if probe in faults.CASES:
            client = faults.check_client(client, probe)
        if (client[0x4a2:0x4a6] != bytes.fromhex("f390ebfc")
                or sha256(client[:2041]) != module["client"]["binary_sha256"] or any(client[2041:page])):
            raise ValueError("cliente Rust fuera de contrato")
        continuations = []
        for item in Cs(CS_ARCH_X86, CS_MODE_64).disasm(client[:527], 0x400000):
            if item.mnemonic == "syscall":
                continuations.append(item.address + item.size)
        dispatch = module["early_cpu"]["dispatch"]
        if len(continuations) != 16:
            raise ValueError("cantidad de llamadas de usuario fuera de contrato")
        for index, address in enumerate(continuations):
            pos = dispatch + 23 + 9 * index + 4 * min(index, 2)
            if image[code_off + pos:code_off + pos + 7] != bytes.fromhex("4881f9") + struct.pack("<I", address):
                raise ValueError("retorno de SYSCALL fuera del cliente verificado")
    stack_bottom, stack_top = entry + 3 * page, entry + 4 * page
    ist_top = entry + 6 * page
    if (
        data_mem + 3 * page != module["data_bytes"]
        or module["stack_bytes"] != page or module["ist_stack_bytes"] != page
        or data_mem != 11 * page or data_size > page
        or module["df_stack_bytes"] != page or module["page_table_bytes"] != 7 * page
    ):
        raise ValueError("reserva de datos o pila fuera de contrato")
    payload = image[code_off:code_off + code_size]
    authority.check_policy(payload)
    dma.check_domain(image, module, user, domain, probe, payload)
    cpu = verify_early_cpu(
        payload, image[data_off:data_off + data_size], entry, data_va, module["early_cpu"], probe, ist_top
    )
    return payload, {
        "entry": entry,
        "irq_frame": module["irq_frame"],
        "code_file_offset": code_off,
        "data_file_offset": data_off,
        "data_bytes": module["data_bytes"],
        "data_mapped_bytes": module["data_bytes"],
        "stack_bottom": stack_bottom,
        "stack_top": stack_top,
        "ist_bottom": ist_top - page,
        "ist_top": ist_top,
        "df_bottom": entry + 7 * page,
        "df_top": entry + 8 * page,
        "page_table_bytes": 7 * page, "client_bytes": client_bytes, "syscall_returns": continuations, "client_reserved_bytes": user_mem,
        "early_cpu": cpu,
    }
