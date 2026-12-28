"""Arrancar en Q35 o revisar las evidencias de procesos sin instalar en metal."""
import argparse
import json
import re
import struct
import tempfile
import time
from pathlib import Path

from tools.input.input_bench import boot
from tools.core.resources import process_seconds, source_lines
from tools.services.services_contract import (H, PAGE, ROOT, LLVM, SITES, REPORT, assemble, analyze, offset,
                               variants, require, run, sha256)

EARLY = {"no_syscall":"K!", "dual":"KA!", "no_ivrs":"KA!", "no_msi":"KC!", "no_pool":"KA!"}
ABANDON = ("abandon","stalled")
ERROR = ("manager_rx","bad_stack","factory_rights","epoch_limit")
SNAP = ("active","scrubbed")
PLAIN = ("normal","phenom","dual","no_ivrs","no_msi","no_syscall")
COUNTERS = ("created","dropped","sent","answered","discarded","faults","expired","pressure","rejected")


def probe(m, folder, labels, name):
    def regs():
        return m.command("human-monitor-command", **{"command-line":"info registers"})
    def ram(addr, size):
        require(0<addr<=128*1024*1024-size and 0<size<=4*PAGE,"RAM fuera de Q35")
        m.command("pmemsave",val=addr,size=size,filename="view.bin")
        data=(folder/"view.bin").read_bytes()
        require(len(data)==size,"lectura corta")
        return data
    until=time.monotonic()+8
    while True:
        registers=regs()
        if "HLT=1" in registers and "CPL=0" in registers and f'RIP={H+labels["sample_resume"]:016x}' not in registers:
            break
        require(time.monotonic()<until,"sin parada acotada")
        time.sleep(.01)
    debug=(folder/"debug.log").read_text("ascii")
    if name in EARLY:
        require(debug==EARLY[name],f"{name}: {debug}")
        return dict(debug=debug)
    label={"active":"run_worker.initial","scrubbed":"release_slot.scrubbed"}.get(name,"halt")
    require(f'RIP={H+labels[label]+1:016x}' in registers,f"{name}: {debug}, RIP {registers[:355]}")
    cr3=int(re.search(r"CR3=([0-9a-fA-F]+)",registers)[1],16)
    base=cr3-5*PAGE
    state=ram(base+PAGE,PAGE)
    def get(key):
        return struct.unpack_from("<Q",state,labels[key]-PAGE)[0]
    pool=get("pool_pa")
    start,length,kind=struct.unpack("<3Q",ram(get("pool_source"),24))
    require(pool==start and pool>=0x100000 and pool%PAGE==base%PAGE==0 and kind==0 and
            length>=4*PAGE and pool+length<=128*1024*1024 and
            (pool+length<=base or pool>=base+17*PAGE),"procedencia de los marcos")
    nx=1<<63
    supervisor={0:base+1,16:base+16*PAGE+1,13:nx|0xfee0001b,14:nx|0xfed0001b,
                15:nx|base+15*PAGE+1}
    supervisor.update({n:nx|base+pa*PAGE+3 for n,pa in ((1,1),(3,3),(5,2),(7,4),(11,11))})
    supervisor.update({17+n:nx|pool+n*PAGE+3 for n in range(4)})
    user={}
    if name=="active":
        user={0:base+14*PAGE+5,2:nx|pool+2*PAGE+7,4:nx|pool+3*PAGE+5}
    tables=[{511:cr3+PAGE+3,0:cr3+4*PAGE+7},{510:cr3+2*PAGE+3},{0:cr3+3*PAGE+3},
            supervisor,{0:cr3+5*PAGE+7},{2:cr3+6*PAGE+7},user]
    for n,entries in enumerate(tables):
        for slot,value in enumerate(struct.unpack("<512Q",ram(cr3+n*PAGE,PAGE))):
            if slot in entries:
                value &= ~(0x60 if n in (3,6) else 0x20)
            require(value==entries.get(slot,0),f"{name}: tabla {n}, hoja {slot} {value:#x}")
    pages=ram(pool,4*PAGE)
    grants=state[labels["slots"]-PAGE:labels["slots"]-PAGE+128]
    fx=state[1536:3072]
    if name=="active":
        require(not any(pages[:PAGE]+pages[2*PAGE:3*PAGE]) and get("owner")==2 and
                [struct.unpack_from("<Q",pages,i*PAGE)[0] for i in (1,3)]==[0x1357,0x2468],
                "pila o prestamo cruzado")
        for i in range(2):
            require(struct.unpack_from("<8Q",grants,64*i)==(
                0x10010+i,0x71000,0x10020+i,0x12001+i,1,512*i,i,1),"tabla de permisos")
    elif name=="scrubbed":
        require(not any(pages[:2*PAGE]+grants[:56]+fx[512:1024]) and
                struct.unpack_from("<2Q",grants,56)==(1,0x10011)
                and struct.unpack_from("<Q",pages,2*PAGE)[0]==0x10021
                and struct.unpack_from("<Q",pages,3*PAGE)[0]==0x2468,"borrado invadio al vecino")
    else:
        require(not any(pages+grants+fx) and not any(get(key) for key in
                ("owner","domain_handle","factory_meta")),"autoridad despues del cierre")
    return dict(debug=debug,base=base,pool=pool,span=length,checked_entries=3584,user_leaves=sorted(user),
                clean_pages=[i for i in range(4) if not any(pages[i*PAGE:(i+1)*PAGE])],
                journal=hex(struct.unpack_from("<Q",ram(base+13*PAGE,8))[0]),
                page_faults=get("page_faults"),fault_code=get("fault_code"),
                fault_va=hex(get("fault_va")),ticks=get("ticks"),rescues=get("rescues"),
                counters={k:get(k) for k in COUNTERS})


def review(report, pin, controls):
    cases=report["cases"]
    expected=dict.fromkeys(PLAIN,pin["image_sha256"])
    expected.update(controls)
    require(report["state"]=="qemu" and report["repeat"] is True and
            report["nasm"].startswith("NASM version 3.02 ") and
            report["code_bytes"]==pin["bytes"]<=8192 and report["data_bytes"]==pin["data_bytes"]==12*PAGE
            and report["critical_bytes"]==pin["critical_bytes"]<=PAGE and report["clients"]==pin["clients"]
            and report["reserved_bytes"]==21*PAGE,"presupuesto de servicios")
    require({k:v["sha256"] for k,v in cases.items()}==expected,"casos o ELF distintos")
    for name,row in cases.items():
        require(row["wall_seconds"]>0 and (row["qemu_cpu_seconds"] is None or row["qemu_cpu_seconds"]>=0),
                name+" coste")
        if name in EARLY:
            require(row["debug"]==EARLY[name] and "pool" not in row,name+" rechazo")
            continue
        active=name=="active"
        c=row["counters"]
        pool=row["pool"]
        require(row["checked_entries"]==3584 and row["user_leaves"]==([0,2,4] if active else [])
                and row["clean_pages"]==([0,2] if active else [0,1] if name=="scrubbed" else [0,1,2,3])
                and pool>=0x100000 and not pool%PAGE and 4*PAGE<=row["span"]<=128*1024*1024-pool
                and (pool+row["span"]<=row["base"] or pool>=row["base"]+17*PAGE),name+" aislamiento")
        require(set(c)==set(COUNTERS) and all(type(v) is int and v>=0 for v in c.values())
                and c["created"]>=c["dropped"] and c["sent"]>=c["answered"]+c["discarded"],
                name+" contadores")
        if name not in SNAP:
            require(c["created"]==c["dropped"] and c["sent"]==c["answered"]+c["discarded"],
                    name+" recursos al cerrar")
        if name in SNAP:
            require(row["debug"]=="KM" and c["created"]==2 and c["sent"]==(2 if active else 1025)
                    and c["answered"]==(0 if active else 1024),name+" captura")
        elif name in ABANDON:
            require(row["debug"]=="KMX" and c["created"]==c["dropped"]==2
                    and c["sent"]==c["answered"]==c["discarded"]==0
                    and c["faults"]==int(name=="abandon")
                    and (name!="stalled" or row["ticks"]>0), name+" gestor perdido")
        elif name=="revoked_page":
            require(row["debug"]=="KMX" and row["page_faults"]==4 and row["fault_code"]==4
                    and row["fault_va"]=="0x404000" and row["journal"]=="0x0"
                    and c==dict(zip(COUNTERS,(71,71,1104,1098,6,5,1,515,354))),name+" revocacion")
        elif name in ERROR:
            require(row["debug"]=="KMX" and c["created"]==0 and c["faults"]==1 and
                    row["page_faults"]==int(name=="manager_rx")
                    and row["fault_code"]==(7 if name=="manager_rx" else 0)
                    and row["fault_va"]==("0x400000" if name=="manager_rx" else "0x0"),name+" cierre")
        else:
            require(row["debug"]=="KMZ" and row["journal"]=="0x58420047"
                    and row["page_faults"]==3 and row["fault_code"]==5
                    and row["fault_va"]=="0xffffffff80000000"
                    and c==dict(zip(COUNTERS,(71,71,1104,1098,6,4,1,515,354)))
                    and (row["ticks"]==0 and row["rescues"]>0 if name=="lost_timer" else row["ticks"]>0),
                    name+" ciclo de vida")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--record",action="store_true")
    mode.add_argument("--review",action="store_true")
    args=parser.parse_args()
    source_lines(ROOT)
    manifest=json.loads((ROOT/"kernel/manifest.json").read_bytes())
    pin=manifest["services"]
    (ROOT/"build/host").mkdir(parents=True, exist_ok=True)
    folder=Path(tempfile.mkdtemp(prefix="services-",dir=ROOT/"build/host"))
    print(folder,flush=True)
    for phase in ("first","repeat"):
        image,clients,labels,deps=assemble(folder/phase)
        contract,sites=analyze(image,clients,labels,deps)
        require(pin==contract and (ROOT/SITES).read_bytes()==sites,"ELF fuera de contrato")
    controls=json.loads(sites)["controls"]
    checks=(68,2*PAGE+625,3*PAGE+16,4*PAGE,6*PAGE+14*16,7*PAGE+1,
            *(offset(labels[k])+1 for k in pin["modules"]))
    for pos in checks:
        bad=bytearray(image)
        bad[pos]^=1
        try:
            candidate,_=analyze(bytes(bad),clients,labels,deps)
        except (ValueError,StopIteration):
            continue
        require(candidate!=pin,"mutacion aceptada")
    if args.review:
        report=json.loads((ROOT/REPORT).read_bytes())
        require(report["elf_bytes"]==len(image) and report["mutations"]==len(checks),"ELF o controles")
        review(report,pin,controls)
        print("GREEN servicios",len(report["cases"]),"casos QEMU")
        return
    require(sha256((ROOT/"build/limine/limine-binary/BOOTX64.EFI").read_bytes())==
            manifest["bootloader"]["efi_sha256"],"cargador inesperado")
    nasm=run("nasm","-v")
    require(nasm.startswith("NASM version 3.02 "),"version NASM")
    report=dict(state="qemu",repeat=True,mutations=len(checks),nasm=nasm,rustc=run("rustc","--version"),
                qemu=run(LLVM.parent.parent/"qemu/qemu-system-x86_64.exe","--version").splitlines()[0],
                code_bytes=pin["bytes"],critical_bytes=pin["critical_bytes"],data_bytes=pin["data_bytes"],
                reserved_bytes=21*PAGE,elf_bytes=len(image),clients=pin["clients"],cpu_w=None,cpu_c=None,cases={})
    for name,blob in {**dict.fromkeys(PLAIN,image),**variants(image,labels)}.items():
        case=folder/name
        started=time.monotonic()
        def capture(m,c,p):
            row=probe(m,c,labels,name)
            row.update(qemu_cpu_seconds=process_seconds(p),wall_seconds=round(time.monotonic()-started,4))
            return row
        row=boot(case,blob,capture)
        trace=(case/"trace").read_text("ascii")
        require(not re.search(r"amdvi_(mmio_write |devtab_inval|translation_result|page_fault)",trace),
                "actividad DMA de servicios")
        report["cases"][name]=dict(sha256=sha256(blob),**row)
        print(name,row["debug"],flush=True)
    review(report,pin,controls)
    out=ROOT/REPORT if args.record else folder/"services.json"
    out.write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    print("GREEN servicios",len(report["cases"]),"casos QEMU")


if __name__=="__main__":
    main()
