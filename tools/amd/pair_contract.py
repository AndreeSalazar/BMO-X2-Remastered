"""Enlace independiente del perfil SMP de dos servicios Rust."""
import json
import struct
import capstone as cs
from tools.amd.amd_contract import DIR
from tools.amd.resident_guard import inspect_kernel
from tools.desktop.surface_guard import inspect_surface
from tools.platform.platform_contract import ROOT, H, PAGE, LLVM, require, run, sha256

PAIR = DIR+"pair/"
SRC = "ring3/services/pair.rs"
CLIENT = "ring3/input/client.ld"
REPORT = "Reports/amd-pair.json"
DISPATCH_REPORT = "Reports/amd-dispatch.json"
MASTER = "ring3/services/master.rs"
SURFACE = "ring3/desktop/surface/surface.rs"
SURFACE_LOCALS = {(8,8),(16,8),(28,4),(32,8)}
TILE = "ring3/desktop/surface/transfer.rs"
PIXELS = "ring3/desktop/surface/tile.rs"
TILE_LOCALS = {(7,1),(8,8),(16,8)}


def rust(folder,dispatch=False,resident=False,tile=False,surface=False):
    src = SURFACE if surface else TILE if tile else MASTER if dispatch else SRC
    obj,raw,dep = [folder/("pair."+ext) for ext in ("o","bin","d")]
    extra = ["-Cjump-tables=no"] if tile or surface else []
    run("rustc",*extra,*(["--cfg","resident"] if resident else []),
        "--out-dir",folder,"--crate-type=lib","--edition=2024",
        "--target","x86_64-unknown-none","-Dwarnings","-Copt-level=z","-Cpanic=abort",
        "-Crelocation-model=static",f"--emit=dep-info={dep},obj={obj}",src)
    run(LLVM/"ld.lld.exe","-m","elf_x86_64","--defsym=base=0x400000","-T",CLIENT,
        "--oformat=binary","--gc-sections",obj,"-o",raw)
    paths = dep.read_text().splitlines()[0].rsplit(": ",1)[1].split()
    names = {(ROOT/x).resolve().relative_to(ROOT).as_posix() for x in paths}
    require(names==({src,"ring3/input/call.rs"} | ({PIXELS} if tile or surface else set())),"Rust")
    return raw.read_bytes(),names|{CLIENT}


def assemble(folder,dispatch=False,board=False,resident=False,tile=False,surface=False):
    require(not surface or (resident and not board and not tile),"superficie solo Q35")
    require(not tile or (resident and not board),"imagen de escritorio solo en QEMU")
    require(not resident or dispatch,"residente requiere MASTER")
    require(not board or dispatch,"sonda sin servicio")
    folder.mkdir(parents=True)
    client,files = rust(folder,dispatch,resident,tile,surface)
    obj = folder/"pair-asm.o"
    run("nasm","-Wall","-Werror","-w-reloc-rel-dword","-DAMD_MASTER=1","-DAMD_LOCAL=1","-DAMD_PAIR=1",
        *(["-DAMD_SURFACE=1"] if surface else []),
        *(["-DAMD_DISPATCH=1"] if dispatch else []),
        *(["-DAMD_RESIDENT=1"] if resident else []),
        *(["-DAMD_RECOVERY=1"] if resident and board else []),
        *(["-DAMD_BOARD=1"] if board else []),
        "-I","kernel/","-I",folder.as_posix()+"/","-f","elf64","-MD",folder/"asm.d",
        "-MT","amd.o",DIR+"bootstrap/boot.asm","-o",obj)
    names = (folder/"asm.d").read_text().replace("\\\n"," ").replace("\\ "," ").split()[2:]
    sources = [DIR+n for n in ("bootstrap/boot.asm","identity/profile.inc","local/layout.inc",
               "topology/topology.inc","local/map.inc","local/tables.inc","pair/entry.inc",
               "local/timer.inc","pair/context.inc","pair/gate.inc","pair/wake.inc","pair/memory.inc")]
    tail = [PAIR+n+".inc" for n in ("channel","mailbox","barrier","reopen")]
    if resident:
        sources.insert(sources.index(PAIR+"entry.inc")+1,"kernel/guards/resident.inc")
        tail.append(PAIR+"recover.inc")
    if surface:
        tail.append(PAIR+"surface.inc")
    config = "kernel/boot/limine.conf"
    if board:
        sources[1:1] = [DIR+"services/entry.inc","kernel/entry/limine.inc","kernel/entry/requests.inc"]
        sources.insert(sources.index(PAIR+"context.inc"),DIR+"services/clock.inc")
        sources.extend([DIR+"services/state.inc","kernel/metal/font.inc"])
        tail.extend(["kernel/metal/acpi.inc",DIR+"services/board.inc","kernel/metal/display.inc",
                     DIR+"diagnostics/master_ap.inc"])
        config = "kernel/boot/ryzen_rust.conf"
        if resident:
            tail.insert(tail.index("kernel/metal/display.inc"),DIR+"services/recovery.inc")
            config = "kernel/boot/ryzen_recovery.conf"
    require(names==sources+[(folder/"pair.bin").as_posix()]+tail,"dependencias NASM "+str(names))
    script = PAIR+("surface.ld" if surface else "boot.ld")
    files.update(sources+tail+[script,config])
    args = [LLVM/"ld.lld.exe","-T",script,"-z","max-page-size=4096","--build-id=none",obj]
    run(*args,"-o",folder/"symbols.elf")
    run(*args,"--strip-all","-o",folder/"entry.elf")
    labels = {}
    for line in run(LLVM/"llvm-nm.exe","-n",folder/"symbols.elf").splitlines():
        address,kind,name = line.split()
        if kind.lower()!="a":
            labels[name] = int(address,16)-H
    return (folder/"entry.elf").read_bytes(),labels,{f:sha256((ROOT/f).read_bytes()) for f in sorted(files)},client

MODULES = [
    ("_start","bootstrap/boot.asm","Admitir doce puestos unicos","duplicate"),
    ("ap_entry","topology/topology.inc","Comprobar AMD, SMT y SYSCALL","stepping"),
    ("check_local","local/map.inc","Acotar la reserva y la raiz","no_guest"),
    ("local_tables","local/tables.inc","Separar GDT, TSS e IST por CPU","io"),
    ("local_tests","pair/entry.inc","Atribuir faltas desde la pila IST","foreign_page"),
    ("timer_open","local/timer.inc","Medir y rescatar cada reloj","no_reference"),
    ("task_start","pair/context.inc","Entrar y desalojar Rust en CPL3","spin"),
    ("gate_a","pair/gate.inc","Verificar retorno y retirar el dominio","bad_stack"),
    ("notify_peer","pair/wake.inc","Avisar al par y dormir en WAIT","lost_ipi"),
    ("pair_map","pair/memory.inc","Compartir solo RX y separar las pilas","stack_nx"),
    ("channel","pair/channel.inc","Arbitrar el turno de entrega y la baja","mid_fault"),
    ("send_word","pair/mailbox.inc","Alternar celdas y verificar generacion","wrong_stamp"),
    ("rendezvous","pair/barrier.inc","Exigir altas y acuses antes de limpiar","missing"),
    ("reopen","pair/reopen.inc","Separar dos sesiones tras doce recargas","stale_epoch")
]
CORE = set(("add and bt bts call cld cli cmp cpuid div fxrstor64 fxsave64 hlt imul inc iretq "
            "ja jae jb je jmp jne lea lgdt lidt lodsq loop ltr mov movabs movzx not or out pop "
            "push rdmsr ret retfq shl shr sti stosq sub test wrmsr xor").split())|{"rep movsq","rep stosq","lock cmpxchg"}
CORE.update(("lock bts","lock btr"))
AUX = set("add or stosq and shl shr call cmp dec inc ja jae jb je jmp jne lea loop mov out sub test xor".split())|{"rep stosq","rep stosd","rep movsq","lock bts","lock btr","lock cmpxchg","lock add"}
USER = set("sub lea add bts call cmp inc je jmp jne mov movabs not or pop push rol test ud2 xor syscall ret".split())
A = 27*PAGE
U = 0x400000


def offset(va):
    return PAGE+va if va<PAGE else va-A+4*PAGE


def check_stack(user,tile=False,surface=False):
    # Recorrer el flujo real de Rust. La puerta fija vuelve al mismo nivel.
    frame = 96 if surface else 80
    by_ip = {i.address:i for i in user}
    todo = [(U+16,0)]
    depths = {}
    while todo:
        ip,depth = todo.pop()
        if ip in depths:
            require(depths[ip]==depth,"pila distinta al unir caminos")
            continue
        require(ip>=U+16 and ip in by_ip and 0<=depth<=frame,"pila fuera de marco")
        depths[ip] = depth
        i = by_ip[ip]
        op = i.mnemonic
        for x in i.operands:
            if x.type==cs.CS_OP_MEM and x.mem.base==cs.x86.X86_REG_RSP:
                require(depth==frame-8 and not x.mem.index and (
                        (x.mem.disp in (0,8,16) and x.size==8 and not tile and not surface) or
                        (surface and (x.mem.disp,x.size) in SURFACE_LOCALS) or
                        (tile and (x.mem.disp,x.size) in TILE_LOCALS)),"local fuera de pila")
        if op=="call":
            require(depth==frame-8 and i.operands[0].imm==U,"RSP de SYSCALL")
        elif op=="push":
            depth += 8
        elif op=="pop":
            require(i.op_str not in ("rsp","sp"),"destino POP")
            depth -= 8
        elif cs.x86.X86_REG_RSP in i.regs_access()[1]:
            require(ip==U+26 and i.bytes.hex()==("4883ec28" if surface else "4883ec18"),"reserva Rust")
            depth += frame-56
        if i.group(cs.CS_GRP_JUMP):
            require(i.operands[0].type==cs.CS_OP_IMM,"salto indirecto")
            todo.append((i.operands[0].imm,depth))
        if op not in ("jmp","ud2"):
            todo.append((ip+i.size,depth))


def analyze(image,l,h,client,dispatch=False,board=False,resident=False,tile=False,surface=False):
    require(not surface or (resident and not board and not tile),"prestamo fuera de Q35")
    require(not tile or (resident and not board),"tile fuera de QEMU")
    require(not resident or dispatch,"residente requiere MASTER")
    require(not board or dispatch,"perfil")
    digest = sha256(image)
    critical,aux = l["code_end"],l["policy_end"]-A
    require(0<critical<=PAGE and 0<aux<=PAGE and l["_start"]==0 and l["channel"]==A
            and image[:7]==bytes.fromhex("7f454c46020101")
            and struct.unpack_from("<HHIQQ",image,16)==(2,62,1,H,64)
            and struct.unpack_from("<6H",image,52)==(64,56,5+surface,64,9+surface,8+surface)
            and struct.unpack_from("<Q",image,40)[0]+576+64*surface==len(image),"ELF")
    segments = [(5,1,0,critical,critical),(6,2,1,320,23*PAGE),(4,3,24,len(client),len(client)),
                (6,4,25,0,2*PAGE),(5,4,27,aux,aux)]
    if surface:
        require(l["surface_page"]==28*PAGE,"pagina ajena")
        segments.append((6,5,28,0,PAGE))
    if board:
        segments[1] = (6,2,1,12608,23*PAGE)
        segments[2:] = [(flags,file+3,p,n,m) for flags,file,p,n,m in segments[2:]]
    for i,(flags,file,page,n,m) in enumerate(segments):
        va = H+page*PAGE
        require(struct.unpack_from("<II6Q",image,64+i*56)==(1,flags,file*PAGE,va,va,n,m,PAGE),"permisos")
    if board:
        require(sha256(image[2*PAGE:6*PAGE])==
                ("48351299ceccc430a0a6b38c4dd0cf9d82ff53a242f7c30ee4904810cb632331" if resident else
                 "66b682f7ffeffc061b8e143bc21866152c6cae9a01fbdd7ed4b80c779f7a06c4")
                and [l[k] for k in ("root_pa","slots","old_root","panel","glyphs","state_end")]==
                [4568,4576,8192,12288,16384,16704],"estado GOP, MP y Limine")
        # Tras comprobar los cinco segmentos y los prefijos, usar el mismo
        # desplazamiento de archivo de amd_pair para las dos RX y el cliente.
        image = image[:3*PAGE]+image[6*PAGE:]
    require((board or sha256(image[2*PAGE:2*PAGE+320])=="e2246be9d0f8c19de00f539c8e845fe71fd73350c6c0dc9d09ae20c993664af7")
            and [l[k] for k in ("root_pa","slots","root","pt","low_a","root_b","low_b",
                "user_image","stack_a","stack_b")]==
            ([4568,4576] if board else [4368,4416])+[53248,65536,69632,81920,86016,98304,102400,106496],
            "posiciones")
    require(client[:16]==bytes.fromhex("4889c80f05c3")+bytes(10) and len(client)<=PAGE
            and image[3*PAGE:4*PAGE]==client.ljust(PAGE,b"\0"),"plantilla Rust")
    cpu = cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    cpu.detail = True

    def decode(base,buf,allowed):
        ops = list(cpu.disasm(buf,base))
        require(sum(i.size for i in ops)==len(buf) and all(i.mnemonic in allowed for i in ops),"decodificacion")
        return ops

    core,aux_ops = CORE,AUX
    calls = {U,l["reload_space"],l["arm_timer"],l["sleep_once"],l["notify_peer"]}
    if board:
        core = CORE|{"js","pause"}
        aux_ops = AUX|set("lodsd rol bt movabs movzx btr div ret jbe cmovb imul stosd bts".split())|{"rep movsb"}
        calls.update(l[n] for n in ("draw","span","checksum","mp_span"))
    if surface:
        aux_ops = aux_ops|{"bts","ret"}
        calls.add(l["surface_wipe"])
    kernel = decode(0,image[PAGE:PAGE+critical],core)+decode(A,image[4*PAGE:4*PAGE+aux],aux_ops)
    if resident:
        inspect_kernel(kernel,l)
    allowed = USER|{"shl","cmove"} if dispatch else USER
    if resident:
        allowed = allowed|{"cmova","imul","movzx","mul","neg","shld"}
    if tile or surface:
        allowed = allowed|set("bt ja shr and setb jb cmovne jae dec sete".split())
    user = decode(U,client[:6],USER)+decode(U+16,client[16:],allowed)
    check_stack(user,tile,surface)
    if surface:
        inspect_surface(kernel,user,l)
    if dispatch:
        # RCX es el LAPIC, RDX solo el byte LAUNCH del BSP. Sin punteros.
        pos = image.index(bytes.fromhex("681000400031c031db"),PAGE,PAGE+critical)+9
        require(image[pos:pos+10]==bytes.fromhex("4489c10fb615")+
                struct.pack("<i",l["slots"]+176-(pos-PAGE+10)),"escalares MASTER")
    # Hojas de retorno derivadas de root_pa, misma RX, dos RW NX separadas.
    pt = offset(l["remap_pair"])
    require(image[pt+41:pt+78].hex()==
            "480505b00000488907488906480502100000480fbae83f4889471048050010000048894610"
            and l["code_end"]==l["remap_pair"]+83,"remapeo CPL3")
    pos = offset(l["release_second"])
    require(image[pos+6:pos+10]==struct.pack("<I",0x40000) and image[pos+16]==3
            and image[offset(l["final_ack"]):offset(l["final_ack"])+8].hex()=="41c6819c00000002",
            "segunda sesion")
    starts = {i.address for i in kernel+user}
    edges,writes,special,refs = [],[],[],[]
    for i in kernel+user:
        op = i.mnemonic
        if tile and i.address>=U:
            for x in i.operands:
                if x.type==cs.CS_OP_MEM and op!="lea":
                    require(x.mem.base==cs.x86.X86_REG_RSP and not x.mem.segment and not x.mem.index
                            and (x.mem.disp,x.size) in TILE_LOCALS,"memoria fuera de pila")
        label = f"{i.address} {op} {i.op_str}".strip()
        if i.group(cs.CS_GRP_JUMP) or op in ("loop","call"):
            x = i.operands[0]
            require(x.type==cs.CS_OP_IMM and x.imm in starts and (x.imm>=U)==(i.address>=U),label)
            if op=="call":
                require(i.address+i.size in starts and x.imm in calls,label)
            edges.append(f"{i.address}>{x.imm}")
        if (board and op in ("rep movsb","stosd")) or op in ("call","push","ltr","fxsave64","stosq","rep stosq","rep stosd","rep movsq") or op.startswith("lock "):
            writes.append(label)
        for x in i.operands:
            if x.type!=cs.CS_OP_MEM:
                continue
            if x.mem.base==cs.x86.X86_REG_RIP:
                dst = i.address+i.size+x.mem.disp
                require(dst in starts or PAGE<=dst<=27*PAGE-x.size,label)
                refs.append(f"{i.address}>{dst}")
            if x.access&cs.CS_AC_WRITE and not (board and op in ("rep movsb","stosd")) and op not in ("fxsave64","stosq","rep stosq","rep stosd","rep movsq") and not op.startswith("lock "):
                require(op in ("mov","and","inc","lock cmpxchg") or (board and op=="bts"),label)
                if surface and i.address>=U:
                    require(op=="mov" and not x.mem.index and not x.mem.segment and (
                            (x.mem.base==cs.x86.X86_REG_RSP and (x.mem.disp,x.size) in SURFACE_LOCALS) or
                            (i.address==U+648 and i.bytes.hex()=="8930")),label)
                elif tile and i.address>=U:
                    require((op,x.mem.disp) in {("mov",7),("mov",8),("mov",16)},label)
                elif i.address>=U:
                    require(not x.mem.index and x.size==8 and (
                            (not x.mem.base and x.mem.disp==0x402000) or
                            (x.mem.base==cs.x86.X86_REG_RSP and x.mem.disp in (0,8,16))),label)
                writes.append(label)
        if op in ("cli","cld","cpuid","out","hlt","sti","iretq","lgdt","lidt","ltr","ud2","syscall",
                  "fxsave64","fxrstor64","retfq","ret","call","rdmsr","wrmsr","div") or "cr" in i.op_str or i.op_str.startswith("ss,"):
            special.append(label)
    control = ["rax, cr0","rax, cr4","cr4, rax","cr3, rax","rdx, cr2","cr3, rax",
               "rcx, cr3","cr3, rcx","rax, cr3","cr3, rax"]
    ports = ["0xe9, al","0xa1, al","0x21, al","0xe9, al"]
    if board:
        control.insert(5,"cr3, rax")
        control.insert(0,"rax, cr3")
        ports.pop()
    require([i.address for i in user if i.mnemonic in ("ret","syscall")]==[U+3,U+5]
            and [i.op_str for i in kernel if "cr" in i.op_str]==control
            and [i.mnemonic for i in kernel if i.mnemonic in ("wrmsr","rdmsr")]==
                ["rdmsr"]*3+["wrmsr"]*3+["rdmsr","wrmsr"],"control")
    resume = [l["sleep_once.woke"],l["wait_woke"]]
    require([i.address+2 for i in kernel if i.mnemonic=="sti"]==resume
            and [i.address+1 for i in kernel if i.mnemonic=="hlt"]==([l["halt.idle"]+1] if board else [])+[l["park"]+1,*resume]
            and all(image[PAGE+a-2:PAGE+a+1]==bytes.fromhex("fbf4fa") for a in resume)
            and [i.op_str for i in kernel if i.mnemonic=="out"]==ports,
            "IF o E/S")
    # STAR, LSTAR, FMASK y EFER. Comprobar tambien los tres MSR previos.
    pos = offset(l["start_service.root"])
    require(image[pos:pos+58].hex()==
            "0f22d8b9810000c031c0ba080000000f30ffc14889d84889da48c1ea200f30"
            "b9840000c0b80047040031d20f30b9800000c00f320fbae8000f30"
            and [image[offset(i.address)-5:offset(i.address)].hex() for i in kernel
                 if i.mnemonic=="rdmsr"]==["b9800000c0","b977020000","b91b000000","b9800000c0"],
            "MSR no autorizado")
    require([i.bytes.hex() for i in kernel if i.mnemonic in
             ("lgdt","ltr","lidt","retfq","fxrstor64","fxsave64","iretq","rep movsq","rep stosq","rep stosd")
             or i.op_str.startswith("ss,")]==
            ["410f0191c8010000","0f00d8","410f0199d2010000","8ed0","48cb","490fae8900080000",
             "48cf","490fae8100060000","490fae8900080000","f348a5","8ed0","490fae8900060000",
             "48cf","48cf","490fae8900080000","f348ab","f348ab","8ed0","f348ab","f348ab","f348ab","f348ab","f348ab","f348a5","f3ab"]+(["f348ab"] if surface else []),"estado y limpieza")
    lapic = (
            ["41c7825003000000000100","41c7826003000000000100","41c782f00000003f010000",
             "41c782e003000003000000","41c7828003000000000000","41c7822003000030000000",
             "41898280030000","41c7828003000000000000","41c7822003000030000100",
             "41c782b000000000000000","41c7822003000030000100","41898280030000"])
    if board:
        lapic[:5] = ["418982"+struct.pack("<I",i).hex() for i in range(0x320,0x380,16)]+lapic[2:4]
        # Dos muestras de progreso, dos de LAPIC, entrada, dos plazos,
        # salida y dos muestras de WAIT. Prohibir lecturas de 64 bits.
        require([i.bytes.hex() for i in kernel if "8001d0f0" in i.op_str]==
                ["8b"+reg+"25f0d00180" for reg in
                 ("14","04","04","0c","04","04","0c","04","0c","0c")],"HPET de 32 bits")
        pos = offset(l["timer_open.reference"])
        require(image[pos+7:pos+14].hex()=="48c7c700d00180" and
                [i.bytes.hex() for i in kernel if pos<=offset(i.address)<offset(l["timer_open.pulse"])
                 and i.mnemonic=="mov" and i.op_str.startswith("dword ptr [rdi")]==["c7471001000000"],
                "HPET solo contador")
    require([i.bytes.hex() for i in kernel if i.mnemonic=="mov" and
             i.op_str.startswith("dword ptr [r10")]==lapic,"LAPIC")
    locked = [i for i in kernel if i.mnemonic.startswith("lock ")]
    if board:
        publication = locked.pop(3)
        require(publication.address==l["release.send"]+14 and publication.bytes.hex()=="f0480fb17710",
                "publicacion AP unica")
    # El indice solo selecciona 0 o 16. Cada celda termina antes de IDT.
    index = "418b497083e101c1e104"
    require(image[offset(l["send_word"])+14:offset(l["send_word.publish"])].hex()==
            index+"49899409e00100004989bc09e801000041c6417801" and
            image[offset(l["take_word"]):offset(l["take_word.stamp"])+8].hex()==
            index+"4889f883f0064939840be8010000" and
            image[offset(l["take_word.stamp"])+14:offset(l["take_word.stamp"])+22].hex()==
            "498b940be0010000","celdas y sello")
    require(locked[0].bytes[:4].hex()=="f00fb015" and
            locked[0].address+locked[0].size+locked[0].operands[0].mem.disp==l["status"] and
            [i.bytes.hex() for i in locked[1:]]==
            ["f0410fba714002","f0410fba6b4001","f0410fba694002","f0410fb15140","f0410fb15140",
             "f0410fba714002","f04183434008"],"arbitraje de WAIT")
    require([i.bytes.hex() for i in kernel if i.op_str.startswith("dword ptr [r11") and
             i.mnemonic in ("bt","mov")]==["410fbaa3000300000c","41898b10030000","41c7830003000032000000"]
            and image[offset(l["notify_peer"]):offset(l["notify_peer.done"])+1].hex()==
                "41f64340047435418b89c000000083f106c1e11849c7c300c00180410fbaa3000300000c7216"
                "41898b1003000041c783000300003200000041ff415cc3","ICR del par")
    for vector in (48,49,50):
        gate = bytes.fromhex("66418981")+struct.pack("<I",512+16*vector)
        ist = bytes.fromhex("41c681")+struct.pack("<I",516+16*vector)+b"\x03"
        at = image.index(gate+ist,PAGE,PAGE+critical)
        require(image[at-7:at]==b"\x48\x8d\x05"+struct.pack("<i",l["local_irq"]-(at-PAGE)),
                "destino IST3")
    vectors = {n:l[k] for n,k in ((2,"unexpected"),(6,"local_ud"),(8,"local_df"),(13,"local_gp"),
                                  (14,"local_pf"),(48,"local_irq"),(49,"local_irq"),(50,"local_irq"),("default","unexpected"))}
    require(set(vectors.values())|{l["gate_a"],l["gate_b"],l["local_tests"],U+5,U+16}<=starts,"destinos")
    sites = json.dumps(dict(edges=edges,writes=writes,special=special,references=refs,vectors=vectors,
                       frames=dict(ist1=[40,48],ist2=[48],ist3=[160],ist4=[40],service=[40],wait=[8,24],
                                   rust=[96 if surface else 80])),indent=2)+"\n"
    modules = {}
    parts = MODULES
    if board:
        parts = [("_start","services/entry.inc","Validar el framebuffer y salvar CR3","no_fb"),*MODULES[1:],
                 ("inventory","kernel/metal/acpi.inc","Validar mapa y XSDT","no_rsdp"),
                 ("survey","services/board.inc","Validar MADT, HPET y reserva","bad_hpet"),
                 ("report","services/board.inc","Cotejar sumas y acuses","bad_proof"),
                 ("finish","kernel/metal/display.inc","Dibujar el resultado","single"),
                 ("master_ap","diagnostics/master_ap.inc","Validar los doce descriptores","duplicate")]
    if surface:
        parts = [*parts,("surface_gate","pair/surface.inc","Prestar y retirar una pagina sin alias de usuario","late_write")]
    for idx,(name,source,purpose,negative) in enumerate(parts):
        a = l[name]
        b = l[parts[idx+1][0]] if idx+1<len(parts) else A+aux
        if b==A:
            b = critical
        require(a in starts and 0<b-a<=(512 if not a else 2048),name)
        if dispatch:
            negative = {"spin":"bad_launch","mid_fault":"bad_sum"}.get(negative,negative)
        if board:
            negative = {"no_guest":"bad_wp","missing":"lost_ipi"}.get(negative,negative)
        modules[name] = dict(source=source if source.startswith("kernel/") else DIR+source,binary="entry.elf",offset=a,bytes=b-a,
                            sha256=sha256(image[offset(a):offset(a)+b-a]),purpose=purpose,
                            negative=negative,evidence="Reports/ryzen-rust.json" if board else DISPATCH_REPORT if dispatch else REPORT,
                            allowed=sorted({i.mnemonic for i in kernel if a<=i.address<b}))
    require(sum(m["bytes"] for m in modules.values())==critical+aux,"cobertura")
    clients = dict(pair=dict(source=SRC,bytes=len(client),sha256=sha256(client),instances=2,
                             allowed=sorted({i.mnemonic for i in user})))
    if dispatch:
        clients = {"master":dict(clients["pair"],source=MASTER)}
    file = "rust-sites.json" if board else "dispatch-sites.json" if dispatch else "pair-sites.json"
    if resident:
        file = "recovery-sites.json" if board else "resident-sites.json"
        for m in modules.values():
            m["evidence"] = "Reports/ryzen-recovery.json" if board else "Reports/amd-resident.json"
        modules["channel"]["negative"] = "bad_cancel"
        modules["reopen"]["negative"] = "stale_epoch"
        modules["reopen"]["purpose"] = "Validar baja, limpiar y reabrir una sola vez"
    if tile:
        clients = {"tile":dict(clients["master"],source=TILE,binary="pair.bin",
                    purpose="Cancelar y confirmar un recorte sin direcciones",
                    evidence="Reports/desktop-tile.json",negative="wrong_pixel")}
        file = "tile-sites.json"
    if surface:
        clients = {"surface":dict(clients["master"],source=SURFACE,binary="pair.bin",
                    purpose="Componer y cotejar una pagina en dos intercambios",
                    evidence="Reports/desktop-surface.json",negative="read_only")}
        file = "surface-sites.json"
        for label,m in modules.items():
            m["evidence"] = "Reports/desktop-surface.json"
            m["negative"] = {
                "_start":"duplicate", "ap_entry":"stepping", "check_local":"no_guest",
                "local_tables":"nx", "local_tests":"guard", "timer_open":"no_reference",
                "task_start":"bad_launch", "gate_a":"bad_stack", "notify_peer":"missing_flush",
                "pair_map":"read_only", "channel":"late_write", "send_word":"wrong_stamp",
                "rendezvous":"missing_flush", "reopen":"stale_flush", "surface_gate":"late_write"
            }[label]
    return dict(bytes=critical+aux,critical_bytes=critical,data_bytes=23*PAGE,sha256=digest,
                clients=clients,dependencies=h,modules=modules,sites=DIR+"contracts/"+file,
                sites_sha256=sha256(sites.encode())),sites
