"""Solo la DSDT observada. Reconocer dos _PRT estaticas sin ejecutar AML."""
import struct

from tools.platform.inspect_acpi import digest
from tools.platform.pci_review import check

DSDT = "a8fde27ced98df8e118f766620088951be6554961fec8af2967de137bdd6ffb1"
# Offset Device, _ADR, nombre, sufijo de paquetes, hijo, _ADR de hijo.
PORTS = ((13668, 0x10003, "GPP2", "03", "PTXH", 0),
         (9000, 0x80001, "GP13", "14", "XHC0", 3))


def read_dsdt():
    import winreg
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\ACPI\DSDT") as root:
        def value(key, depth):
            children, values, _ = winreg.QueryInfoKey(key)
            if children:
                check(children==1 and depth<4, "DSDT ambigua")
                with winreg.OpenKey(key,winreg.EnumKey(key,0)) as child:
                    return value(child,depth+1)
            check(values==1, "DSDT ausente")
            _, data, kind = winreg.EnumValue(key,0)
            check(kind==winreg.REG_BINARY, "tipo de tabla")
            return data
        return value(root,0)


def decode(package):
    # Cuatro Package(Address=0000ffff, Pin, Source=Zero, SourceIndex=Byte).
    check(len(package)==45 and package[:3]==b"\x12\x2c\x04","paquete _PRT")
    out = []
    pos = 3
    for pin, encoded in enumerate((b"\0", b"\1", b"\x0a\2", b"\x0a\3")):
        size = 8+len(encoded)
        header = bytes([0x12,size,4,0x0b,255,255])+encoded+b"\0\x0a"
        check(package[pos:pos+size]==header,"pin o enlace dinamico")
        out.append(package[pos+size])
        pos += size+1
    check(pos==len(package) and len(set(out))==4,"GSI ambiguo")
    return out


def extract(data):
    check(data[:4]==b"DSDT" and struct.unpack_from("<I",data,4)[0]==len(data)
          and not sum(data)%256 and digest(data)==DSDT, "DSDT distinta del perfil")
    entries = []
    for off, address, name, suffix, child, fn in PORTS:
        size = (data[off+2]&15) + 16*data[off+3]
        device = data[off:off+2+size]
        check(device[:2]==b"\x5b\x82" and device[2]>>6==1 and len(device)==size+2 and
              device[4:18]==name.encode()+b"\x08_ADR\x0c"+struct.pack("<I",address), "puerto AML")
        child_adr = b"\0" if not fn else bytes([10,fn])
        check(device.count(child.encode()+b"\x08_ADR"+child_adr)==1,"hijo AML")
        apic, pic = ("AR"+suffix).encode(), ("PD"+suffix).encode()
        method = b"\x14\x16_PRT\0\xa0\x0aPICM\xa4"+apic+b"\xa4"+pic
        check(device.count(method)==1 and data.count(b"\x08"+apic)==1,"metodo _PRT")
        start = data.index(b"\x08"+apic)+5
        entries.append(decode(data[start:start+45]))
    return dict(dsdt=DSDT, apic=entries)


def candidates(prt, branches, routes):
    check(prt["dsdt"]==DSDT and prt["apic"]==[[32,33,34,35],[37,38,39,36]], "rutas DSDT")
    io = routes[1]
    check(io["id"]==14 and io["gsi_base"]==24 and routes[0]["gsi_base"]==0, "base MADT")
    for branch, port, pins in zip(branches,PORTS,prt["apic"],strict=True):
        _, address, name, suffix, child, fn = port
        check(branch["port"]==address//65536*8+address%65536 and branch["usb"]%256==fn,
              "ruta PCI distinta de AML")
        branch["apic_candidates"] = dict(bridge=name,device=child,package="AR"+suffix,
                                         pin_abcd=pins,ioapic_candidate=io["id"],
                                         offsets=[n-io["gsi_base"] for n in pins])
