"""Contraste independiente de ACPI, PCI y las traducciones de la sonda QEMU."""
import struct
from platform_contract import PAGE, require, sha256


TOPOLOGIES = ("relocated", "dual", "no_hpet", "no_ivrs", "duplicate_usb", "high_rid", "bridged", "mixed_bridge", "empty_bridge", "other_xhci")
REJECT = {
    "no_rsdp": "KA!", "bad_sum": "KA!", "bad_span": "KA!", "dual": "KA!",
    "no_hpet": "KA!", "no_ivrs": "KA!", "duplicate_usb": "KP!", "high_rid": "KP!", "bridged": "KP!",
    "mixed_bridge": "KP!", "empty_bridge": "KP!", "other_xhci": "KP!",
    "bad_rid": "KI!", "alias_mmio": "KW!", "missing": "K!",
}


def configure(args, name):
    if name in ("relocated", "relocated_restart", "moved_fault"):
        # Mover tambien la funcion AMD-Vi y la apertura PCI elegida por OVMF.
        args[args.index("qemu64")] = "qemu64,phys-bits=39"
        index = args.index("amd-iommu,dma-remap=on") - 1
        args[index:index] = ["-device", "pci-testdev,addr=02.0"]
    if name in ("relocated", "relocated_restart", "moved_fault", "high_rid"):
        index = next(i for i, arg in enumerate(args) if str(arg).startswith("qemu-xhci,"))
        slot = "10" if name == "high_rid" else "06"
        args[index] = args[index].replace("addr=05.0", f"addr={slot}.0")
    if name == "bridged":
        index = next(i for i, arg in enumerate(args) if str(arg).startswith("qemu-xhci,"))
        args[index] = args[index].replace("addr=05.0", "bus=port1,addr=00.0")
        args[index-1:index-1] = ["-device", "pcie-root-port,id=port1,slot=5,addr=05.0"]
    if name in ("mixed_bridge", "empty_bridge"):
        args.extend(["-device", "pcie-root-port,id=port1,slot=6,addr=06.0"])
        if name == "mixed_bridge":
            args.extend(["-device", "qemu-xhci,id=nested,msi=off,msix=off,bus=port1,addr=00.0"])
    if name == "other_xhci":
        args.extend(["-device", "nec-usb-xhci,id=extra,addr=06.0"])
    if name == "dual":
        args[args.index("-smp")+1] = "2"
    if name == "no_hpet":
        args[args.index("-machine")+1] += ",hpet=off"
    if name == "no_ivrs":
        index = args.index("amd-iommu,dma-remap=on")
        del args[index-1:index+1]
    if name == "duplicate_usb":
        args.extend(["-device", "qemu-xhci,msi=off,msix=off,addr=06.0"])
    return args


def rejected_pci(m, name):
    if name not in ("bridged", "mixed_bridge", "empty_bridge", "other_xhci"):
        return {}
    def model(d):
        return d["id"]["vendor"], d["id"]["device"]

    devices = m.command("query-pci")[0]["devices"]
    root = [d for d in devices if d["qdev_id"] == "input_xhci"]
    require(len(root) == int(name != "bridged") and all(
        d["bus"] == 0 and model(d) == (0x1b36, 13) for d in root), "USB raiz")
    if name == "other_xhci":
        extra, = [d for d in devices if d["qdev_id"] == "extra"]
        require(extra["bus"] == 0 and extra["class_info"]["class"] == 0x0c03
                and model(extra) == (0x1033, 0x0194), "segundo controlador USB ausente")
        return dict(root_usb=2, extra_model="1033:0194")
    port, = [d for d in devices if d["qdev_id"] == "port1"]
    require(port["bus"] == 0 and port["class_info"]["class"] == 0x0604, "sin puente en raiz")
    children = port["pci_bridge"].get("devices", [])
    if name == "empty_bridge":
        require(not children, "puente ocupado")
        return dict(root_usb=1, secondary_usb=0)
    child, = children
    require(child["bus"] > 0 and child["qdev_id"] == ("nested" if root else "input_xhci")
            and model(child) == (0x1b36, 13), "sin xHCI tras puente")
    return dict(root_usb=len(root), secondary_usb=1, usb_bus=child["bus"])


def inventory(m, case, field, page, retired):
    def physical(addr, count):
        require(0 < addr <= 128*1024*1024-count and 0 < count <= 65536, "rango de ACPI")
        m.command("pmemsave", val=addr, size=count, filename="firmware.bin")
        return (case/"firmware.bin").read_bytes()

    def table(addr):
        length = struct.unpack_from("<I", physical(addr, 36), 4)[0]
        require(length >= 36, "cabecera")
        data = physical(addr, length)
        require(sum(data)%256 == 0, "checksum SDT")
        return data

    root = field("rsdp_pa")
    rsdp = physical(root, 36)
    require(rsdp[:8] == b"RSD PTR " and not sum(rsdp[:20])%256 and not sum(rsdp)%256, "RSDP")
    xsdt = struct.unpack_from("<Q", rsdp, 24)[0]
    directory = table(xsdt)
    require(field("xsdt_pa")==xsdt and directory[:4]==b"XSDT", "XSDT")
    entries = {}
    for addr, in struct.iter_unpack("<Q", directory[36:]):
        sig = physical(addr, 4)
        if sig in (b"APIC", b"HPET", b"IVRS"):
            require(sig not in entries, "tabla duplicada")
            entries[sig] = addr
    require(entries == {b"APIC": field("madt_pa"), b"HPET": field("hpet_table"),
                        b"IVRS": field("ivrs_pa")}, "origen de tablas")
    madt, hpet, ivrs = (table(entries[key]) for key in (b"APIC", b"HPET", b"IVRS"))
    lapic = struct.unpack_from("<I", madt, 36)[0]
    timer = struct.unpack_from("<Q", hpet, 44)[0]
    iommu = struct.unpack_from("<Q", ivrs, 56)[0]
    require([field(k) for k in ("lapic_pa","hpet_pa","iommu_pa")]==[lapic,timer,iommu], "bases ACPI")
    devices = m.command("query-pci")[0]["devices"]

    def locate(vendor, product):
        dev, = [d for d in devices if (d["id"]["vendor"],d["id"]["device"])==(vendor,product)]
        return dev, (dev["bus"]<<8) | (dev["slot"]<<3) | dev["function"]

    usb, rid = locate(0x1b36, 13)
    _, amd = locate(0x1022, 0x1419)
    bar, = [r for r in usb["regions"] if r["bar"]==0]
    require(bar["address"]==(-1 if retired else field("bar_pa")) and bar["size"]==4*PAGE and bar["mem_type_64"], "BAR")
    require(field("pci_device","w")==0x80000000 | rid<<8 and
            field("pci_amd","w")==0x80000000 | amd<<8 | ivrs[54] and
            struct.unpack_from("<H",ivrs,52)[0]==amd, "selectores PCI")
    require(usb["irq"]==field("irq_line","b") and field("irq_bit","b")==1<<(usb["irq"]-8), "INTx")
    require(struct.unpack_from("<Q",page(15))[0]==0x2000000000000000 | rid,"invalidacion RID")
    pt = struct.unpack("<512Q",page(8))
    for slot,addr in ((12,iommu),(13,iommu+8192),(15,lapic),(16,timer)):
        require((pt[slot] & ~0x60)==((1<<63)|addr|0x1b),"hoja MMIO supervisora")
    return dict(rsdp=hex(root), xsdt=hex(xsdt), tables={k.decode():hex(v) for k,v in entries.items()},
                digest=sha256(rsdp+directory+madt+hpet+ivrs), lapic=hex(lapic), hpet=hex(timer),
                amd=amd, iommu=hex(iommu), rid=rid, bdf=f"00:{rid>>3:02x}.{rid&7}",
                bar=None if retired else hex(bar["address"]), irq=usb["irq"])
