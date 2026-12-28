"""Retirada de una ronda y fallos entre inventarios. Solo QEMU Q35."""
import argparse
import json
import re
import socket
import tempfile
from copy import deepcopy
from pathlib import Path

from tools.amd.retirement import sites
from tools.core import core_guard, core_lock, core_retire
from tools.input import usb15
from tools.input.input_bench import boot, verify_trace
from tools.platform.platform_contract import H, PAGE, ROOT, LLVM, require, run, sha256

REPORT = ROOT/"Reports/usb16.json"
LAYOUT = core_guard.Layout(1,4032,0xc020000000,3821)
CASES = {"retire":"KZ","command":"KB!","intx":"KB!","lost_ready":"K!","stale_ack":"K!"}
# Dos escrituras PCI alternativas solo desde el banco, con la VM detenida.
CHANGES = {"command":(0x103,4,3),"intx":(0x104,60,254)}
# El banco de 0.2 usa el mismo ELF y cambia un unico Command por VM.
GROUP = {f"bme_{rid:04x}":(rid,4,3) for rid in usb15.MEMBERS}
CHANGES.update(GROUP)
# El banco de ruta cambia solo Interrupt Line de un miembro de B en Q35.
ROUTES = {"port_line":(0x30,60,10),"xhci_line":(0x103,60,10)}
CHANGES.update(ROUTES)
# Fallos en la pagina privada del invitado detenido. No activar el bit
# cero de remote_done desde el banco, pues ordenaria la baja a los AP.
READY_FAULTS = {f"lost_{i:02d}":0xfff ^ (1<<i) for i in range(12)}
READY_FAULTS.update(lost_ready=0x7ff,extra_id=0x1fff)
PRIOR_FAULTS = {f"prior_{i:02d}":1<<i for i in range(1,12)}
PRIOR_FAULTS.update(stale_ack=2,prior_seal=0x1000)
# Parejas SMT de la topologia Q35 fija. El bit 0 de remote_done solo
# pertenece al BSP. Ninguna inyeccion de acuses previos puede activarlo.
READY_FAULTS.update({f"core_{i}":0xfff ^ (3 << (2*i)) for i in range(6)})
READY_FAULTS.update(even_only=0x555,odd_only=0xaaa,bsp_only=1)
PRIOR_FAULTS.update({f"prior_pair_{i}":3 << (2*i) for i in range(1,6)})


def marker(key):
    if key in READY_FAULTS or key in PRIOR_FAULTS:
        return "K!"
    return "KB!" if key in GROUP or key in ROUTES else CASES[key]


def bdf(rid):
    return f"{rid>>8:02x}:{(rid>>3)&31:02x}.{rid&7}"


def inject(stream,key,base,labels):
    # qtest local, solo una escritura por arranque sobre datos de la VM.
    if key in CHANGES:
        rid,off,value = CHANGES[key]
        address = 0xe0000000+rid*PAGE+off
        width = "b"
        old = 7 if off==4 else 11 if key in ROUTES else 255
    else:
        if key in READY_FAULTS:
            field,old,value = "remote_ready",0xfff,READY_FAULTS[key]
        else:
            field,old,value = "remote_done",0,PRIOR_FAULTS[key]
            require(value & 1==0,"orden de baja desde el banco")
        require(PAGE<=labels[field]<=2*PAGE-4,"fuera de la pagina de estado")
        address = base+labels[field]
        width = "l"

    def request(command):
        stream.write((command+"\n").encode("ascii"))
        stream.flush()
        answer = stream.readline().split()
        require(answer and answer[0]==b"OK","qtest sin confirmacion")
        return answer[1:]

    read = f"read{width} {address:#x}"
    require(int(request(read)[0],16)==old,"estado inicial de la inyeccion")
    request(f"write{width} {address:#x} {value:#x}")
    require(int(request(read)[0],16)==value,"fallo no reproducido")


def trial(folder,image,labels,files,key,observer=None,extra_pci=None):
    require(extra_pci is None or (extra_pci in GROUP or extra_pci in ROUTES)
            and (key in READY_FAULTS or key in PRIOR_FAULTS),"fallos combinados solo Q35")
    points = {labels[n]:n for n in ("branch15","remote_ap","remote_ap.flush","remote_ap.ack",
              "remote_close","remote_close.seal","remote_close.abort","retire_driver","channel_close",
              "dma_reopen","reset_only","terminal","finish16","scan15.bad")}
    points[0] = "start"
    points[sites(image,labels)[3]] = "terminal_reload"
    case = folder/key
    print(key,flush=True)
    with socket.socket() as server:
        server.bind(("127.0.0.1",0))
        server.listen(1)
        server.settimeout(5)

        def config(args,name,bridge):
            args = usb15.config(args,name,bridge,points)
            if key!="retire":
                args += ["-qtest",f"tcp:127.0.0.1:{server.getsockname()[1]}","-qtest-log","none"]
            return args

        def inspect(m,case,phase,l):
            sample = usb15.snapshot(m,case,phase,l,LAYOUT)
            core_guard.verify_sample(sample,image,phase=="after",LAYOUT)
            base = sample["root"]-5*PAGE
            require(base==sample["control"][0]["CR3"]-5*PAGE,"raiz de muestra")
            name = phase+"/saved.bin"
            m.command("pmemsave",val=base+l["saved_pt"],size=48,filename=name)
            sample["saved_clear"] = (case/name).read_bytes()==bytes(48)
            if observer is not None:
                sample["route"] = observer(m,case,phase,l)
            if phase=="before" and key!="retire":
                conn,_ = server.accept()
                conn.settimeout(5)
                with conn,conn.makefile("rwb") as stream:
                    if extra_pci is not None:
                        inject(stream,extra_pci,base,l)
                    inject(stream,key,base,l)
            return sample

        def capture(m,case,proc):
            return core_retire.capture_retirement(m,case,labels,inspect,marker(key))

        result = boot(case,image,capture,configure_machine=config)

    esp = case/"esp"
    require({p.relative_to(esp).as_posix():sha256(p.read_bytes()) for p in esp.rglob("*") if p.is_file()}
            ==files,"otra ESP")
    trace = usb15.executed((case/"trace").read_text("ascii"))
    result["events"] = core_retire.trace_events(trace,points)
    check_trace(result,case,trace,labels,key,extra_pci)
    result["scans"] = [usb15.scan(trace,labels["branch15"],"pci_cfg_write")]
    if key=="retire":
        result["scans"].append(usb15.scan(trace,labels["reset_only"],f'/{H+labels["finish16"]:x}/'))
    base = result["before"]["root"]-5*PAGE
    dma = dict(hardware={"bdf":"00:05.0"},completion=dict(address=hex(base+PAGE+504),
               observed=result["after"]["receipt"],stopped_at=0),frames=[base+18*PAGE])
    verify_trace(case,"reader_stop",dma)
    result["dma"] = dma
    return result


def check_trace(result,case,trace,labels,key,extra_pci=None):
    # La escritura del banco debe ser exactamente la del fallo y aparecer
    # entre alta y retirada. El invitado solo toca el Command directo.
    marker = f"/{H:x}/"
    require(trace.count(marker)==1 and "pci_cfg_write" in trace.split(marker)[0],"entrada ausente")
    body = trace.split(marker)[1]
    result["pci"] = [line for line in body.splitlines() if "pci_cfg_write" in line]
    if key in CHANGES:
        start = body.split(f'/{H+labels["reset_only"]:x}/')
        require(len(start)==2,"segunda lectura")
        tail = start[1].split(f'/{H+labels["scan15.bad"]:x}/')
        require(len(tail)==2,"fallo de inventario")
        records = re.findall(r"pci_cfg_read \S+ (\S+) @0x(\w+) -> 0x(\w+)",tail[0])
        rid,off,value = CHANGES[key]
        values = [int(n,16) for dev,reg,n in records
                  if dev==bdf(rid) and int(reg,16)==off]
        page = bytearray((case/"before"/f"rid-{rid}.bin").read_bytes())
        page[off] = value
        require(values==[int.from_bytes(page[off:off+4],"little")],"lectura del cambio")
        require(page==(case/"after"/f"rid-{rid}.bin").read_bytes(),"otra diferencia ECAM")
    if extra_pci is not None:
        # Ante un fallo de CPU no debe haber segundo inventario ni reapertura.
        require(key in READY_FAULTS or key in PRIOR_FAULTS,"combinacion no permitida")
        require(f'/{H+labels["reset_only"]:x}/' not in body,"segundo inventario tras aborto CPU")
        rid,off,value = CHANGES[extra_pci]
        for member in usb15.MEMBERS:
            before = bytearray((case/"before"/f"rid-{member}.bin").read_bytes())
            if member==rid:
                require(before[off]!=value,"cambio ECAM vacio")
                before[off]=value
            require(before==(case/"after"/f"rid-{member}.bin").read_bytes(),"cambio ECAM fuera del caso")



def verify_order(events,key,extra_pci=None):
    require(events[:3]==[["start",0],["branch15",0],["pci",0x402]] and
            sorted(events[3:14])==[["remote_ap",i] for i in range(1,12)],"identidad de AP")
    pci_key = extra_pci if extra_pci is not None else key
    changes = [["pci",CHANGES[pci_key][2]]] if pci_key in CHANGES else []
    middle = [["receipt",32],["pci",6],*changes,["retire_driver",0],["pci",0x400],
              ["receipt",64],["channel_close",0],["terminal",0],["terminal_reload",0],["remote_close",0]]
    require(events[14:14+len(middle)]==middle,"orden de baja")
    rest = events[14+len(middle):]
    if key in PRIOR_FAULTS:
        require(rest==[["remote_close.abort",0]],"acuse previo aceptado")
        return
    need = {i:["remote_ap.flush","remote_ap.ack"] for i in range(1,12)}
    if key in READY_FAULTS:
        for cpu in need:
            if not READY_FAULTS[key] & (1<<cpu):
                need[cpu] = ["remote_ap.flush"]
    count = sum(map(len,need.values()))
    for step,cpu in rest[:count]:
        require(cpu in need and need[cpu] and need[cpu].pop(0)==step,"orden de acuse")
    require(not any(need.values()),"acuse ausente")
    end = [["remote_close.abort",0]] if key in READY_FAULTS else [
        ["remote_close.seal",0],["reset_only",0],["scan15.bad" if key in CHANGES else "finish16",0]]
    require(rest[count:]==end,"sello, segundo inventario o parada")


def verify(result,image,reader,key,extra_pci=None):
    require(extra_pci is None or (extra_pci in GROUP or extra_pci in ROUTES)
            and (key in READY_FAULTS or key in PRIOR_FAULTS),"combinacion invalida")
    core_lock.check_image("usb16",image)
    before,after = result["before"], result["after"]
    require(reader["bytes"]==1032 and reader["sha256"]==sha256(image[10*PAGE:10*PAGE+1032]),"lector ELF")
    for sample,retired in ((before,False),(after,True)):
        core_guard.verify_sample(sample,image,retired,LAYOUT)
        require(sample["reader_sha256"]==reader["sha256"] and sample["journal"]==[0,2**64-1,0x10003],
                "lector o diario distinto")
        require(sample["root"]==before["root"]==sample["control"][0]["CR3"],"raiz")
        require(sample["generation"]==1 and sample["saved_clear"] is retired,"estado reutilizado")
    usb15.verify_branch(before)
    require(before["grants"]==dict(zip(core_retire.HANDLES,(0x10003,0x10004,0x10005,0x10006,0)))
            and after["grants"]==dict.fromkeys(core_retire.HANDLES,0),"concesion residual")
    require((before["debug"],before["ready"],before["done"],before["receipt"],before["closed"],
             before["device_status"],before["passes"])==("K",4095,0,32,0,0x90,1),"estado inicial")
    ready = READY_FAULTS.get(key,0xfff)
    done = 0x1fff
    if key in PRIOR_FAULTS:
        done = 0x80000000 | PRIOR_FAULTS[key]
    elif key in READY_FAULTS:
        # El BSP inicia la ronda incluso si falta su bit de identidad.
        # Solo se sella tras cotejar otra vez la mascara completa.
        done = 0x80000001 | (ready & 0xffe)
    require((after["debug"],after["ready"],after["done"],after["receipt"],after["closed"],
             after["device_status"],after["passes"])==
            (marker(key),ready,done,64,1,0xe0000036,2 if key=="retire" else 1),
            "barrera o estado final")
    original = deepcopy(before["branch"])
    writes = [f"pci_cfg_write qemu-xhci 00:05.0 @0x4 <- {hex(x)}" for x in (0x402,6,0x400)]
    pci_key = extra_pci if extra_pci is not None else key
    if pci_key in CHANGES:
        rid,off,value = CHANGES[pci_key]
        row = original[hex(rid)]
        if off==4:
            row["command"] = value
        else:
            row["intx"] = (row["intx"] & 0xff00) | value
        changed = after["branch"][hex(rid)]["sha256"]
        require(row["sha256"]!=changed and re.fullmatch("[0-9a-f]{64}",changed),"cambio ausente")
        row["sha256"] = changed
        model = {0x30:"pcie-root-port",0x103:"qemu-xhci"}.get(rid,"pci-testdev")
        writes.insert(2,f"pci_cfg_write {model} {bdf(rid)} @{off:#x} <- {value:#x}")
    require(result["pci"]==writes and original==after["branch"] and before["records"]==after["records"]
            and result["scans"]==([257,257] if key=="retire" else [257]),"PCI fuera de contrato")
    verify_order(result["events"],key,extra_pci)
    base = before["root"]-5*PAGE
    require(result["dma"]==dict(hardware={"bdf":"00:05.0"},invalidations=1,rejected_dma=[],
            completion=dict(address=hex(base+PAGE+504),observed=64,stopped_at=0),
            frames=[base+18*PAGE]),"traduccion o retirada DMA")


def negatives(cases,image,reader):
    rejected = []
    for name,case,path,value in (
        ("early_seal","lost_ready",("after","done"),8191),
        ("stale_seal","stale_ack",("events",-1),["remote_close.seal",0]),
        ("duplicate_id","retire",("before","ids",11),10),
        ("duplicate_ack","retire",("events",-4),["remote_ap.ack",0]),
        ("no_wp","retire",("after","control",11,"CR0"),0),
        ("stale_tx","lost_ready",("after","grants","tx"),0x10004),
        ("stale_rx","command",("after","grants","rx"),0x20005),
        ("alias","intx",("after","tables","11","2"),"0x7"),
        ("saved","stale_ack",("after","saved_clear"),False),
        ("dma","lost_ready",("after","tables","17","1"),"0x1"),
        ("extra_write","command",("pci",2),"pci_cfg_write qemu-xhci 01:00.3 @0x4 <- 0x7"),
        ("missing_change","intx",("after","branch","0x104","intx"),255)):
        bad = deepcopy(cases[case])
        obj = bad
        for part in path[:-1]:
            obj = obj[part]
        obj[path[-1]] = value
        try:
            verify(bad,image,reader,case)
        except ValueError:
            rejected.append(name)
            continue
        raise ValueError("control aceptado "+name)
    return rejected


def encode(report):
    # Una fila por campo de muestra y una por secuencia de eventos.
    rows = []
    for key,result in report["cases"].items():
        items = []
        for field,value in result.items():
            if field in ("before","after"):
                data = ",\n".join(f'        "{k}": {json.dumps(v)}' for k,v in value.items())
                items.append(f'      "{field}": {{\n'+data+"\n      }")
            else:
                items.append(f'      "{field}": {json.dumps(value)}')
        rows.append(f'    "{key}": {{\n'+",\n".join(items)+"\n    }")
    head = json.dumps({k:v for k,v in report.items() if k!="cases"},indent=2)[:-2]
    data = head+',\n  "cases": {\n'+",\n".join(rows)+"\n  }\n}\n"
    require(json.loads(data)==report and len(data.splitlines())<=1000,"informe incompleto")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--record",action="store_true")
    mode.add_argument("--review",action="store_true")
    args = parser.parse_args()
    host = ROOT/"build/host"
    host.mkdir(parents=True,exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="usb16-",dir=host))
    print(folder,flush=True)
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    image,labels,files,controls = usb15.build(folder,manifest,"usb16",LAYOUT)
    pin = manifest["usb16"]
    reader = pin["clients"]["reader"]
    if args.review:
        saved = json.loads(REPORT.read_bytes())
        cases,denied = saved["cases"],saved["denied"]
    else:
        cases,denied = {},{}
    for key in CASES:
        if not args.review:
            cases[key] = trial(folder,image,labels,files,key)
        verify(cases[key],image,reader,key)
    if not args.review:
        denied = {k:usb15.trial(folder,image,labels,files,k) for k in usb15.DENY}
    require(set(cases)==set(CASES) and denied=={k:dict(debug=v,pci_writes=[],amdvi_writes=0)
            for k,v in usb15.DENY.items()},"casos de retirada o inventario")
    report = dict(profile="usb16",state="qemu",metal=False,frozen=False,permissions_metal=[],
                  qemu=run(LLVM.parent.parent/"qemu/qemu-system-x86_64.exe","--version").splitlines()[0],
                  files=files,clients=pin["clients"],code_bytes=pin["bytes"],critical_bytes=pin["critical_bytes"],
                  data_bytes=pin["data_bytes"],cases=cases,denied=denied,controls=controls,
                  rejected=negatives(cases,image,reader))
    if args.review:
        require(report==saved,"informe usb16")
    else:
        target = REPORT if args.record else folder/"report.json"
        target.write_text(encode(report),"ascii",newline="\n")
    print("usb16 Q35, cinco retiradas, cinco rechazos iniciales, cero permisos finales. Metal pendiente.")


if __name__ == "__main__":
    main()
