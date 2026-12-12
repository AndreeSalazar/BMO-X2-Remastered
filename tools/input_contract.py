"""Contrato del ELF integrado de entrada Q35. Los controles nunca se instalan."""
import json
import struct
from pathlib import Path

import capstone as cs
from platform_contract import ROOT, run, LLVM, H, PAGE, sha256, require

MODULES = [
    ("_start","input/boot.asm","Entrega, pila y marca","missing"),
    ("install_paging_root","memory/paging_root.inc","Separar CPL y guardas","reader_kernel"),
    ("install_early_tables","cpu/early_tables.inc","Instalar GDT, IDT y TSS","reader_dma"),
    ("wake_fault","input/boot.asm","Validar estado FX","reader_spin"),
    ("domain_map","memory/domain.inc","Acotar DMA y retirar PCI","recovery"),
    ("device_setup","time/device_irq.inc","Preparar PIC y puerta","silent"),
    ("pair_gate","input/gate.inc","Resolver tokens y buzon","persistent"),
    ("to_reader","input/transfer.inc","Separar PT, FX y esperas","reader_mmio"),
    ("clear_client","input/lifetime.inc","Retirar y reiniciar una vez","restart"),
    ("sleep_input","input/irq.inc","Dormir, rescatar y limitar CPU","reader_spin"),
]


def assemble(folder):
    ld=LLVM/"ld.lld.exe"
    clients={}
    for role,base in (("driver",0x403000),("reader",0x400000)):
        raw=folder/(role+".bin")
        run("rustc","--crate-type=lib","--edition=2024","--target","x86_64-unknown-none","-Dwarnings",
            "-Copt-level=z","-Cpanic=abort","-Crelocation-model=static",
            f"--emit=dep-info={folder/(role+'.d')},obj={folder/(role+'.o')}",f"ring3/input/{role}.rs")
        run(ld,"-m","elf_x86_64",f"--defsym=base={base}","-T","ring3/input/client.ld","--oformat=binary",
            "--gc-sections",folder/(role+".o"),"-o",raw)
        clients[role]=raw.read_bytes()
    obj=folder/"kernel.o"
    run("nasm","-Wall","-w-reloc-rel-dword","-w-reloc-abs-dword","-Werror","-f","elf64","-I","kernel/",
        "-I",folder.as_posix()+"/","-MD",folder/"asm.d","-MT","kernel.o","-o",obj,"kernel/input/boot.asm")
    args=["-T","kernel/input/boot.ld","-z","max-page-size=4096","--build-id=none",obj]
    run(ld,*args,"-o",folder/"symbols.elf")
    run(ld,*args,"--strip-all","-o",folder/"entry.elf")
    labels={}
    for line in run(LLVM/"llvm-nm.exe","-n",folder/"symbols.elf").splitlines():
        addr,kind,name=line.split()
        labels[name]=int(addr,16)-H
    return (folder/"entry.elf").read_bytes(),clients,labels


def dependencies(folder):
    raw = (folder/"asm.d").read_text().replace("\\\n"," ").replace("\\ ","|")
    names = [n.replace("|"," ") for n in raw.split()[2:]]
    require(names[-2:]==[(folder/n).as_posix() for n in ("driver.bin","reader.bin")], "incbin externo")
    files = set(names[:-2]) | {"kernel/input/boot.ld","ring3/input/client.ld"}
    for role in ("driver","reader"):
        line = (folder/(role+".d")).read_text().splitlines()[0].rsplit(": ",1)[1]
        files.update((ROOT/path).resolve().relative_to(ROOT).as_posix() for path in line.split())
    require(all((ROOT/p).resolve().is_relative_to(ROOT) for p in files),"dependencia externa")
    return {p:sha256((ROOT/p).read_bytes()) for p in sorted(files)}


def variants(image,labels):
    def patch(pos,before,after):
        require(len(before)==len(after) and image[pos:pos+len(before)]==before,"mutacion inesperada")
        return image[:pos]+after+image[pos+len(before):]

    def one(data):
        code=image[PAGE:PAGE+labels["timer_irq"]]
        require(code.count(data)==1,"control ambiguo")
        return PAGE+code.index(data)+len(data)-4

    entry = 10*PAGE+16
    trap = lambda address: patch(entry,image[entry:entry+8],b"\x48\x8b\x04\x25"+struct.pack("<I",address))
    mode = one(bytes.fromhex("c704252020400002000000"))
    cpu=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    cpu.detail=True
    hits=[i.address+i.imm_offset for i in cpu.disasm(image[PAGE:PAGE+labels["install_paging_root"]],PAGE)
          if i.mnemonic=="mov" and i.imm_size==4 and i.operands[-1].imm==0x10003]
    require(len(hits)==1,"token de arranque ambiguo")
    token=hits[0]
    # En la variante de agotamiento el driver consulta su generacion en lugar
    # del indicador de retirada. Se detiene tras tres eventos en las dos altas.
    driver=image[3*PAGE:4*PAGE]
    cpu.skipdata=True
    reads=[i for i in cpu.disasm(driver,3*PAGE)
           if i.mnemonic=="mov" and i.op_str=="eax, dword ptr [0x402044]"]
    require(len(reads)==1 and reads[0].disp_size==4,"control de agotamiento ambiguo")
    pos=reads[0].address+reads[0].disp_offset
    exhaust=patch(pos,struct.pack("<I",0x402044),struct.pack("<I",0x402008))
    mixed=bytearray(patch(mode,b"\2",b"\3"))
    mixed[PAGE+labels["silent"]]=1
    mixed[4*PAGE+68]=1
    return dict(restart=patch(4*PAGE+68,b"\0",b"\1"), combined=bytes(mixed), exhaust=exhaust,
                silent=patch(PAGE+labels["silent"],b"\0",b"\1"),
                recovery=patch(mode,b"\2",b"\3"),
                missing=patch(token,b"\3",b"\0"),
                driver_spin=patch(3*PAGE+16,image[3*PAGE+16:3*PAGE+18],b"\xeb\xfe"),
                reader_spin=patch(entry,image[entry:entry+2],b"\xeb\xfe"),
                reader_gp=patch(entry,image[entry:entry+1],bytes([0xfa])),
                reader_kernel=trap(0x80000000),reader_dma=trap(0x405000),reader_mmio=trap(0x406000))


def analyze(image,clients,labels,deps):
    require(image[:7]==b"\x7fELF\x02\x01\x01" and struct.unpack_from("<HHIQQ",image,16)==(2,62,1,H,64)
            and struct.unpack_from("<HHH",image,52)==(64,56,5),"cabecera ELF")
    size=struct.unpack_from("<Q",image,96)[0]
    require(0<size<=PAGE and labels["_start"]==0 and labels["state_end"]<=2*PAGE,"presupuesto")
    layout=[(5,1,0,size,size),(6,2,1,labels["state_end"]-PAGE,11*PAGE),(4,3,12,4*PAGE,4*PAGE),
            (6,7,16,3*PAGE,3*PAGE),(4,10,19,3*PAGE,3*PAGE)]
    for i,(flags,off,va,n,m) in enumerate(layout):
        require(struct.unpack_from("<II6Q",image,64+56*i)==
                (1,flags,off*PAGE,H+va*PAGE,H+va*PAGE,n,m,PAGE),"segmento incorrecto")
    d,r=clients["driver"],clients["reader"]
    require(PAGE<len(d)<=2*PAGE and 0<len(r)<=PAGE and d[:6]==r[:6]==bytes.fromhex("4889c80f05c3")
            and d[8:10]==b"\x0f\x0b","entradas de CPL3")
    cmd=struct.pack("<QQ",0x2000000000000028,0)+3*struct.pack("<QQ",0x3000000100000000,4096)
    require(image[3*PAGE:7*PAGE]==d[:PAGE]+bytes(PAGE)+cmd.ljust(PAGE,b"\0")+d[PAGE:].ljust(PAGE,b"\0")
            and image[10*PAGE:13*PAGE]==r.ljust(3*PAGE,b"\0"),"pila, carga o invalidacion")
    require(image[7*PAGE:10*PAGE]==struct.pack("<4Q",1,0,0,0)*128+bytes(2*PAGE),"dominio inicial")
    code=image[PAGE:PAGE+size]
    cpu=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    cpu.detail=True
    ops=list(cpu.disasm(code,0))
    starts={i.address for i in ops}
    require(sum(i.size for i in ops)==size,"hueco RX")
    for n in range(48):
        key,ist={0:("client_fault",0),12:("client_error",0),13:("client_error",0),
                 16:("client_fault",0),17:("client_error",0),19:("client_fault",0),6:("driver_trap",0),8:("domain_stop",2),14:("page_fault",1),
                 32:("timer_irq",3),39:("ghost_master",3),42:("device_irq",3),47:("ghost_slave",3)}.get(n,("domain_stop",0))
        at=PAGE+labels["idt"]+n*16
        require(labels[key] in starts and image[at:at+16]==
                struct.pack("<HHBBHII",labels[key],8,ist,0x8e,0x8000,0xffffffff,0),"IDT")
    writes,special,edges=[],[],[]
    for op in ops:
        mn=op.mnemonic
        site=f"{op.address} {mn} {op.op_str}".strip()
        if op.group(cs.CS_GRP_JUMP) or mn in ("call","loop"):
            dest=op.operands[0]
            require(dest.type==cs.CS_OP_IMM and dest.imm in starts,"salto no permitido")
            edges.append(f"{op.address}>{dest.imm}")
        if mn in ("push","call","rep movsq","rep stosq","rep stosd","fxsave64") or any(
                a.type==cs.CS_OP_MEM and a.access & cs.CS_AC_WRITE for a in op.operands):
            writes.append(site)
        if mn in ("cpuid","lgdt","lidt","ltr","in","out","wrmsr","rdmsr","fxsave64","fxrstor64",
                  "cli","sti","hlt","iretq","ret") or "cr" in op.op_str:
            special.append(site)
    resume=labels["device_resume"]
    require(code[resume-2:resume+1]==b"\xfb\xf4\xfa" and sum(i.mnemonic=="sti" for i in ops)==1,
            "reposo fuera del contrato")
    modules={}
    limits=[labels[n] for n,*_ in MODULES]+[size]
    for (name,path,purpose,negative),a,b in zip(MODULES,limits,limits[1:]):
        require(a in starts and 0<b-a<=(512 if not a else 2048),"tamano de modulo")
        modules[name]=dict(source="kernel/"+path,binary="entry.elf",offset=a,bytes=b-a,
                           sha256=sha256(code[a:b]),purpose=purpose,negative=negative,
                           evidence="Reports/input.json",allowed=sorted({i.mnemonic for i in ops if a<=i.address<b}))
    sites=dict(writes=writes,special=special,edges=edges,dependencies=deps,
               controls={k:sha256(v) for k,v in variants(image,labels).items()})
    data=(json.dumps(sites,indent=2)+"\n").encode("ascii")
    return dict(image_sha256=sha256(image),bytes=size,critical_bytes=size,data_bytes=14*PAGE,
                clients={n:dict(bytes=len(x),sha256=sha256(x)) for n,x in clients.items()},
                modules=modules,sites="kernel/input/sites.json",sites_sha256=sha256(data)),data
