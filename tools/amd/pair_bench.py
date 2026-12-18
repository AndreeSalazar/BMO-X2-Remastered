"""Dos instancias Rust en un SMP Q35. Sin autorizacion de metal."""
import argparse
import json
import re
import struct
import tempfile
import time
from pathlib import Path

from tools.amd.master_bench import machine
from tools.amd.pair_contract import A, H, PAGE, REPORT, DISPATCH_REPORT, ROOT, LLVM, analyze, assemble, offset
from tools.core.qmp import registers
from tools.core.resources import process_seconds, source_lines
from tools.input.input_bench import boot
from tools.platform.platform_contract import require, run, sha256

NX = 1<<63
WORKERS = (2,4)
FAILED = 0xfffffffe
SPIN = 464
SECOND = 0x40000
ROUNDS = 64
MASK = (1<<64)-1


def message(cpu,g,epoch=0):
    token = epoch+0x10000+cpu+256*g
    return (0 if g==1 else MASK if g==2 else token^0x5a5a),token


def digest(cpu,count,epoch=0):
    proof = message(cpu,0,epoch)[0]
    for g in range(count):
        proof = ((proof<<7)&MASK | (proof>>57)) ^ message(cpu^6,g,epoch)[0]
    return proof


def check_reuse():
    """Modelo de las dos secuencias normales. Un paso por escritura,
    publicacion, concesion y lectura. Los plazos sin avance no cambian celdas.
    """
    end = 4*ROUNDS
    visited = set()
    pending = [(0,0)]
    needs_second = False
    while pending:
        state = pending.pop()
        if state in visited:
            continue
        visited.add(state)
        progress = False
        for i in (0,1):
            own,peer = state[i],state[i^1]
            g,phase = divmod(own,4)
            written,published,read = (peer+3)//4,(peer+2)//4,peer//4
            require(0<=published-g<=2,"distancia fuera de contrato")
            if own==end or (phase==2 and published==g):
                continue
            if phase==0:
                # g-2 ya debe estar leida, aunque el otro siga leyendo g-1.
                require(g-2<read,"sobrescritura antes de lectura")
                needs_second |= g>0 and read==g-1
            if phase==3:
                require(g<published and written<=g+2,"sello desplazado durante la entrega")
            pending.append((own+1,peer) if i==0 else (peer,own+1))
            progress = True
        require(progress or state==(end,end),"bloqueo del modelo")
    require(needs_second and (end,end) in visited,"falta el caso de lector atrasado")
    return len(visited)


def mailbox(raw,l,cpu,count,epoch=0):
    # Las cuatro palabras fisicas, incluido el token de cada productor.
    cells = struct.unpack_from("<4Q",raw,l["slots"]+cpu*PAGE+480)
    require(cells==(*message(cpu,count-2,epoch),*message(cpu,count-1,epoch)),"reutilizacion "+str(cpu))
    return list(cells)


def ordered(image,l,cpu,field):
    """Solo controles. Retrasar el alta de un servicio hasta el hito del otro."""
    blob = bytearray(image)
    entry = l["rendezvous.ready"]+(4 if cpu==2 else 14)
    end = l["code_end"]
    target = l["slots"]+(cpu^6)*PAGE+field
    def rel(dest,after):
        return struct.pack("<i",dest-after)
    with tempfile.TemporaryDirectory(dir=ROOT/"build/host") as work:
        path = Path(work)/"order.bin"
        run("nasm","-Wall","-Werror","-f","bin",f"-DSTUB={end}",f"-DFIELD={target}",
            f"-DSERVICE={l['start_service']}",f"-DSLEEP={l['sleep_once']}",f"-DSTOP={l['unexpected']}",
            "tools/amd/pair_order.asm","-o",path)
        stub = path.read_bytes()
    require(len(stub)==27 and end+27<=PAGE and not any(blob[PAGE+end:PAGE+end+27])
            and blob[offset(entry):offset(entry)+6]==b"\x0f\x84"+rel(l["start_service"],entry+6),"orden")
    blob[offset(entry)+2:offset(entry)+6] = rel(end,entry+6)
    blob[PAGE+end:PAGE+end+27] = stub
    struct.pack_into("<QQ",blob,64+32,end+27,end+27)
    return bytes(blob)


def variants(image,l,dispatch=False):
    cases = dict(normal=(image,"PR"),repeat=(image,"PR"),single=(image,"N"),stepping=(image,"C"),
                 no_smt=(image,"C"),vendor=(image,"C"))
    def patch(name,start,before,after,status):
        end = start+len(before)//2
        require(len(before)==len(after) and image[start:end].hex()==before,name)
        cases[name] = image[:start]+bytes.fromhex(after)+image[end:],status
    def change(name,key,d,before,after,status):
        patch(name,offset(l[key])+d,before,after,status)
    change("duplicate","_start.unique",-8,"8b4704","31c090","N")
    change("no_guest","check_local",5,"735b","725b","C")
    change("missing_flush","rendezvous.flush",5,"b001","b000","PT")
    change("stale_flush","final_ack",7,"02","01","PT")
    change("stale_epoch","release_second",6,"00000400","00000000","PX")
    # Parar tras la limpieza antes de recrear las PTE para inspeccion QMP.
    site = l["reopen.ready"]
    change("boundary","reopen.ready",1,struct.pack("<i",l["remap_pair"]-site-5).hex(),
           struct.pack("<i",l["timeout"]-site-5).hex(),"PT")
    change("missing","release.send",8,"0c","0b","T")
    change("no_reference","timer_open.enable",3,"4c41","4841","X")
    change("lost_irq","arm_timer.source",9,"00","01","PR")
    pos = image.index(bytes.fromhex("41c781bc00000001000301"))+7
    patch("wrong_rights",pos,"01000301","01000701","PD")
    base = 3*PAGE
    change("wrong_stamp","take_word",6,"01","00","PX")
    for name,code in dict(io="e680",foreign_page="488b042500100080",stack_nx="b800204000ffe0",
                          write_rx="c604250000400001",guard="488b042500104000",bad_rip="0f05",
                          bad_stack="31e4e9e9ffffff",illegal="0f0b").items():
        original = "5541574156415541"[:len(code)]
        patch(name,base+16,original,code,"PD")
    cases["wait_first"] = ordered(image,l,2,68),"PR"
    cases["reverse"] = ordered(image,l,4,68),"PR"
    change("lost_ipi","notify_peer.send",0,"41c7830003000032000000","90"*11,"PR")
    for name in ("lost_ipi","lost_irq"):
        cases[name] = ordered(cases[name][0],l,2,68),"PR"
    both = bytearray(cases["lost_ipi"][0])
    both[offset(l["arm_timer.source"])+9] = 1
    cases["lost_both"] = bytes(both),"PR"
    # Simular un vector 48 ya pendiente con IF=0 al retirar la pareja.
    # Solo en la imagen de control. Conservar la parada del contador.
    at = image.index(bytes.fromhex("41c782200300003000010041898280030000"),offset(l["retire"]))
    patch("retired_timer",at,"41c7822003000030000100","41c7820003000030000400","PR")
    if dispatch:
        # La pareja original comprueba las celdas retenidas con otro formato.
        del cases["missing_flush"],cases["stale_flush"]
        pos = image.index(bytes.fromhex("4489c10fb615"),PAGE,2*PAGE)
        patch("bad_launch",pos+3,image[pos+3:pos+10].hex(),"ba010000009090","PD")
        patch("bad_cpu",pos,"4489c1","31c990","PD")
        patch("second_fault",base+67,"4883fa03","4883fa04","PD")
        patch("bad_job",base+347,"4801ea","48ffc2","PD")
        patch("bad_sum",base+277,"48c1e207","48c1e206","PD")
        patch("bad_end",base+366,"6aff","6afe","PD")
        return cases
    patch("spin",base+SPIN,"4889","ebfe","PD")
    patch("quota",base+87,"4885","ebef","PD")
    # Solo LAPIC 4 consulta antes de bloquear. El par sale tras su primer HLT.
    duplicate = "4889df4c89ee4889ea4c89e9e81ffeffff4885d20f85360200004883f8fe0f852c020000"
    patch("retry",base+SPIN,duplicate,"4080ff02741e31f631d231c9e81ffeffff4885d20f85360200004883f8fc0f852c020000","PR")
    cases["retry"] = ordered(cases["retry"][0],l,2,68),"PR"
    # Interrumpir la plantilla en la frontera de la generacion 32.
    branch = "4181ff004000000f84b9010000"
    patch("reuse",base+373,branch,"4181ff002000000f84f3ffffff","PD")
    # EBX contiene el token del canal.
    patch("mid_fault",base+373,branch,"81fb02200100900f84"+struct.pack("<i",823-386).hex(),"PD")
    # Sustituir solo el segundo envio rechazado por el testigo XMM15.
    # Trabajo finito en CPL3 para que la preempcion no dependa de WAIT.
    patch("preempt",base+SPIN,duplicate,
          "664d0f6efcb900800000f390e2fc664c0f7ef84c39e074020f0b"+"90"*10,"PR")
    fx = image.index(bytes.fromhex("490fae8900060000"))
    lost = bytearray(cases["preempt"][0])
    lost[fx+5] = 8
    cases["lost_fx"] = bytes(lost),"PD"
    # #UD solo en LAPIC 2. Antes del envio o justo despues de publicar.
    patch("one_fault",base+35,"48833c2500204000000f853c040000","4080ff0275090f0b"+"90"*7,"PD")
    patch("second_fault",base+35,"48833c2500204000000f853c040000","81ff0200050075070f0b"+"90"*5,"PD")
    # Parar solo la segunda pareja antes de que escriba la primera marca.
    patch("second_live",base+35,"48833c2500204000000f853c040000","f7c7000004007402ebfe"+"90"*5,"PD")
    patch("after_send",base+SPIN,"4889df4c89ee4889ea4c89e9","4080ff0275020f0b4c89e990","PD")
    cases["early_fault"] = ordered(cases["one_fault"][0],l,4,0),"PD"
    cases["cancel_race"] = ordered(cases["after_send"][0],l,2,68),"PD"
    cases["after_send"] = ordered(cases["after_send"][0],l,4,0),"PD"
    cases["one_fault"] = ordered(cases["one_fault"][0],l,2,68),"PD"
    # Aviso tardio con ambos en CPL3, sin registro de WAIT.
    late = bytearray(ordered(cases["spin"][0],l,2,120))
    late[offset(l["notify_peer"])+3:offset(l["notify_peer"])+5] = b"\x78\x01"
    cases["late_ipi"] = bytes(late),"PD"
    for name,ticks in (("poll",0),("deadline",500000),("oversize",25000001)):
        patch(name,base+538,"40787d01",struct.pack("<I",ticks).hex(),"PD")
        cases[name] = ordered(cases[name][0],l,2,0),"PD"
    return cases


def pages(raw,base,live,surface=False):
    # Rehacer las once tablas desde las propiedades del enlace.
    expected = [0]*(11*512)
    def leaf(page,index,value):
        expected[(page-13)*512+index] = value
    for root,low,stack in ((13,17,25),(20,21,26)):
        leaf(root,511,base+14*PAGE+3)
        leaf(root,0,base+low*PAGE+7)
        leaf(low,0,base+(low+1)*PAGE+7)
        leaf(low+1,2,base+(low+2)*PAGE+7)
        if live:
            leaf(low+2,0,base+24*PAGE+5)
            leaf(low+2,2,NX+base+stack*PAGE+7)
    leaf(14,510,base+15*PAGE+3)
    leaf(15,0,base+16*PAGE+3)
    for p in (0,27):
        leaf(16,p,base+p*PAGE+1)
    for p in (*range(1,24),25,26):
        leaf(16,p,NX+base+p*PAGE+3)
    for i in range(12):
        leaf(16,32+i*2,NX+base+(i+1)*PAGE+3)
    if surface:
        leaf(16,30,NX+base+28*PAGE+3)
    leaf(16,28,NX+0xfee0001b)
    leaf(16,29,NX+0xfed0001b)
    for i,actual in enumerate(struct.unpack_from("<5632Q",raw,13*PAGE)):
        require(actual&~(0x60 if expected[i] else 0)==expected[i],"PTE "+str(i))


def audit_first(raw,l):
    result = []
    for j,i in enumerate(WORKERS):
        at = l["slots"]+3248+j*128
        def field(off,fmt="I"):
            return struct.unpack_from("<"+fmt,raw,at+off-64)[0]
        require(not any(raw[at+32:at+48]) and field(156)==1 and field(140)==0,"derechos anteriores")
        result.append(dict(cpu=i,consumed=field(112),phase=field(120),proof=field(128,"Q"),
                           refused=field(136),calls=field(152),enter=field(160,"Q"),exit=field(168,"Q"),
                           event=field(64),halts=field(68),ipi=field(80),timeouts=field(188)))
    return result


def snapshot(m,c,l,elf,live,epoch=0):
    base = m.memory(H+l["root_pa"])-13*PAGE
    surface = "surface_page" in l
    size = (28+surface)*PAGE
    require(base%PAGE==0 and 0x100000<=base<=128*1024*1024-size,"direccion")
    filename = "live.bin" if live else "final.bin"
    m.command("pmemsave",val=base,size=size,filename=filename)
    raw = (c/filename).read_bytes()
    require(len(raw)==size and raw[:l["code_end"]]==elf[PAGE:PAGE+l["code_end"]]
            and raw[24*PAGE:25*PAGE]==elf[3*PAGE:4*PAGE]
            and raw[A:l["policy_end"]]==elf[4*PAGE:offset(l["policy_end"])],"imagen en RAM")
    pages(raw,base,live,surface)
    if surface and not live:
        require(not any(raw[28*PAGE:]) and all(not any(raw[l["slots"]+i*PAGE+84:l["slots"]+i*PAGE+88])
                for i in (0,2,4)),"pagina o handles sin borrar")
    require(struct.unpack_from("<I",raw,l["slots"]+228)[0]==epoch,"sesion")
    if live:
        for i,p in zip(WORKERS,(25,26)):
            marker = 0 if epoch else (0x10000+i)^0x5a5a
            require(struct.unpack_from("<Q",raw,p*PAGE)==(marker,),"pila ajena")
            if epoch:
                require(not any(raw[p*PAGE:(p+1)*PAGE-80]),"residuos de pila")
    else:
        require(not any(raw[25*PAGE:27*PAGE]),"pilas sin borrar")
    result = []
    cpus = m.command("query-cpus-fast")
    require(len(cpus)==12 and len({x["thread-id"] for x in cpus})==12,"ejecutores")
    for t in sorted(cpus,key=lambda t:t["cpu-index"]):
        i = t["cpu-index"]
        props = t["props"]
        require((props["core-id"],props["thread-id"])==divmod(i,2),"SMT")
        regs = registers(m,i)
        def reg(key):
            return int(re.search(key+"=([0-9a-fA-F]+)",regs)[1],16)
        require(reg("CR3")==base+(20 if i==4 else 13)*PAGE and reg("CR0")&65536
                and not reg("CR4")&0x61080,"CR3 o permisos")
        a = l["slots"]+i*PAGE
        slot = raw[a:a+3776]
        def read(k,kind="I"):
            return struct.unpack_from("<"+kind,slot,k)[0]
        require(read(4)==0xa20f12 and read(8)==i and read(192)==i and read(176)==(1 if i else 2+bool(epoch))
                and read(24,"Q")==H+(33+i*2)*PAGE and 65000<=read(36)<=100000,"estado local")
        if not live:
            require("HLT=1" in regs and "CPL=0" in regs and reg("RIP")==H+l["park"]+1
                    and reg("RSP")==read(24,"Q") and not reg("RFL")&0x600 and read(156)==2
                    and not any(slot[96:112]+slot[184:192]+slot[480:512]+slot[1536:2048])
                    and ((i==0 and epoch) or not any(slot[3248:3504])),"baja "+str(i))
        if i not in WORKERS:
            require(not any(slot[64:84]+slot[92:156]+slot[204:212]+slot[232:240]),"alta ajena")
            continue
        if not live:
            require(not any(slot[2560:3776]),"pilas supervisoras del servicio")
        if live:
            g = 32 if c.name=="reuse" else 0
            require(read(184)==1 and read(96,"Q")==epoch+0x10000+i+g*256 and read(104,"Q")==epoch+0x20000+i
                    and read(112)==g and read(124)>0,"simultaneidad")
            if epoch:
                require(read(156)==1 and not any(slot[480:512]) and read(64)==0,"registro heredado")
        result.append(dict(cpu=i,ack=read(0),phase=read(120),slices=read(124),proof=read(128,"Q"),
                           consumed=read(112),ahead=read(116),
                           refused=read(136),trap=read(140),calls=read(152),enter=read(160,"Q"),
                           exit=read(168,"Q"),irq=read(200),rescue=read(60),cr2=read(216,"Q"),
                           rip=read(240,"Q"),rsp=read(248,"Q"),event=read(64),halts=read(68),
                           ipi=read(80),attempts=read(92),wait_ticks=read(204),timeouts=read(208),
                           wait_start=read(232,"Q"),wait_end=read(72,"Q")))
    return result


def capture(m,c,p,l,elf,status):
    def debug():
        return (c/"debug.log").read_text("ascii")
    row = {}
    if c.name in ("spin","reuse","second_live"):
        if c.name=="second_live":
            until = time.monotonic()+5
            while m.memory(H+l["slots"]+224)>>32!=SECOND and time.monotonic()<until:
                time.sleep(.005)
            time.sleep(.04)
        m.command("stop")
        row["live"] = snapshot(m,c,l,elf,True,SECOND if c.name=="second_live" else 0)
        if c.name=="reuse":
            ram = (c/"live.bin").read_bytes()
            row["cells"] = [mailbox(ram,l,i,32) for i in WORKERS]
        m.command("cont")
    until = time.monotonic()+12
    while debug()=="P" and time.monotonic()<until:
        time.sleep(.01)
    m.command("stop")
    value = debug()
    require(value==status,c.name+" "+repr(value))
    if c.name in ("missing_flush","stale_flush","boundary"):
        # Sin doce acuses se conservan ambos marcos privados, ya sin PTE.
        base = m.memory(H+l["root_pa"])-13*PAGE
        m.command("pmemsave",val=base,size=28*PAGE,filename="pending.bin")
        ram = (c/"pending.bin").read_bytes()
        pages(ram,base,False)
        epoch = SECOND if c.name=="stale_flush" else 0
        require(struct.unpack_from("<I",ram,l["slots"]+228)[0]==epoch,"epoca de barrera")
        acks = [ram[l["slots"]+i*PAGE+156] for i in range(12)]
        row["acks"] = acks
        if c.name=="boundary":
            require(not any(ram[25*PAGE:27*PAGE]),"pilas anteriores")
            for i in WORKERS:
                s = l["slots"]+i*PAGE
                require(not any(ram[s+64:s+84]+ram[s+92:s+156]+ram[s+480:s+512]+ram[s+1536:s+2048]),
                        "restos de proceso")
            row["first"] = audit_first(ram,l)
        else:
            require(all(struct.unpack_from("<Q",ram,p*PAGE)==(message(i,0,epoch)[0],)
                        for i,p in zip(WORKERS,(25,26))),"reciclaje antes de barrera")
            row["retained"] = 2
            row["cells"] = [mailbox(ram,l,i,64,epoch) for i in WORKERS]
    if c.name=="wrong_stamp":
        base = m.memory(H+l["slots"]+2*PAGE+112)
        other = m.memory(H+l["slots"]+4*PAGE+112)
        row["consumed"] = [base&0xffffffff,other&0xffffffff]
    if value in ("PR","PD"):
        epoch = SECOND if status=="PR" or c.name in ("second_fault","second_live") else 0
        row["workers"] = snapshot(m,c,l,elf,False,epoch)
        if epoch:
            row["first"] = audit_first((c/"final.bin").read_bytes(),l)
    return dict(**row,debug=value,sha256=sha256(elf),cpu_seconds=process_seconds(p))


def total(cpu,launch):
    # Oraculo ajeno a Rust. Recorrer todos los elementos de los 63 lotes.
    base = launch*65536
    return sum(range(base,base+63*256)) + ((cpu==(2 if launch==2 else 4))<<32)


def check(name,row,elf,status,dispatch=False):
    require(row["sha256"]==sha256(elf) and row["debug"]==status,name)
    skip = int(name in ("preempt","retry"))
    refused = 0 if dispatch else 16-skip
    if status=="PR" or name in ("boundary","second_fault","second_live"):
        old = row["first"]
        require([w["cpu"] for w in old]==list(WORKERS) and
                max(w["enter"] for w in old)<min(w["exit"] for w in old),name+" primera sesion")
        for w in old:
            require(w["consumed"]==64 and w["phase"]==3 and w["event"]==512 and w["enter"]>0
                    and w["proof"]==(total(w["cpu"],2) if dispatch else digest(w["cpu"],64))
                    and w["refused"]==refused
                    and w["timeouts"]==int(name=="retry" and w["cpu"]==4)
                    and w["calls"]==193+refused+w["timeouts"],name+" prueba anterior")
        if name=="boundary":
            require(row["acks"]==[1]*12,name)
        else:
            require(max(w["exit"] for w in old)<min(w["enter"] for w in row["workers"]),name+" solape")
    if name in ("missing_flush","stale_flush"):
        ack = 1+int(name=="stale_flush")
        expected = [ack if not i or (ack==1 and i in WORKERS) else ack-1 for i in range(12)]
        require(row["retained"]==2 and row["acks"]==expected,name)
    if name in ("reuse","missing_flush","stale_flush"):
        n = 32 if name=="reuse" else ROUNDS
        epoch = SECOND if name=="stale_flush" else 0
        require(row["cells"]==[[*message(i,n-2,epoch),*message(i,n-1,epoch)] for i in WORKERS],name+" celdas")
    if name=="wrong_stamp":
        require(max(row["consumed"])==1 and min(row["consumed"])>=0,name)
    if status not in ("PD","PR"):
        return
    workers = row["workers"]
    require([w["cpu"] for w in workers]==list(WORKERS),name)
    if name=="spin":
        require([w["cpu"] for w in row["live"]]==list(WORKERS) and
                all(w["phase"]==1 and w["slices"] and not w["exit"] and w["rip"]==0x400000+SPIN
                    for w in row["live"]),name)
    a,b = workers
    if name=="second_live":
        require([w["cpu"] for w in row["live"]]==list(WORKERS) and
                all(w["phase"]==0 and w["slices"] and not w["calls"] and not w["exit"]
                    and w["rip"]==0x400000+43 for w in row["live"]),name)
    if name=="reuse":
        require([w["cpu"] for w in row["live"]]==list(WORKERS) and
                all(w["phase"]==0 and w["slices"] and w["consumed"]==32 and w["event"]==256
                    and not w["exit"] and w["rip"]-0x400000 in (373,380) for w in row["live"]),name)
    if name in ("wait_first","reverse","lost_ipi","lost_irq","lost_both","one_fault","retry"):
        sender,receiver = (b,a) if name=="reverse" else (a,b)
        require(receiver["halts"]>0 and receiver["enter"]<=sender["enter"]<receiver["exit"]
                and sender["attempts"]>0 and bool(receiver["ipi"])==(name not in ("lost_ipi","lost_both")),
                name+" aviso")
    if name in ("lost_ipi","lost_both"):
        require(not a["ipi"] and not b["ipi"],name)
    if name=="late_ipi":
        require(b["ipi"] and all(not w["wait_start"] and not w["halts"] for w in workers),name)
    if name in ("early_fault","after_send"):
        require(a["phase"]==int(name=="after_send") and a["exit"]<=b["enter"] and not b["halts"],name)
    if name=="cancel_race":
        require(a["phase"]==1 and b["halts"] and b["enter"]<=a["enter"]<b["exit"]
                and b["consumed"] in (0,1) and b["event"]==10,name)
    if name=="mid_fault":
        require(a["consumed"]==32 and a["phase"]==0 and b["consumed"] in (31,32)
                and b["event"]==258,name)
    if name in ("poll","deadline"):
        limit = 500000 if name=="deadline" else 0
        require(b["wait_end"]-b["wait_start"]==limit and b["wait_ticks"]>=limit
                and bool(b["halts"])==bool(limit) and b["calls"]==11 and b["exit"]<=a["enter"],name)
    if name=="oversize":
        require(b["refused"]==10 and not b["wait_start"] and b["calls"]==11,name)
    for w in workers:
        i = w["cpu"]
        n = w["consumed"]
        require(0<w["enter"]<w["exit"] and not w["event"]&5 and w["calls"]<=256+int(name=="quota")
                and 0<=w["ahead"]<=n<=w["event"]>>3<=min(n+2,ROUNDS)
                and w["timeouts"]==int(name in ("poll","deadline","retry") and i==4),name)
        if w["wait_start"]:
            require(w["enter"]<=w["wait_start"]<=w["wait_start"]+w["wait_ticks"]<=w["exit"]
                    and 0<=w["wait_end"]-w["wait_start"]<=25000000,name+" reloj")
        if name in ("spin","late_ipi","reuse","second_live"):
            require(w["exit"]-w["enter"]>=50000000 and w["slices"]>0,"plazo de desalojo")
        if name=="quota":
            require(w["calls"]==257 and w["refused"]==256 and not n,name)
        if w["slices"]:
            size = struct.unpack_from("<Q",elf,64+2*56+32)[0]
            require(0x400000<=w["rip"]<0x400000+size and 0x402fa8<=w["rsp"]<=0x402ff8,name+" marco")
        if name in ("preempt","lost_fx"):
            require(w["slices"]>0,name+" sin preempcion")
        if status=="PR":
            require(w["ack"]==1 and w["phase"]==3 and w["event"]==ROUNDS*8 and w["refused"]==refused
                    and n==ROUNDS and not w["trap"] and w["proof"]==(total(i,3) if dispatch else digest(i,n,SECOND))
                    and w["calls"]==193+refused+w["timeouts"]
                    and w["wait_end"]-w["wait_start"]==25000000,name+" respuesta")
            if name in ("lost_irq","lost_both"):
                require(not w["irq"] and w["rescue"]>=1,name)
        else:
            if dispatch and name in ("bad_job","bad_sum","bad_end"):
                owner,count = {"bad_job":(4,1),"bad_sum":(2,2),"bad_end":(4,64)}[name]
                if i==owner:
                    require(w["ack"]==FAILED and w["trap"]==6 and n==count and not w["proof"],name)
                else:
                    require(w["ack"]==1 and not w["trap"],name+" par")
                    if name=="bad_end":
                        require(n==64 and w["phase"]==3 and w["proof"]==total(i,2),name)
                    else:
                        require(w["phase"]==4 and w["event"]&2 and count-1<=n<=count+1,name+" baja")
                continue
            if dispatch and name in ("bad_launch","bad_cpu","second_fault"):
                require(w["ack"]==FAILED and w["trap"]==6 and not n and not w["calls"]
                        and not w["proof"],name+" alta")
                continue
            if (name in ("one_fault","early_fault","after_send","cancel_race","mid_fault","second_fault") and i==4 or
                name in ("poll","deadline","oversize") and i==2):
                require(w["ack"]==1 and w["phase"]==4 and not w["trap"] and w["event"]&2
                        and w["refused"]==(15 if n>=2 else 11 if w["wait_start"] else 9)
                        and w["proof"]==digest(i,n,SECOND if name=="second_fault" else 0),"cancelacion no observada por Rust")
                continue
            trap = dict(io=13,foreign_page=14,guard=14,stack_nx=14,write_rx=14,bad_stack=2,
                        bad_rip=2,illegal=6,wrong_rights=6,spin=1,one_fault=6,early_fault=6,
                        after_send=6,cancel_race=6,late_ipi=1,poll=6,deadline=6,oversize=6,lost_fx=6,
                        reuse=1,mid_fault=6,quota=1,second_fault=6,second_live=1)[name]
            require(w["ack"]==FAILED and w["trap"]==trap and not w["proof"],name+" fallo "+str(w))
            if trap==14:
                require(w["cr2"]==dict(guard=0x401000,write_rx=0x400000,foreign_page=H+PAGE,
                                        stack_nx=0x402000)[name],"CR2")
    if status=="PR":
        require(max(w["enter"] for w in workers)<min(w["exit"] for w in workers),"sin solape")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dispatch",action="store_true",help="Coordinador y trabajador Rust")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--record",action="store_true")
    mode.add_argument("--review",action="store_true")
    args = parser.parse_args()
    dispatch = args.dispatch
    profile = "amd_dispatch" if dispatch else "amd_pair"
    path = ROOT/(DISPATCH_REPORT if dispatch else REPORT)
    source_lines(ROOT)
    print("Estados del modelo de dos celdas",check_reuse())
    host = ROOT/"build/host"
    host.mkdir(parents=True,exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="pair-",dir=host)).relative_to(ROOT)
    print(folder,flush=True)
    built = assemble(folder/"first",dispatch)
    require(built==assemble(folder/"second",dispatch),"doble enlace")
    elf,l,h,client = built
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    pin,sites = analyze(*built,dispatch)
    require(manifest[profile]==pin and sites.encode()==(ROOT/pin["sites"]).read_bytes(),"contrato")
    require(sha256((ROOT/"build/limine/limine-binary/BOOTX64.EFI").read_bytes())==
            manifest["bootloader"]["efi_sha256"],"EFI")
    cases = variants(elf,l,dispatch)
    require(all(m["negative"] in cases for m in pin["modules"].values()),"controles ausentes")
    changes = [68,124,180,236,292,2*PAGE+72,3*PAGE+3,3*PAGE+16,3*PAGE+29,3*PAGE+34,
               offset(l["local_irq.late"]),offset(l["local_irq.late"])+10,offset(l["local_irq.late"])+20,
               offset(l["send_word.publish"])-26,offset(l["take_word"])+6]+[offset(l[k]) for k in
               (*pin["modules"],"start_service","switch_out","retire","user_frame","gate_b","gate_check",
                "arm_timer.source","reload_space","finish_gate","flush_all","notify_peer.send",
                "wait_block","wait_woke","wait_check","delivered","pending","cancelled","take_word",
                "take_word.stamp","take_word.next","take_word.last","send_word.publish","wait_check.claim",
                "joined.save","joined.again","final_ack","reopen.worker","remap_pair","release_second")]
    for pos in changes:
        image = bytearray(elf)
        image[pos] ^= 1
        try:
            other,_ = analyze(bytes(image),l,h,client,dispatch)
        except ValueError:
            continue
        require(other!=pin,"mutacion aceptada")
    header = dict(profile=profile,state="qemu",machine="Q35 TCG 6x2",sha256=sha256(elf),
                  elf_bytes=len(elf),bytes=pin["bytes"],critical_bytes=pin["critical_bytes"],
                  data_bytes=pin["data_bytes"],rust_bytes=len(client),user_pages=3,workers=list(WORKERS),
                  mutations=len(changes),permissions=[],frozen=False,cpu_w=None,cpu_c=None)
    if args.review:
        report = json.loads(path.read_bytes())
        require(all(report[k]==v for k,v in header.items()) and set(report["cases"])==set(cases),"informe")
    else:
        report = dict(**header,nasm=run("nasm","-v"),rust=run("rustc","-V"),
                      qemu=run(LLVM.parent.parent/"qemu/qemu-system-x86_64.exe","--version").splitlines()[0],cases={})
    require(report["nasm"].startswith("NASM version 3.02 "),"NASM")
    for name,(blob,status) in cases.items():
        if not args.review:
            def observe(m,c,p):
                return capture(m,c,p,l,blob,status)
            report["cases"][name] = boot((folder/name).resolve(),blob,observe,configure_machine=machine)
            print(name,report["cases"][name]["debug"],flush=True)
        check(name,report["cases"][name],blob,status,dispatch)
    if not args.review:
        target = path if args.record else folder/"report.json"
        target.write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    print("GREEN QEMU SMP Rust",len(cases),"casos, dos raices, sin DMA. Metal pendiente.")


if __name__=="__main__":
    main()
