"""Contrato del ELF independiente de preparacion, sin programar la unidad."""
import json
import struct
import capstone as cs
from tools.platform.platform_contract import H, LLVM, PAGE, ROOT, require, run, sha256
from tools.amd.ryzen_inventory import SNAPSHOT

LD = "kernel/ryzen/boot.ld"
ASM = "kernel/ryzen/boot.asm"
SITES = "kernel/ryzen/sites.json"
REPORT = "Reports/ryzen.json"
MODULES = [
    ("_start", ASM, "Validar entrega y capacidad anunciada", "no_segments"),
    ("group_scan","kernel/ryzen/groups.inc","Agrupar por rama sin asumir ACS","orphan"),
    ("route_scan","kernel/ryzen/routes.inc","Cotejar fuentes especiales con MADT y HPET","duplicate_id"),
    ("prepare_tables","kernel/ryzen/tables.inc","Preparar ocho tablas sin permisos","over_budget"),
]


def assemble(folder, blob):
    folder.mkdir(parents=True)
    (folder/"snapshot.bin").write_bytes(blob)
    obj = folder/"kernel.o"
    run("nasm", "-Wall", "-w-reloc-rel-dword", "-w-reloc-abs-dword", "-Werror", "-f", "elf64",
        "-I", "kernel/", "-I", folder.as_posix()+"/", "-MD", folder/"asm.d", "-MT", "kernel.o",
        "-o", obj, ASM)
    deps = (folder/"asm.d").read_text().replace("\\\n"," ").replace("\\ ","|")
    names = [n.replace("|"," ") for n in deps.split()[2:]]
    require(names == [ASM, "kernel/entry/requests.inc", *(m[1] for m in MODULES[1:]),
                      (folder/"snapshot.bin").as_posix()], "dependencias Ryzen")
    hashes = {p:sha256((ROOT/p).read_bytes()) for p in names[:-1]+[LD]}
    hashes["snapshot.bin"] = sha256(blob)
    hashes["Reports/ryzen-host.json"] = sha256(SNAPSHOT.read_bytes().replace(b"\r\n",b"\n"))
    args = [LLVM/"ld.lld.exe", "-T", LD, "-z", "max-page-size=4096", "--build-id=none", obj]
    run(*args, "-o", folder/"symbols.elf")
    run(*args, "--strip-all", "-o", folder/"entry.elf")
    labels = {}
    for line in run(LLVM/"llvm-nm.exe", "-n", folder/"symbols.elf").splitlines():
        addr, kind, name = line.split()
        if kind.lower() != "a":
            labels[name] = int(addr,16)-H
    return (folder/"entry.elf").read_bytes(), labels, hashes


def analyze(image, labels, hashes, blob):
    require(image[:7]==b"\x7fELF\x02\x01\x01" and struct.unpack_from("<HHIQQ",image,16)==(2,62,1,H,64)
            and struct.unpack_from("<HHH",image,52)==(64,56,2), "cabecera Ryzen")
    size = struct.unpack_from("<Q",image,96)[0]
    used = labels["state_end"]-PAGE
    require(0 < size <= PAGE and labels["_start"]==0 and used <= PAGE//2
            and labels["stack_top"]==labels["tables"]==2*PAGE, "presupuesto Ryzen")
    for n,(flags,length,mem) in enumerate([(5,size,size),(6,used,37*PAGE)]):
        va = H+n*PAGE
        require(struct.unpack_from("<II6Q",image,64+56*n)==
                (1,flags,(n+1)*PAGE,va,va,length,mem,PAGE),"segmento Ryzen")
    shoff = struct.unpack_from("<Q",image,40)[0]
    entsize,count = struct.unpack_from("<HH",image,58)
    require(entsize==64 and shoff+count*64==len(image), "secciones")
    sections = [struct.unpack_from("<IIQQQQ",image,shoff+i*64) for i in range(1,count)]
    require([s[1:3] for s in sections]==[(1,6),(1,3),(1,3),(8,3),(3,0)], "seccion inesperada")
    pos = PAGE+labels["snapshot"]
    require(len(blob)==36+39*8+9 and image[pos:pos+len(blob)]==blob and labels["rows"]==labels["snapshot"]+36
            and labels["masks"]==labels["rows"]+324, "captura alterada")
    state = bytearray(used)
    state[labels["pages"]-PAGE:labels["pages"]-PAGE+8] = bytes([1])*8
    require(image[2*PAGE+used-8:2*PAGE+used]==bytes(8) and
            image[pos+len(blob):2*PAGE+used]==state[labels["snapshot"]-PAGE+len(blob):], "estado inicial")
    rx = image[PAGE:PAGE+size]
    cpu = cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    cpu.detail = True
    ops = list(cpu.disasm(rx,0))
    starts = {i.address for i in ops}
    require(sum(i.size for i in ops)==size, "RX incompleto")
    allowed = set("cli cld lea cmp jne je jmp mov test jz jb ja jae jbe out hlt and xor movzx "
                  "shr shl inc dec sub add bts rep_stosq loop".split())
    writes, special, edges = [], [], []
    for i in ops:
        mn = i.mnemonic
        site = f"{i.address} {mn} {i.op_str}".strip()
        require(mn.replace(" ","_") in allowed, "instruccion "+site)
        if i.group(cs.CS_GRP_JUMP) or mn=="loop":
            arg = i.operands[0]
            require(arg.type==cs.CS_OP_IMM and arg.imm in starts, "destino "+site)
            edges.append(f"{i.address}>{arg.imm}")
        if mn=="rep stosq" or any(a.type==cs.CS_OP_MEM and a.access & cs.CS_AC_WRITE for a in i.operands):
            writes.append(site)
        if mn in ("out","cli","cld","hlt"):
            special.append(site)
    require(special==["0 cli","1 cld",f"{labels['stop']} out 0xe9, al",f"{labels['stop.halt']} hlt"],
            "E/S no admitida")
    require([s.split(" ",1)[1] for s in writes]==[
        "mov byte ptr [rdi + rcx], r9b", "mov byte ptr [r11 + r10], dl",
        "mov byte ptr [rsi + r8], r9b",
        *[f"mov qword ptr [rip + {labels['masks']+n*8-i.address-i.size:#x}], r{n+9}"
          for n,i in enumerate(i for i in ops if i.mnemonic=="mov" and
              i.operands[0].type==cs.CS_OP_MEM and i.operands[0].mem.base==cs.x86.X86_REG_RIP)],
        "mov word ptr [rdi + rcx*2], r10w", "mov byte ptr [rdi + rcx], dl",
        "mov qword ptr [rdi + rcx*8], rsi", "rep stosq qword ptr [rdi], rax",
        "mov byte ptr [rdi], 1"] and len(writes)==10, "escritura fuera del contrato")
    # Los unicos RIP relativos que forman punteros corresponden a estos objetos.
    addresses = [i.address+i.size+i.disp for i in ops if i.mnemonic=="lea" and
                 i.operands[1].mem.base==cs.x86.X86_REG_RIP]
    require(addresses==[labels[k] for k in ("stack_top","_start","rows","roots","usb_roots","pages",
            "sources","ids","special","pins","gsi","bases","tables","tables")], "base inesperada")
    sites = json.dumps(dict(writes=writes,special=special,edges=edges),indent=2)+"\n"
    modules = {}
    bounds = [labels[m[0]] for m in MODULES]+[size]
    for (name,src,purpose,negative),a,b in zip(MODULES,bounds,bounds[1:]):
        require(a in starts and 0 < b-a <= (512 if not a else 2048), "modulo "+name)
        modules[name] = dict(source=src,binary="entry.elf",offset=a,bytes=b-a,sha256=sha256(rx[a:b]),
                             purpose=purpose,negative=negative,evidence=REPORT,
                             allowed=sorted({i.mnemonic for i in ops if a<=i.address<b}))
    return dict(bytes=size,critical_bytes=size,data_bytes=37*PAGE,state_bytes=used,
                sha256=sha256(image),dependencies=hashes,modules=modules,sites=SITES,
                sites_sha256=sha256(sites.encode())), sites
