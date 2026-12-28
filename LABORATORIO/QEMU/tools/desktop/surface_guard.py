"""Validar el prestamo de una sola pagina contra el codigo ya enlazado."""
import capstone as cs

from tools.platform.platform_contract import PAGE, require


def inspect_surface(kernel, user, l):
    def target(i):
        mem = next(o.mem for o in i.operands if o.type==cs.CS_OP_MEM)
        require(mem.base==cs.x86.X86_REG_RIP and not mem.index,"direccion de pagina")
        return i.address+i.size+mem.disp

    def code(a,b):
        return b"".join(i.bytes for i in kernel if a<=i.address<b)

    slot = l["slots"]
    leaves = [l[key]+2*PAGE+32 for key in ("low_a","low_b")]
    channel = l["channel"]
    gate = l["surface_gate"]
    seal = l["surface_gate.seal"]
    wipe = l["surface_wipe"]
    # El guardian de sesion y el token siguen precediendo a los permisos.
    require(code(channel,channel+43).hex().endswith("418b49544839cf") and
            [i.operands[0].imm for i in kernel if i.address==channel+43 and i.mnemonic=="je"]==[gate],
            "clave dedicada")
    require(bytes.fromhex("8d860000010041894154") in code(l["start_service.root"],l["user_frame"]),
            "alta sin clave")
    require(code(l["retire.clear"],l["retire.clear"]+21).hex()==
            "4889074889471041894154488947200f20d90f22d9","retirada antes de CR3")
    require(bytes.fromhex("4881fb0030fe07") in code(l["check_local"],l["local_tables"]),
            "limite fisico de 29 paginas")
    alias = [i for i in kernel if l["pair_map"]<=i.address<l["release"] and
             i.mnemonic=="mov" and i.op_str.startswith("qword ptr [rip")]
    require(target(alias[2])==l["pt"]+30*8 and
            code(alias[1].address+alias[1].size,alias[2].address).hex()=="480500200000",
            "alias de limpieza")
    ops = [i for i in kernel if i.address>=gate]
    require([target(i) for i in ops if "rip" in i.op_str]==
            leaves+[slot+228,slot+84,slot+84,l["root_pa"],slot+84]+leaves+[slot+84],
            "referencias de superficie")
    require([i.op_str for i in ops if i.mnemonic=="mov" and
             i.operands[0].type==cs.CS_OP_MEM and "rip" not in i.op_str]==[
             "qword ptr [r11], rax","qword ptr [r11], 0","dword ptr [r9 + 0x54], 0"],
             "escritura de superficie")
    require([i.op_str for i in ops if i.mnemonic=="mov" and i.op_str.startswith("eax,")]==
            ["eax, 7","eax, 5"],"RW o RO")
    require([i.operands[0].imm for i in ops if i.mnemonic=="call"]==[l["reload_space"]]*2 and
            code(l["surface_gate.map"]+17,seal-10).hex()=="480500f00000480fbae83f498903" and
            code(seal+10,seal+17).hex()=="49c70300000000" and
            code(seal+22,seal+30).hex()=="41c7415400000000","cortar antes de publicar")
    require(code(wipe+36,l["policy_end"]).hex()=="48c7c700e00180b900020000f348abc3" and
            [i.address for i in kernel if i.mnemonic=="call" and i.operands[0].imm==wipe]==
            [l["master.next"]+9,l["flush_all.wipe"]+47],"limpieza fuera de barrera")
    # El unico par de accesos a la ventana recorre 1024 dwords de 4 B.
    data = [i for i in user if i.mnemonic!="lea" and any(
            o.type==cs.CS_OP_MEM and o.mem.base!=cs.x86.X86_REG_RSP for o in i.operands)]
    u = 0x400000
    require([(i.address-u,i.bytes.hex()) for i in data]==[(607,"8b10"),(648,"8930")],
            "memoria externa a la pila")
    loop = [i for i in user if u+384<=i.address<u+703]
    require(b"".join(i.bytes for i in loop[:5]).hex()==
            "b80040400031c941b9600200004881f9000400000f8425010000","rango de dibujo")
    require([i.address-u for i in loop if set(i.regs_access()[1]) & {
            cs.x86.X86_REG_RAX,cs.x86.X86_REG_EAX,cs.x86.X86_REG_RCX,cs.x86.X86_REG_ECX}]
            ==[384,389,670,674] and
            b"".join(i.bytes for i in loop if 670<=i.address-u<682).hex()=="4883c00448ffc1e9e3feffff",
            "paso de pixel")
    for i in user:
        if i.group(cs.CS_GRP_JUMP) and u+384<i.operands[0].imm<u+703:
            require(i in loop and i.operands[0].imm>=u+397,"entrada lateral al dibujo")
