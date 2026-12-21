"""Contrato del ELF Ryzen 10, tres regiones RX y una RW."""
import json
import struct

import capstone as cs
from tools.amd.retire_contract import ALLOWED, BRANCH_PARTS
from tools.platform.platform_contract import H, PAGE, require, sha256

PIN = "70dc9db9cdf3fc49c462a589548080f2ce4edfada79221b49ad4326b26178d7c"
REPORT = "Reports/ryzen-active.json"
SITES = "kernel/usb_b/active-sites.json"
SOURCE = "kernel/usb_b/active.inc"
PARTS = BRANCH_PARTS+(
    ("task_start",SOURCE,"Activar dos tareas sin permisos","no_monitor"),
    ("task_check",SOURCE,"Validar grupo e identidad antes del cierre","wrong_group"),
    ("task_return",SOURCE,"Exigir IST4 privado y hoja ausente","stale_reply"),
    ("monitor",SOURCE,"Examinar grupo e identidad desde CPL3","no_identity"),
)
INDIRECT = """
488934c2 48ab f0480fb15710 45894108 41c701ffffffff 49894128 49894130
6641c741386700 664189413a 4188413c 41c6413d89 4188413f 41c74140ffffffff
66c747666800 48896704 48894724 4889472c 48894734 4889473c 49894148 49894150
6641c781d00000003700 4989b9d2000000 6641c781da000000ff01 4989b9dc000000
48ab c707ffffffff 41c6814402000002 41c681e401000003 66418981b0030000
6641c781b403000004ee 66418981a0020000 41c70101000000 c704250800018001000000
41c7410401000000 41c70102000000 41c701feffffff 49893424 f3a4 881f ab ab
89042500f00080 89142504f00080
""".split()


def analyze(image,l,deps):
    require(image[:7]==bytes.fromhex("7f454c46020101") and l["_start"]==0
            and struct.unpack_from("<HHIQQ",image,16)==(2,62,1,H,64)
            and struct.unpack_from("<6H",image,52)==(64,56,4,64,8,7)
            and struct.unpack_from("<Q",image,40)[0]+512==len(image),"ELF 10")
    cpu = cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    cpu.detail = True
    modules,ops = {},[]
    critical = total = 0
    for n,(base,end) in enumerate(((0,"code_end"),(PAGE,"state_end"),(13*PAGE,"aux_end"),(14*PAGE,"tasks_end"))):
        length = l[end]-base
        va = H+base
        pos = (n+1)*PAGE
        flags,mem = (6,12*PAGE) if n==1 else (5,length)
        require(0<length<=PAGE and struct.unpack_from("<II6Q",image,64+n*56)==
                (1,flags,pos,va,va,length,mem,PAGE),"segmento "+end)
        if n==1:
            continue
        total += length
        if n!=2:
            critical += length
        parts = sorted((l[k],k,src,purpose,neg) for k,src,purpose,neg in PARTS if base<=l[k]<l[end])
        require(parts[0][0]==base,"inicio RX")
        for j,(start,key,src,purpose,neg) in enumerate(parts):
            stop = parts[j+1][0] if j+1<len(parts) else l[end]
            raw = image[pos+start-base:pos+stop-base]
            ins = list(cpu.disasm(raw,start))
            require(0<len(raw)<=(512 if not start else 2048) and sum(i.size for i in ins)==len(raw),key)
            ops.extend(ins)
            if key=="observe_b":
                purpose = "Validar cinco miembros y prestar ECAM solo al supervisor"
            if key=="prepare_map":
                purpose = "Separar codigo CPL3, buzon NX y ECAM de supervisor"
            modules[key] = dict(source=src,binary="entry.elf",offset=start,bytes=len(raw),sha256=sha256(raw),
                                purpose=purpose,negative={"model":"vendor","no_smt":"bad_core"}.get(neg,neg),
                                evidence=REPORT,allowed=sorted({i.mnemonic for i in ins}))
    require(len(modules)==len(PARTS) and total<=8192 and critical<=PAGE,"cuota")
    allowed = ALLOWED|{"invlpg","repe cmpsq","int","iretq","ud2"}
    starts = {i.address for i in ops}
    calls = {l[x] for x in ("span","checksum","mp_span","draw")}
    writes,edges,refs,special,indirect,controls = [],[],[],[],[],[]
    tables = {40952,45040,45056,49152,49216,49248,49256,49264,49272,49280}
    for i in ops:
        mn,pc = i.mnemonic,i.address
        site = f"{pc} {mn} {i.op_str}".strip()
        require(mn in allowed,site)
        if i.group(cs.CS_GRP_JUMP) or mn in ("loop","call"):
            arg = i.operands[0]
            require(arg.type==cs.CS_OP_IMM and arg.imm in starts and
                    (pc>=l["monitor"])==(arg.imm>=l["monitor"]),site)
            if mn=="call":
                require(arg.imm in calls and pc+i.size in starts,site)
            edges.append(f"{pc}>{arg.imm}")
        if mn in ("push","call","ltr","int","iretq","retfq"):
            writes.append(site)
        if mn in ("int","iretq","ud2","cli","cld","hlt","lgdt","lidt","ltr","retfq","ret","rdmsr",
                  "cpuid","out","pause","xchg","invlpg") or mn.startswith("lock ") or "cr" in i.op_str:
            special.append(site)
        if "cr" in i.op_str:
            controls.append(i.op_str)
        for a in i.operands:
            if a.type!=cs.CS_OP_MEM:
                continue
            write = bool(a.access&cs.CS_AC_WRITE) or mn.startswith("lock ") or mn=="xchg"
            if write:
                writes.append(site)
            if pc>=l["monitor"]:
                require(not a.mem.base and not a.mem.index and a.size==4 and
                        a.mem.disp-H+2**64 in ((61440,61444) if write else (61448,)),site)
            if a.mem.base!=cs.x86.X86_REG_RIP:
                if write:
                    indirect.append(i.bytes.hex())
                continue
            dst = pc+i.size+i.disp
            refs.append(f"{pc}>{dst}")
            if write:
                require((4464<=dst<=4616-a.size or (dst,a.size) in ((4712,8),(4728,1))
                         or (a.size==8 and dst in tables)),site)
            else:
                require(PAGE<=dst<=l["state_end"]-a.size or dst in (32768,49216,49256)
                        or (mn=="lea" and (dst in starts or dst in (8192,49160))),site)
    require(indirect==INDIRECT and controls==["r15, cr3","rax, cr0","rax, cr4","cr3, rax",
            "rax, cr3","cr3, rax","rax, cr2","cr3, r15"],"escrituras y CR")
    require([(i.address,i.bytes.hex()) for i in ops if i.mnemonic in ("iretq","int")]==
            [(2783,"48cf"),(l["monitor.report"],"cd1f")] and
            [i.address for i in ops if i.mnemonic=="invlpg"]==[2253,2681,2699,3266,3509] and
            [i.op_str for i in ops if i.mnemonic=="out"]==["0xe9, al"] and
            [image[PAGE+i.address-5:PAGE+i.address] for i in ops if i.mnemonic=="rdmsr"]==
            [bytes([185])+struct.pack("<I",x) for x in (27,27,0xc0000080,0x277)],"sitios especiales")
    require(sha256(image)==PIN,"imagen 10")
    sites = (json.dumps(dict(writes=writes,special=special,edges=edges,references=refs),indent=2)+"\n").encode()
    return dict(bytes=total,critical_bytes=critical,data_bytes=12*PAGE,state_bytes=l["state_end"]-PAGE,
                sha256=PIN,dependencies=deps,modules=modules,sites=SITES,sites_sha256=sha256(sites)),sites
