"""Cruce de PnP e IVRS del anfitrion. Solo el subconjunto observado, sin conceder DMA."""
import argparse
import json
import re
import struct
import sys

from tools.platform.inspect_acpi import ROOT, collect, digest
from tools.platform.dte_plan import controls, coverage


def check(test, reason):
    if not test:
        raise ValueError(reason)


def ranges(data):
    result = []
    pos = 0
    while pos < len(data):
        kind = data[pos]
        size = {0: 4, 3: 4, 0x43: 8, 0x48: 8}.get(kind)
        check(size and pos + size <= len(data), "entrada IVHD desconocida o truncada")
        if kind in (3, 0x43):
            end = pos + size
            check(end + 4 <= len(data) and data[end] == 4, "rango sin cierre")
            start = struct.unpack_from("<H", data, pos + 1)[0]
            last = struct.unpack_from("<H", data, end + 1)[0]
            check(start <= last, "rango invertido")
            alias = struct.unpack_from("<H", data, pos + 5)[0] if kind == 0x43 else None
            result.append(dict(first=start, last=last, alias=alias))
            pos += 4
        pos += size
    check(result, "sin rangos IVHD")
    return result


def ivrs(data):
    pos = 48
    entries = []
    for kind, header in ((0x10, 24), (0x11, 40)):
        check(pos + header <= len(data), "falta IVHD")
        tag, _, size, unit, cap, base, segment = struct.unpack_from("<BBHHHQH", data, pos)
        check(tag == kind and header <= size <= len(data) - pos and segment == 0, "IVHD no admitida")
        entries.append((unit, cap, base, ranges(data[pos + header:pos + size])))
        pos += size
    check(pos == len(data) and entries[0] == entries[1], "IVHD ambiguas")
    # Solo la copia de firmware. IVInfo.EFRSup y EFR[39:38] de IVHD 11h.
    # El registro vivo y el estado de la unidad siguen sin verificar.
    efr = struct.unpack_from("<Q", data, pos-size+24)[0] if data[36]&1 else None
    return entries[0][3], efr


def inspect(tables, rows):
    mcfg = tables["MCFG"]
    check(len(mcfg) == 60, "se requiere una ventana MCFG")
    base, segment, first, last, reserved = struct.unpack_from("<QHBBI", mcfg, 44)
    check(base and not segment and not first and not reserved, "ventana no admitida")
    groups, efr = ivrs(tables["IVRS"])
    devices = {}
    for row in rows:
        bus, address = row["bus"], row["address"]
        dev, fn = divmod(address, 65536)
        model, path = row["model"], row["path"]
        check(re.fullmatch(r"[0-9A-F]{4}:[0-9A-F]{4}", model)
              and re.fullmatch(r"PCIROOT\(0\)(#PCI\([0-9A-F]{4}\))+", path)
              and path.endswith(f"#PCI({dev:02X}{fn:02X})"), "ruta PnP inesperada")
        rid = (bus << 8) | (dev << 3) | fn
        check(0 <= bus <= last and 0 <= dev < 32 and fn < 8 and rid not in devices, "BDF invalida")
        matches = [g for g in groups if g["first"] <= rid <= g["last"]]
        check(len(matches) == 1 and matches[0]["alias"] is None, "RID ambiguo, con alias o ausente")
        devices[rid] = dict(model=model, path=path, bdf=f"{bus:02x}:{dev:02x}.{fn}",
                            rid=rid, bridges=path.count("#PCI") - 1,
                            dense_pages=rid // 128 + 1)
    check(devices, "sin controladores")
    return dict(state="host", source="Windows PnP + GetSystemFirmwareTable",
                sources_lf={f: digest((ROOT / f).read_bytes().replace(b"\r\n", b"\n")) for f in
                         ("tools/platform/inspect_acpi.py", "tools/platform/usb_topology.ps1", "tools/platform/pci_review.py",
                          "tools/platform/dte_plan.py")},
                tables={k: digest(tables[k]) for k in ("MCFG", "IVRS")},
                segment=0, last_bus=last, ivhd_ranges=groups,
                usb=[devices[rid] for rid in sorted(devices)],
                dte=coverage(devices, groups, last, efr),
                permissions=[], kernel_delta_bytes=0,
                scope="Comparacion parcial. No prueba rutas, aislamiento ni capacidad de AMD-Vi.")


def negative(tables, rows):
    controls()
    absent = bytearray(tables["IVRS"])
    absent[36] &= 0xfe
    check(ivrs(absent)[1] is None,"EFR no anunciado")
    broken = bytearray(tables["IVRS"])
    broken[50:52] = b"\0\0"
    mismatch = dict(rows[0], path="PCIROOT(0)#PCI(FFFF)")
    alias = bytes.fromhex("4308000000a5000004ffff00")
    check(ranges(alias) == [dict(first=8, last=65535, alias=165)], "alias mal interpretado")
    for test in (lambda: ivrs(broken), lambda: ivrs(tables["IVRS"][:-1]),
                 lambda: ranges(bytes([3, 0, 0, 0])), lambda: ranges(bytes(3)),
                 lambda: inspect(tables, [mismatch]), lambda: inspect(tables, rows + rows)):
        try:
            test()
        except ValueError:
            continue
        raise ValueError("se acepto un control negativo")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    inventory = json.load(sys.stdin)
    rows = inventory if isinstance(inventory, list) else [inventory]
    tables = collect()
    report = inspect(tables, rows)
    negative(tables, rows)
    check(tables == collect(), "tablas inestables")
    if args.record:
        (ROOT / "Reports/pci-host.json").write_text(json.dumps(report, indent=2) + "\n",
                                                    "ascii", newline="\n")
    print(json.dumps(report["usb"]))
