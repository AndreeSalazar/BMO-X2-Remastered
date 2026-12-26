"""0.2.3. Unir MADT, INTx y control de la rama en una retirada de usb16. Solo Q35."""
import argparse
import json
import struct
import tempfile
from copy import deepcopy
from pathlib import Path

from tools.input import usb15, usb16
from tools.platform.platform_contract import ROOT, LLVM, PAGE, require, run

REPORT = ROOT/"Reports/route02.json"
KEYS = ("retire","port_line","xhci_line")


def observe(m,case,phase,labels):
    state = (case/phase/"page-1.bin").read_bytes()
    def field(name,fmt):
        offset = labels[name]-PAGE
        require(0<=offset<=PAGE-struct.calcsize("<"+fmt),"campo fuera del estado")
        return struct.unpack_from("<"+fmt,state,offset)[0]

    def read(addr,count,leaf):
        name = phase+"/"+leaf+".bin"
        m.command("pmemsave",val=addr,size=count,filename=name)
        data = (case/name).read_bytes()
        require(len(data)==count,"lectura corta de "+leaf)
        return data

    addr = field("madt_pa","Q")
    require(0<addr<=128*1024*1024-PAGE,"direccion MADT")
    length = struct.unpack_from("<I",read(addr,36,"header"),4)[0]
    require(44<=length<=PAGE,"longitud MADT")
    madt = read(addr,length,"madt")
    devices = m.command("query-pci")[0]["devices"]
    direct, = [d for d in devices if d["qdev_id"]=="input_xhci"]
    port, = [d for d in devices if "pci_bridge" in d]
    bridge = port["pci_bridge"]
    def identity(d):
        return [d["qdev_id"],d["bus"],d["slot"],d["function"],d.get("irq_pin"),d.get("irq")]
    config = read(0xe0000000+40*PAGE,64,"direct")
    return dict(madt=madt.hex(),ioapic=field("ioapic_pa","Q"),iso=field("iso_map","H"),
                line=field("irq_line","B"),bit=field("irq_bit","B"),selector=field("pci_device","I"),
                direct=config.hex(),bus=[bridge["bus"][k] for k in ("number","secondary","subordinate")],
                devices=[identity(direct),identity(port),*sorted(map(identity,bridge["devices"]))])


def madt(data,ids):
    require(44<=len(data)<=PAGE and data[:4]==b"APIC" and not sum(data)%256
            and struct.unpack_from("<I",data,4)[0]==len(data)
            and struct.unpack_from("<II",data,36)==(0xfee00000,1),"cabecera de MADT")
    cpu,io,iso,nmi = [],[],{},[]
    pos = 44
    while pos<len(data):
        require(len(data)-pos>=2,"entrada MADT truncada")
        kind,size = data[pos:pos+2]
        require({0:8,1:12,2:10,4:6}.get(kind)==size and pos+size<=len(data),"tipo o medida de MADT")
        row = data[pos+2:pos+size]
        if kind==0:
            uid,apic,flags = struct.unpack("<BBI",row)
            require(uid==apic and flags==1,"CPU desactivada o distinta")
            cpu.append(apic)
        elif kind==1:
            io.append(struct.unpack("<BBII",row))
        elif kind==2:
            bus,line,gsi,flags = struct.unpack("<BBIH",row)
            require(bus==0 and line not in iso,"origen de IRQ duplicado")
            iso[line] = (gsi,flags)
        else:
            nmi.append(struct.unpack("<BHB",row))
        pos += size
    require(cpu==ids==list(range(12)) and io==[(0,0,0xfec00000,0)] and nmi==[(255,0,1)],
            "identidades QMP, IOAPIC o NMI")
    require(iso=={0:(2,0),5:(5,13),9:(9,13),10:(10,13),11:(11,13)},"rutas de nivel Q35")
    return sum(1<<i for i,(gsi,flags) in iso.items() if gsi==i and flags==13)


def verify_route(sample,key,retired):
    route = sample["route"]
    level = madt(bytes.fromhex(route["madt"]),sample["ids"])
    require(route["ioapic"]==0xfec00000 and route["iso"]==level
            and route["bus"]==[0,1,1],"ventana PCI o mapa de IRQ")
    direct = bytes.fromhex(route["direct"])
    require(len(direct)==64 and direct[:4]==bytes.fromhex("361b0d00")
            and int.from_bytes(direct[4:6],"little")== (0x400 if retired else 6)
            and list(direct[60:62])==[10,1] and route["selector"]==0x80002800
            and route["line"]==10 and route["bit"]==4,"controlador directo o PIC")
    expected = [["input_xhci",0,5,0,1,10]]
    changed = {"port_line":48,"xhci_line":259}.get(key) if retired else None
    for rid in usb15.MEMBERS:
        row = sample["branch"][hex(rid)]
        pin,line = divmod(row["intx"],256)
        if rid in (48,259):
            require(pin==1 and line==(10 if rid==changed else 11) and level & (1<<line),
                    "linea de la rama distinta")
        else:
            require((pin,line)==(0,255),"funcion auxiliar con IRQ")
        device = "portB" if rid==48 else "b"+str(rid&7)
        expected.append([device,rid>>8,(rid>>3)&31,rid&7,pin,line if pin else None])
    require(route["devices"]==expected,"discrepancia QMP y ECAM")


def ownership(sample):
    rows = sample["branch"]
    def mask(test):
        return sum(1<<bit for rid,bit in zip(usb15.MEMBERS,(8,0,1,3,4),strict=True)
                   if test(rows[hex(rid)]))
    # La ausencia de Device Status no acredita que la funcion este inactiva.
    blocked = dict(master=mask(lambda r:r["command"]&4),
                   acs_unproven=mask(lambda r:r["acs"] in (None,[95,0])),
                   pending_unknown=mask(lambda r:r["pending"] is None),
                   pending=mask(lambda r:r["pending"] is True))
    require(blocked==dict(master=0x11b,acs_unproven=0x11b,pending_unknown=0x13,pending=0),
            "cambio de condiciones de propiedad")
    return blocked


def check(result,image,reader,key):
    usb16.verify(result,image,reader,key)
    before,after = result["before"],result["after"]
    verify_route(before,key,False)
    verify_route(after,key,True)
    require(before["route"]["madt"]==after["route"]["madt"] and
            ownership(before)==ownership(after),"cambio de MADT o autoridad")
    require(after["done"]==0x1fff and after["receipt"]==64 and
            after["debug"]==("KZ" if key=="retire" else "KB!"),"retirada sin cerrar")


def negatives(cases,image,reader):
    rejected = []
    for name,key,path,value in (
        ("sibling_route","retire",("route","devices",4,5),10),
        ("other_pin","retire",("route","devices",1,4),2),
        ("direct_as_branch","retire",("route","selector"),0x80010300),
        ("wrong_pic","retire",("route","bit"),8),
        ("other_bus","retire",("route","bus",1),2),
        ("iso_mismatch","retire",("route","iso"),0),
        ("wrong_controller","retire",("route","ioapic"),0),
        ("unknown_as_idle","retire",("branch","0x100","pending"),False),
        ("acs_claim","retire",("branch","0x30","acs"),[95,95]),
        ("missing_ack","retire",("done",),0x17ff),
        ("grant","retire",("grants","tx"),0x10004),
        ("port_as_xhci","port_line",("route",),cases["xhci_line"]["after"]["route"]),
        ("stale_route","xhci_line",("route",),cases["retire"]["after"]["route"])):
        bad = deepcopy(cases[key])
        target = bad["after"]
        for part in path[:-1]:
            target = target[part]
        target[path[-1]] = value
        try:
            check(bad,image,reader,key)
        except ValueError:
            rejected.append(name)
            continue
        raise ValueError("control aceptado "+name)
    for name,pos,value in (("duplicate_apic",55,0),("other_gsi",196,10),("short_entry",45,0)):
        data = bytearray.fromhex(cases["retire"]["before"]["route"]["madt"])
        require(data[pos]!=value,"mutacion vacia")
        data[pos] = value
        data[9] = (data[9]-sum(data))%256
        try:
            madt(data,list(range(12)))
        except ValueError:
            rejected.append(name)
            continue
        raise ValueError("MADT aceptada "+name)
    return rejected


def collect():
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    host = ROOT/"build/host"
    host.mkdir(parents=True,exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="route02-",dir=host))
    print(folder,flush=True)
    image,labels,files,_ = usb15.build(folder,manifest,"usb16",usb16.LAYOUT)
    reader = manifest["usb16"]["clients"]["reader"]
    return folder,image,labels,files,reader


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--record",action="store_true")
    mode.add_argument("--review",action="store_true")
    args = parser.parse_args()
    folder,image,labels,files,reader = collect()
    if args.review:
        saved = json.loads(REPORT.read_bytes())
        cases = saved["cases"]
    else:
        cases = {key:usb16.trial(folder,image,labels,files,key,observe) for key in KEYS}
    require(set(cases)==set(KEYS),"casos de ruta incompletos")
    for key in KEYS:
        check(cases[key],image,reader,key)
    report = dict(target="0.2",profile="usb16",state="qemu",files=files,
                  qemu=run(LLVM.parent.parent/"qemu/qemu-system-x86_64.exe","--version").splitlines()[0],
                  permissions_metal=[],exclusive=False,confirmed_intx_metal=None,
                  branch=ownership(cases["retire"]["after"]),rejected=negatives(cases,image,reader),
                  cases=cases)
    if args.review:
        require(report==saved,"informe de rutas distinto")
    else:
        target = REPORT if args.record else folder/"report.json"
        target.write_text(usb16.encode(report),"ascii",newline="\n")
    print("Q35 usb16. 12 CPU, INTx 10 directo y 11 en B. Dos cambios bloqueados. Sin entrega de B.")


if __name__=="__main__":
    main()
