"""Dos instancias Rust en un SMP Q35. Sin autorizacion de metal."""
import argparse
import json
import re
import struct
import tempfile
import time
from pathlib import Path

from tools.amd.master_bench import machine
from tools.amd.pair_contract import A, H, PAGE, REPORT, ROOT, LLVM, analyze, assemble, offset
from tools.core.qmp import registers
from tools.core.resources import process_seconds, source_lines
from tools.input.input_bench import boot
from tools.platform.platform_contract import require, run, sha256

NX = 1<<63
WORKERS = (2,4)
FAILED = 0xfffffffe


def variants(image,l):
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
    change("missing_flush","rendezvous.flush",12,"01","00","PT")
    change("missing","release.send",8,"0c","0b","T")
    change("no_reference","timer_open.enable",3,"4c41","4841","X")
    change("lost_irq","arm_timer.source",9,"00","01","PR")
    pos = image.index(bytes.fromhex("41c781bc00000001000301"))+7
    patch("wrong_rights",pos,"01000301","01000701","PD")
    base = 3*PAGE
    patch("spin",base+378,"f390","ebfe","PD")
    for name,code in dict(io="e680",foreign_page="488b042500100080",stack_nx="b800204000ffe0",
                          write_rx="c604250000400001",guard="488b042500104000",bad_rip="0f05",
                          bad_stack="31e4e9e9ffffff",illegal="0f0b").items():
        original = "5541574156415453"[:len(code)]
        patch(name,base+16,original,code,"PD")
    # Solo la primera instancia falla. El segundo proceso conserva el prologo.
    one = bytearray(image)
    entry,stub = base+16,base+604
    one[entry:entry+5] = b"\xe9"+struct.pack("<i",stub-entry-5)
    prefix = bytes.fromhex("4080ff0275020f0b")+image[entry:entry+5]
    one[stub:stub+len(prefix)+5] = prefix+b"\xe9"+struct.pack("<i",entry-stub-len(prefix))
    cases["one_fault"] = bytes(one),"PD"
    return cases


def pages(raw,base,live):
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
    leaf(16,28,NX+0xfee0001b)
    leaf(16,29,NX+0xfed0001b)
    for i,actual in enumerate(struct.unpack_from("<5632Q",raw,13*PAGE)):
        require(actual&~(0x60 if expected[i] else 0)==expected[i],"PTE "+str(i))


def snapshot(m,c,l,elf,live):
    base = m.memory(H+l["root_pa"])-13*PAGE
    require(base%PAGE==0 and 0x100000<=base<=128*1024*1024-28*PAGE,"direccion")
    filename = "live.bin" if live else "final.bin"
    m.command("pmemsave",val=base,size=28*PAGE,filename=filename)
    raw = (c/filename).read_bytes()
    require(len(raw)==28*PAGE and raw[:l["code_end"]]==elf[PAGE:PAGE+l["code_end"]]
            and raw[24*PAGE:25*PAGE]==elf[3*PAGE:4*PAGE]
            and raw[A:l["policy_end"]]==elf[4*PAGE:offset(l["policy_end"])],"imagen en RAM")
    pages(raw,base,live)
    if live:
        for i,p in zip(WORKERS,(25,26)):
            require(struct.unpack_from("<Q",raw,p*PAGE)==((0x10000+i)^0x5a5a,),"pila ajena")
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
        require(read(4)==0xa20f12 and read(8)==i and read(192)==i and read(176)==(1 if i else 2)
                and read(24,"Q")==H+(33+i*2)*PAGE and 65000<=read(36)<=100000,"estado local")
        if not live:
            require("HLT=1" in regs and "CPL=0" in regs and reg("RIP")==H+l["park"]+1
                    and reg("RSP")==read(24,"Q") and not reg("RFL")&0x600 and read(156)==1
                    and not any(slot[96:120]+slot[184:192]+slot[1536:2048]+slot[3248:3408]),"baja "+str(i))
        if i not in WORKERS:
            require(not any(slot[96:156]),"alta ajena")
            continue
        if not live:
            require(not any(slot[2560:3776]),"pilas supervisoras del servicio")
        if live:
            require(read(184)==1 and read(96,"Q")==0x10000+i and read(104,"Q")==0x20000+i
                    and read(120)==1 and read(124)>0 and read(240,"Q")==0x400000+378,"simultaneidad")
        result.append(dict(cpu=i,ack=read(0),phase=read(120),slices=read(124),proof=read(128,"Q"),
                           refused=read(136),trap=read(140),calls=read(152),enter=read(160,"Q"),
                           exit=read(168,"Q"),irq=read(200),rescue=read(60),cr2=read(216,"Q"),
                           rip=read(240,"Q"),rsp=read(248,"Q")))
    return result


def capture(m,c,p,l,elf,status):
    def debug():
        return (c/"debug.log").read_text("ascii")
    row = {}
    if c.name=="spin":
        m.command("stop")
        row["live"] = snapshot(m,c,l,elf,True)
        m.command("cont")
    until = time.monotonic()+12
    while debug()=="P" and time.monotonic()<until:
        time.sleep(.01)
    m.command("stop")
    value = debug()
    require(value==status,c.name+" "+repr(value))
    if c.name=="missing_flush":
        # Sin doce acuses se conservan ambos marcos privados, ya sin PTE.
        base = m.memory(H+l["root_pa"])-13*PAGE
        m.command("pmemsave",val=base,size=28*PAGE,filename="pending.bin")
        ram = (c/"pending.bin").read_bytes()
        pages(ram,base,False)
        require(all(struct.unpack_from("<Q",ram,p*PAGE)==((0x10000+i)^0x5a5a,)
                    for i,p in zip(WORKERS,(25,26))),"reciclaje antes de barrera")
        row["retained"] = 2
    if value in ("PR","PD"):
        row["workers"] = snapshot(m,c,l,elf,False)
    return dict(**row,debug=value,sha256=sha256(elf),cpu_seconds=process_seconds(p))


def check(name,row,elf,status):
    require(row["sha256"]==sha256(elf) and row["debug"]==status,name)
    if name=="missing_flush":
        require(row["retained"]==2,name)
    if status not in ("PD","PR"):
        return
    workers = row["workers"]
    require([w["cpu"] for w in workers]==list(WORKERS),name)
    if name=="spin":
        require([w["cpu"] for w in row["live"]]==list(WORKERS) and
                all(w["phase"]==1 and w["slices"] and not w["exit"] and w["rip"]==0x40017a
                    for w in row["live"]),name)
    for w in workers:
        i = w["cpu"]
        require(0<w["enter"]<w["exit"],name)
        if name=="spin":
            require(w["exit"]-w["enter"]>=50000000 and w["slices"]>0,"plazo de desalojo")
        if status=="PR":
            value = (0x10000+i)^0x5a5a
            require(w["ack"]==1 and w["phase"]==3 and w["slices"] and w["refused"]==8
                    and not w["trap"] and w["proof"]==((value^6)<<7)^value and 12<=w["calls"]<=8210
                    and 0x400000<=w["rip"]<0x400288 and 0x402fc8<=w["rsp"]<=0x402ff8,name+" respuesta")
            if name=="lost_irq":
                require(not w["irq"] and w["rescue"]>=2,name)
        else:
            if name=="one_fault" and i==4:
                require(w["ack"]==1 and w["phase"]==4 and not w["trap"] and w["refused"]==9
                        and w["proof"]==((0x10000+i)^0x5a5a),"cancelacion no observada por Rust")
                continue
            trap = dict(io=13,foreign_page=14,guard=14,stack_nx=14,write_rx=14,bad_stack=2,
                        bad_rip=2,illegal=6,wrong_rights=6,spin=1,one_fault=6)[name]
            require(w["ack"]==FAILED and w["trap"]==trap and not w["proof"],name+" fallo "+str(w))
            if trap==14:
                require(w["cr2"]==dict(guard=0x401000,write_rx=0x400000,foreign_page=H+PAGE,
                                        stack_nx=0x402000)[name],"CR2")
    if status=="PR":
        require(max(w["enter"] for w in workers)<min(w["exit"] for w in workers),"sin solape")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--record",action="store_true")
    mode.add_argument("--review",action="store_true")
    args = parser.parse_args()
    source_lines(ROOT)
    host = ROOT/"build/host"
    host.mkdir(parents=True,exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="pair-",dir=host)).relative_to(ROOT)
    print(folder,flush=True)
    built = assemble(folder/"first")
    require(built==assemble(folder/"second"),"doble enlace")
    elf,l,h,client = built
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    pin,sites = analyze(*built)
    require(manifest["amd_pair"]==pin and sites.encode()==(ROOT/pin["sites"]).read_bytes(),"contrato")
    require(sha256((ROOT/"build/limine/limine-binary/BOOTX64.EFI").read_bytes())==
            manifest["bootloader"]["efi_sha256"],"EFI")
    cases = variants(elf,l)
    require(all(m["negative"] in cases for m in pin["modules"].values()),"controles ausentes")
    changes = [68,124,180,236,292,2*PAGE+72,3*PAGE+3,3*PAGE+16]+[offset(l[k]) for k in
               (*pin["modules"],"start_service","switch_out","retire","user_frame","gate_b","gate_check",
                "arm_timer.source","reload_space","finish_gate","flush_all")]
    for pos in changes:
        image = bytearray(elf)
        image[pos] ^= 1
        try:
            other,_ = analyze(bytes(image),l,h,client)
        except ValueError:
            continue
        require(other!=pin,"mutacion aceptada")
    header = dict(profile="amd_pair",state="qemu",machine="Q35 TCG 6x2",sha256=sha256(elf),
                  elf_bytes=len(elf),bytes=pin["bytes"],critical_bytes=pin["critical_bytes"],
                  data_bytes=pin["data_bytes"],rust_bytes=len(client),user_pages=3,workers=list(WORKERS),
                  mutations=len(changes),permissions=[],frozen=False,cpu_w=None,cpu_c=None)
    if args.review:
        report = json.loads((ROOT/REPORT).read_bytes())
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
        check(name,report["cases"][name],blob,status)
    if not args.review:
        target = ROOT/REPORT if args.record else folder/"report.json"
        target.write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    print("GREEN QEMU SMP Rust",len(cases),"casos, dos raices, sin DMA. Metal pendiente.")


if __name__=="__main__":
    main()
