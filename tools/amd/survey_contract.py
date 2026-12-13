"""Contrato de la sonda BSP. Sin peticion MP, PCI ni codigo de dispositivo."""
import json
import struct

import capstone as cs
from tools.metal.metal_contract import ASM, SURVEY
from tools.platform.platform_contract import H, PAGE, require, sha256

REPORT = "Reports/ryzen-survey.json"
SITES = SURVEY+"contracts/survey-sites.json"
MODULES = (
    ("_start",ASM,"Limitar GOP y tomar pila propia","no_fb"),
    ("inventory","kernel/metal/acpi.inc","Cotejar mapa, sumas y MADT unica","no_rsdp"),
    ("survey",SURVEY+"diagnostics/survey.inc","Validar firma, BSP y doce LAPIC sin envio","duplicate"),
    ("topology",SURVEY+"diagnostics/survey.inc","Medir SMT del BSP y distinguir hoja virtual","no_smt"),
    ("finish","kernel/metal/display.inc","Mostrar datos y parar con IF a cero","model"),
)


def analyze(image,l,deps):
    size,used = l["code_end"],l["state_end"]-PAGE
    require(image[:7]==b"\x7fELF\x02\x01\x01" and 0<size<=PAGE and l["_start"]==0
            and struct.unpack_from("<HHIQQ",image,16)==(2,62,1,H,64)
            and struct.unpack_from("<6H",image,52)==(64,56,2,64,6,5)
            and struct.unpack_from("<Q",image,40)[0]+384==len(image),"cabecera")
    for n,(flags,length,mem) in enumerate(((5,size,size),(6,used,2*PAGE))):
        va = H+n*PAGE
        require(struct.unpack_from("<II6Q",image,64+n*56)==(1,flags,(n+1)*PAGE,va,va,length,mem,PAGE),
                "segmentos RX y RW")
    require([l[k] for k in ("fb","stride","madt","results","panel","glyphs","complete","state_end",
            "stack","stack_top")]==[4408,4416,4424,4432,4512,4960,5280,5312,8192,12288],"estado")
    state = image[2*PAGE:2*PAGE+used]
    require(sha256(state[:312])=="455f728c3c7cf780f312ae77a0cd86dcef7dc0116bf1930113407f2fb62c86f4"
            and state[312:416]==bytes(24)+b"\1"+bytes(79)
            and all(32<=c<=95 for c in state[416:864]+state[-32:]),"peticiones, ceros o panel")
    rx = image[PAGE:PAGE+size]
    cpu = cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    cpu.detail = True
    ops = list(cpu.disasm(rx,0))
    starts = {i.address for i in ops}
    require(sum(i.size for i in ops)==size and rx[:2]==b"\xfa\xfc"
            and rx[l["halt"]:l["inventory"]]==bytes.fromhex("e6e9f4ebfd"),"entrada o parada")
    allowed = set(("add and bt bts call cld cli cmovb cmp cpuid dec div hlt imul inc ja jae jb jbe "
                   "je jmp jne lea lodsd loop mov movabs movzx not out rdmsr rep_movsb ret rol shl "
                   "shr stosd sub test xor").split())
    writes,edges,special,refs,indirect = [],[],[],[],[]
    for i in ops:
        mn = i.mnemonic
        site = f"{i.address} {mn} {i.op_str}".strip()
        require(mn.replace(" ","_") in allowed,site)
        if i.group(cs.CS_GRP_JUMP) or mn in ("loop","call"):
            a = i.operands[0]
            require(a.type==cs.CS_OP_IMM and a.imm in starts,"destino "+site)
            if mn=="call":
                require(a.imm in (l["span"],l["checksum"],l["draw"]) and i.address+i.size in starts,
                        "llamada "+site)
                writes.append(site)
            edges.append(f"{i.address}>{a.imm}")
        for a in i.operands:
            if a.type!=cs.CS_OP_MEM:
                continue
            if a.mem.base==cs.x86.X86_REG_RIP:
                dst = i.address+i.size+i.disp
                require(PAGE<=dst<=l["state_end"]-a.size or (mn=="lea" and dst==l["stack_top"]),site)
                refs.append(f"{i.address}>{dst}")
                if a.access&cs.CS_AC_WRITE:
                    require(mn in ("mov","inc") and l["fb"]<=dst<=l["panel"]-a.size,site)
                    writes.append(site)
            elif a.access&cs.CS_AC_WRITE:
                indirect.append(i.bytes.hex())
                writes.append(site)
        if mn in ("cld","cli","cpuid","rdmsr","out","hlt","ret"):
            special.append(site)
    require(indirect==["49893424","f3a4","881f","ab","ab"],"destinos indirectos")
    require([i.op_str for i in ops if i.mnemonic=="out"]==["0xe9, al"] and
            [i.address for i in ops if i.mnemonic=="ret"]==[l["checksum"]-1,l["survey"]-1,size-1]
            and [i.mnemonic for i in ops if i.mnemonic in ("cpuid","rdmsr")]==
            ["cpuid"]*4+["rdmsr"]+["cpuid"]*3,"sitios privilegiados")
    msr = next(i.address for i in ops if i.mnemonic=="rdmsr")
    require(rx[msr-5:msr+2]==bytes.fromhex("b91b0000000f32") and
            rx.count(bytes.fromhex("f7c261028107"))==1 and
            rx[l["survey.enabled"]:l["survey.enabled"]+22]==
            bytes.fromhex("837e0401721d75e00fb646033c0c73d8410fabc072d2"),"APIC y mascara")
    sites = (json.dumps(dict(writes=writes,special=special,edges=edges,references=refs),indent=2)+"\n").encode()
    modules = {}
    bounds = [l[key] for key,*_ in MODULES]+[size]
    for (key,src,purpose,negative),a,b in zip(MODULES,bounds,bounds[1:]):
        require(a in starts and 0<b-a<=(512 if a==0 else 2048),"modulo "+key)
        modules[key] = dict(source=src,binary="entry.elf",offset=a,bytes=b-a,sha256=sha256(rx[a:b]),
                            purpose=purpose,negative=negative,evidence=REPORT,
                            allowed=sorted({i.mnemonic for i in ops if a<=i.address<b}))
    return dict(bytes=size,critical_bytes=size,data_bytes=2*PAGE,state_bytes=used,sha256=sha256(image),
                dependencies=deps,modules=modules,sites=SITES,sites_sha256=sha256(sites)),sites
