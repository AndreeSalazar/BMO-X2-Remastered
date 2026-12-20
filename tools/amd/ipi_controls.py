"""Controles de SONDA 03. Solo las copias en QEMU reciben inyecciones."""
import re
import struct

from tools.core.qmp import registers
from tools.platform.platform_contract import H, PAGE, require

# La prueba retenida observa HLT con IF antes del primer envio.
STOP = {"guard","stale","bad_frame","lost","expired","held","wrong_cpu","bad_base","bad_chip","busy"}


def identity_cases(cases,patch,l):
    # La rama de metal contrasta EAX, EBX y ECX. Reproducir por ID en una copia.
    image = cases["replay"][0]
    start = PAGE+l["slot.amd"]-32
    require(image[start:start+5]==bytes.fromhex("b800000080") and
            image[start+32:start+34]==bytes.fromhex("0fa2"),"hoja AP")
    registers_amd = bytes.fromhex("4489c389d8d1eb80cf0131c9")
    cases["replay"] = image[:start]+registers_amd.ljust(34,b"\x90")+image[start+34:],"9"
    def inject(key,label,offset,before,after):
        cases[key] = patch(label,offset,bytes.fromhex(before),bytes.fromhex(after)),"8"
    inject("bad_span","mp_span.found",4,"05","06")
    inject("duplicate_mp","master_ap.id",0,"8b4604","31c090")
    inject("occupied","master_ap.unique",25,"00","01")
    inject("bad_chip","prepare_map",13,"0009e0fe","0008e0fe")
    inject("wrong_cpu","slot.amd",-64,"4439c3","4439c1")
    inject("bad_base","slot.control",-6,"0008e0fe","0009e0fe")
    return inject


def add_cases(cases,patch,l):
    inject = identity_cases(cases,patch,l)
    inject("guard","sleep",7,"41c7828003000000000008","498b83f8efffff90909090")
    inject("stale","dispatch.send",0,"896e04","909090")
    inject("bad_frame","interrupt",38,"08","10")
    inject("held","dispatch.send",0,"896e04","eb1890")
    inject("busy","dispatch.busy",11,"7409","9090")
    inject("lost","dispatch.send",15,"41c7820003000032400000","90"*11)
    # Perder IPI y acortar la cuenta del reloj. Nunca alterar la imagen normal.
    lost = cases["lost"][0]
    a = PAGE+l["sleep"]+14
    require(lost[a:a+4]==struct.pack("<I",0x8000000),"reloj")
    cases["expired"] = lost[:a]+struct.pack("<I",0x100000)+lost[a+4:],"8"
    # Mantener una ventana amplia para inspeccionar el reposo antes del respaldo.
    for name in ("held","lost","busy"):
        blob = cases[name][0]
        cases[name] = blob[:a]+struct.pack("<I",0xffffffff)+blob[a+4:],"8"


def check_map(mem,base,l):
    tables = struct.unpack_from("<2048Q",mem,13*PAGE)
    expected = [0]*2048
    for n,frame in ((511,14),(512+510,15),(1024,16)):
        expected[n] = base+frame*PAGE+3
    expected[1536] = base+1
    for i in range(12):
        expected[1537+i] = expected[1568+i*2] = (base+(i+1)*PAGE+3)|(1<<63)
    expected[1553] = 0x80000000fee0001b
    require(all((a & ~0x60 if b else a)==b for a,b in zip(tables,expected)),"raiz, UC o guarda")
    for i in range(12):
        slot = (1+i)*PAGE+1600
        top = H+(33+2*i)*PAGE
        def qword(off):
            return struct.unpack_from("<Q",mem,slot+off)[0]
        require([qword(off) for off in (32,40,48)]==[0,0x00af9b000000ffff,0x00cf93000000ffff]
                and qword(2480)==H+l["open_local"] and
                qword(2488)==(8 if i else H+l["draw"]-13),"segmentos o retorno lejano")
        require(qword(74)==H+slot+32 and qword(84)==H+slot+448 and qword(100)==top
                and mem[slot+61]==0x8b and [qword(132+j*8) for j in range(4)]==
                [H+slot+x for x in (1664,1856,2048,2240)],"GDT, TSS o IST "+str(i))
        for vector in range(64):
            handler = {49:"expired",50:"interrupt"}.get(vector,"fault")
            ist = {2:3,8:2,49:4,50:4}.get(vector,1)
            pos = slot+448+vector*16
            require(mem[pos:pos+16]==struct.pack("<HHBBHII",l[handler],8,ist,0x8e,0x8000,
                                                 0xffffffff,0),"IDT "+str(vector))
        require(all(not any(mem[slot+n-96:slot+n-56]) for n in (1664,1856,2048,2240,2496)),
                "profundidad de pila")
        if i:
            require(qword(2200)==H+l["awake"] and qword(2208)==8 and not qword(2216)&0x600
                    and qword(2224)==top and qword(2232)==16,"marco de retorno")


def inspect(m,c,blob,l,status):
    name = c.name
    loaded = status=="9" or name in STOP-{"bad_chip"}
    cpus = m.command("query-cpus-fast")
    require(len(cpus)==(1 if name=="single" else 12),"cantidad de CPU")
    if status=="F":
        return dict(halted=1)
    exe = m.memory(H+l["executable_address_response"])
    base = m.memory(exe+8)
    require(0x100000<=base<=128*1024*1024-17*PAGE and not base%PAGE,"base")
    m.command("pmemsave",val=base,size=17*PAGE,filename="ram.bin")
    mem = (c/"ram.bin").read_bytes()
    require(mem[:l["code_end"]]==blob[PAGE:PAGE+l["code_end"]],"codigo")
    values = list(struct.unpack_from("<26I",mem,l["results"]))
    if status=="9":
        check_map(mem,base,l)
    slots = []
    halted = 1
    for cpu in sorted(cpus,key=lambda x:x["cpu-index"]):
        i = cpu["cpu-index"]
        if not i:
            continue
        regs = registers(m,i)
        def reg(key):
            return int(re.search(key+"=([0-9a-fA-F]+)",regs)[1],16)
        if not loaded:
            require(reg("RIP")<H,"AP inesperado")
            continue
        props = cpu["props"]
        slot = PAGE*(1+i)+1600
        state = list(struct.unpack_from("<4I",mem,slot))
        slots.append(state)
        sleeping = reg("RIP")==H+l["awake"]
        require((props["core-id"],props["thread-id"])==divmod(i,2) and
                "HLT=1" in regs and "CPL=0" in regs and reg("RFL")&0x600==512*sleeping
                and (sleeping or reg("RIP")==H+l["terminal"]+1),"reposo "+str(i))
        if status=="9" or sleeping:
            require(reg("CR3")==base+13*PAGE and reg("RSP")==H+(33+i*2)*PAGE,"pila o CR3")
        if name=="guard":
            require(reg("CR2")==H+(32+i*2)*PAGE-8,"guarda")
        if name=="held":
            require(sleeping,"no durmio")
        if name=="expired":
            require(not sleeping,"sin cierre de reloj")
        halted += 1
    registers(m,0)
    return dict(values=values,slots=slots,halted=halted)


def validate(name,row,status):
    if status=="F":
        require(row["halted"]==1,"sin panel")
        return
    v = row["values"]
    tail = v[20:]
    slots = row["slots"]
    if status=="9":
        require(tail==[4095,4095,8,88,4094,0] and row["halted"]==12 and
                slots==[[9,8,i,8] for i in range(1,12)],name+" 88 IPI")
    elif name in STOP-{"bad_chip"}:
        require(row["halted"]==12 and len(slots)==11 and tail[0]==4095
                and tail[2:5]==[0,0,0] and all(s[3]==0 for s in slots),name)
        errors = {"wrong_cpu":0x41,"bad_base":0x41,"guard":0x51,"stale":0x51,
                  "bad_frame":0x51,"held":0x71,"lost":0x71,"expired":0x91,"busy":0x61}
        require(tail[5]==errors[name],name+" "+str(tail))
        if name=="held":
            require(slots==[[1,0,i,0] for i in range(1,12)],"reposo previo")
        if name=="expired":
            require(all(s[0]==0xfffffffd for s in slots),"respaldo")
    else:
        require(not slots and row["halted"]==1 and tail==(
            [4095,0,0,0,0,32] if name=="bad_chip" else [0]*6),name)
