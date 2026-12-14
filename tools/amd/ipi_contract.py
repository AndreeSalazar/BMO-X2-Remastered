"""RX enlazada de SONDA 03. Dos segmentos, doce puestos, sin codigo CPL3."""
import json
import struct

import capstone as cs

from tools.amd.survey_contract import MODULES, AP_SOURCE
from tools.metal.metal_contract import SURVEY
from tools.platform.platform_contract import H, PAGE, require, sha256

REPORT = "Reports/ryzen-ipi.json"
SITES = SURVEY+"contracts/ipi-sites.json"
MEMORY = SURVEY+"ipi/memory.inc"
LOCAL = SURVEY+"ipi/local.inc"
PARTS = MODULES[:-1]+(
    ("master_ap",AP_SOURCE,"Validar directorio MP sin publicar","duplicate_mp"),
    ("mp_span",AP_SOURCE,"Acotar objetos del cargador","bad_span"),
    ("prepare_map",MEMORY,"Construir mapa minimo y entregar una entrada por AP","bad_chip"),
    ("ipi_entry",MEMORY,"Tomar pila y comprobar identidad, controles y PAT","wrong_cpu"),
    ("install",LOCAL,"Instalar CR3, GDT, TSS, IDT e IST privadas","guard"),
    ("open_local",LOCAL,"Habilitar LAPIC local y armar espera por evento","held"),
    ("interrupt",LOCAL,"Validar marco, vector y turno antes del acuse","bad_frame"),
    ("expired",LOCAL,"Cerrar sin aceptar un reloj como IPI","expired"),
    ("dispatch",SURVEY+"ipi/rounds.inc","Enviar y cotejar ocho rondas con cota","lost"),
    MODULES[-1],
)
ALLOWED = set(("add and bt bts call cld cli cmovb cmp cpuid dec div hlt imul inc iretq ja jae jb "
               "jbe je jmp jne lea lgdt lidt lodsd loop ltr mov movabs movzx not or out pause push "
               "rdmsr ret retfq rol shl shr sti stosd stosq sub test xor").split())|{"lock cmpxchg","rep movsb"}


def analyze(image,l,deps):
    size,used = l["code_end"],l["state_end"]-PAGE
    require(image[:7]==b"\x7fELF\x02\x01\x01" and 0<size<=PAGE and l["_start"]==0
            and struct.unpack_from("<HHIQQ",image,16)==(2,62,1,H,64)
            and struct.unpack_from("<6H",image,52)==(64,56,2,64,6,5)
            and struct.unpack_from("<Q",image,40)[0]+384==len(image),"cabecera")
    for n,(flags,length,mem) in enumerate(((5,size,size),(6,used,16*PAGE))):
        va = H+n*PAGE
        require(struct.unpack_from("<II6Q",image,64+n*56)==(1,flags,(n+1)*PAGE,va,va,length,mem,PAGE),
                "segmentos RX y RW")
    require([l[k] for k in ("mp_response","fb","results","directory","root_pa","panel","glyphs",
            "complete","state_end","stack_top","root","pdpt","pd","pt")]==
            [4432,4464,4488,4592,4688,4696,5240,5560,5592,8192,53248,57344,61440,65536]
            and sha256(image[2*PAGE:2*PAGE+used])==
            "d7294bc088c14a434f998eaa87a8c2ca9a514f5e9e80763a77c2ca6877df5a7f","estado y peticiones")
    rx = image[PAGE:PAGE+size]
    cpu = cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    cpu.detail = True
    ops = list(cpu.disasm(rx,0))
    starts = {i.address for i in ops}
    require(sum(i.size for i in ops)==size and rx[:2]==b"\xfa\xfc"
            and rx[l["ipi_entry"]:l["ipi_entry"]+2]==b"\xfa\xfc"
            and rx[l["halt"]:l["inventory"]]==bytes.fromhex("e6e9f4ebfd")
            and rx[l["terminal"]:l["dispatch"]]==bytes.fromhex("f4ebfd"),"entrada o parada")
    def exact(label,offset,pattern):
        p = l[label]+offset
        value = bytes.fromhex(pattern)
        require(rx[p:p+len(value)]==value,label+" fuera de contrato")
    exact("prepare_map.send",-9,"31c0488d1515000000f0480fb15710")
    exact("install.gate",-5,"b94000000048abc707ffffffff4883c708")
    exact("open_local",-18,"66b810008ed06a08488d05030000005048cb")
    exact("slot",0,"4489c0c1e00c4c8d8840160080498da1c0090000")
    exact("awake",-2,"fbf4fa")
    exact("expired",-7,"80642411fd48cf")
    exact("dispatch.send",0,"896e0489f8c1e0184189821003000041c7820003000032400000")
    exact("dispatch.busy",-5,"b90000100041f7820003000000100000")
    exact("dispatch.poll",-5,"b900001000")
    exact("sleep",7,"41c7828003000000000008418929")
    exact("open_local",0,"49c7c200100180")
    exact("close_map",0,"410f22df")
    writes,edges,special,refs,mmio,indirect,controls = [],[],[],[],[],[],[]
    tables = {l["root"]+511*8,l["pdpt"]+510*8,l["pd"],l["pt"],l["pt"]+17*8}
    addresses = {l[k] for k in ("stack_top","ipi_entry","fault","expired","interrupt","open_local","awake")}
    addresses.update((l["pt"]+8,l["pt"]+256))
    calls = {l[k] for k in ("span","checksum","mp_span","draw")}
    for i in ops:
        mn = i.mnemonic
        site = f"{i.address} {mn} {i.op_str}".strip()
        require(mn in ALLOWED,site)
        if i.group(cs.CS_GRP_JUMP) or mn in ("loop","call"):
            arg = i.operands[0]
            require(arg.type==cs.CS_OP_IMM and arg.imm in starts,site)
            if mn=="call":
                require(arg.imm in calls and i.address+i.size in starts,site)
            edges.append(f"{i.address}>{arg.imm}")
        if mn in ("push","call","ltr"):
            writes.append(site)
        if mn in ("cli","cld","sti","hlt","lgdt","lidt","ltr","iretq","retfq","ret","rdmsr",
                  "cpuid","out","lock cmpxchg","pause") or "cr" in i.op_str:
            special.append(site)
        if "cr" in i.op_str:
            controls.append(i.op_str)
        for a in i.operands:
            if a.type!=cs.CS_OP_MEM:
                continue
            write = bool(a.access&cs.CS_AC_WRITE) or mn=="lock cmpxchg"
            if a.mem.base==cs.x86.X86_REG_RIP:
                dst = i.address+i.size+i.disp
                refs.append(f"{i.address}>{dst}")
                require(PAGE<=dst<=l["state_end"]-a.size or (mn=="lea" and dst in addresses)
                        or (write and dst in tables and a.size==8 and
                            l["prepare_map.map"]<=i.address<l["prepare_map.release"]),site)
                if write:
                    require(mn in ("mov","inc","bts") and
                            (l["fb"]<=dst<=l["directory"]-a.size or dst in tables or dst==l["root_pa"]),site)
            elif write:
                indirect.append(i.bytes.hex())
            if write:
                writes.append(site)
            if a.mem.base==cs.x86.X86_REG_R10 and i.address>=l["open_local"]:
                require(a.size==4 and a.mem.disp in (0,0x20,0x30,0x80,0xb0,0xf0,0x100,0x110,0x210,
                        0x300,0x310,0x320,0x330,0x340,0x350,0x360,0x370,0x380,0x3e0),site)
                mmio.append(site)
    require(controls==["r15, cr3","rax, cr0","rax, cr4","cr3, rax","cr3, r15"],"CR")
    require([i.address+i.size+i.disp for i in ops if i.mnemonic=="lea"
             and i.operands[1].mem.base==cs.x86.X86_REG_RIP and i.address+i.size+i.disp<PAGE]==
            [l[k] for k in ("ipi_entry","fault","expired","interrupt","open_local","awake")],
            "entrada de AP, puertas y destinos de retorno")
    require([i.address for i in ops if i.mnemonic=="ret"]==
            [l["checksum"]-1,l["survey"]-1,l["prepare_map"]-1,size-1] and
            [i.address for i in ops if i.mnemonic in ("sti","iretq","retfq")]==
            [l["open_local"]-2,l["awake"]-2,l["expired"]-2] and
            [i.op_str for i in ops if i.mnemonic=="out"]==["0xe9, al"],"retornos e IF")
    require([rx[i.address-5:i.address] for i in ops if i.mnemonic=="rdmsr"]==
            [b"\xb9"+struct.pack("<I",n) for n in (0x1b,0x1b,0xc0000080,0x277)],"MSR")
    # Incluye CMPXCHG aunque Capstone informe solo lectura. Orden del enlace.
    require(indirect==("""
        49893424 488934c2 48ab 488906 f0480fb15710 45894108 41c701ffffffff
        49894128 49894130 6641c741386700 664189413a 4188413c 41c6413d89 4188413f 41c74140ffffffff
        66c747666800 48896704 48894724 4889472c 48894734 4889473c 6641c741482700 4989794a
        6641c74152ff03 49897954 48ab c707ffffffff 41c6814402000002 41c681e401000003
        66418981d0040000 41c681d404000004 66418981e0040000 41c681e404000004
        41898220030000 41898230030000 41898240030000 41898250030000 41898260030000
        41898270030000 41c782f00000003f010000 41c782e003000003000000 41c7822003000031000000
        41c7828003000000000008 418929 41c7822003000031000100 418929 41c7828003000000000000
        41ff410c 41c782b000000000000000 80642411fd 41c7822003000031000100 41c782b000000000000000
        41c701fdffffff 41c701feffffff 896e04 41898210030000 41c7820003000032400000
        f3a4 881f ab ab""").split(),"escrituras indirectas")
    sites = (json.dumps(dict(writes=writes,special=special,edges=edges,references=refs,lapic=mmio),
                        indent=2)+"\n").encode()
    modules = {}
    bounds = [l[key] for key,*_ in PARTS]+[size]
    for (key,src,purpose,negative),a,b in zip(PARTS,bounds,bounds[1:]):
        require(a in starts and 0<b-a<=(512 if a==0 else 2048),"modulo "+key)
        modules[key] = dict(source=src,binary="entry.elf",offset=a,bytes=b-a,sha256=sha256(rx[a:b]),
                            purpose=purpose,negative=negative,evidence=REPORT,
                            allowed=sorted({i.mnemonic for i in ops if a<=i.address<b}))
    return dict(bytes=size,critical_bytes=size,data_bytes=16*PAGE,state_bytes=used,sha256=sha256(image),
                dependencies=deps,modules=modules,sites=SITES,sites_sha256=sha256(sites)),sites
