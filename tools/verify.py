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

from capstone import CS_ARCH_X86, CS_MODE_64, Cs, __version__ as capstone_version

ROOT = Path(__file__).resolve().parents[1]
BASE = 0x1000
SELF_TEST_ALLOWED = ["cli", "hlt", "jmp"]
HASH_PATTERN = re.compile(r"[0-9a-f]{64}")
ID_PATTERN = re.compile(r"[a-z][a-z0-9_-]*")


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
    return 0 if failures == 0 else 1


def validate_manifest(manifest):
    if not isinstance(manifest, dict):
        return ["manifiesto invalido"], []
    errors = []
    if manifest.get("schema") != 1:
        errors.append("esquema de manifiesto desconocido")
    if manifest.get("architecture") != "x86-64":
        errors.append("arquitectura distinta de x86-64")
    if manifest.get("max_code_bytes") != 8192 or manifest.get("max_data_bytes") != 16384:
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
        for field in ("source", "binary", "evidence"):
            if not isinstance(module.get(field), str) or not module[field]:
                errors.append(f"modulo sin campo {field}")
        if not isinstance(module.get("allowed"), list) or not module["allowed"] or not all(
            isinstance(name, str) and name for name in module["allowed"]
        ):
            errors.append(f"modulo sin instrucciones permitidas: {module_id}")
        cap = 512 if module_id == "entry" else 2048
        size = module.get("bytes")
        limit = module.get("max_bytes")
        if type(size) is not int or type(limit) is not int or not 0 < size <= limit <= cap:
            errors.append(f"presupuesto invalido: {module_id}")
        if not isinstance(module.get("binary_sha256"), str) or not HASH_PATTERN.fullmatch(
            module["binary_sha256"]
        ):
            errors.append(f"SHA-256 de referencia invalido: {module_id}")
        if module.get("profile") == "elf64":
            image_hash = module.get("image_sha256")
            if not isinstance(image_hash, str) or not HASH_PATTERN.fullmatch(image_hash):
                errors.append(f"SHA-256 de imagen invalido: {module_id}")
            for field in ("data_bytes", "stack_bytes"):
                if type(module.get(field)) is not int or module[field] <= 0:
                    errors.append(f"reserva invalida: {module_id}: {field}")
            if not module.get("negative"):
                errors.append(f"caso negativo invalido: {module_id}")
        else:
            try:
                negative = bytes.fromhex(module.get("negative_hex", ""))
            except (TypeError, ValueError):
                negative = b""
            if not negative:
                errors.append(f"caso negativo invalido: {module_id}")
        source = module.get("source")
        if isinstance(source, str) and source:
            source_path = (ROOT / source).resolve()
            if not source_path.is_relative_to(ROOT / "kernel") or not source_path.is_file():
                errors.append(f"fuente invalida: {module_id}")
    return errors, modules


def check_binary(data, module):
    errors, instructions = audit_bytes(data, module["allowed"], module["max_bytes"])
    if len(data) != module["bytes"]:
        errors.append(f"se esperaban {module['bytes']} bytes")
    if sha256(data) != module["binary_sha256"]:
        errors.append("SHA-256 distinto del manifiesto")
    return errors, instructions


def elf_payload(image, module):
    header = struct.Struct("<16sHHIQQQIHHHHHH")
    ph = struct.Struct("<II6Q")
    if len(image) < header.size + 2 * ph.size:
        raise ValueError("ELF truncado")
    ident, kind, machine, version, entry, phoff, _, flags, ehsize, phsize, phnum, *_ = (
        header.unpack_from(image)
    )
    if (
        ident[:7] != b"\x7fELF\x02\x01\x01"
        or (kind, machine, version, flags) != (2, 62, 1, 0)
        or (ehsize, phoff, phsize, phnum) != (header.size, header.size, ph.size, 2)
    ):
        raise ValueError("formato de entrada ELF64 invalido")
    code, data = (ph.unpack_from(image, phoff + index * phsize) for index in range(phnum))
    page = 4096
    for segment, required_flags in zip((code, data), (5, 6)):
        kind, permissions, offset, address, physical, size, memory, alignment = segment
        if (kind, permissions) != (1, required_flags):
            raise ValueError("segmentos esperados RX y RW/NX")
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
    stack_top = data_va + data_mem
    stack_bottom = stack_top - module["stack_bytes"]
    if (
        data_mem != module["data_bytes"]
        or stack_bottom != ((data_va + data_size + 15) & ~15)
        or stack_top % 16
    ):
        raise ValueError("reserva de datos o pila fuera de contrato")
    return image[code_off:code_off + code_size], {
        "entry": entry,
        "code_file_offset": code_off,
        "data_file_offset": data_off,
        "data_bytes": data_mem,
        "data_mapped_bytes": (data_mem + page - 1) & ~(page - 1),
        "stack_bottom": stack_bottom,
        "stack_top": stack_top,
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
            boot_report = {"image_sha256": sha256(image), "layout": layout, "negative": str(error)}
        else:
            return ["el verificador ELF acepto codigo RWX"], None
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
        "binary_sha256": sha256(data),
        "bytes": len(data),
        "capstone": capstone_version,
        **boot_report,
        "max_bytes": int(module["max_bytes"]),
        "allowed": module["allowed"],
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
    for module in selected:
        module_errors, report = verify_module(module, run_dir)
        if report is not None:
            total += report["bytes"]
            total_data += report.get("layout", {}).get("data_mapped_bytes", 0)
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
    if not failed and not args.only:
        print(f"GREEN host: {total} bytes de codigo y {total_data} de datos mapeados")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
