"""Contrato enlazado del ensayo AMD_LOCAL, 12 LAPIC, sin CPL3."""
import json
import struct

import capstone as cs
from tools.amd.amd_contract import DIR, MASTER
from tools.platform.platform_contract import H, PAGE, require, sha256

PARTS = [
    *MASTER[:2],
    ("check_local","local/map.inc","Admitir xAPIC y construir la raiz comun","no_guest"),
    ("local_tables","local/tables.inc","Instalar GDT, TSS, IST e IDT por CPU","double"),
    ("local_tests","local/traps.inc","Comprobar FX y limitar retornos de excepcion","bad_fx"),
    ("timer_open","local/timer.inc","Calibrar contra HPET y rescatar IRQ perdidas","bad_period"),
    ("switch_out","local/switch.inc","Preemptar dos tareas y restaurar GPR, marco y FX","lost_fx"),
    ("replace_window","local/coherence.inc","Retirar ventana por acuse o NMI con plazo","wrong_page"),
    *MASTER[2:]
]
ALLOWED = set(("add and bt bts call cld cli cmp cpuid dec fxrstor64 fxsave64 hlt imul inc invlpg "
               "iretq ja jae jb je jmp jne lea lgdt lidt lodsq loop ltr mov movabs movd movzx not "
               "or out pcmpeqd push rdmsr ret retfq shl shr sti stosq sub test ud2 xchg xor div loopne pop").split()) | {"lock bts","rep movsq"}


def analyze(image,l,hashes):
    idle = "partition.idle_sleep" in l
    size = l["code_end"]
    require(image[:7]==bytes.fromhex("7f454c46020101") and 0<size<=PAGE and l["_start"]==0
            and struct.unpack_from("<HHIQQ",image,16)==(2,62,1,H,64)
            and struct.unpack_from("<6H",image,52)==(64,56,2,64,6,5)
            and struct.unpack_from("<Q",image,40)[0]+384==len(image),"ELF local")
    for n,(flags,length,mem) in enumerate(((5,size,size),(6,320,16*PAGE))):
        va = H+n*PAGE
        require(struct.unpack_from("<II6Q",image,64+n*56)==(1,flags,(n+1)*PAGE,va,va,length,mem,PAGE),
                "carga local")
    require(sha256(image[2*PAGE:2*PAGE+320])=="e2246be9d0f8c19de00f539c8e845fe71fd73350c6c0dc9d09ae20c993664af7"
            and [l[k] for k in ("revision","response","exec_response","leader","status","directory",
                 "root_pa","slots","second_slot","root","pdpt","pd","pt","end_slots")]==
            [4128,4192,4240,4264,4268,4272,4368,4416,8192,53248,57344,61440,65536,69632],"datos")
    rx = image[PAGE:PAGE+size]
    decoder = cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    decoder.detail = True
    ops = list(decoder.disasm(rx,0))
    starts = {i.address for i in ops}
    require(sum(i.size for i in ops)==size,"RX local")
    writes,edges,special,refs,apic = [],[],[],[],[]
    for i in ops:
        op = i.mnemonic
        site = f"{i.address} {op} {i.op_str}".strip()
        require(op in ALLOWED,site)
        if i.group(cs.CS_GRP_JUMP) or op in ("loop","loopne","call"):
            arg = i.operands[0]
            require(arg.type==cs.CS_OP_IMM and arg.imm in starts,site)
            if op=="call":
                require(i.address+i.size in starts and arg.imm in [l[k] for k in ("sleep_once","arm_timer","replace_window","check_window")],site)
            edges.append(f"{i.address}>{arg.imm}")
        if op in ("call","push","ltr","fxsave64","stosq"):
            writes.append(site)
        for a in i.operands:
            if a.type!=cs.CS_OP_MEM:
                continue
            if a.mem.base==cs.x86.X86_REG_RIP:
                dst = i.address+i.size+a.mem.disp
                require(dst in starts or PAGE<=dst<=17*PAGE-a.size,site)
                refs.append(f"{i.address}>{dst}")
                if op=="xchg":
                    require(dst==l["pt"]+160 and a.size==8,site)
            if a.access&cs.CS_AC_WRITE and op not in ("fxsave64","stosq"):
                require(op in ("mov","xchg","add","inc","and","lock bts","rep movsq"),site)
                writes.append(site)
                if a.mem.base==cs.x86.X86_REG_R10:
                    require(op=="mov" and a.size==4 and not a.mem.index and i.operands[1].type in (cs.CS_OP_IMM,cs.CS_OP_REG),site)
                    apic.append((a.mem.disp,i.operands[1].imm if i.operands[1].type==cs.CS_OP_IMM else i.reg_name(i.operands[1].reg)))
        if op in ("cli","cld","cpuid","out","hlt","sti","invlpg","iretq","lgdt","lidt","ltr","ud2",
                  "fxsave64","fxrstor64","retfq","ret","call","rdmsr","xchg","lock bts","rep movsq","div") or "cr" in i.op_str or i.op_str.startswith(("ss,","ds,")):
            special.append(site)
    require([i.op_str for i in ops if "cr" in i.op_str]==
            ["rax, cr0","rax, cr4","cr4, rax","cr3, rax","rax, cr2"],"registros de control")
    require([i.bytes.hex() for i in ops if i.mnemonic in
             ("lgdt","ltr","lidt","retfq","fxsave64","fxrstor64","iretq","ret")
             or i.op_str.startswith(("ss,","ds,"))]==
            ["410f019128010000","0f00d8","410f019932010000","8ed0","48cb",
             "490fae8100060000","490fae8900060000","8ed8","48cf","c3","c3","480fae03",
             "490fae8900080000","490fae8900060000","48cf","c3","8ed0","48cf"],"tablas y retorno")
    require(rx[l["ud_probe"]:l["ud_resume"]]==bytes.fromhex("0f0b")
            and rx[l["gp_probe"]:l["gp_resume"]]==bytes.fromhex("8ed8")
            and rx[l["pf_probe"]:l["pf_probe"]+3]==bytes.fromhex("418b03"),"puntos de fallo")
    require(apic==[(0x350,65536),(0x360,65536),(0xf0,319),(0x3e0,3),(0x380,0),(0x320,48),
                   (0x380,"eax"),(0x380,0),(0x320,65584),(0xb0,0),(0x310,"eax"),
                   (0x300,0x4400),(0x320,65584),(0x380,0)],"escrituras LAPIC")
    require([i.op_str for i in ops if i.mnemonic=="out"]==["0xa1, al","0x21, al","0xe9, al"]
            and [i.mnemonic for i in ops if i.mnemonic in ("sti","hlt")]==["sti","hlt","sti","sti","hlt"]
            and rx[l["sleep_once.woke"]-2:l["sleep_once.woke"]+1]==bytes.fromhex("fbf4fa")
            and rx[l["park"]:l["park"]+3]==bytes.fromhex("f4ebfd"),"IF y parada")
    require([i.bytes.hex() for i in ops if i.mnemonic=="invlpg"]==["0f013c2500400180"]*2
            and [i.address for i in ops if i.mnemonic=="xchg"]==[l["check_window"]-7,l["revoke"]+2]
            and [rx[i.address-5:i.address].hex() for i in ops if i.mnemonic=="rdmsr"]==
            ["b9800000c0","b977020000","b91b000000"],"PTE o MSR")
    require([i.bytes.hex() for i in ops if i.mnemonic=="mov" and i.op_str.startswith("dword ptr [")
             and (l["timer_open"]<=i.address<l["calibrate"] and "rdi" in i.op_str
                  or "0xffffffff80013" in i.op_str)]==
            ["c7471000000000","c7475400f0effe","c7475031000000","c747404c410000",
             "894748","c7474820a10700","c704251030018001000000","c704254031018000000000"],"HPET")
    require([i.operands[1].imm & ((1<<64)-1) for i in ops if i.mnemonic=="cmp"
             and i.op_str.startswith("rdx, ") and l["local_irq"]<i.address<l["switch_out"]]==
            [H+l[k] for k in ("sleep_once.woke","task_b","task_b_end","task_a","task_a_end")],
            "limites de RIP")
    require([i.bytes.hex() for i in ops if i.mnemonic=="and" and i.op_str.startswith("byte ptr [")]==
            ["806511fd","80a42489000000fd"],"cierre de IF en HLT y retorno a A")
    require([i.op_str for i in ops if i.mnemonic=="lock bts"]==["dword ptr [r9 + 0x48], 0"]*2
            and [i.op_str for i in ops if i.mnemonic=="rep movsq"]==["qword ptr [rdi], qword ptr [rsi]"],
            "reclamo o copia del marco")
    regs = "rax rcx rdx rbx rbp rsi rdi r8 r9 r10 r11 r12 r13 r14 r15".split()
    require([i.op_str for i in ops if i.mnemonic=="push"]==["8","rax"]+regs[::-1]+["rax"]
            and [i.op_str for i in ops if i.mnemonic=="pop"]==regs+["rax"],"orden de GPR")
    require([i.address+1 for i in ops if i.mnemonic=="sti"]==
            [l["sleep_once.idle"]+1,l["task_a"],l["task_b.work"]],"apertura de IF")
    vectors = {n:l[k] for n,k in ((2,"force_retire"),(6,"local_ud"),(8,"local_df"),(13,"local_gp"),(14,"local_pf"),
                                  (48,"local_irq"),(49,"local_irq"),("default","unexpected"))}
    require(set(vectors.values())<=starts and all(l[k] in starts for k in
            ("local_tests","ud_resume","gp_resume","pf_resume","sleep_once.woke","task_a","task_b","task_b.work")),"retornos")
    if idle:
        marker = [s for s in writes if "[r9 + 0x60]" in s]
        sleep = next(i for i in ops if i.address==l["partition.idle_sleep"])
        require(len(marker)==1 and marker[0].endswith("mov dword ptr [r9 + 0x60], edx")
                and sleep.mnemonic=="call" and sleep.operands[0].imm==l["sleep_once"],
                "acuse de reposo: solo HLT y mascara local")
    sites = json.dumps(dict(writes=writes,special=special,edges=edges,references=refs,vectors=vectors,
                            hardware_frames={"IST1":[40,48],"IST2":[48],"IST3":[40],"IST4":[40]}),indent=2)+"\n"
    modules = {}
    bounds = [l[m[0]] for m in PARTS]+[size]
    for (name,src,purpose,negative),a,b in zip(PARTS,bounds,bounds[1:]):
        require(a in starts and 0<b-a<=(512 if a==0 else 2048),"tamano "+name)
        modules[name] = dict(source=DIR+src,binary="entry.elf",offset=a,bytes=b-a,sha256=sha256(rx[a:b]),
                             purpose=purpose,negative=negative,evidence="Reports/amd-local-idle.json" if idle else "Reports/amd-local.json",
                             allowed=sorted({i.mnemonic for i in ops if a<=i.address<b}))
    return dict(bytes=size,critical_bytes=size,data_bytes=16*PAGE,sha256=sha256(image),
                dependencies=hashes,modules=modules,
                sites=DIR+("contracts/local-idle-sites.json" if idle else "contracts/local-sites.json"),
                sites_sha256=sha256(sites.encode())),sites
