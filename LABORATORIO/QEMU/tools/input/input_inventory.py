"""Contraste independiente de ACPI, PCI y las traducciones de la sonda QEMU."""
import struct
from tools.platform.platform_contract import PAGE, require, sha256


CPU_MODELS = {"no_mmx":"qemu64,-mmx", "no_syscall":"qemu64,-syscall",
              "nehalem":"Nehalem", "phenom":"phenom,-fxsr-opt"}
TOPOLOGIES = (*CPU_MODELS, "relocated", "dual", "no_hpet", "no_ivrs", "duplicate_usb", "high_rid", "bridged", "mixed_bridge", "empty_bridge", "other_xhci")
REJECT = {
    "no_mmx":"K!", "no_syscall":"K!", "no_rsdp": "KA!", "bad_sum": "KA!", "bad_span": "KA!", "dual": "KA!",
    "no_hpet": "KA!", "no_ivrs": "KA!", "duplicate_usb": "KP!", "high_rid": "KP!", "bridged": "KP!",
    "mixed_bridge": "KP!", "empty_bridge": "KP!", "other_xhci": "KP!",
    "bad_window": "KP!", "bad_rid": "KI!", "alias_mmio": "KW!", "missing": "K!",
}


BRIDGE_NEGATIVE = ("no_bridge", "shared_group", "two_ports")
BRIDGE_TOPOLOGIES = tuple(n for n in TOPOLOGIES if n != "bridged") + BRIDGE_NEGATIVE
REJECT.update(dict.fromkeys(BRIDGE_NEGATIVE, "KP!"))


def configure(args, name, bridge=False):
    if name.startswith("usb_b_fence") and name!="usb_b_fence_unmarked":
        args[args.index("qemu64")] = "qemu64,vendor=BMOX2Q35LAB1"
    if name in CPU_MODELS:
        args[args.index("qemu64")] = CPU_MODELS[name]
    if name in ("relocated", "relocated_restart", "moved_fault"):
        # Mover tambien la funcion AMD-Vi y la apertura PCI elegida por OVMF.
        args[args.index("qemu64")] = "qemu64,phys-bits=39"
        index = args.index("amd-iommu,dma-remap=on") - 1
        args[index:index] = ["-device", "pci-testdev,addr=02.0"]
    if name in ("relocated", "relocated_restart", "moved_fault", "high_rid"):
        index = next(i for i, arg in enumerate(args) if str(arg).startswith("qemu-xhci,"))
        slot = "10" if name == "high_rid" else "06"
        args[index] = args[index].replace("addr=05.0", f"addr={slot}.0")
    # Estos controles requieren conservar el xHCI en el bus raiz.
    root_usb = ("mixed_bridge","empty_bridge","other_xhci","duplicate_usb","high_rid","no_bridge")
    if name == "bridged" or (bridge and name not in root_usb):
        index = next(i for i, arg in enumerate(args) if str(arg).startswith("qemu-xhci,"))
        slot = 6 if "addr=06.0" in args[index] else 5
        args[index] = args[index].replace(f"addr=0{slot}.0", "bus=port1,addr=00.0")
        args[index-1:index-1] = ["-device", f"pcie-root-port,id=port1,slot={slot},addr=0{slot}.0"]
        if name.startswith("usb_b"):
            # Un puerto, funciones 0,1,3,4 como la rama fisica. Sin passthrough.
            args[index+2] = args[index+2].replace("addr=00.0","addr=00.3")
            args[index+1:index+1] = ["-device","pci-testdev,bus=port1,addr=00.0,multifunction=on,id=fn0"]
            siblings = {
                "usb_b_missing":[1], "usb_b_fence_missing":[1],
                "usb_b_extra":[1,4,5], "usb_b_fence_extra":[1,4,5],
                "usb_b_fence_replace_one":[2,4], "usb_b_fence_replace_four":[1,2],
                "usb_b_fence_last":[1,4,7], "usb_b_fence_minimal":[],
            }
            for fn in siblings.get(name,[1,4]):
                args.extend(["-device",f"pci-testdev,bus=port1,addr=00.{fn},id=fn{fn}"])
        if name == "shared_group":
            args[index+2] += ",multifunction=on"
            args.extend(["-device", "pci-testdev,bus=port1,addr=00.1,id=sibling"])
        if name == "two_ports":
            args.extend(["-device", "pcie-root-port,id=port2,slot=6,addr=06.0"])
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
    if name not in (*BRIDGE_NEGATIVE, "bridged", "mixed_bridge", "empty_bridge", "other_xhci"):
        return {}
    def model(d):
        return d["id"]["vendor"], d["id"]["device"]

    devices = m.command("query-pci")[0]["devices"]
    root = [d for d in devices if d["qdev_id"] == "input_xhci"]
    ports = [d for d in devices if "pci_bridge" in d]
    if name == "no_bridge":
        require(len(root)==1 and not ports, "perfil sin puerto")
        return dict(ports=0, root_usb=1)
    if name in ("shared_group","two_ports"):
        require(len(ports)==1+(name=="two_ports") and not root, "numero de puertos")
        children = next(p["pci_bridge"]["devices"] for p in ports if p["qdev_id"]=="port1")
        require(all(d["bus"]==1 and d["slot"]==0 for d in children)
                and {d["function"]:d["qdev_id"] for d in children} ==
                ({0:"input_xhci",1:"sibling"} if name=="shared_group" else {0:"input_xhci"}), "grupo")
        return dict(ports=len(ports), group_functions=sorted(d["function"] for d in children))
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

    ports = [d for d in devices if "pci_bridge" in d]
    if ports:
        port, = ports
        child, = port["pci_bridge"]["devices"]
        devices = devices + [child]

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
    extras = {}
    if ports:
        _, selector = locate(0x1b36,12)
        bus = port["pci_bridge"]["bus"]
        window = bus["memory_range"]
        lo, hi = window["base"], window["limit"]
        require(child == usb and rid==256 and selector<256 and bus["number"]==0 and bus["secondary"]==1
                and bus["subordinate"]==1 and port["irq"]==usb["irq"]
                and field("bridge_selector","w")==0x80000000 | selector<<8
                and field("bridge_window","w")==((hi & 0xfff00000) | (lo>>16))
                and (retired or lo<=bar["address"]<=hi+1-bar["size"]), "ruta del puente")
        pos = 48
        for tag,header in ((16,24),(17,40)):
            end = pos + struct.unpack_from("<H",ivrs,pos+2)[0]
            records = ivrs[pos+header:end]
            require(ivrs[pos]==tag and ivrs[pos+4:pos+18]==ivrs[52:66]
                    and records.count(struct.pack("<BHB",2,selector,0))==1
                    and records.count(bytes.fromhex("0300010004ff0100"))==1, "rango del puerto")
            pos = end
        require(pos==len(ivrs), "cola del IVRS")
        extras["group"] = dict(port=selector,members=[rid],first=256,last=511,dte_pages=4,window=[lo,hi])
    pt = struct.unpack("<512Q",page(8))
    for slot,addr in ((12,iommu),(13,iommu+8192),(15,lapic),(16,timer)):
        require((pt[slot] & ~0x60)==((1<<63)|addr|0x1b),"hoja MMIO supervisora")
    return dict(rsdp=hex(root), xsdt=hex(xsdt), tables={k.decode():hex(v) for k,v in entries.items()},
                digest=sha256(rsdp+directory+madt+hpet+ivrs), lapic=hex(lapic), hpet=hex(timer),
                amd=amd, iommu=hex(iommu), rid=rid, bdf=f"{rid>>8:02x}:{(rid>>3)&31:02x}.{rid&7}", **extras,
                bar=None if retired else hex(bar["address"]), irq=usb["irq"])
