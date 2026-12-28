"""Enlace aislado del compositor. NASM produce todos los bytes RX del supervisor."""
import json
import struct

import capstone as cs

from tools.platform.platform_contract import ROOT, LLVM, PAGE, H, require, run, sha256

DIR = "kernel/display/"
RUST = "ring3/desktop/"
REPORT = "Reports/desktop-qemu.json"
SITES = DIR+"sites.json"
USER = 0x400000
TEXT = 10517
RO = 616
MODULES = [
    ("_start","boot.asm","Admitir solo el BSP Q35 AMD","vendor"),
    ("loan","loan.inc","Validar el prestamo de 800 por 600","pitch"),
    ("build_map","map.inc","Separar tablas, pilas y codigo de usuario","kernel_read"),
    ("tables","cpu.inc","Instalar TSS, IST y plazo de salida","timeout"),
    ("next_block","turn.inc","Alternar concesiones de una pagina","read_only"),
    ("gate","turn.inc","Exigir token, turno y marco antes de avanzar","stale"),
    ("retire","present.inc","Publicar cuadros completos con plazo y retirar la superficie","cancel"),
]
KERNEL = set(("loop jne jb or shl jae lea cld inc add shr bts retfq wrmsr bt hlt stosq "
              "cli and movabs iretq movzx lodsq ja xor cpuid lgdt lidt ltr sub push rdmsr "
              "test cmp jmp je mov out").split())|{"jbe","sti","rep movsq","rep stosq"}
CLIENT = set(("cmovge cmovb push not jne call cmp sete mul bt add neg idiv jb dec xor jae cdqe jo shl "
              "jmp sar jl inc jge cmovle js setbe movsxd cmovg cmovne seto setae jbe movzx imul "
              "ud2 or cmovae test cdq mov syscall cmove div shr movabs ja ret cmovs jle sub "
              "rol int3 and jg cmovl pop je lea").split())|{"sbb","movsx","setne","jns","cmovns","rep movsq","rep stosq","rep stosb"}


def assemble(folder):
    folder.mkdir(parents=True)
    flags = ["--cfg","intro","--target=x86_64-unknown-none","--edition=2024","-Dwarnings","-Copt-level=s",
             "-Cpanic=abort","-Coverflow-checks=yes","-Cjump-tables=no","-Ccodegen-units=1",
             "-Crelocation-model=static","-Cno-redzone=yes"]
    library = folder/"libdesktop.rlib"
    run("rustc",*flags,"--crate-name","desktop","--crate-type=rlib",RUST+"lib.rs",
        f"--emit=link={library},dep-info={folder/'lib.d'}")
    run("rustc",*flags,"--extern","desktop="+str(library),"--crate-type=staticlib","-Clto=fat",
        RUST+"qemu/display.rs",f"--emit=link={folder/'display.a'},dep-info={folder/'display.d'}")
    sources = set()
    for f in ("lib.d","display.d"):
        names = (folder/f).read_text().splitlines()[0].split(": ",1)[1].split()
        sources.update((ROOT/n).resolve().relative_to(ROOT).as_posix() for n in names)
    require(sources=={RUST+n for n in ("lib.rs","render/region.rs","render/frame.rs",
            "render/typeface.rs","render/skyline.rs","qemu/display.rs","render/intro.rs")},
            "dependencias Rust "+str(sources))
    run(LLVM/"ld.lld.exe","-m","elf_x86_64","-T",RUST+"qemu/display.ld","--gc-sections",
        "--build-id=none",folder/"display.a","-o",folder/"user.elf")
    sizes = {parts[0]:list(map(int,parts[1:])) for line in run(LLVM/"llvm-size.exe","-A",
             folder/"user.elf").splitlines() if (parts:=line.split()) and parts[0].startswith(".")}
    require({k:v for k,v in sizes.items() if not k.startswith(".debug")}==
            {".text":[TEXT,USER],".rodata":[RO,USER+3*PAGE]},"secciones Rust "+str(sizes))
    run(LLVM/"llvm-objcopy.exe","-O","binary",folder/"user.elf",folder/"user.bin")
    run("nasm","-Wall","-Werror","-w-reloc-rel-dword","-w-reloc-abs-qword","-I","kernel/",
        "-I",folder.as_posix()+"/","-f","elf64","-MD",folder/"kernel.d","-MT","display.o",
        DIR+"boot.asm","-o",folder/"kernel.o")
    names = (folder/"kernel.d").read_text().replace(chr(92)+chr(10)," ").split()[2:]
    asm = [DIR+"boot.asm","kernel/entry/limine.inc","kernel/entry/requests.inc"]+[
        DIR+n+".inc" for n in ("layout","loan","map","cpu","turn","present","state")]
    require(names==asm+[(folder/"user.bin").as_posix()],"grafo NASM")
    sources.update(asm+[DIR+"display.ld",RUST+"qemu/display.ld","kernel/boot/limine.conf"])
    args = [LLVM/"ld.lld.exe","-T",DIR+"display.ld","-z","max-page-size=4096",
            "--build-id=none",folder/"kernel.o"]
    run(*args,"-o",folder/"symbols.elf")
    run(*args,"--strip-all","-o",folder/"entry.elf")
    labels = {}
    for line in run(LLVM/"llvm-nm.exe","-n",folder/"symbols.elf").splitlines():
        addr,kind,name = line.split()
        if kind.lower()!="a":
            labels[name] = int(addr,16)-H
    return ((folder/"entry.elf").read_bytes(),labels,
            {s:sha256((ROOT/s).read_bytes()) for s in sorted(sources)},(folder/"user.bin").read_bytes())


def stack_depth(ops,edges,*,live=False):
    # Seguir tambien los marcos de los auxiliares de Rust y el memset de la GOT R NX.
    by_ip = {i.address:i for i in ops}
    todo = [(0x400010 if live else USER,0,())]
    seen = {}
    high = 0
    while todo:
        ip,depth,frames = todo.pop()
        key = ip,frames
        if key in seen:
            require(seen[key]==depth,"union de pilas")
            continue
        require(ip in by_ip and 0<=depth<=PAGE and len(frames)<=12,"flujo de usuario")
        seen[key] = depth
        high = max(depth,high)
        i = by_ip[ip]
        op = i.mnemonic
        nxt = ip+i.size
        if op=="call":
            todo.append((edges[ip],depth+8,frames+((nxt,depth),)))
            continue
        if op=="ret":
            require(frames and depth==frames[-1][1]+8,"retorno de Rust")
            todo.append((frames[-1][0],depth-8,frames[:-1]))
            continue
        if op=="syscall" and live:
            require(ip==0x400003 and frames and depth>=8,"retorno de llamada de pantalla")
            todo.append((nxt,depth,frames))
            continue
        if op=="syscall":
            require(ip==USER+25 and depth==0 and not frames,"marco terminal")
            continue
        if op=="ud2":
            continue
        require(op!="int3","relleno ejecutable")
        if op=="push":
            depth += 8
        elif op=="pop":
            require(i.op_str!="rsp","pop rsp")
            depth -= 8
        elif cs.x86.X86_REG_RSP in i.regs_access()[1]:
            require(op in ("sub","add") and i.op_str.startswith("rsp, ") and
                    i.operands[1].type==cs.CS_OP_IMM,"RSP variable")
            depth += (1 if op=="sub" else -1)*i.operands[1].imm
        if i.group(cs.CS_GRP_JUMP):
            todo.append((edges[ip],depth,frames))
        if op!="jmp":
            todo.append((nxt,depth,frames))
    if live:
        require(any(ip==0x400003 for ip,_ in seen),"falta puerta del compositor")
    else:
        require((USER+25,()) in seen,"salida Rust")
    return high


def decode(cpu,raw,start,allowed):
    ops = list(cpu.disasm(raw,start))
    require(sum(i.size for i in ops)==len(raw) and
            all(i.mnemonic in allowed for i in ops),"instrucciones fuera de contrato")
    return ops


def inspect_ops(ops,user,client):
    starts = {i.address for i in ops}
    edges,writes,special,refs = {},[],[],[]
    for i in ops:
        op = i.mnemonic
        tag = f"{i.address} {op} {i.op_str}".strip()
        if op in ("call","loop") or i.group(cs.CS_GRP_JUMP):
            x = i.operands[0]
            if x.type==cs.CS_OP_IMM:
                dst = x.imm
            else:
                require(user and op=="call" and i.address==USER+4505 and
                        i.bytes.hex()=="ff15c1200000","salto indirecto")
                slot = i.address+i.size+x.mem.disp-USER
                dst, = struct.unpack_from("<Q",client,slot)
                require(slot==0x3260 and dst==USER+0x28d0,"GOT de memset")
            require(dst in starts,tag)
            edges[i.address] = dst
        if op in ("push","call","stosq") or op.startswith("rep "):
            writes.append(tag)
        for x in i.operands:
            if x.type!=cs.CS_OP_MEM:
                continue
            if x.mem.base==cs.x86.X86_REG_RIP:
                dst = i.address+i.size+x.mem.disp
                if user:
                    require(USER+12288<=dst<=USER+len(client)-x.size,tag)
                else:
                    require(dst in starts or PAGE<=dst<489*PAGE,tag)
                refs.append([i.address,dst])
            if x.access&cs.CS_AC_WRITE and not op.startswith("rep ") and op!="stosq":
                require(not x.mem.segment and (not user or x.mem.base!=cs.x86.X86_REG_RIP),tag)
                writes.append(tag)
        if op in ("iretq","retfq","lgdt","lidt","ltr","rdmsr","wrmsr","out","hlt","syscall",
                  "sti","cpuid","call","ret","ud2","int3","cli","cld","div","idiv") or "cr" in i.op_str:
            special.append(tag)
    return dict(edges=sorted(edges.items()),writes=writes,special=special,refs=refs),edges

def guard(kernel,l,raw):
    # Destinos RIP de escrituras explicitas. El resto de escrituras se fija por
    # los sitios, los marcos de pila y los intervalos implicitos de las cadenas.
    dest = []
    strings = []
    for j,i in enumerate(kernel):
        if i.mnemonic in ("rep stosq","rep movsq"):
            k = j-2 if i.address in (1273,1395) else j-1
            n = kernel[k]
            require(n.mnemonic=="mov" and n.op_str.startswith("ecx, ") and
                    n.operands[1].type==cs.CS_OP_IMM,"contador de copia")
            strings.append((i.address,n.operands[1].imm))
        for op in i.operands:
            if op.type==cs.CS_OP_MEM and op.access&cs.CS_AC_WRITE and op.mem.base==cs.x86.X86_REG_RIP:
                dest.append((i.address+i.size+op.mem.disp,op.size))
    expected = [0x1140,0x1148,0x6ff8,0x7ff0,0x8000,0x6000,0xa000,0xb010,
                0x9000,0x9008,0x9010,0x9fa8,0x9fb8,0x9fc8,0x9090,0x9098,0x9f80,
                0xc000,0xc008,0xc010,0xc018,0xc040]
    require(dest==[(at,8) for at in expected]+[
        (0x1192,2),(0x1194,1),(0x1197,1),(0x2084,1),(0x20e0,2),(0x2300,2),
        (0xc080,8),(0x1150,8),(0x1150,8),(0xc080,8),(0x1158,4),(0x1160,1),
        (0x1150,8),(0x1160,1),(0x8008,8),(0x8008,8)],"destino de supervisor")
    require(strings==[(605,4096),(1273,512),(1395,512),(1663,469),(1877,512),
                      (2022,240000),(2046,512),(2073,469),(2136,471*512),(2151,471)],"copia sin limite")
    require([i.address for i in kernel if i.mnemonic=="stosq"]==[786,978,1338,1916,1967]
            and [i.address for i in kernel if i.mnemonic=="rep movsq"]==[2022] and
            [i.op_str for i in kernel if i.mnemonic=="out"]==["0x21, al","0xa1, al","0xe9, al","0xe9, al"],
            "cadenas o puertos")
    require([i.address for i in kernel if i.mnemonic=="wrmsr"]==[1119,1133,1151,1165]
            and [i.address for i in kernel if i.mnemonic=="rdmsr"]==[126,139,156,1114]
            and [i.address for i in kernel if i.mnemonic=="iretq"]==[1513]
            and [i.address for i in kernel if i.op_str=="cr3, rax"]==
            [1041,1378,1669,1883,2000,2079,2119,2157],"CR3 o MSR")
    require(l["retire.resume"]==2110 and [i.address for i in kernel if i.mnemonic=="sti"]==[2108]
            and [i.address for i in kernel if i.mnemonic=="hlt"]==[2109,2168],"reposo")
    for start,pattern in [
        (320,"48817818800c0000"),(1525,"4881f91b004000"),(1538,"4981fb00904000"),
        (1551,"4883f801"),(1570,"48393d270b0000757a"),(1596,"81f9f6030000"),
        (1663,"f348ab0f20d80f22d8"),(1877,"f348ab0f20d80f22d8"),
        (2010,"48c7c700002080b980a90300f348a5"),(2108,"fbf4fa")]:
        require(raw[start:start+len(pattern)//2].hex()==pattern,"contrato "+str(start))
    require({l[x] for x in ("gate","page_fault","expired","fault","long_mode","stop.idle")}
            <= {i.address for i in kernel},"destino de puerta")


def analyze(image,l,deps,client):
    size = l["code_end"]
    require(l["_start"]==0 and 0<size<=PAGE and len(image)==29248 and
            image[:7]==bytes.fromhex("7f454c46020101") and
            struct.unpack_from("<HHIQQ",image,16)==(2,62,1,H,64) and
            struct.unpack_from("<Q",image,40)[0]==28736 and
            struct.unpack_from("<6H",image,52)==(64,56,4,64,8,7),"ELF")
    segments = [(5,1,0,size,size),(6,2,1,540,13*PAGE),(4,3,14,12904,12904),(6,7,18,0,471*PAGE)]
    for i,(flags,file,page,n,m) in enumerate(segments):
        va = H+page*PAGE
        require(struct.unpack_from("<II6Q",image,64+i*56)==(1,flags,file*PAGE,va,va,n,m,PAGE),"permisos")
    require([l[k] for k in ("idt","root","low_pt","video_pt","client","user_stack",
                            "tile_page","frame","end_image")]==[PAGE*i for i in (2,6,12,13,14,18,19,20,489)]
            and sha256(image[8192:8732])=="37b7da3533ed4d39390514e28423f776ca8c50e28315592bf445b7236f98afb6",
            "layout")
    require(len(client)==3*PAGE+RO and not any(client[TEXT:12288]) and
            image[3*PAGE:7*PAGE]==client.ljust(4*PAGE,b"\0") and
            client[:29].hex()=="57524889f74889d64889cae80d0000005e5f89c2b8010000000f050f0b","cliente")
    cpu = cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    cpu.detail = True
    raw = image[PAGE:PAGE+size]
    kernel = decode(cpu,raw,0,KERNEL)
    user = decode(cpu,client[:TEXT],USER,CLIENT)
    ksites,_ = inspect_ops(kernel,False,client)
    usites,edges = inspect_ops(user,True,client)
    guard(kernel,l,raw)
    high = stack_depth(user,edges)
    require(high==848 and [i.address for i in user if i.mnemonic=="syscall"]==[USER+25],"puerta Rust "+str(high))
    sites = json.dumps(dict(kernel=ksites,user=usites,stack_bytes=high),indent=2)+"\n"
    modules = {}
    for idx,(name,src,why,bad) in enumerate(MODULES):
        a = l[name]
        end = l[MODULES[idx+1][0]] if idx+1<len(MODULES) else size
        require(0<end-a<=(512 if not a else 2048) and a in {i.address for i in kernel},name)
        modules[name] = dict(source=DIR+src,binary="entry.elf",offset=a,bytes=end-a,
            sha256=sha256(raw[a:end]),purpose=why,negative=bad,evidence=REPORT,
            allowed=sorted({i.mnemonic for i in kernel if a<=i.address<end}))
    rust = dict(source=RUST+"qemu/display.rs",binary="user.bin",bytes=len(client),text=TEXT,rodata=RO,
                sha256=sha256(client),stack_bytes=high,purpose="Componer 475 bloques y animar 64 cuadros",
                evidence=REPORT,negative="guard",allowed=sorted({i.mnemonic for i in user}))
    return dict(bytes=size,critical_bytes=size,data_bytes=13*PAGE,sha256=sha256(image),
                clients={"display":rust},dependencies=deps,modules=modules,sites=SITES,
                sites_sha256=sha256(sites.encode())),sites
