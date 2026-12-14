"""Contratos visuales de CPU. Solo la segunda sonda solicita MP."""
import json
import struct

import capstone as cs
from tools.metal.metal_contract import ASM, SURVEY
from tools.platform.platform_contract import H, PAGE, require, sha256

REPORT = "Reports/ryzen-survey.json"
SITES = SURVEY+"contracts/survey-sites.json"
AP_REPORT = "Reports/ryzen-ap.json"
AP_SITES = SURVEY+"contracts/ap-sites.json"
AP_SOURCE = SURVEY+"diagnostics/master_ap.inc"
MODULES = (
    ("_start",ASM,"Limitar GOP y tomar pila propia","no_fb"),
    ("inventory","kernel/metal/acpi.inc","Cotejar mapa, sumas y MADT unica","no_rsdp"),
    ("survey",SURVEY+"diagnostics/survey.inc","Validar firma, BSP y doce LAPIC sin envio","duplicate"),
    ("topology",SURVEY+"diagnostics/survey.inc","Medir SMT del BSP y distinguir hoja virtual","no_smt"),
    ("finish","kernel/metal/display.inc","Mostrar datos y parar con IF a cero","model"),
)
AP_MODULES = MODULES[:-1]+(
    ("master_ap",AP_SOURCE,"Validar directorio y esperar acuse acotado","missing"),
    ("mp_span",AP_SOURCE,"Limitar descriptores a memoria del cargador","bad_span"),
    ("idle_entry",AP_SOURCE,"Registrar reposo de diez AP sin usar pila","missing_idle"),
    ("ap_entry",AP_SOURCE,"Tomar pila de AP 02 y publicar recibo","wrong_ap"),
    ("identify",AP_SOURCE,"Cotejar identidad y nucleo del AP","wrong_core"),
    MODULES[-1],
)


def analyze(image,l,deps,ap=False):
    size,used = l["code_end"],l["state_end"]-PAGE
    data_bytes = (3 if ap else 2)*PAGE
    require(image[:7]==b"\x7fELF\x02\x01\x01" and 0<size<=PAGE and l["_start"]==0
            and struct.unpack_from("<HHIQQ",image,16)==(2,62,1,H,64)
            and struct.unpack_from("<6H",image,52)==(64,56,2,64,6,5)
            and struct.unpack_from("<Q",image,40)[0]+384==len(image),"cabecera")
    for n,(flags,length,mem) in enumerate(((5,size,size),(6,used,data_bytes))):
        va = H+n*PAGE
        require(struct.unpack_from("<II6Q",image,64+n*56)==(1,flags,(n+1)*PAGE,va,va,length,mem,PAGE),
                "segmentos RX y RW")
    layout = ([4464,4472,4480,4488,4616,5160,5480,5512] if ap else
              [4408,4416,4424,4432,4512,4960,5280,5312])
    require([l[k] for k in ("fb","stride","madt","results","panel","glyphs","complete","state_end",
            "stack","stack_top")]==layout+[8192,12288],"estado")
    state = image[2*PAGE:2*PAGE+used]
    requests = ("b58b51b38b5c2ebced297ae75500354d3e709608c07745f47708d52fe67c6b12" if ap else
                "455f728c3c7cf780f312ae77a0cd86dcef7dc0116bf1930113407f2fb62c86f4")
    a,b,c = (l[k]-PAGE for k in ("fb","panel","glyphs"))
    require(sha256(state[:a])==requests and state[a:b]==bytes(24)+b"\1"+bytes(b-a-25)
            and all(32<=v<=95 for v in state[b:c]+state[-32:]),"peticiones, ceros o panel")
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
    calls = {l["span"],l["checksum"],l["draw"]}
    lea = {l["stack_top"]}
    returns = [l["checksum"]-1,l["survey"]-1]
    indirect_ops = ["49893424"]
    if ap:
        require([l[k] for k in ("mp_response","selected","receipt_id","receipt_core","receipt",
                "idle_bits","ap_stack","ap_top")]==[4432,4592,4600,4604,4608,4612,12288,16384],"MP")
        allowed.update(("pause","lock_cmpxchg","lock_bts"))
        calls.update((l["mp_span"],l["identify"]))
        lea.update((l["ap_top"],l["ap_entry"],l["idle_entry"]))
        returns.extend(l[k]-1 for k in ("idle_entry","identify.virtual","finish"))
        indirect_ops.extend(["f0480fb15710"]*2)
        for name,target in (("master_ap.send","ap_entry"),("master_ap.idle_send","idle_entry")):
            p = l[name]
            require(rx[p-9:p+6]==bytes.fromhex("31c0488d15")+struct.pack("<i",l[target]-p)
                    +bytes.fromhex("f0480fb15710"),"publicacion "+target)
        require(rx[l["master_ap.wait"]-5:l["master_ap.wait"]]==bytes.fromhex("b900001000")
                and rx[l["ap_park"]:l["identify"]]==bytes.fromhex("f4ebfd")
                and all(rx[l[k]:l[k]+2]==b"\xfa\xfc" for k in ("ap_entry","idle_entry")),"reposo")
        require(rx[l["idle_entry"]:l["ap_entry"]]==bytes.fromhex(
                "fafc8b470483f80c7327f00fab05580a0000eb1d"),"limite y bit de reposo")
        require(rx[l["ap_entry"]:l["ap_park"]]==bytes.fromhex(
                "fafc483b3d390a00007512488d2540380000e8090000008905350a0000"),
                "descriptor, pila, llamada y publicacion del AP")
        panel = state[b:c]+state[-32:]
        for char in set(panel)-{32}:
            pos = c+(char-32)*5
            require(any(state[pos:pos+5]),"glifo ausente "+chr(char))
    writes,edges,special,refs,indirect = [],[],[],[],[]
    for i in ops:
        mn = i.mnemonic
        site = f"{i.address} {mn} {i.op_str}".strip()
        require(mn.replace(" ","_") in allowed,site)
        if i.group(cs.CS_GRP_JUMP) or mn in ("loop","call"):
            a = i.operands[0]
            require(a.type==cs.CS_OP_IMM and a.imm in starts,"destino "+site)
            if mn=="call":
                require(a.imm in calls and i.address+i.size in starts,
                        "llamada "+site)
                writes.append(site)
            edges.append(f"{i.address}>{a.imm}")
        for a in i.operands:
            if a.type!=cs.CS_OP_MEM:
                continue
            if a.mem.base==cs.x86.X86_REG_RIP:
                dst = i.address+i.size+i.disp
                require(PAGE<=dst<=l["state_end"]-a.size or (mn=="lea" and dst in lea),site)
                refs.append(f"{i.address}>{dst}")
                if a.access&cs.CS_AC_WRITE:
                    if ap and l["idle_entry"]<=i.address<l["finish"]:
                        owner = ("idle_bits",) if i.address<l["ap_entry"] else (
                            ("receipt",) if i.address<l["identify"] else ("receipt_id","receipt_core"))
                        require(dst in [l[k] for k in owner] and a.size==4 and
                                mn==("lock bts" if "idle_bits" in owner else "mov"),site)
                    else:
                        end = l["receipt_id"] if ap else l["panel"]
                        require(mn in ("mov","inc") and l["fb"]<=dst<=end-a.size,site)
                    writes.append(site)
            elif a.access&cs.CS_AC_WRITE or mn=="lock cmpxchg":
                indirect.append(i.bytes.hex())
                writes.append(site)
        if mn in ("cld","cli","cpuid","rdmsr","out","hlt","ret","lock bts","lock cmpxchg","pause"):
            special.append(site)
    require(indirect==indirect_ops+["f3a4","881f","ab","ab"],"destinos indirectos")
    require([i.op_str for i in ops if i.mnemonic=="out"]==["0xe9, al"] and
            [i.address for i in ops if i.mnemonic=="ret"]==returns+[size-1]
            and [i.mnemonic for i in ops if i.mnemonic in ("cpuid","rdmsr")]==
            ["cpuid"]*4+["rdmsr"]+["cpuid"]*(9 if ap else 3),"sitios privilegiados")
    msr = next(i.address for i in ops if i.mnemonic=="rdmsr")
    require(rx[msr-5:msr+2]==bytes.fromhex("b91b0000000f32") and
            rx.count(bytes.fromhex("f7c261028107"))==1 and
            rx[l["survey.enabled"]:l["survey.enabled"]+22]==
            bytes.fromhex("837e0401721d75e00fb646033c0c73d8410fabc072d2"),"APIC y mascara")
    sites = (json.dumps(dict(writes=writes,special=special,edges=edges,references=refs),indent=2)+"\n").encode()
    modules = {}
    catalog = AP_MODULES if ap else MODULES
    bounds = [l[key] for key,*_ in catalog]+[size]
    for (key,src,purpose,negative),a,b in zip(catalog,bounds,bounds[1:]):
        require(a in starts and 0<b-a<=(512 if a==0 else 2048),"modulo "+key)
        modules[key] = dict(source=src,binary="entry.elf",offset=a,bytes=b-a,sha256=sha256(rx[a:b]),
                            purpose=purpose,negative=negative,evidence=AP_REPORT if ap else REPORT,
                            allowed=sorted({i.mnemonic for i in ops if a<=i.address<b}))
    return dict(bytes=size,critical_bytes=size,data_bytes=data_bytes,state_bytes=used,sha256=sha256(image),
                dependencies=deps,modules=modules,sites=AP_SITES if ap else SITES,sites_sha256=sha256(sites)),sites
