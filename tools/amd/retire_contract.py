"""Sonda 06. Contrato cerrado sobre los dos segmentos del ELF enlazado."""
import json
import struct

import capstone as cs
from tools.amd.survey_contract import AP_SOURCE, MODULES
from tools.metal.metal_contract import SURVEY
from tools.platform.platform_contract import H, PAGE, require, sha256

PROFILE = "ryzen_retire"
REPORT = "Reports/ryzen-retire.json"
SITES = SURVEY+"contracts/retire-sites.json"
CONFIG = "kernel/boot/ryzen_retire.conf"
MEM = SURVEY+"ipi/memory.inc"
LOCAL = SURVEY+"ipi/local.inc"
RETIRE = SURVEY+"diagnostics/retire.inc"
PARTS = MODULES[:-1]+(
    ("master_ap",AP_SOURCE,"Exigir doce descriptores MP distintos","duplicate_mp"),
    ("mp_span",AP_SOURCE,"Limitar lectura a memoria del cargador","bad_span"),
    ("prepare_map",MEM,"Publicar una pagina de prueba sin MMIO","bad_chip"),
    ("ipi_entry",MEM,"Verificar CPUID y puesto privado antes de CR3","wrong_cpu"),
    ("install",LOCAL,"Instalar tablas privadas y puerta de fallo","wrong_frame"),
    ("open_local",RETIRE,"Retirar una hoja tras doce lecturas","kept"),
    ("confirm_fault",RETIRE,"Comprobar CR2, marco y doce acuses unicos","stale"),
    MODULES[-1],
)
PIN = "d02cb28c2aa23c146571c80363a119b8a6da30edd4fcb6fd9ec5b3cd2d875b90"
ALLOWED = set(("add and bt bts call cld cli cmovb cmp cpuid dec div hlt imul inc ja jae jb "
               "jbe je jmp jne lea lgdt lidt lodsd loop ltr mov movabs movzx not or out pause push "
               "rdmsr ret retfq rol shl shr stosd stosq sub test xchg xor").split())
ALLOWED.update(("lock bts","lock cmpxchg","lock inc","rep movsb"))


OWNER_PIN = "e1ec771ca58297edf686ddc0d3fe8a4e0f0c9347a7a8b3e21557706bfd61078f"
OWNER_REPORT = "Reports/ryzen-owner.json"
OWNER_SITES = "kernel/usb_b/owner-sites.json"
BRANCH_PIN = "c5b02ee7668f57fe5f17a19759b5861cbd4a736d4837d0a4a44af0235064f390"
BRANCH_REPORT = "Reports/ryzen-branch.json"
BRANCH_SITES = "kernel/usb_b/observe-sites.json"
BRANCH_PARTS = PARTS[:-1]+(
    ("check_window","kernel/usb_b/observe.inc","Validar MCFG y excluir RAM","board"),
    ("observe_b","kernel/usb_b/observe.inc","Cotejar dos veces el grupo sin permisos","usb_b_extra"),
    PARTS[-1],
)


def analyze(image,l,deps,*,branch=False,owner=False):
    require(not owner or branch,"08 requiere grupo B")
    pin = OWNER_PIN if owner else BRANCH_PIN if branch else PIN
    parts = BRANCH_PARTS if branch else PARTS
    allowed = ALLOWED|{"invlpg","repe cmpsq"} if branch else ALLOWED
    size = l["code_end"]
    used = l["state_end"]-PAGE
    require(0<size<=PAGE and l["_start"]==0 and image[:7]==b"\x7fELF\x02\x01\x01"
            and struct.unpack_from("<HHIQQ",image,16)==(2,62,1,H,64)
            and struct.unpack_from("<6H",image,52)==(64,56,2,64,6,5)
            and struct.unpack_from("<Q",image,40)[0]+384==len(image),"cabecera 06")
    for n,(flags,length,mem) in enumerate(((5,size,size),(6,used,12*PAGE))):
        va = H+n*PAGE
        require(struct.unpack_from("<II6Q",image,64+n*56)==(1,flags,(n+1)*PAGE,va,va,length,mem,PAGE),
                "carga RX o RW")
    keys = "fb results directory root_pa panel glyphs complete state_end stack_top slots loan root pdpt pd pt"
    state = ([4616,4712,4792,5432,5752,5784] if branch else [4592,4688,4696,5240,5560,5592])
    data_pin = ("5d95da9167f5595817904025fa2a8b514175d8355167298fe9871666d5608eb3" if branch else
                "7000ae23c3e81f09946c84b65718a89ea43ad55a0fd19042cecf87b78c2f1aa2")
    if owner:
        data_pin = "07d5e304c8fee26dd122ebf25d3052dc462798bb355edeb3e40464726a457b64"
        require(l["pending_mask"]==l["gaps"] and l["unknown_mask"]==l["port_acs"],"estado 08")
    require([l[k] for k in keys.split()]==[4464,4488,*state,8192,8192,32768,36864,40960,45056,49152]
            and sha256(image[2*PAGE:2*PAGE+used])==data_pin,"datos")
    rx = image[PAGE:PAGE+size]
    cpu = cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    cpu.detail = True
    ops = list(cpu.disasm(rx,0))
    starts = {op.address for op in ops}
    require(sum(i.size for i in ops)==size,"codigo sin decodificar")
    def exact(label,pattern):
        raw = bytes.fromhex(pattern)
        require(rx[l[label]:l[label]+len(raw)]==raw,"sitio "+label)
    exact("slot","4489c0c1e00b4c8d8800200080498da100080000")
    exact("prepare_map.send","f0480fb15710")
    exact("open_local.remove","31c048870567b50000" if branch else "31c048870578b50000")
    exact("open_local.reload","0f20d80f22d841c7410401000000")
    exact("open_local.read","8b05f7740000" if branch else "8b0508750000")
    exact("confirm_fault.accept","41c70102000000f0ff0570060000" if branch else "41c70102000000f0ff0581060000")
    exact("terminal","f4ebfd")
    writes,edges,special,refs,indirect,controls = [],[],[],[],[],[]
    tables = {l["root"]+511*8,l["pdpt"]+510*8,l["pd"],l["pt"],l["pt"]+12*8}
    addresses = {l[k] for k in ("stack_top","ipi_entry","fault","confirm_fault","open_local","slots")}
    addresses.add(l["pt"]+8)
    if branch:
        addresses.update(l[k] for k in ("mcfg","board","models"))
        exact("observe_b.map","48890584b300000f013b8b13")
        if owner:
            exact("observe_b.command","0fab3d8b0400008b43046683f8ff746ef6c404750a8d4f10")
            exact("observe_b.cap","80f9407232f6c103752d8b040b3c1074090fb6ccffce75e8eb1d")
            exact("observe_b.status","80f9f47718668b440b0a6683f8ff740da820")
        exact("close_map","48c70566b40000000000000f013c2500d00080410f22df")
        masks = {l[k] for k in ("members","gaps","masters")}
        if owner:
            masks.add(l["unknown_mask"])
        require([i.address for i in ops if i.mnemonic=="invlpg"]==
                [l["close_map"]+11,l["observe_b.map"]+7],"invalidacion ECAM")
    calls = {l[k] for k in ("span","checksum","mp_span","draw")}
    for i in ops:
        mn = i.mnemonic
        site = f"{i.address} {mn} {i.op_str}".strip()
        require(mn in allowed,site)
        if i.group(cs.CS_GRP_JUMP) or mn in ("loop","call"):
            arg = i.operands[0]
            require(arg.type==cs.CS_OP_IMM and arg.imm in starts,site)
            if mn=="call":
                require(arg.imm in calls and i.address+i.size in starts,site)
            edges.append(f"{i.address}>{arg.imm}")
        if mn in ("push","call","ltr"):
            writes.append(site)
        if mn in ("cli","cld","hlt","lgdt","lidt","ltr","retfq","ret","rdmsr","cpuid",
                  "out","pause","xchg","invlpg") or mn.startswith("lock ") or "cr" in i.op_str:
            special.append(site)
        if "cr" in i.op_str:
            controls.append(i.op_str)
        for a in i.operands:
            if a.type!=cs.CS_OP_MEM:
                continue
            write = bool(a.access&cs.CS_AC_WRITE) or mn.startswith("lock ") or mn=="xchg"
            if write:
                writes.append(site)
            if a.mem.base!=cs.x86.X86_REG_RIP:
                if write:
                    indirect.append(i.bytes.hex())
                continue
            dst = i.address+i.size+i.disp
            refs.append(f"{i.address}>{dst}")
            setup = l["prepare_map.map"]<=i.address<l["prepare_map.release"]
            if write:
                if branch and l["check_window"]<=i.address<l["finish"]:
                    require((mn=="mov" and (dst,a.size) in {
                        (l["pt"]+104,8),(l["stage"],1),(l["window_ok"],1),(l["reason"],1),
                        (l["members"],8),(l["gaps"],8),(l["scanned"],4),(l["port_acs"],4)})
                        or (mn=="bts" and a.size==4 and dst in masks)
                        or (mn=="inc" and dst==l["scanned"] and a.size==4),site)
                    continue
                if branch and i.address==l["close_map"]:
                    require(mn=="mov" and dst==l["pt"]+104 and a.size==8,site)
                    continue
                require((l["fb"]<=dst<=l["directory"]-a.size and mn in ("mov","inc","lock bts","lock inc"))
                        or (setup and mn=="mov" and ((a.size==8 and dst in tables|{l["root_pa"]})
                            or (a.size==4 and dst==l["loan"])))
                        or (mn=="xchg" and dst==l["pt"]+64 and a.size==8),site)
            else:
                require(PAGE<=dst<=l["state_end"]-a.size or dst in (l["loan"],l["pt"]+64)
                        or (mn=="lea" and dst in addresses),site)
    require(controls==["r15, cr3","rax, cr0","rax, cr4","cr3, rax","rax, cr3","cr3, rax",
                       "rax, cr2","cr3, r15"],"registros de control")
    require([i.op_str for i in ops if i.mnemonic=="out"]==["0xe9, al"] and
            [rx[i.address-5:i.address] for i in ops if i.mnemonic=="rdmsr"]==
            [b"\xb9"+struct.pack("<I",n) for n in (0x1b,0x1b,0xc0000080,0x277)],"puertos o MSR")
    require(indirect==("""
        49893424 488934c2 48ab f0480fb15710 45894108 41c701ffffffff
        49894128 49894130 6641c741386700 664189413a 4188413c 41c6413d89 4188413f 41c74140ffffffff
        66c747666800 48896704 48894724 4889472c 48894734 4889473c 6641c741482700 4989794a
        6641c74152ff01 49897954 48ab c707ffffffff 41c6814402000002 41c681e401000003 66418981a0020000
        41c70101000000 41c7410401000000 41c70102000000 41c701feffffff f3a4 881f ab ab""").split(),
        "escrituras indirectas")
    require(sha256(image)==pin,"ELF de referencia")
    sites = (json.dumps(dict(writes=writes,special=special,edges=edges,references=refs),indent=2)+"\n").encode()
    modules = {}
    bounds = [l[key] for key,*_ in parts]+[size]
    for (key,src,purpose,negative),a,b in zip(parts,bounds,bounds[1:]):
        require(a in starts and 0<b-a<=(512 if a==0 else 2048),"modulo "+key)
        if branch:
            negative = {"model":"vendor","no_smt":"bad_core"}.get(negative,negative)
        if owner and key=="observe_b":
            purpose,negative = "Comparar permisos, pendientes e incertidumbre de todo el grupo","drift"
        modules[key] = dict(source=src,binary="entry.elf",offset=a,bytes=b-a,sha256=sha256(rx[a:b]),
                            purpose=purpose,negative=negative,evidence=OWNER_REPORT if owner else BRANCH_REPORT if branch else REPORT,
                            allowed=sorted({i.mnemonic for i in ops if a<=i.address<b}))
    return dict(bytes=size,critical_bytes=size,data_bytes=12*PAGE,state_bytes=used,sha256=pin,
                dependencies=deps,modules=modules,sites=OWNER_SITES if owner else BRANCH_SITES if branch else SITES,sites_sha256=sha256(sites)),sites
