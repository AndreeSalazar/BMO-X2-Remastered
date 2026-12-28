"""Inventario filtrado del Ryzen. Sin ID de instancia, AML ni acceso a PCI directo."""
import argparse
import json
import re
import struct
import sys

from tools.platform.dte_plan import layout
from tools.amd.ryzen_prt import candidates, extract, read_dsdt
from tools.platform.inspect_acpi import ROOT, collect, digest
from tools.platform.pci_review import check, inspect, ivrs

SNAPSHOT = ROOT/"Reports/ryzen-host.json"
SOURCES = ("tools/amd/ryzen_prt.py", "tools/amd/ryzen_topology.ps1", "tools/amd/ryzen_inventory.py")
USB = "0C0330"
BRIDGE = "060400"


def specials(scopes, io, hpet):
    # Solo el formato observado. Los Data Settings de cada fuente se conservan.
    check(len(scopes) == 48 and scopes[20:24] == bytes(4), "longitud IVHD")
    mapping = {}
    for pos in (24, 32, 40):
        tag, reserved, flags, handle, source, kind = struct.unpack_from("<BHBBHB", scopes, pos)
        key = kind, handle
        check(tag == 0x48 and not reserved and kind in (1, 2) and key not in mapping,
              "fuente especial invalida")
        mapping[key] = dict(source=source, flags=flags)
    check(len(io) == 2 and len({d["id"] for d in io}) == len({d["address"] for d in io})
          == len({d["gsi_base"] for d in io}) == 2, "MADT ambigua")
    expected = {(1, d["id"]) for d in io} | {(2, hpet)}
    check(set(mapping) == expected, "rutas MADT/HPET e IVHD distintas")
    return [dict(kind="ioapic", **d, **mapping[1, d["id"]]) for d in io] + [
        dict(kind="hpet", id=hpet, **mapping[2, hpet])]


def inventory(rows, fw):
    acpi = json.loads((ROOT/"Reports/acpi-host.json").read_bytes())
    pci = json.loads((ROOT/"Reports/pci-host.json").read_bytes())
    check(fw["tables"] == {k: acpi["tables"][k]["sha256"] for k in ("APIC","MCFG","HPET","IVRS")}
          and all(fw["tables"][k] == h for k, h in pci["tables"].items()), "firmware distinto")
    scopes = bytes.fromhex(fw["scopes"])
    routes = specials(scopes, acpi["madt"]["io"], fw["hpet"])
    from tools.platform.pci_review import ranges
    groups = ranges(scopes)
    check(groups == pci["ivhd_ranges"] and fw["efr"] == pci["dte"]["firmware_efr"]
          and (int(fw["efr"], 16) >> 38) & 3 == 3, "rangos o EFR inesperados")
    aliases = {g["alias"] for g in groups if g["alias"] is not None}
    paths, buses, parents, nodes = {}, {}, {}, []
    check(0 < len(rows) <= 64, "tamano de inventario")
    for row in rows:
        bus, address, path = row["bus"], row["address"], row["path"]
        dev, fn = divmod(address, 65536)
        rid = bus*256 + dev*8 + fn
        parent = path.rsplit("#", 1)[0]
        check(type(bus) is type(address) is int and 0 <= bus <= pci["last_bus"]
              and 0 <= dev < 32 and fn < 8 and (not nodes or nodes[-1]["rid"] < rid)
              and re.fullmatch("[0-9A-F]{4}:[0-9A-F]{4}", row["model"])
              and re.fullmatch("[0-9A-F]{6}", row["class"]) and path not in paths
              and path.endswith(f"#PCI({dev:02X}{fn:02X})")
              and buses.setdefault(bus, parent) == parent and parents.setdefault(parent, bus) == bus,
              "BDF, funcion o bus incoherente")
        if bus:
            check(parent in paths and nodes[paths[parent]]["class"] == BRIDGE, "puente ausente")
            root, index = nodes[paths[parent]]["root"], paths[parent]
        else:
            check(parent == "PCIROOT(0)", "raiz distinta")
            root, index = rid, 255
        paths[path] = len(nodes)
        nodes.append(dict(rid=rid, root=root, parent=index, **row))
    usb = [n for n in nodes if n["class"] == USB]
    check([(n["rid"], n["path"], n["model"]) for n in usb] ==
          [(d["rid"], d["path"], d["model"]) for d in pci["usb"]], "xHCI distintos")
    branches = []
    for node in usb:
        mask = sum(1 << i for i,n in enumerate(nodes) if n["root"] == node["root"])
        members = [n["rid"] for n in nodes if n["root"] == node["root"]]
        for rid in members:
            matches = [g["alias"] for g in groups if g["first"] <= rid <= g["last"]]
            check(matches == [None] and rid not in aliases, "grupo ambiguo o con alias")
        check(node["support"] == 7 and 0 < node["irq_count"] <= node["maximum"] <= 255,
              "recursos de interrupcion incompletos")
        branches.append(dict(usb=node["rid"], port=node["root"], members=members,
                             mask=hex(mask), acs_verified=False, private=False,
                             intx_gsi=None, msi_remapping_verified=False))
    candidates(fw['prt'],branches,routes)
    rids = sorted({n["rid"] for n in nodes} | aliases | {r["source"] for r in routes} | {fw["unit"]})
    models = [layout(rids, n)["pages"] for n in (1,2,4,8)]
    check(models[-1] == [7,23,1,1,1,1,1,1], "coste distinto al autorizado")
    return dict(state="host", rows=rows, firmware=fw, branches=branches, routes=routes,
                pages=models, represented=rids, permissions=[],
                sources={p:digest((ROOT/p).read_bytes().replace(b"\r\n", b"\n")) for p in SOURCES})


def capture(rows):
    tables = collect()
    data = tables["IVRS"]
    inspect(tables, [row for row in rows if row["class"] == USB])
    check(len(data) == 208 and data[72:120] == data[160:] and tables == collect(),
          "IVHD o plataforma inestable")
    fw = dict(prt=extract(read_dsdt()),tables={k:digest(tables[k]) for k in ("APIC","MCFG","HPET","IVRS")},
              scopes=data[72:120].hex(), efr=hex(ivrs(data)[1]), hpet=tables["HPET"][52],
              unit=struct.unpack_from("<H",data,52)[0])
    return inventory(rows, fw)


def fixture(report):
    # EFR, numero de filas, dos ID MADT y un ID HPET, tres entradas especiales.
    fw = report["firmware"]
    blob = struct.pack("<Q4B", int(fw["efr"],16), len(report["rows"]),
                       *(d["id"] for d in report["routes"]))
    blob += bytes.fromhex(fw["scopes"])[24:]
    index = {}
    for i,row in enumerate(report["rows"]):
        parent = row["path"].rsplit("#",1)[0]
        index[row["path"]] = i
        rid = row["bus"]*256 + row["address"]//65536*8 + row["address"]%65536
        kind = {BRIDGE:1, USB:2}.get(row["class"],0)
        blob += struct.pack("<H6B",rid,index.get(parent,255),kind,row.get("support",0),
                            row.get("maximum",0),row.get("irq_count",0),0)
    return blob + bytes([report['routes'][1]['gsi_base']]) + bytes(sum(fw['prt']['apic'],[]))


def review():
    report = json.loads(SNAPSHOT.read_bytes())
    rows, fw = report["rows"], report["firmware"]
    check(inventory(rows,fw) == report, "inventario no reproducible")
    for bad in (rows[:-1]+[rows[-2]], [r for r in rows if r["address"] != 65539],
                [dict(r, irq_count=0) if r["class"] == USB else r for r in rows]):
        try:
            inventory(bad,fw)
        except ValueError:
            continue
        raise ValueError("topologia invalida aceptada")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record",action="store_true")
    args = parser.parse_args()
    if args.record:
        SNAPSHOT.write_text(json.dumps(capture(json.load(sys.stdin)), indent=2)+"\n","ascii",newline="\n")
    print(review()["branches"])
