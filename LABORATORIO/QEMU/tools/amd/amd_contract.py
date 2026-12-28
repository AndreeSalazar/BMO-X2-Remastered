"""Perfil QEMU de arranque MP. Verificar el ELF enlazado y cada escritura."""
import json
import struct

import capstone as cs
from tools.platform.platform_contract import ROOT, LLVM, H, PAGE, require, run, sha256

DIR = "kernel/cpu/amd/ryzen_5_5600x/"
SITES = DIR+"contracts/sites.json"
MODULES = [
    ("_start","bootstrap/boot.asm","Admitir 12 LAPIC distintos antes del primer envio","duplicate"),
    ("ap_entry","topology/topology.inc","Contrastar CPUID y seleccionar una pila por LAPIC","no_smt"),
    ("release","diagnostics/work.inc","Publicar una vez y comprobar doce sumas disjuntas","missing"),
]


MASTER = [
    *MODULES[:2],
    ("release","smp/master.inc","Liberar once AP y exigir once altas","missing"),
    ("dispatch","smp/master.inc","Repartir por nucleos o por hilos","wrong_rank"),
    ("collect","smp/master.inc","Comprobar acuse, cuenta y suma de cada AP","wrong_sum"),
    ("partition","smp/worker.inc","Consumir solo el turno propio y registrar la causa","future"),
]


LOCAL = ["local/"+n+".inc" for n in ("layout","map","tables","traps","timer","switch","coherence")]


def assemble(folder,master=False,local=False,idle=False):
    require(not idle or master and local,"reposo requiere AMD_LOCAL")
    folder.mkdir(parents=True)
    obj = folder/"amd.o"
    run("nasm","-Wall","-w-reloc-rel-dword","-Werror",*(["-DAMD_MASTER=1"] if master else []),
        *(["-DAMD_LOCAL=1"] if local else []),*(["-DAMD_IDLE=1"] if idle else []),
        "-I","kernel/","-f","elf64",
        "-MD",folder/"files.d","-MT","amd.o",DIR+"bootstrap/boot.asm","-o",obj)
    files = (folder/"files.d").read_text().replace("\\\n"," ").split()[2:]
    inputs = ["bootstrap/boot.asm","identity/profile.inc","topology/topology.inc",
              "smp/master.inc","smp/worker.inc"] if master else [part[1] for part in MODULES]
    if local:
        require(master,"requiere MASTER")
        inputs = inputs[:2]+LOCAL[:1]+inputs[2:3]+LOCAL[1:]+inputs[3:]
    require(files==[DIR+part for part in inputs],"includes AMD")
    hashes = {name:sha256((ROOT/name).read_bytes()) for name in files+[DIR+"bootstrap/boot.ld","kernel/boot/limine.conf"]}
    args = [LLVM/"ld.lld.exe","-T",DIR+"bootstrap/boot.ld","-z","max-page-size=4096","--build-id=none",obj]
    run(*args,"-o",folder/"symbols.elf")
    run(*args,"--strip-all","-o",folder/"entry.elf")
    labels = {}
    for line in run(LLVM/"llvm-nm.exe","-n",folder/"symbols.elf").splitlines():
        address,kind,name = line.split()
        if kind.lower()!="a":
            labels[name] = int(address,16)-H
    return (folder/"entry.elf").read_bytes(),labels,hashes


def analyze(image,labels,hashes,master=False):
    require(master==("dispatch" in labels),"perfil MP")
    parts = MASTER if master else MODULES
    size = labels["code_end"]
    require(image[:7]==b"\x7fELF\x02\x01\x01" and 0<size<=PAGE and labels["_start"]==0
            and struct.unpack_from("<HHIQQ",image,16)==(2,62,1,H,64)
            and struct.unpack_from("<6H",image,52)==(64,56,2,64,6,5)
            and struct.unpack_from("<Q",image,40)[0]+384==len(image),"cabecera AMD")
    for n,(flags,length,mem) in enumerate(((5,size,size),(6,224,14*PAGE))):
        va = H+n*PAGE
        require(struct.unpack_from("<II6Q",image,64+n*56)==(1,flags,(n+1)*PAGE,va,va,length,mem,PAGE),
                "carga AMD")
    request = (0xf6b8f4b39de7d1ae,0xfab91a6940fcb9cf,0x785c6ed015d3e316,0x181e920a7852b9d9,
               0xf9562b2d5c95a6c8,0x6a7b384944536bdc,4,0xc7b1dd30df4c8b88,0x0a82e883a194f07b,
               0x95a67b819a1b857e,0xa0b61b723b6a73e0,0,0,0xadc0e0531bb10d03,0x9572709f31764c62)
    require(image[2*PAGE:2*PAGE+224]==struct.pack("<15Q",*request)+bytes(104)
            and [labels[n] for n in ("revision","response","leader","status","directory","boot_stack",
                 "slots","end_slots")]==[4128,4192,4216,4220,4224,8192,12288,61440],"estado AMD")
    rx = image[PAGE:PAGE+size]
    decoder = cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    decoder.detail = True
    ops = list(decoder.disasm(rx,0))
    starts = {i.address for i in ops}
    require(sum(i.size for i in ops)==size and labels["release.send"] in starts,"RX AMD")
    allowed = set(("add and bt bts cld cli cmp cpuid dec hlt inc ja jae jb je jmp jne lea loop "
                   "mov or out pause shl shr test xor").split())
    if master:
        allowed.update(("imul","movzx"))
    writes,edges,special,refs = [],[],[],[]
    for i in ops:
        site = f"{i.address} {i.mnemonic} {i.op_str}".strip()
        compact_sub = master and i.address==labels["collect.sum_terms"]+4 and i.bytes.hex()=="29ea"
        require(i.mnemonic in allowed or compact_sub,site)
        if i.group(cs.CS_GRP_JUMP) or i.mnemonic=="loop":
            arg = i.operands[0]
            require(arg.type==cs.CS_OP_IMM and arg.imm in starts,"destino "+site)
            edges.append(f"{i.address}>{arg.imm}")
        for arg in i.operands:
            if arg.type!=cs.CS_OP_MEM:
                continue
            if arg.mem.base==cs.x86.X86_REG_RIP:
                dst = i.address+i.size+i.disp
                require((master and dst==labels["slots"]+PAGE and i.mnemonic=="lea") or
                        dst==labels["revision"]+16 or dst in [labels[k] for k in ("slots","revision","leader","response","status",
                                                    "directory","ap_entry")],site)
                refs.append(f"{i.address}>{dst}")
            if arg.access&cs.CS_AC_WRITE:
                require(i.mnemonic=="mov",site)
                writes.append(site)
        if i.mnemonic in ("cli","cld","cpuid","out","hlt","pause"):
            special.append(site)
    if master:
        check_master(ops,rx,labels)
    else:
        require([s.split(" mov ")[1] for s in writes]==[
            "dword ptr [rip + 0x1014], eax","qword ptr [rdx + rax*8], rdi","dword ptr [r9 + 4], eax",
            "dword ptr [r9 + 8], eax","dword ptr [r9 + 0xc], ebx","dword ptr [r9 + 0x10], ecx",
            "dword ptr [r9 + 8], edx","dword ptr [r9 + 0xc], edx","dword ptr [r9 + 0x10], 0xb0000",
            "qword ptr [rdi + 0x10], rax","dword ptr [r9 + 0x14], edx","qword ptr [r9 + 0x18], rsp",
            "dword ptr [r9], 1","byte ptr [rip + 0xdac], al"],"escrituras AMD")
    require(rx[labels["release.send"]:labels["release.skip"]]==bytes.fromhex("48894710")
            and rx[labels["park"]-2:labels["park"]+3]==bytes.fromhex("e6e9f4ebfd")
            and [i.op_str for i in ops if i.mnemonic=="out"]==["0xe9, al"],"publicacion")
    sites = json.dumps(dict(writes=writes,special=special,edges=edges,references=refs),indent=2)+"\n"
    modules = {}
    bounds = [labels[m[0]] for m in parts]+[size]
    for (name,src,purpose,negative),a,b in zip(parts,bounds,bounds[1:]):
        require(a in starts and 0<b-a<=(512 if a==0 else 2048),"tamano "+name)
        modules[name] = dict(source=DIR+src,binary="entry.elf",offset=a,bytes=b-a,sha256=sha256(rx[a:b]),
                             purpose=purpose,negative=negative,evidence="Reports/amd-master.json" if master else "Reports/amd-mp.json",
                             allowed=sorted({i.mnemonic for i in ops if a<=i.address<b}))
    return dict(bytes=size,critical_bytes=size,data_bytes=14*PAGE,sha256=sha256(image),
                dependencies=hashes,modules=modules,sites=DIR+"contracts/master-sites.json" if master else SITES,sites_sha256=sha256(sites.encode())),sites

def check_master(ops,rx,l):
    # Orden completo, ancho, registro base y desplazamiento de cada store.
    stores = [i.bytes.hex() for i in ops if any(
        a.type==cs.CS_OP_MEM and a.access&cs.CS_AC_WRITE for a in i.operands)]
    publish = (bytes.fromhex("8805")+struct.pack("<i",l["status"]-l["publish"]-6)).hex()
    require(stores==[
        "890515100000","48893cc2","41894104","41894108","4189590c","41894910",
        "41895108","4189510c","41c7411000000b00","49896118","48894710","894640",
        "478974e178","47897ce17c","458921",publish,"49896118","41c701ffffffff",
        "41895114","41897120","438954e178","438974e17c","458921","41c701feffffff"],
        "escrituras MASTER")
    for name,code in (("dispatch.pack","4489e2c1e21009d0894640"),
                      ("collect.sum_terms","8d54006e29ea"),
                      ("partition.changed","41ffc44439e2"),
                      ("partition.done","4189511441897120438954e178438974e17c458921"),
                      ("partition.ack","4589214183fc08"),
                      ("partition.fail","41c701feffffff")):
        pos = l[name]
        require(rx[pos:pos+len(code)//2].hex()==code,"protocolo "+name)
    generation_reject = next(i for i in ops if i.address==l["partition.changed"]+6)
    require(generation_reject.mnemonic=="jne" and
            generation_reject.operands[0].imm==l["partition.fail"],"generacion de MASTER")
    require(rx.count(bytes.fromhex("3d120fa200"))==1 and
            rx.count(bytes.fromhex("4881c600100000"))==2 and
            [i.mnemonic for i in ops if i.mnemonic in ("pause","hlt","out")]==
            ["pause","out","hlt","pause"],"identidad, avance o parada")
