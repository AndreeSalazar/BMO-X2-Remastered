"""Controles MP exclusivos de la SONDA 02. Solo copias en la ESP virtual."""
import re
import struct

from tools.core.qmp import registers
from tools.platform.platform_contract import H, PAGE, require


def ap_cases(cases,patch,l,host):
    # TCG no expone TopologyExtensions. Reproducir las dos hojas en una copia.
    ap = next(r for r in host["rows"] if r["apic"]==2)
    image = cases["replay"][0]
    start = PAGE+l["identify.amd"]-32
    require(image[start:start+5]==bytes.fromhex("b800000080") and
            image[start+32:start+34]==bytes.fromhex("0fa2"),"hoja AP")
    def replay(core):
        def mov(op,value):
            return bytes([op])+struct.pack("<I",value)
        cpuid = mov(0xb8,ap["extended"])+mov(0xbb,core)+mov(0xb9,ap["ecx"])
        return image[:start]+cpuid.ljust(34,b"\x90")+image[start+34:]
    cases["replay"] = replay(ap["ebx"]),"9"
    cases["wrong_core"] = replay(0x100),"8"
    cases["wrong_ap"] = patch("identify",52,b"\x83\xfb\x02",b"\x83\xfb\x03"),"8"
    cases["bad_span"] = patch("mp_span.found",4,b"\x05",b"\x06"),"8"
    cases["duplicate_mp"] = patch("master_ap.id",0,bytes.fromhex("8b4604"),bytes.fromhex("31c090")),"8"
    cases["occupied"] = patch("master_ap.unique",14,b"\x00",b"\x01"),"8"
    cases["missing"] = patch("master_ap.send",0,bytes.fromhex("f0480fb15710"),b"\x90"*6),"8"
    cases["missing_idle"] = patch("idle_entry",10,bytes.fromhex("f00fab05580a0000"),b"\x90"*8),"8"


def expected(name,status):
    released = status=="9" or name in ("wrong_core","wrong_ap","missing","missing_idle")
    return released, released and name!="missing"


def check_aps(m,name,l,status):
    released,test = expected(name,status)
    cpus = m.command("query-cpus-fast")
    require(sorted(c["cpu-index"] for c in cpus)==list(range(1 if name=="single" else 12)),name)
    mp = m.memory(H+l["mp_response"])
    require(mp and m.memory(mp+16)==len(cpus),"directorio MP")
    vector = m.memory(mp+24)
    dest = {}
    for n in range(len(cpus)):
        ptr = m.memory(vector+8*n)
        dest[m.memory(ptr+4,"w")] = m.memory(ptr+16)
    halted = 1
    for cpu in cpus:
        i = cpu["cpu-index"]
        if not i:
            continue
        regs = registers(m,i)
        def reg(key):
            return int(re.search(key+"=([0-9a-fA-F]+)",regs)[1],16)
        active = test if i==2 else released
        if active:
            props = cpu["props"]
            require((props["core-id"],props["thread-id"])==divmod(i,2) and
                    dest[i]==H+l["ap_entry" if i==2 else "idle_entry"] and
                    reg("RIP")==H+l["ap_park"]+1 and "HLT=1" in regs and "CPL=0" in regs
                    and not reg("RFL")&0x600,"reposo "+str(i))
            require((reg("RSP")==H+l["ap_top"]) if i==2 else reg("RSP")<H,"pila "+str(i))
            halted += 1
        else:
            require(dest[i]==0 and reg("RIP")<H,"AP inesperado "+str(i))
    registers(m,0)
    return dict(halted=halted,ap_stack=test)


def check_result(name,row,status):
    released,test = expected(name,status)
    require(row["halted"]==1+10*released+test and row["ap_stack"]==test,name+" reposo")
    if status=="F":
        return
    v = row["values"]
    want = [0]*6
    if released:
        want = [4095,4090,2,2,1,1]
        if name in ("wrong_core","wrong_ap"):
            want[-2:] = [0,255]
        if name in ("missing","missing_idle"):
            want[-3:] = [0]*3
            if name=="missing_idle":
                want[1] = 0
    require(v[20:]==want,name+" recibo "+str(v[20:]))
