"""Banco Q35 aislado. IRQ, excepciones y retirada de una ventana en 12 CPU."""
import argparse
import json
import re
import struct
import tempfile
from pathlib import Path

from tools.amd.amd_contract import assemble
from tools.amd.local_contract import analyze
from tools.amd.master_bench import expected, machine, probes as master_probes, report_text, ROUNDS, JOBS, WORDS
from tools.amd.master_bench import SCALING_JOBS, WORKERS
from tools.core.qmp import registers
from tools.core.resources import process_seconds, source_lines
from tools.input.input_bench import boot
from tools.platform.platform_contract import H, LLVM, PAGE, ROOT, require, run, sha256

REPORT = ROOT/"Reports/amd-local.json"
WINDOW = H+20*PAGE+512
NX = 1<<63
IDLE_REPORT = ROOT/"Reports/amd-local-idle.json"
IDLE_MASK = sum(1<<n for n in range(1,ROUNDS,2))


def idle_result(lapic,turn):
    if lapic==0:
        return expected(0,1,True)
    workers = WORKERS[10 if turn%2 else 11]
    blocks = [b for b in range(SCALING_JOBS) if workers[b%len(workers)]==lapic]
    return [sum(sum(range(b*WORDS,(b+1)*WORDS)) for b in blocks),len(blocks)]


def probes(image,l):
    cases = master_probes(image,l)
    for name in ("normal","repeat"):
        cases[name] = image,"L"
    def add(name,key,offset,before,after,status="X"):
        start = PAGE+l[key]+offset
        end = start+len(before)//2
        require(len(before)==len(after) and image[start:end].hex()==before,name)
        cases[name] = image[:start]+bytes.fromhex(after)+image[end:],status
    add("no_guest","check_local",5,"735b","725b","C")
    add("double","local_tables.gp_gate",7,"66418981d0020000","41c681d502000000")
    add("bad_fx","local_tests.restore",0,"490fae8900060000","90"*8)
    add("one_ap","ud_probe",-5,"4439c0753e","83f80b733e","D")
    add("bad_period","arm_timer.count",0,"418b4124","31c09090")
    add("lost_fx","switch_out.restore_a",0,"490fae8900060000","90"*8)
    add("no_reference","timer_open.enable",3,"4c41","4841")
    add("lost_irq","arm_timer.source",9,"00","01","L")
    # El AP 11 se estaciona con IF=0 tras el octavo acuse. Los otros siguen.
    delta = l["park"]-l["await_revoke.next"]-10
    dest = struct.pack("<i",delta-3).hex()
    add("stuck_ap","await_revoke.next",0,"803d76040000000f85"+dest,
        "4183f80b0f84"+struct.pack("<i",delta).hex()+"909090","L")
    start = PAGE+l["confirm_retire.send"]
    stalled = cases["stuck_ap"][0]
    require(stalled[start:start+11].hex()=="41c7820003000000440000","NMI")
    cases["lost_nmi"] = stalled[:start]+bytes([0x90])*11+stalled[start+11:],"T"
    add("wrong_page","replace_window",7,"4a8b04e6","488b0690")
    add("stale","revoke",2,"48870580f40000","90"*7)
    add("unarmed","arm_timer",7,"01","00")
    add("lost_retirement","await_revoke.next",19,"09740e","0a740e","T")
    if "partition.idle_sleep" in l:
        off = l["partition.idle_sleep"]
        step = struct.pack("<i",l["sleep_once"]-off-5).hex()
        add("idle_no_wake","partition.idle_sleep",0,"e8"+step,"90"*5,"D")
    return cases


def check_map(ram,base):
    require(PAGE*256<=base<=128*1024*1024-len(ram) and base%PAGE==0,"base fisica")
    table = [0]*2048
    table[511],table[1022],table[1024] = [base+n*PAGE+3 for n in (14,15,16)]
    table[1536] = base+1
    for n in range(1,17):
        table[1536+n] = NX+base+n*PAGE+3
    table[1536+18] = NX+0xfee0001b
    table[1536+19] = NX+0xfed0001b
    for i in range(12):
        table[1536+32+i*2] = table[1537+i]
    for i,value in enumerate(struct.unpack_from("<2048Q",ram,13*PAGE)):
        require(value & ~(0x60 if table[i] else 0)==table[i],"tabla "+str(i))


def cpu_state(m,i,l,ram,root):
    regs = registers(m,i)
    def reg(key):
        return int(re.search(key+"=([0-9a-fA-F]+)",regs)[1],16)
    offset = l["slots"]+i*PAGE
    slot = ram[offset:offset+3776]
    va = H+offset
    top = H+(33+i*2)*PAGE
    require("CPL=0" in regs and "HLT=1" in regs and not reg("RFL")&0x600
            and reg("RIP")==H+l["park"]+1 and reg("RSP")==top and reg("CR2")==WINDOW
            and reg("CR3")==root and reg("CR0")&0x1000c==65536 and reg("CR4")&0x61680==0x600
            and re.search(rf"TR =0018\s+{va+320:016x} 00000067",regs)
            and re.search(rf"GDT=\s+{va+256:016x} 00000027",regs)
            and re.search(rf"IDT=\s+{va+512:016x} 000003ff",regs),"estado CPU "+str(i))
    ack,signature,extended,core,source,last,stack,count = struct.unpack_from("<6IQI",slot)
    require((ack,signature,extended,core,source,stack)==(8,0xa20f12,i,256+i//2,0xb0000,top),"identidad")
    history = [list(t) for t in struct.iter_unpack("<II",slot[128:192])]
    require([last,count]==(history[-1] if i else [0,0]),"resultado")
    tag,seen,ticks,errors,retired,armed,cr2,flags,initial,guard = struct.unpack_from("<6IQIIQ",slot,192)
    require((tag,seen,armed,cr2,flags,initial,guard)==
            (i,8,0,WINDOW,0xfee00800+256*(i==0),0,top-PAGE-8),"sondas "+str(i))
    require(struct.unpack_from("<Q",slot,324)==(top,) and struct.unpack_from("<4Q",slot,356)==
            (va+2736,va+2896,va+3248,va+3024) and struct.unpack_from("<H",slot,422)==(104,)
            and struct.unpack_from("<I",slot,1696)==(i,),"TSS y FX")
    targets = {2:"force_retire",6:"local_ud",8:"local_df",13:"local_gp",14:"local_pf",48:"local_irq",49:"local_irq"}
    for n in range(64):
        ist = {2:4,8:2,48:3,49:3}.get(n,1)
        addr = l[targets.get(n,"unexpected")]
        require(slot[512+n*16:528+n*16]==struct.pack("<HHBBHII",addr,8,ist,0x8e,0x8000,0xffffffff,0),"IDT")
    quantum,epoch,elapsed,counts,watch,rescue = struct.unpack_from("<IQ4I",slot,36)
    turn,claim,forced,sent,retries,sampled,target = struct.unpack_from("<7I",slot,68)
    require(epoch and sampled==claim==1 and turn==3 and struct.unpack_from("<I",slot,2208)==(0xffffffff,),
            "calibracion, FX o reclamo")
    frames = []
    for off,lo,hi,stack,token in ((3248,"task_a","task_a_end",top,0x12345678),
                                  (3408,"task_b.work","task_b_end",top-112,0x76543210)):
        ctx = struct.unpack_from("<20Q",slot,off)
        rip,cs,flags,rsp,ss = ctx[15:]
        require(ctx[3]==token and ctx[7:10]==(i,va,H+18*PAGE) and (cs,rsp,ss)==(8,stack,16)
                and H+l[lo]<=rip<H+l[hi] and flags&0x600==(0 if off==3248 else 512),
                "marco preemptado "+str(i))
        frames.append(rip-H)
    idle = "partition.idle_sleep" in l
    zero_start = 100 if idle else 96
    require(not any(slot[zero_start:128]+slot[240:256]+slot[456:512]+slot[2560:2688]+slot[2736:2896]+
                    slot[2896:2976]+slot[3024:3080]+slot[3568:3656]+slot[3664:3760]),"limites de pila")
    timing = [quantum,elapsed,counts,watch,rescue,retries,forced,sent,target,*frames]
    result = dict(lapic=i,timing=timing,irq=ticks,fault_score=errors,retired=retired,history=history,
                  tags=list(struct.unpack_from("<8I",slot,424)),command=struct.unpack_from("<I",slot,64)[0])
    if idle:
        result["idle_wakes"] = struct.unpack_from("<I",slot,96)[0]
    return result


def capture(m,c,p,l,status,elf):
    m.command("stop")
    debug = (c/"debug.log").read_text("ascii")
    require(debug==status and m.memory(H+l["leader"])==ord(status)<<32,c.name+" "+repr(debug))
    cpus = m.command("query-cpus-fast")
    row = dict(debug=debug,cpu_seconds=process_seconds(p),cpus=len(cpus))
    regs = registers(m,0)
    require("HLT=1" in regs and f'RIP={H+l["park"]+1:016x}' in regs,"parada BSP")
    m.command("memsave",val=H,size=17*PAGE,filename="ram.bin")
    ram = (c/"ram.bin").read_bytes()
    require(len(ram)==17*PAGE and ram[:l["code_end"]]==elf[PAGE:PAGE+l["code_end"]],"captura RX")
    def word(i,k):
        return struct.unpack_from("<I",ram,l["slots"]+i*PAGE+k)[0]
    row.update(completed=word(0,0),fault_score=word(0,204),retired=word(0,208),
               failed=[i for i in range(12) if word(i,0)==0xfffffffe])
    if c.name=="missing":
        require(word(0,200)+word(0,60)==515 and not word(0,3224)&0x200,"512 esperas con IF cerrado")
    if c.name=="lost_retirement":
        require(word(1,76)==1 and word(1,208)==9 and all(word(i,208)==0 for i in range(2,12)),
                "solo un rescate por barrera")
    if c.name=="lost_nmi":
        require(word(0,92)==11 and word(11,208)==word(11,76)==0 and word(11,204)==7,"sin acuse NMI")
    if c.name=="no_reference":
        require(word(0,84)==2 and word(0,68)==0,"dos plazos, ninguna tarea")
    if c.name=="unarmed":
        require(f'RSP={H+l["slots"]+3248-160:016x}' in regs and not word(0,200),"IRQ sin armar")
    if c.name=="double":
        require(f'RSP={H+l["slots"]+2896-48:016x}' in regs,"IST2 de #DF")
    if c.name=="one_ap":
        require(not word(11,200) and not any(word(i,64) for i in range(12)),"alta prematura")
    if status=="L":
        root = struct.unpack_from("<Q",ram,l["root_pa"])[0]
        check_map(ram,root-13*PAGE)
        require(len({t["thread-id"] for t in cpus})==12,"ejecutores distintos")
        row["threads"] = []
        for t in sorted(cpus,key=lambda t:t["cpu-index"]):
            i = t["cpu-index"]
            props = t["props"]
            require(props["socket-id"]==0 and (props["core-id"],props["thread-id"])==divmod(i,2),"SMT")
            row["threads"].append(cpu_state(m,i,l,ram,root))
    return row


def check(name,row,elf,status,l):
    require(row["debug"]==status and row["sha256"]==sha256(elf)
            and row["cpus"]==(1 if name=="single" else 12),name)
    if status=="L":
        require((row["completed"],row["retired"],row["failed"])==(8,9,[]) and len(row["threads"])==12,name)
        for i,t in enumerate(row["threads"]):
            q,elapsed,counts,watch,rescue,retries,forced,sent,target,a,b = t["timing"]
            require(1000000<=elapsed<10000000 and 65000<=q==counts*125000//elapsed<=100000
                    and 0<=retries<=1 and 0<=rescue<=watch and l["task_a"]<=a<l["task_a_end"]
                    and l["task_b.work"]<=b<l["task_b_end"],"reloj y marcos")
            stalled = int(name=="stuck_ap")
            require((forced,sent,target)==(stalled*(i==11),stalled*(i==0),11*stalled*(i==0)),"NMI")
            if name=="lost_irq":
                require(t["irq"]==0 and rescue>=3,"sin recuperacion")
            else:
                require(t["irq"]>=3,"sin IRQ local")
            idle = "partition.idle_sleep" in l
            oracle = idle_result if idle else expected
            wanted = dict(lapic=i,timing=t["timing"],irq=t["irq"],fault_score=11,retired=9,
                          history=[oracle(i,n) for n in range(1,9)],tags=list(range(1,9)),
                          command=8<<16|11<<8|(i-1) if i else 9)
            if idle:
                wanted["idle_wakes"] = IDLE_MASK if i==1 else 0
            require(t["irq"]+rescue<=10243 and t==wanted,name+" hilo "+str(i))
    elif name in ("lost_retirement","lost_nmi"):
        require(row["completed"]==8 and row["retired"]==9 and row["fault_score"]==11,name)
    elif status=="X":
        require(row["completed"]==0xfffffffe and not row["retired"] and row["fault_score"]==
                {"double":223,"bad_fx":0}.get(name,7),name)
    else:
        require(row["completed"]==int(name=="second_width") and not row["retired"],name)
        if status=="D":
            require(row["failed"] and (name!="one_ap" or row["failed"]==[11])
                    and (name!="idle_no_wake" or row["failed"]==[1]),name)


def encode(report):
    # Compactar los ocho pares de cada tarea y los vectores por CPU.
    data = re.sub(r'("history": )(\[(?:\s*\[\d+, \d+\],?\s*)+\])',
                  lambda m: m[1]+json.dumps(json.loads(m[2])),report_text(report))
    return re.sub(r'("(?:tags|timing)": )(\[[0-9,\s]+\])',
                  lambda m: m[1]+json.dumps(json.loads(m[2])),data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--record",action="store_true")
    mode.add_argument("--review",action="store_true")
    parser.add_argument("--idle",action="store_true",help="variante 10/11 con HLT comprobado")
    args = parser.parse_args()
    report_path = IDLE_REPORT if args.idle else REPORT
    source_lines(ROOT)
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    host = ROOT/"build/host"
    host.mkdir(parents=True,exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="local-",dir=host))
    print(folder,flush=True)
    image,l,h = assemble(folder/"first",True,True,args.idle)
    require((image,l,h)==assemble(folder/"second",True,True,args.idle),"ELF distinto")
    pin,sites = analyze(image,l,h)
    registered = manifest["amd_local"]
    if args.idle:
        entry = manifest["amd_local_idle"]
        data = (ROOT/entry["contract"]).read_bytes()
        require(sha256(data)==entry["sha256"],"huella del contrato de reposo")
        registered = json.loads(data)
    require(pin==registered and sites.encode()==(ROOT/pin["sites"]).read_bytes(),"contrato")
    require(sha256((ROOT/"build/limine/limine-binary/BOOTX64.EFI").read_bytes())==
            manifest["bootloader"]["efi_sha256"],"EFI")
    cases = probes(image,l)
    require(all(m["negative"] in cases for m in pin["modules"].values()),"negativos")
    changes = [68,124,2*PAGE+72]+[PAGE+l[k] for k in (*pin["modules"],"release.send","dispatch.issue",
               "timer_open.enable","arm_timer.source","local_irq","switch_out.restore_a",
               "force_retire","confirm_retire.send","collect.check","partition.changed","partition.done","partition.ack","park")]
    if args.idle:
        changes.append(PAGE+l["partition.idle_sleep"])
    for pos in changes:
        altered = bytearray(image)
        altered[pos] ^= 1
        try:
            other,_ = analyze(bytes(altered),l,h)
        except ValueError:
            continue
        require(other!=pin,"mutacion aceptada")
    header = dict(timing_fields="quantum elapsed counts watch rescue retries forced sent target rip_a rip_b",state="qemu",profile="amd_local_idle" if args.idle else "amd_local",machine="Q35 TCG 6x2, CPUID 0Bh",bsp=0,
                  sha256=pin["sha256"],bytes=pin["bytes"],data_bytes=pin["data_bytes"],
                  elf_bytes=len(image),rounds=ROUNDS,blocks=SCALING_JOBS if args.idle else JOBS,
                  words=WORDS,mutations=len(changes),
                  permissions=[],frozen=False,cpu_w=None,cpu_c=None)
    if args.idle:
        header["widths"] = [10,11]*4
    if args.review:
        report = json.loads(report_path.read_bytes())
        require(all(report[k]==v for k,v in header.items()) and set(report["cases"])==set(cases),"informe")
    else:
        report = dict(**header,cases={},nasm=run("nasm","-v"),
                      qemu=run(LLVM.parent.parent/"qemu/qemu-system-x86_64.exe","--version").splitlines()[0])
    require(report["nasm"].startswith("NASM version 3.02 "),"NASM")
    for name,(elf,status) in cases.items():
        if not args.review:
            def observe(m,c,p):
                return capture(m,c,p,l,status,elf)
            row = boot(folder/name,elf,observe,configure_machine=machine)
            report["cases"][name] = dict(**row,sha256=sha256(elf))
            print(name,row["debug"],row["completed"],flush=True)
        check(name,report["cases"][name],elf,status,l)
    if not args.review:
        target = report_path if args.record else folder/"report.json"
        target.write_text(encode(report),"ascii",newline="\n")
    if args.idle:
        print("LAPIC 1: cuatro reposos comprobados y cuatro rondas activas; sin medida de rendimiento.")
    print("GREEN QEMU LOCAL",len(cases),"casos, 8 rondas, 12 CPU. Metal pendiente.")


if __name__=="__main__":
    main()
