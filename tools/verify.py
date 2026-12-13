#!/usr/bin/env python3
"""Verificador de bytes del Ring 0 de BMO-X2 Remastered.

No confia en la fuente: lee el binario, lo desensambla con Capstone y lo
contrasta con kernel/manifest.json. Escribe Reports/ring0-<id>.json.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
from datetime import datetime, timezone
from pathlib import Path

if __package__ in (None, ""):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.core import authority
from tools.core import fault_contract as faults
from tools.core import domain_contract as dma
from tools.core.resources import source_lines
from capstone import (
    CS_AC_WRITE, CS_ARCH_X86, CS_GRP_CALL, CS_GRP_JUMP, CS_MODE_64,
    Cs, __version__ as capstone_version,
)
from capstone.x86 import (
    X86_OP_IMM, X86_OP_MEM, X86_OP_REG, X86_REG_CS, X86_REG_DS, X86_REG_ES,
    X86_REG_FS, X86_REG_GS, X86_REG_RIP, X86_REG_SS,
)

ROOT = Path(__file__).resolve().parents[1]
BASE = 0x1000
SELF_TEST_ALLOWED = ["cli", "hlt", "jmp"]
HASH_PATTERN = re.compile(r"[0-9a-f]{64}")
ID_PATTERN = re.compile(r"[a-z][a-z0-9_-]*")
SOURCE_PATH = re.compile(r"kernel/(?:[a-z][a-z0-9_]*/)+[a-z][a-z0-9_]*\.(?:asm|inc|ld)")
SPECIAL = {"sti", "in", "lfence", "rdtsc", "pop", "cpuid", "wrmsr", "cld", "cli", "hlt", "iretq", "lgdt", "lidt", "ltr", "out", "rdmsr", "ud2"}
REGULAR = {"movabs", "shl", "or", "bts", "add", "and", "cmp", "dec", "imul", "lea", "mov", "sar", "shr", "sub", "test", "xor"}
EARLY_CPU_FIELDS = (
    "gdt", "idt", "journal", "tss", "paging", "install", "trigger", "ud_trigger", "ud_handler",
    "gp_trigger", "gp_handler", "pf_trigger", "pf_handler", "df_handler", "client_entry", "replace", "launch", "dispatch", "time", "irq", "timer_handler", "fx", "recovery",
)
SEGMENT_REGS = {X86_REG_CS, X86_REG_DS, X86_REG_ES, X86_REG_FS, X86_REG_GS, X86_REG_SS}
PAGE_SIZE = 4096


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def relative(path: Path) -> str:
    return path.resolve().relative_to(ROOT.resolve()).as_posix()


def audit_bytes(data: bytes, allowed: list[str], max_bytes: int):
    """Devuelve la lista de errores y las instrucciones decodificadas."""
    errors: list[str] = []
    if not data:
        return ["binario vacio"], []
    if len(data) > max_bytes:
        errors.append(f"tamano {len(data)} supera el limite {max_bytes}")
    allowed_set = {name.lower() for name in allowed}
    decoder = Cs(CS_ARCH_X86, CS_MODE_64)
    decoder.detail = True
    instructions = list(decoder.disasm(data, BASE))
    decoded = sum(item.size for item in instructions)
    if decoded != len(data):
        errors.append(f"bytes sin decodificar: {len(data) - decoded}")
    for item in instructions:
        if item.mnemonic.lower() not in allowed_set:
            errors.append(
                f"instruccion no permitida en 0x{item.address - BASE:x}: {item.mnemonic}"
            )
    return errors, instructions


def self_test() -> int:
    cases = [
        ("valida", bytes.fromhex("FAF4EBFE"), 64, 0),
        ("syscall inyectado", bytes.fromhex("FAF4EBFE0F05"), 64, 1),
        ("truncada", bytes.fromhex("0F"), 64, 1),
        ("sobredimensionada", b"\x90" * 65, 64, 1),
    ]
    failures = 0
    for name, data, limit, expected in cases:
        errors, _ = audit_bytes(data, SELF_TEST_ALLOWED, limit)
        rejected = 1 if errors else 0
        ok = rejected == expected
        failures += 0 if ok else 1
        state = "GREEN" if ok else "RED"
        print(f"{state} autoprueba {name}: {'rechazada' if rejected else 'aceptada'}")
        for error in errors[:3]:
            print(f"      {error}")
        if len(errors) > 3:
            print(f"      ... {len(errors) - 3} errores mas")
    contract_cases = [
        ("salto al interior", "ebff", ["jmp"], [], {}, "destino de control invalido"),
        ("escritura sin declarar", "488907", ["mov"], [], {}, "acceso de memoria sin contrato"),
        ("carga de ES sin declarar", "8ec0", ["mov"], [], {}, "carga de segmento sin contrato"),
        (
            "puerto distinto", "e6e8", ["out"], [{"offset": 0, "bytes": "e6e9"}], {},
            "instrucciones especiales distintas del contrato",
        ),
        (
            "salto que omite CPU", "eb01f4f4", ["jmp", "hlt"],
            [{"offset": 2, "bytes": "f4"}, {"offset": 3, "bytes": "f4"}],
            {"early_cpu": {"journal": 320, "install": 2, "trigger": 3}},
            "salto entre modulos sin contrato",
        ),
    ]
    for name, blob, allowed, special, extra, expected in contract_cases:
        data = bytes.fromhex(blob)
        module = {
            "bytes": len(data), "binary_sha256": sha256(data), "max_bytes": len(data),
            "allowed": allowed, "writes": [], "special": special,
            **extra,
        }
        errors, _ = check_binary(data, module)
        ok = any(error.startswith(expected) for error in errors)
        failures += int(not ok)
        print(f"{'GREEN' if ok else 'RED'} autoprueba {name}: {'rechazada' if ok else errors}")
    return 0 if failures == 0 else 1


def validate_manifest(manifest):
    if not isinstance(manifest, dict):
        return ["manifiesto invalido"], []
    errors = []
    if manifest.get("schema") != 1:
        errors.append("esquema de manifiesto desconocido")
    if manifest.get("architecture") != "x86-64":
        errors.append("arquitectura distinta de x86-64")
    budgets = ("max_code_bytes", "max_data_bytes", "max_critical_code_bytes")
    if tuple(manifest.get(field) for field in budgets) != (8192, 57344, 4096):
        errors.append("presupuesto distinto del contrato de Ring 0")
    modules = manifest.get("modules")
    if not isinstance(modules, list) or not modules:
        errors.append("manifiesto sin modulos")
        return errors, []
    seen = set()
    for module in modules:
        if not isinstance(module, dict):
            errors.append("modulo invalido")
            continue
        module_id = module.get("id", "")
        if not isinstance(module_id, str) or not ID_PATTERN.fullmatch(module_id):
            errors.append(f"id de modulo invalido: {module_id!r}")
            continue
        if module_id in seen:
            errors.append(f"modulo repetido: {module_id}")
        seen.add(module_id)
        if module.get("profile") not in ("flat", "elf64"):
            errors.append(f"perfil invalido: {module_id}")
        if type(module.get("critical")) is not bool:
            errors.append(f"clasificacion critica invalida: {module_id}")
        includes = module.get("includes")
        if not isinstance(includes, list) or not all(kernel_source(item, ".inc") for item in includes):
            errors.append(f"includes invalidos: {module_id}")
        elif len(set(includes)) != len(includes):
            errors.append(f"includes repetidos: {module_id}")
        for field in ("writes", "special"):
            if not isinstance(module.get(field), list):
                errors.append(f"contrato {field} invalido: {module_id}")
        for field in ("source", "binary", "evidence"):
            if not isinstance(module.get(field), str) or not module[field]:
                errors.append(f"modulo sin campo {field}")
        if not isinstance(module.get("allowed"), list) or not module["allowed"] or not all(
            isinstance(name, str) and name for name in module["allowed"]
        ):
            errors.append(f"modulo sin instrucciones permitidas: {module_id}")
        cap = 8192 if module.get("profile") == "elf64" else 2048
        size = module.get("bytes")
        limit = module.get("max_bytes")
        if type(size) is not int or type(limit) is not int or not 0 < size <= limit <= cap:
            errors.append(f"presupuesto invalido: {module_id}")
        if not isinstance(module.get("binary_sha256"), str) or not HASH_PATTERN.fullmatch(
            module["binary_sha256"]
        ):
            errors.append(f"SHA-256 de referencia invalido: {module_id}")
        if module.get("profile") == "elf64":
            cpu = module.get("early_cpu")
            if not isinstance(cpu, dict) or not all(
                type(cpu.get(field)) is int and cpu[field] >= 0 for field in EARLY_CPU_FIELDS
            ):
                errors.append(f"layout de CPU invalido: {module_id}")
            if not kernel_source(module.get("linker_script"), ".ld"):
                errors.append(f"guion de enlace invalido: {module_id}")
            image_hash = module.get("image_sha256")
            if not isinstance(image_hash, str) or not HASH_PATTERN.fullmatch(image_hash):
                errors.append(f"SHA-256 de imagen invalido: {module_id}")
            for field in ("data_bytes", "stack_bytes", "ist_stack_bytes", "df_stack_bytes", "page_table_bytes"):
                if type(module.get(field)) is not int or module[field] <= 0:
                    errors.append(f"reserva invalida: {module_id}: {field}")
            if module.get("irq_frame") != dict(vector=32, ist=3, top_below_bsp=1024, cpu_bytes=40, saved_bytes=16):
                errors.append("marco de IRQ0 fuera de contrato")
            probe = module.get("authority", {})
            if (probe.get("sources") != authority.SOURCES or probe.get("bytes") != authority.SIZE
                    or not HASH_PATTERN.fullmatch(probe.get("binary_sha256", ""))):
                errors.append("sonda de autoridad invalida")
            driver = module.get("usb_driver", {})
            if (driver.get("sources") != dma.SOURCES or type(driver.get("bytes")) is not int
                    or not HASH_PATTERN.fullmatch(driver.get("tail_sha256", ""))
                    or not HASH_PATTERN.fullmatch(driver.get("binary_sha256", ""))):
                errors.append("driver xHCI invalido")
            client = module.get("client", {})
            if (client.get("source") != "ring3/probes/first.rs" or client.get("bytes") != 2041
                    or client.get("hid") != "ring3/drivers/usb-hid-boot/src/lib.rs"
                    or client.get("stack_bytes") != 2 * PAGE_SIZE
                    or not HASH_PATTERN.fullmatch(client.get("binary_sha256", ""))):
                errors.append("cliente Rust fuera de contrato")
            if not module.get("negative"):
                errors.append(f"caso negativo invalido: {module_id}")
        else:
            try:
                negative = bytes.fromhex(module.get("negative_hex", ""))
            except (TypeError, ValueError):
                negative = b""
            if not negative:
                errors.append(f"caso negativo invalido: {module_id}")
        if not kernel_source(module.get("source"), ".asm"):
            errors.append(f"fuente invalida: {module_id}")
    return errors, modules


def kernel_source(name, suffix):
    if not isinstance(name, str) or not SOURCE_PATH.fullmatch(name) or not name.endswith(suffix):
        return False
    path = (ROOT / name).resolve()
    return path.is_relative_to(ROOT / "kernel") and path.is_file()


def verify_dependencies(module, run_dir):
    assembly = [module["source"], *module["includes"]]
    if run_dir is not None:
        dependencies = run_dir / f"{module['id']}.d"
        if not dependencies.is_file():
            raise ValueError("falta el listado de dependencias de NASM")
        target, separator, body = dependencies.read_text(encoding="ascii").partition(":")
        observed = body.replace("\\\n", "").split()
        if not separator or target.strip() != module["id"] or set(observed) != set(assembly):
            raise ValueError("dependencias de NASM distintas del manifiesto")
    paths = assembly + ([module["linker_script"]] if "linker_script" in module else [])
    if "client" in module:
        paths.extend(authority.SOURCES)
        paths.extend(dma.SOURCES)
        paths.extend((module["client"]["source"], module["client"]["hid"]))
    return {path: sha256((ROOT / path).read_bytes()) for path in paths}


def audit_contract(instructions, module):
    errors = []
    writes = []
    special = []
    starts = {item.address for item in instructions}
    cpu = module.get("early_cpu")
    journal = BASE + PAGE_SIZE + cpu["journal"] if cpu else None
    journal_writes = (
        {(journal, 8): "fault_rip", (journal + 8, 8): "fault_error",
         (journal + 16, 8): "fault_address", (journal + 24, 1): "fault_vector",
         (journal + 26, 1): "client_index", (journal + 27, 1): "event_ready",
         (journal + 168, 8): "local_token", (journal + 178, 1): "local_rights", (journal + 194, 1): "receive_rights",
         (journal + 210, 1): "send_rights", (journal + 29, 1): "peer_phase",
         (journal + 144, 8): "started", (journal + 152, 8): "expired_ticks",
         (journal + 160, 8): "signal_ticks", (journal + 752, 8): "deadline_ticks",
         (journal + 760, 8): "irq_count", (journal + 768, 8): "irq_rip",
         (journal + 1808, 8): "peer_fault_rip", (journal + 1816, 8): "peer_fault_error",
         (journal + 1824, 8): "peer_fault_address"} if cpu else {}
    )
    paging = cpu.get("paging") if cpu else None
    table_slots = {
        BASE + page * PAGE_SIZE + slot * 8: f"{name}_{slot}"
        for page, name, slots in ((5, "pml4", [0, 511]), (6, "pdpt", [510]),
                                  (7, "pd", [0]), (8, "pt", [0, 1, 3, 5, 7, 11]),
                                  (9, "user_pdpt", [0]), (10, "user_pd", [2]), (11, "user_pt", [0, 2]))
        for slot in slots
    }
    paging_cr = {
        0: b"\x41\x0f\x20\xdc", 16: b"\x0f\x20\xe0",
        30: b"\x0f\x20\xc0", 368: b"\x41\x0f\x22\xdd",
    }
    for item in instructions:
        offset = item.address - BASE
        exact = {"offset": offset, "bytes": item.bytes.hex()}
        operands = item.operands
        memory = [operand for operand in operands if operand.type == X86_OP_MEM]
        if item.group(CS_GRP_CALL) or item.group(CS_GRP_JUMP):
            if len(operands) != 1 or operands[0].type != X86_OP_IMM or operands[0].imm not in starts:
                errors.append(f"destino de control invalido en {offset:#x}")
            elif cpu and not early_control_edge(offset, operands[0].imm - BASE, item.mnemonic, cpu):
                errors.append(f"salto entre modulos sin contrato en {offset:#x}")
            if item.group(CS_GRP_CALL):
                writes.append(exact | {"width": 8, "region": "boot_stack"})
        elif item.mnemonic in ("fxsave64", "fxrstor64"):
            slots = {2434: 1296, 2447: 1296, 2455: 1808, 2468: 1808, 2476: 1296, 2489: 1808}
            if (offset not in slots or len(memory) != 1 or memory[0].mem.base != X86_REG_RIP
                    or memory[0].mem.index or memory[0].mem.segment
                    or offset + item.size + memory[0].mem.disp != PAGE_SIZE + slots[offset]
                    or (item.mnemonic == "fxsave64") != (offset in (2447, 2468))):
                errors.append(f"estado extendido fuera de contrato en {offset:#x}")
            else:
                special.append(exact)
                if item.mnemonic == "fxsave64":
                    writes.append(exact | {"width": 512, "region": "fx_receiver" if offset == 2447 else "fx_sender"})
        elif item.mnemonic in SPECIAL:
            special.append(exact)
            if cpu and item.mnemonic == "ud2" and offset == cpu.get("ud_trigger"):
                writes.append(exact | {"width": 40, "region": "exception_frame"})
            if item.mnemonic == "ltr":
                writes.append(exact | {"width": 1, "region": "tss_busy_field"})
        elif any(
            operand.type == X86_OP_REG and item.reg_name(operand.reg).startswith(("cr", "dr"))
            for operand in operands
        ):
            if (
                cpu and offset == cpu.get("pf_handler") and item.bytes == b"\x0f\x20\xd6"
                or cpu and offset == cpu.get("replace", -100) + 14 and item.bytes == bytes.fromhex("0f20d8")
                or cpu and offset == cpu.get("replace", -100) + 36 and item.bytes == bytes.fromhex("0f22d8")
                or cpu and offset - cpu.get("time", -10000) in (168, 325) and item.bytes == bytes.fromhex("0f20d8")
                or cpu and offset - cpu.get("time", -10000) in (190, 347) and item.bytes == bytes.fromhex("0f22d8")
                or cpu and item.bytes.hex() == {2397: "0f20c0", 2411: "0f20e0", 2431: "0f22e0", 3823: "0f20c0", 3832: "0f22c0"}.get(offset)
                or cpu and item.bytes.hex() == dma.CR3.get(offset)
                or paging is not None and item.bytes == paging_cr.get(offset - paging)
            ):
                special.append(exact)
            else:
                errors.append(f"acceso a registro de control sin contrato en {offset:#x}")
        elif any(
            operand.type == X86_OP_REG and operand.reg in SEGMENT_REGS and operand.access & CS_AC_WRITE
            for operand in operands
        ):
            if cpu and offset == cpu.get("gp_trigger") and item.bytes == b"\x8e\xd8":
                special.append(exact)
                writes.append(exact | {"width": 48, "region": "gp_or_df_frame"})
            else:
                errors.append(f"carga de segmento sin contrato en {offset:#x}")
        elif item.mnemonic == "rep stosd" and len(memory) == 1 and memory[0].size == 4:
            writes.append(exact | {"width": 4, "region": "framebuffer"})
        elif paging is not None and offset == paging + 166 and item.bytes == b"\xf3\x48\xab":
            writes.append(exact | {"width": 8, "count": 3584, "region": "page_tables"})
        elif item.mnemonic == "push" and cpu and offset >= cpu["launch"] and not memory:
            region = "iret_frame"
            if cpu["time"] <= offset < cpu["irq"]:
                region = "peer_stack"
            if cpu["timer_handler"] <= offset < cpu["fx"]:
                region = "irq_stack"
            writes.append(exact | {"width": 8, "region": region})
        elif item.mnemonic not in REGULAR:
            errors.append(f"semantica aun no auditada en {offset:#x}: {item.mnemonic}")
        elif item.mnemonic != "lea":
            if cpu and offset == cpu.get("pf_trigger") and item.bytes == b"\x48\x8b\x00":
                writes.append(exact | {"width": 48, "region": "ist_frame"})
            for operand in memory:
                if operand.access and not operand.access & CS_AC_WRITE:
                    continue
                target = item.address + item.size + operand.mem.disp
                region = journal_writes.get((target, operand.size))
                in_paging = paging is not None and paging <= offset < cpu["install"]
                if (cpu and table_slots.get(target) == "user_pt_2" and
                        (offset == cpu.get("replace", -100) + 29 or offset - cpu.get("time", -10000) in (183, 340))):
                    region = "user_pt_2" if operand.size == 8 else None
                if cpu and offset == 3807 and target == BASE + PAGE_SIZE + 542 and operand.size == 1:
                    region = "sender_vector"
                elif cpu and offset >= dma.DOMAIN:
                    region = dma.WRITES.get(target - BASE) if operand.size == 8 else None
                if in_paging:
                    region = table_slots.get(target) if operand.size == 8 else None
                if (
                    item.mnemonic == "mov" and operand.access == CS_AC_WRITE
                    and operand.mem.base == X86_REG_RIP and not operand.mem.index
                    and not operand.mem.segment and region
                    and (in_paging or offset >= cpu["df_handler"])
                ):
                    writes.append(exact | {"width": operand.size, "region": region})
                else:
                    errors.append(f"acceso de memoria sin contrato en {offset:#x}")
    if writes != module["writes"]:
        errors.append("escrituras distintas del contrato")
    if special != module["special"]:
        errors.append("instrucciones especiales distintas del contrato")
    return errors


def early_control_edge(source, target, mnemonic, cpu):
    install, trigger = cpu["install"], cpu["trigger"]
    paging = cpu.get("paging", install)
    if (source, target) in dma.EDGES:
        return True
    if source < paging:
        return target < paging or (target == paging and mnemonic == "jmp")
    if source < install:
        return paging <= target < install
    if source < trigger:
        return install <= target < trigger or (target == trigger and mnemonic == "jmp")
    if "client_entry" not in cpu:
        return target >= trigger
    boundaries = [cpu[name] for name in ("client_entry", "time", "irq", "fx", "recovery", "domain", "device_irq", "sender_exception")]
    if target >= trigger and all((source < edge) == (target < edge) for edge in boundaries):
        return True
    # Lista cerrada de cruces observables en el ELF. Incluye errores y retornos.
    return (source, target) in {
        (840, 3723), (3813, 2526), (3818, 859), (2442, 3823), (3867, 797), (3895, 797),
        (658, 2372), (1013, 2489), (1276, 2183), (1343, 1576), (1373, 1788),
        (1583, 1544), (1588, 1544), (1593, 1535), (1602, 1535), (1607, 1526), (1616, 1544),
        (1633, 1569), (1702, 1569), (1714, 1526), (1783, 2447), (1795, 1544), (1808, 1544),
        (1818, 1544), (1828, 1535), (1837, 1535), (1947, 2468), (1959, 1569), (2032, 1569),
        (2045, 1526), (2066, 1569), (2168, 1034), (2178, 2502), (2195, 1291), (2209, 1569),
        (2222, 1569), (2235, 1569), (2335, 1901), (2347, 967), (2367, 859), (2391, 1569),
        (2405, 1569), (2419, 1569), (2463, 2079), (2484, 2624), (2497, 1952),
        (2509, 1034), (2521, 1034), (2542, 859), (2594, 1901), (2606, 2340),
        (2619, 859), (2631, 1997), (2646, 1997),
    }


def check_binary(data, module):
    errors, instructions = audit_bytes(data, module["allowed"], module["max_bytes"])
    errors.extend(audit_contract(instructions, module))
    if len(data) != module["bytes"]:
        errors.append(f"se esperaban {module['bytes']} bytes")
    if sha256(data) != module["binary_sha256"]:
        errors.append("SHA-256 distinto del manifiesto")
    return errors, instructions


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


def verify_module(module, run_dir):
    errors = []
    source = (ROOT / module["source"]).resolve()
    if run_dir is None:
        binary = (ROOT / module["binary"]).resolve()
        evidence = (ROOT / module["evidence"]).resolve()
        evidence_root = ROOT / "Reports"
    else:
        extension = "elf" if module["profile"] == "elf64" else "bin"
        binary = (run_dir / f"{module['id']}.{extension}").resolve()
        evidence = (run_dir / f"{module['id']}.json").resolve()
        evidence_root = run_dir
    for path, label in ((source, "fuente"), (binary, "binario")):
        if not path.is_file():
            errors.append(f"{label} inexistente: {path}")
        if not path.is_relative_to(ROOT):
            errors.append(f"{label} fuera del proyecto: {path}")
    if not evidence.is_relative_to(evidence_root):
        errors.append(f"evidencia fuera de {evidence_root}")
    if errors:
        return errors, None
    try:
        dependency_hashes = verify_dependencies(module, run_dir)
    except ValueError as error:
        return [str(error)], None
    data = binary.read_bytes()
    source_data = source.read_bytes()
    layout = {}
    boot_report = {}
    if module["profile"] == "elf64":
        image = data
        try:
            data, layout = elf_payload(image, module)
        except ValueError as error:
            return [str(error)], None
        if sha256(image) != module["image_sha256"]:
            return ["SHA-256 de imagen distinto del manifiesto"], None
        malformed = bytearray(image)
        struct.pack_into("<I", malformed, 68, 7)
        try:
            elf_payload(malformed, module)
        except ValueError as error:
            rwx_error = str(error)
        else:
            return ["el verificador ELF acepto codigo RWX"], None
        negatives = {"rwx": rwx_error}
        for field, delta, name in (("domain", 363, "wrong_iommu_control"),
                                   ("sender_exception", 2, "wrong_fault_vector"),
                                   ("sender_exception", 54, "wrong_fault_frame"),
                                   ("sender_exception", 63, "wrong_fault_cs"),
                                   ("sender_exception", 72, "wrong_fault_owner"),
                                   ("sender_exception", 81, "wrong_fault_phase"),
                                   ("device_irq", 266, "missing_sti"),
                                   ("device_irq", 314, "missing_slave_eoi"),
                                   ("dispatch", 26, "wrong_syscall_return"),
                                   ("launch", 1, "wrong_user_ss"),
                                   ("sender_exception", 105, "missing_ne"),
                                   ("sender_exception", 107, "wrong_am"),
                                   ("fx", 56, "wrong_xm"),
                                   ("recovery", 15, "wrong_sender_target"),
                                   ("fx", 25, "wrong_fx_control"),
                                   ("irq", 59, "wrong_irq_mask"),
                                   ("irq", 68, "wrong_sender_flags"),
                                   ("timer_handler", 71, "wrong_eoi"),
                                   ("timer_handler", 117, "timer_left_unmasked"),
                                   ("dispatch", 404, "changed_generation"),
                                   ("dispatch", 217, "truncated_selector"),
                                   ("dispatch", 234, "truncated_token"),
                                   ("dispatch", 265, "receive_extra_right"),
                                   ("dispatch", 283, "sender_token"),
                                   ("dispatch", 295, "sender_extra_right"),
                                   ("dispatch", 315, "bypass_local_owner"),
                                   ("dispatch", 341, "recycled_rights"),
                                   ("dispatch", 356, "missing_revoke_right"),
                                   ("dispatch", 360, "truncated_argument"),
                                   ("dispatch", 369, "truncated_operation"),
                                   ("time", 7, "wrong_receiver_context"),
                                   ("time", 219, "wrong_sender_context"),
                                   ("fx", 79, "aliased_fx_save"),
                                   ("time", 452, "wrong_receiver_return"),
                                   ("time", 410, "wrong_sender_stack"),
                                   ("time", 90, "unbounded_poll"),
                                   ("time", 143, "wrong_saved_register"),
                                   ("paging", 157, "wrong_table_base")):
            malformed = bytearray(image)
            mask = {"truncated_selector": 8, "truncated_token": 8, "truncated_argument": 8,
                    "truncated_operation": 8, "receive_extra_right": 2, "recycled_rights": 2,
                    "missing_revoke_right": 4, "missing_ne": 32, "wrong_am": 4, "wrong_xm": 4}.get(name, 1)
            malformed[layout["code_file_offset"] + module["early_cpu"][field] + delta] ^= mask
            try:
                elf_payload(malformed, module)
            except ValueError as error:
                negatives[name] = str(error)
            else:
                return [f"el verificador acepto {name}"], None
        for delta, name in ((0, "dirty_dte"), (4096, "extra_dma_leaf"), (8192, "dirty_dma_buffer")):
            malformed = bytearray(image)
            malformed[struct.unpack_from("<Q", image, 240)[0] + delta] ^= 1
            try:
                elf_payload(malformed, module)
            except ValueError as error:
                negatives[name] = str(error)
            else:
                return [f"el verificador acepto {name}"], None
        for delta, name in ((2344, "implicit_dma_authority"), (1296, "dirty_fx_state"), (690, "local_rights"), (704, "wrong_owner"), (722, "sender_can_wait"),
                            (691, "reserved_grant_byte"), (696, "duplicate_token"), (690, "revoke_removed")):
            malformed = bytearray(image)
            malformed[layout["data_file_offset"] + delta] ^= {"duplicate_token": 3, "revoke_removed": 4}.get(name, 1)
            try:
                elf_payload(malformed, module)
            except ValueError as error:
                negatives[name] = str(error)
            else:
                return [f"el verificador acepto {name}"], None
        malformed = bytearray(image)
        malformed[struct.unpack_from("<Q", image, 184)[0] + PAGE_SIZE] = 1
        try:
            elf_payload(malformed, module)
        except ValueError as error:
            negatives["dirty_client_stack"] = str(error)
        else:
            return ["el verificador acepto una pila de usuario sucia"], None
        for vector, name in ((0, "de"), (12, "ss"), (16, "mf"), (17, "ac"), (19, "xm"),
                             (6, "ud"), (8, "df"), (13, "gp"), (14, "pf"), (32, "timer"), (42, "device")):
            malformed = bytearray(image)
            malformed[layout["data_file_offset"] + module["early_cpu"]["idt"] + vector * 16 + 5] = 0xee
            try:
                elf_payload(malformed, module)
            except ValueError as error:
                negatives[f"{name}_dpl3"] = str(error)
            else:
                return [f"el verificador ELF acepto la puerta #{name.upper()} con DPL3"], None
        malformed = bytearray(image)
        struct.pack_into("<Q", malformed, layout["data_file_offset"] + module["early_cpu"]["tss"] + 36,
                         layout["stack_top"])
        try:
            elf_payload(malformed, module)
        except ValueError as error:
            negatives["ist1_stack_alias"] = str(error)
        else:
            return ["el verificador ELF acepto IST1 dentro de la pila BSP"], None
        malformed = bytearray(image)
        malformed[layout["data_file_offset"] + module["early_cpu"]["idt"] + 14 * 16 + 4] = 0
        try:
            elf_payload(malformed, module)
        except ValueError as error:
            negatives["pf_ist_disabled"] = str(error)
        else:
            return ["el verificador ELF acepto #PF sin IST1"], None
        malformed = bytearray(image)
        struct.pack_into("<Q", malformed, layout["data_file_offset"] + module["early_cpu"]["tss"] + 44,
                         layout["ist_top"])
        try:
            elf_payload(malformed, module)
        except ValueError as error:
            negatives["ist2_stack_alias"] = str(error)
        else:
            return ["el verificador ELF acepto IST2 dentro de IST1"], None
        for offset, name in ((module["early_cpu"]["tss"] + 4, "rsp0_stack_alias"),
                             (module["early_cpu"]["tss"] + 52, "ist3_stack_alias"),
                             (module["early_cpu"]["idt"] + 32 * 16 + 4, "irq_ist_disabled")):
            malformed = bytearray(image)
            pos = layout["data_file_offset"] + offset
            if name in ("ist3_stack_alias", "rsp0_stack_alias"):
                struct.pack_into("<Q", malformed, pos, layout["stack_top"])
            else:
                malformed[pos] = 0
            try:
                elf_payload(malformed, module)
            except ValueError as error:
                negatives[name] = str(error)
            else:
                return [f"el verificador acepto {name}"], None
        boot_report = {"authority_bytes": authority.SIZE, "image_sha256": sha256(image), "layout": layout, "negative": negatives}
    errors, instructions = check_binary(data, module)
    if not boot_report:
        negative_errors, _ = check_binary(bytes.fromhex(module["negative_hex"]), module)
        if not negative_errors:
            errors.append("el caso negativo fue aceptado")
        boot_report = {"negative": {"hex": module["negative_hex"], "errors": negative_errors}}
    report = {
        "schema": 1,
        "module": module["id"],
        "result": "RED" if errors else "GREEN",
        "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": relative(source),
        "binary": relative(binary),
        "source_sha256": sha256(source_data),
        "dependency_sha256": dependency_hashes,
        "binary_sha256": sha256(data),
        "bytes": len(data),
        "capstone": capstone_version,
        **boot_report,
        "max_bytes": int(module["max_bytes"]),
        "allowed": module["allowed"],
        "writes": module["writes"],
        "special": module["special"],
        "instructions": [
            {
                "offset": item.address - BASE,
                "bytes": item.bytes.hex().upper(),
                "mnemonic": item.mnemonic,
                "operands": item.op_str,
            }
            for item in instructions
        ],
        "limits": module.get("limits", ""),
        "errors": errors,
    }
    evidence.parent.mkdir(parents=True, exist_ok=True)
    evidence.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    return errors, report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", default=str(ROOT / "kernel/manifest.json"))
    parser.add_argument("--only", help="id de un solo modulo")
    parser.add_argument("--profile", choices=("flat", "elf64"))
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--check-manifest", action="store_true")
    parser.add_argument("--run-dir", type=Path, help="directorio de artefactos de HOST")
    args = parser.parse_args()

    if args.self_test:
        return self_test()

    source_lines(ROOT)
    manifest = read_json(Path(args.manifest))
    errors, modules = validate_manifest(manifest)
    if errors:
        for error in errors:
            print(f"RED {error}")
        return 1
    if args.check_manifest:
        return 0
    run_dir = args.run_dir.resolve() if args.run_dir else None
    if run_dir is not None and (
        run_dir.parent != ROOT / "build" / "host" or not run_dir.is_dir()
    ):
        parser.error("--run-dir debe ser una corrida existente en build/host")

    selected = [
        m for m in modules
        if (not args.only or m["id"] == args.only) and (not args.profile or m["profile"] == args.profile)
    ]
    if not selected:
        print(f"RED modulo inexistente: {args.only}")
        return 1

    failed = 0
    total = 0
    total_data = 0
    critical_bytes = 0
    for module in selected:
        module_errors, report = verify_module(module, run_dir)
        if report is not None:
            total += report["bytes"]
            total_data += report.get("layout", {}).get("data_mapped_bytes", 0)
            if module["critical"]:
                critical_bytes += report["bytes"]
            state = report["result"]
            print(
                f"{state} {report['module']} {report['bytes']} bytes "
                f"sha256={report['binary_sha256']}"
            )
        for error in module_errors:
            print(f"      {error}")
        if module_errors:
            failed += 1

    if total > int(manifest.get("max_code_bytes", 0)):
        print(f"RED codigo total {total} supera {manifest['max_code_bytes']}")
        failed += 1
    if total_data > manifest["max_data_bytes"]:
        print(f"RED datos mapeados {total_data} superan {manifest['max_data_bytes']}")
        failed += 1
    if critical_bytes > manifest["max_critical_code_bytes"]:
        print(f"RED codigo critico {critical_bytes} supera {manifest['max_critical_code_bytes']}")
        failed += 1
    if not failed and not args.only:
        print(f"GREEN host: {total} bytes de codigo y {total_data} de datos mapeados")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
