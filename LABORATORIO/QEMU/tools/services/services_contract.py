"""Contrato enlazado del perfil de procesos. Solo el banco Q35."""
import json
import struct

import capstone as cs
from tools.platform.platform_contract import H, LLVM, PAGE, ROOT, require, run, sha256

ASM = "kernel/services/boot.asm"
LD = "kernel/services/boot.ld"
CLIENT = "ring3/input/client.ld"
ROLES = ("manager", "worker")
SITES = "kernel/services/sites.json"
REPORT = "Reports/services.json"


def assemble(folder):
    folder.mkdir(parents=True)
    ld = LLVM/"ld.lld.exe"
    clients = {}
    files = {LD, CLIENT}
    for role in ROLES:
        src = f"ring3/services/{role}.rs"
        dep, obj, raw = (folder/(role+ext) for ext in (".d", ".o", ".bin"))
        run("rustc", "--out-dir", folder, "--crate-type=lib", "--edition=2024",
            "--target", "x86_64-unknown-none", "-Dwarnings", "-Copt-level=z",
            "-Cpanic=abort", "-Crelocation-model=static", f"--emit=dep-info={dep},obj={obj}", src)
        run(ld, "-m", "elf_x86_64", "--defsym=base=0x400000", "-T", CLIENT, "--oformat=binary",
            "--gc-sections", obj, "-o", raw)
        clients[role] = raw.read_bytes()
        paths = dep.read_text().splitlines()[0].rsplit(": ", 1)[1].split()
        names = {(ROOT/x).resolve().relative_to(ROOT).as_posix() for x in paths}
        require(names == {src, "ring3/input/call.rs"}, "dependencia Rust")
        files.update(names)
    obj = folder/"kernel.o"
    run("nasm", "-Wall", "-w-reloc-rel-dword", "-w-reloc-abs-dword", "-Werror", "-f", "elf64",
        "-I", "kernel/", "-I", folder.as_posix()+"/", "-MD", folder/"asm.d", "-MT", "kernel.o",
        "-o", obj, ASM)
    args = ["-T", LD, "-z", "max-page-size=4096", "--build-id=none", obj]
    run(ld, *args, "-o", folder/"symbols.elf")
    run(ld, *args, "--strip-all", "-o", folder/"entry.elf")
    labels = {}
    for line in run(LLVM/"llvm-nm.exe", "-n", folder/"symbols.elf").splitlines():
        address, kind, name = line.split()
        if kind.lower() != "a":
            labels[name] = int(address, 16)-H
    raw = (folder/"asm.d").read_text().replace("\\\n"," ").replace("\\ ","|")
    sources = [n.replace("|", " ") for n in raw.split()[2:]]
    require(sources[-2:] == [(folder/(k+".bin")).as_posix() for k in ROLES], "incbin externo")
    files.update(sources[:-2])
    require(all((ROOT/f).resolve().is_relative_to(ROOT) for f in files), "fuente externa")
    deps = {f:sha256((ROOT/f).read_bytes()) for f in sorted(files)}
    return (folder/"entry.elf").read_bytes(), clients, labels, deps


# nombre, fuente, utilidad y caso adverso para cada intervalo de RX
MODULES = [
    ("_start","entry/q35.inc","Validar CPU y pila","no_syscall"),
    ("install_paging_root","memory/paging_root.inc","Separar paginas CPL3","manager_rx"),
    ("install_early_tables","cpu/early_tables.inc","Instalar GDT IDT y TSS","manager_rx"),
    ("wake_fault","entry/q35.inc","Activar FX y comprobar xAPIC","no_msi"),
    ("domain_map","services/boot.asm","Exigir inventario antes del mapa","dual"),
    ("publish_root","services/switch.inc","Limpiar y publicar la puerta","factory_rights"),
    ("run_worker","services/switch.inc","Conceder una pila y una lectura","active"),
    ("restore_manager","services/switch.inc","Restaurar el gestor aislado","scrubbed"),
    ("dispatch","services/gate.inc","Validar retorno y propiedad de canal","bad_stack"),
    ("reply_gate","services/gate.inc","Suspender una respuesta de su dueno","normal"),
    ("factory","services/gate.inc","Limitar altas y generaciones","epoch_limit"),
    ("watch_irq","services/recover.inc","Recuperar turno perdido","lost_timer"),
    ("service_page","services/recover.inc","Retirar al causante de un fallo","manager_rx"),
    ("release_slot","services/recover.inc","Desmapear y borrar antes de reutilizar","scrubbed"),
    ("finish","services/recover.inc","Cerrar sin permisos ni prestamos","factory_rights"),
    ("clock_open","input/clock.inc","Calibrar y limitar trabajo","no_msi"),
    ("inventory","input/acpi.inc","Verificar ACPI y mapa de Limine","dual"),
    ("map_services","services/map.inc","Reservar cuatro marcos fisicos libres","no_pool"),
]


def offset(va):
    return va+PAGE if va<PAGE else va-9*PAGE


def variants(image, labels):
    def patch(pos, data):
        return image[:pos]+data+image[pos+len(data):]
    cpu=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    cpu.detail=True
    first=labels["map_services.candidate"]
    bound,=[i for i in cpu.disasm(image[offset(first):offset(labels["aux_end"])],first)
            if i.mnemonic=="cmp" and i.op_str=="qword ptr [rsi + 8], 0x4000"]
    require(bound.imm_size==4, "ancho del limite de RAM")
    pool=offset(bound.address)+bound.imm_offset
    old = bytearray(image)
    for n in range(2):
        struct.pack_into("<Q",old,PAGE+labels["slots"]+64*n+56,65535)
    # El gestor falla o deja de cooperar tras abrir ambos canales.
    # Ambas imagenes conservan el mismo kernel y el mismo trabajador.
    def replace_manager(code, target="esi, 0x1357"):
        client=image[3*PAGE:4*PAGE]
        start,=[i.address for i in cpu.disasm(client[16:],16)
                if i.mnemonic=="mov" and i.op_str==target]
        return patch(3*PAGE+start,code)
    return dict(abandon=replace_manager(b"\x0f\x0b"), stalled=replace_manager(b"\xeb\xfe"),
                revoked_page=replace_manager(bytes.fromhex("488b042500404000"),
                                             "qword ptr [0x402000], 0x58420047"),
                lost_timer=patch(PAGE+labels["lost"],b"\1"),
                active=patch(offset(labels["run_worker.initial"]),b"\xf4"),
                scrubbed=patch(offset(labels["release_slot.scrubbed"]),b"\xf4"),
                manager_rx=patch(3*PAGE+16,bytes.fromhex("c604250000400000")),
                bad_stack=patch(3*PAGE+16,bytes.fromhex("31e4e9e9ffffff")),
                factory_rights=patch(PAGE+labels["factory_meta"],b"\x01"),
                epoch_limit=bytes(old), no_pool=patch(pool,struct.pack("<I",0x7fffffff)))


def check_data(image, clients, labels):
    size = labels["critical_end"]
    aux = labels["aux_end"]-16*PAGE
    require(0<size<=PAGE and 0<aux<=PAGE and labels["_start"]==0 and labels["clock_open"]==16*PAGE,
            "presupuesto de codigo")
    require(image[:7]==b"\x7fELF\x02\x01\x01" and struct.unpack_from("<HHIQQ",image,16)==(2,62,1,H,64)
            and struct.unpack_from("<HHH",image,52)==(64,56,5), "cabecera de servicios")
    for n,(flags,off,va,length,mem) in enumerate([
            (5,1,0,size,size),(6,2,1,3088,11*PAGE),(4,3,12,3*PAGE,3*PAGE),
            (4,6,15,PAGE,PAGE),(5,7,16,aux,aux)]):
        require(struct.unpack_from("<II6Q",image,64+56*n)==
                (1,flags,off*PAGE,H+va*PAGE,H+va*PAGE,length,mem,PAGE),"segmento de servicios")
    require(labels["fx_base"]==labels["state_end"]==PAGE+1024 and labels["fx_end"]==PAGE+3072 and labels["data_end"]==PAGE+3088
            and labels["stack_top"]==4*PAGE and labels["client_pt"]==11*PAGE,"estado")
    tss = PAGE+labels["early_tss"]
    require(tss==2*PAGE+512 and struct.unpack_from("<Q",image,tss+4)[0]==H+4*PAGE-1536
            and struct.unpack_from("<3Q",image,tss+36)==(H+6*PAGE,H+8*PAGE,H+4*PAGE-2048)
            and struct.unpack_from("<H",image,tss+102)[0]==104
            and struct.unpack_from("<HQ",image,PAGE+labels["idt_pointer"])==(4095,H+15*PAGE),"TSS o IDTR")
    state = bytearray(3088-624)
    struct.pack_into("<4Q",state,0,0,0x10300,0,H+4*PAGE)
    state[1022-624]=1
    struct.pack_into("<H",state,1024-624,0x37f)
    struct.pack_into("<I",state,1048-624,0x1f80)
    require(labels["domain_handle"]==PAGE+624 and labels["slots"]==PAGE+784 and
            image[2*PAGE+624:2*PAGE+3088]==state,"permiso, cola o FX inicial")
    for n, role in enumerate(ROLES):
        blob=clients[role]
        pos=(3+n*2)*PAGE
        require(16<len(blob)<=PAGE and blob[:6]==bytes.fromhex("4889c80f05c3")
                and image[pos:pos+PAGE]==blob.ljust(PAGE,b"\0"),"cliente RX")
    require(not any(image[4*PAGE:5*PAGE]),"pila inicial")
    return size,aux


def analyze(image, clients, labels, deps):
    size,aux=check_data(image,clients,labels)
    cpu=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    cpu.detail=True
    ops=list(cpu.disasm(image[PAGE:PAGE+size],0))
    ops.extend(cpu.disasm(image[7*PAGE:7*PAGE+aux],16*PAGE))
    starts={i.address for i in ops}
    require(sum(i.size for i in ops)==size+aux,"hueco RX")
    for n in range(256):
        key,ist={0:("service_fault",0),6:("service_fault",0),8:("domain_stop",2),
                 12:("service_error",0),13:("service_error",0),14:("service_page",1),
                 16:("service_fault",0),17:("service_error",0),19:("service_fault",0),
                 48:("watch_irq",3),49:("timer_irq",3),63:("ghost_irq",3)}.get(n,("domain_stop",0))
        addr=labels[key]
        require(addr in starts and addr<PAGE and image[6*PAGE+n*16:6*PAGE+n*16+16]==
                struct.pack("<HHBBHII",addr,8,ist,0x8e,0x8000,0xffffffff,0),"destino de IDT")
    writes,special,edges=[],[],[]
    for i in ops:
        mn=i.mnemonic
        site=f"{i.address} {mn} {i.op_str}".strip()
        if i.group(cs.CS_GRP_JUMP) or mn in ("call","loop"):
            arg=i.operands[0]
            require(arg.type==cs.CS_OP_IMM and arg.imm in starts,"destino fuera de RX")
            edges.append(f"{i.address}>{arg.imm}")
            if mn=="call":
                require(labels["inventory"]<=i.address<labels["acpi_span"] and i.address+i.size in starts
                        and arg.imm in (labels["table_sum"],labels["acpi_span"]),"CALL fuera de inventario")
        if mn=="ret":
            require(i.address+i.size in (labels["table_sum"],labels["bad_acpi"]),"RET no autorizado")
        if mn in ("push","call","fxsave64","rep stosq","rep stosd","stosq") or any(
                a.type==cs.CS_OP_MEM and a.access&cs.CS_AC_WRITE for a in i.operands):
            writes.append(site)
        if "cr" in i.op_str or mn in ("rdmsr","wrmsr","iretq","retfq","lgdt","lidt","ltr","fxsave64","fxrstor64"):
            require(i.address<PAGE,"sitio critico en auxiliar")
            special.append(site)
        if mn in ("in","out","cli","sti","hlt","cpuid","cld","ret","call"):
            special.append(site)
        require(mn not in ("std","syscall","sysret","popfq","int","iret"),"instruccion prohibida")
    require([i.address for i in ops if i.mnemonic=="sti"]==[labels["sample_resume"]-2]
            and image[offset(labels["sample_resume"])-2:offset(labels["sample_resume"])+1]==b"\xfb\xf4\xfa",
            "ventana de calibracion")
    require([i.address for i in ops if i.mnemonic=="iretq"]==[labels[k]-2 for k in
            ("run_worker","dispatch","service_page")],"retornos de usuario")
    # El mapa de CPL3 nunca admite un puntero proporcionado por el cliente.
    def region(start,end):
        return [i for i in ops if labels[start]<=i.address<labels[end]]
    def stores(start,end):
        return [i.address+i.size+i.disp for i in region(start,end) if i.mnemonic=="mov" and
                i.operands[0].type==cs.CS_OP_MEM and i.operands[0].mem.base==cs.x86.X86_REG_RIP]
    pt=labels["client_pt"]
    require(stores("run_worker","restore_manager")==[labels[k] for k in ("deadline","owner","current_top")]
            +[pt,pt+16,pt+32,pt+40],"destinos del trabajador")
    adds=[i for i in region("run_worker","restore_manager") if i.mnemonic=="add"]
    require(len(adds)==3 and adds[0].op_str=="rax, 0x4c4b40" and adds[2].op_str=="rdx, 0xffe",
            "plazo o prestamo RO")
    load=adds[1]
    dst,src=load.operands
    require(dst.type==cs.CS_OP_REG and dst.reg==cs.x86.X86_REG_RDX and
            src.type==cs.CS_OP_MEM and src.size==8 and src.mem.base==cs.x86.X86_REG_RIP and
            not src.mem.index and load.address+load.size+src.mem.disp==labels["pool_pa"],
            "origen de pila del trabajador")
    clean=region("release_slot","release_slot.scrubbed")
    require([clean[n-1].op_str for n,i in enumerate(clean) if i.mnemonic=="rep stosq"]==
            ["ecx, 7","ecx, 6","ecx, 0x400","ecx, 0x40"] and
            [i.op_str for i in clean if i.mnemonic=="mov" and "cr3" in i.op_str]==["rdx, cr3","cr3, rdx"],
            "borrado o invalidacion")
    require([i.op_str for i in region("dispatch","reply_gate") if i.mnemonic=="push"]==
            ["0x1b","r11","0x202","0x23","rcx","rbx","rbp","rsi","rdi","r8","r9","r10","r12","r13","r14","r15"],
            "marco de llamada")
    modules={}
    for index,(key,path,purpose,negative) in enumerate(MODULES):
        a=labels[key]
        b=labels[MODULES[index+1][0]] if index+1<len(MODULES) else labels["aux_end"]
        if b==16*PAGE:
            b=size
        require(a in starts and 0<b-a<=(512 if not a else 2048),"limite de modulo")
        modules[key]=dict(source="kernel/"+path,binary="entry.elf",offset=a,bytes=b-a,
                          sha256=sha256(image[offset(a):offset(a)+b-a]),purpose=purpose,negative=negative,
                          evidence=REPORT,allowed=sorted({i.mnemonic for i in ops if a<=i.address<b}))
    require(sum(m["bytes"] for m in modules.values())==size+aux,"cobertura de modulos")
    sites=dict(writes=writes,special=special,edges=edges,dependencies=deps,
               controls={k:sha256(v) for k,v in variants(image,labels).items()})
    data=(json.dumps(sites,indent=2)+"\n").encode("ascii")
    return dict(image_sha256=sha256(image),bytes=size+aux,critical_bytes=size,data_bytes=12*PAGE,
                clients={k:dict(bytes=len(v),sha256=sha256(v)) for k,v in clients.items()},
                modules=modules,sites=SITES,sites_sha256=sha256(data)),data
