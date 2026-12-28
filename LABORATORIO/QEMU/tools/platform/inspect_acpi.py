"""Inventario de lectura del anfitrion. No guarda tablas crudas ni concede recursos."""
import argparse
import ctypes
import hashlib
import json
import struct
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROVIDER = int.from_bytes(b"ACPI", "big")
NAMES = ("APIC", "IVRS", "MCFG", "FACP", "HPET")
SOURCE = "ring3/probes/madt.rs"
ADAPTER = "tools/platform/madt_host.rs"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read(fn, *params):
    size = fn(*params, None, 0)
    if not 0 < size <= 65536:
        raise ValueError("consulta ACPI fallida o fuera del limite")
    data = ctypes.create_string_buffer(size)
    if fn(*params, data, size) != size:
        raise ValueError("la tabla cambio durante la consulta")
    return data.raw


def collect():
    dll = ctypes.WinDLL("kernel32", use_last_error=True)
    names = read(dll.EnumSystemFirmwareTables, PROVIDER)
    if len(names) % 4:
        raise ValueError("directorio incompleto")
    entries = [names[i:i+4] for i in range(0, len(names), 4)]
    tables = {}
    for name in NAMES:
        key = name.encode("ascii")
        if entries.count(key) != 1:
            raise ValueError(f"{name} ausente o ambigua para este perfil")
        data = read(dll.GetSystemFirmwareTable, PROVIDER, int.from_bytes(key, "little"))
        if (len(data) < 36 or data[:4] != key or int.from_bytes(data[4:8], "little") != len(data)
                or sum(data) % 256):
            raise ValueError(f"{name} corrupta")
        tables[name] = data
    return tables


def describe(text):
    result = {"io": [], "isa": [], "all_cpu_nmi": []}
    for line in text.splitlines():
        kind, *fields = line.split()
        values = list(map(int, fields))
        if kind == "io":
            ident, address, base = values
            result[kind].append(dict(id=ident, address=hex(address), gsi_base=base))
        elif kind == "nmi":
            lint, flags = values
            result["all_cpu_nmi"].append(dict(lint=lint, flags=flags))
        elif kind == "isa":
            irq, gsi, flags = values
            result[kind].append(dict(irq=irq, gsi=gsi, flags=flags))
        else:
            result[kind] = hex(values[0]) if kind == "lapic" else values[0]
    return result


def executable_bytes(obj):
    # Secciones SHF_EXECINSTR del objeto ELF64 sin enlazar.
    sections = struct.unpack_from("<Q", obj, 40)[0]
    stride, count = struct.unpack_from("<HH", obj, 58)
    if obj[:6] != b"\x7fELF\x02\x01" or stride != 64 or sections + stride*count > len(obj):
        raise ValueError("objeto Rust invalido")
    sizes = [struct.unpack_from("<II4Q", obj, sections+i*stride) for i in range(count)]
    total = sum(size for _, _, flags, _, _, size in sizes if flags & 4)
    if not total:
        raise ValueError("objeto vacio")
    return total


def run(output):
    def compile_source(source, *args):
        subprocess.run(["rustc", "--edition", "2024", "-Dwarnings", source, *args], cwd=ROOT, check=True)

    tests, adapter, obj = (output / name for name in ("test.exe", "inspect.exe", "madt.o"))
    compile_source(SOURCE, "--test", "-o", tests)
    subprocess.run([tests], check=True)
    compile_source(SOURCE, "--crate-type=lib", "--target=x86_64-unknown-none", "-Copt-level=z",
                   "-Cpanic=abort", "--emit=obj", "-o", obj)
    compile_source(ADAPTER, "-o", adapter)
    tables = collect()
    inventory = describe(subprocess.check_output([adapter], input=tables["APIC"]).decode("ascii"))
    if collect() != tables:
        raise ValueError("inventario inestable")
    return dict(state="host", source="GetSystemFirmwareTable", kernel_delta_bytes=0,
                tables={name: dict(bytes=len(data), sha256=digest(data), revision=data[8])
                        for name, data in tables.items()},
                madt=inventory, permissions=[], unlinked_rx_bytes=executable_bytes(obj.read_bytes()),
                rustc=subprocess.check_output(["rustc", "--version"], text=True).strip(),
                sources={name: digest((ROOT/name).read_bytes()) for name in (SOURCE, ADAPTER)},
                scope="Solo MADT parcial. Las otras tablas solo tienen cabecera y suma verificadas.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    directory = ROOT / "build/host"
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory) as temp:
        report = run(Path(temp))
    if args.record:
        (ROOT / "Reports/acpi-host.json").write_text(json.dumps(report, indent=2)+"\n", "ascii", newline="\n")
    print(json.dumps(report["madt"]))
