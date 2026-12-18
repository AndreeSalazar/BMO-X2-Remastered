"""SONDA 04. Comprobaciones de la imagen USB con dos servicios en QEMU."""
import argparse
import json
import re
import shutil
import struct
import tempfile
from pathlib import Path

from tools.amd.pair_bench import audit_first, machine, pages, total
from tools.amd.pair_contract import A, H, PAGE, ROOT, LLVM, analyze, assemble
from tools.amd.survey_bench import verify_media
from tools.core.qmp import registers
from tools.core.resources import process_seconds, source_lines
from tools.input.input_bench import boot
from tools.metal.metal_bench import validate_screen
from tools.metal.metal_contract import EFI
from tools.platform.platform_contract import require, run, sha256

REPORT = ROOT/"Reports/ryzen-rust.json"
SCREEN = REPORT.with_suffix(".png")
CONFIG = ROOT/"kernel/boot/ryzen_rust.conf"


def pos(va):
    return PAGE+va if va<PAGE else 7*PAGE+va-A


def controls(image,l):
    cases = dict(normal=(image,"9"),repeat=(image,"9"),single=(image,"3"),
                 stepping=(image,"8"),no_smt=(image,"8"))
    def patch(name,start,before,after,status):
        end = start+len(before)//2
        require(len(before)==len(after) and image[start:end].hex()==before,name)
        cases[name] = image[:start]+bytes.fromhex(after)+image[end:],status
    def change(name,label,d,before,after,status):
        patch(name,pos(l[label])+d,before,after,status)
    change("no_fb","_start",23,"488b0542100000","31c0"+"90"*5,"F")
    change("no_rsdp","inventory.root",0,"488b057c5afeff","31c0"+"90"*5,"2")
    change("bad_hpet","survey.advance",image.index(bytes.fromhex("b80000d0fe"),pos(l["survey.advance"]))-
           pos(l["survey.advance"]),"b80000d0fe","b80010d0fe","4")
    change("duplicate","master_ap.unique",0,"410fabc5","4531ed90","8")
    change("bad_wp","check_local",7,"7357","7257","8")
    change("no_reference","timer_open.progress",8,"7707","9090","6")
    change("lost_ipi","notify_peer.send",0,"41c7830003000032000000","90"*11,("7","8"))
    change("no_receipt","local_irq.count_ipi",14,"41ff4154","90"*4,"8")
    change("wrong_stamp","take_word",6,"01","00","7")
    change("stale_epoch","release_second",6,"00000400","00000000","8")
    change("bad_proof","report",86,"8060c08501","8160c08501","8")
    base = 6*PAGE
    for name,code in dict(io="e680",foreign_page="488b042500100080",stack_nx="b800204000ffe0",
                          write_rx="c604250000400001",bad_stack="31e4e9e9ffffff").items():
        patch(name,base+16,"5541574156415541"[:len(code)],code,"7")
    patch("bad_launch",base+35,"4883fa02","4883fa01","7")
    patch("bad_job",base+347,"4801ea","48ffc2","7")
    patch("bad_sum",base+277,"48c1e207","48c1e206","7")
    patch("bad_end",base+366,"6aff","6afe","7")
    return cases


def inspect(m,c,p,image,l):
    m.command("stop")
    debug = (c/"debug.log").read_text("ascii")
    row = dict(debug=debug,sha256=sha256(image),cpu_seconds=process_seconds(p))
    regs = registers(m,0)
    require("HLT=1" in regs and "CPL=0" in regs and
            int(re.search("RIP=([0-9a-fA-F]+)",regs)[1],16)==H+l["halt.idle"]+1,"fin BSP")
    if debug=="F":
        return row
    raw = b"".join(struct.pack("<Q",m.memory(H+i)) for i in range(l["results"],l["results_end"],8))
    row["values"] = list(struct.unpack("<16I",raw))
    for ext in ("ppm","png"):
        m.command("screendump",filename="screen."+ext,format=ext)
    row["screen_sha256"] = validate_screen(c,image,l,row["values"])
    if row["values"][5]!=4095 or row["values"][1] not in (68,82):
        return row
    base = m.memory(H+l["root_pa"])-13*PAGE
    require(base%PAGE==0 and 0x100000<=base<=128*1024*1024-28*PAGE,"direccion")
    m.command("pmemsave",val=base,size=28*PAGE,filename="final.bin")
    ram = (c/"final.bin").read_bytes()
    pages(ram,base,False)
    require(not any(ram[25*PAGE:27*PAGE]) and
            ram[24*PAGE:25*PAGE]==image[6*PAGE:7*PAGE] and
            ram[:l["code_end"]]==image[PAGE:PAGE+l["code_end"]] and
            ram[A:l["policy_end"]]==image[7*PAGE:pos(l["policy_end"])],"imagen final")
    if row["values"][1]==82:
        row["first"] = audit_first(ram,l)
    row["workers"] = []
    for i in range(12):
        regs = registers(m,i)
        root = struct.unpack_from("<Q",ram,l["old_root"])[0] if not i else base+(20 if i==4 else 13)*PAGE
        require("HLT=1" in regs and "CPL=0" in regs and
                int(re.search("CR3=([0-9a-fA-F]+)",regs)[1],16)==root and
                not int(re.search("RFL=([0-9a-fA-F]+)",regs)[1],16)&0x600,"retiro "+str(i))
        slot = l["slots"]+i*PAGE
        def word(n,kind="I"):
            return struct.unpack_from("<"+kind,ram,slot+n)[0]
        require(word(192)==i and word(156)==2 and word(200)>0 and
                not any(ram[slot+96:slot+112]+ram[slot+184:slot+192]+ram[slot+480:slot+512]+
                        ram[slot+1536:slot+2048]),"estado "+str(i))
        if i in (2,4):
            require(not any(ram[slot+2560:slot+3616]),"pila supervisora")
            row["workers"].append(dict(cpu=i,ack=word(0),calls=word(152),consumed=word(112),phase=word(120),
                event=word(64),trap=word(140),proof=word(128,"Q"),ticks=word(200),halts=word(68),
                wait_ipi=word(84),enter=word(160,"Q"),exit=word(168,"Q"),
                first_wait_ipi=struct.unpack_from("<I",ram,l["slots"]+3248+128*(i==4)+20)[0]))
    return row


def check(name,row,blob,status):
    if name=="lost_ipi":
        # Si se consume el plazo vence el dominio. Si llegan todas las
        # palabras por reloj, la ausencia de IPI aun impide dar verde.
        require(row["debug"] in status,"IPI ausente aceptada")
        status = row["debug"]
    require(row["debug"]==status and row["sha256"]==sha256(blob) and
            row["amdvi_events"]==0 and row["cpu_seconds"]>0,name)
    if status=="F":
        require("values" not in row and "screen_sha256" not in row,name)
        return
    values = row["values"]
    require(len(values)==16 and values[0]==int(status) and len(row["screen_sha256"])==64,name)
    if name=="lost_ipi" and values[1]==68:
        require(values[4:6]==[4095,4095] and values[14:]==[0,0] and
                all(not w["first_wait_ipi"] and not w["wait_ipi"] for w in row["workers"])
                and any(w["ack"]==0xfffffffe and w["trap"]==1 and w["exit"]-w["enter"]>=50000000
                        for w in row["workers"]),name+" plazo")
    elif name in ("normal","repeat","lost_ipi","no_receipt","bad_proof"):
        require(values[1:12]==[82,4095,10000000,4095,4095,*([total(4,2)]*2),
                               *([total(2,3)]*2),193,193] and min(values[12:14])>0,name+" panel")
        for launch,key in ((2,"first"),(3,"workers")):
            pair = row[key]
            require([w["cpu"] for w in pair]==[2,4] and
                    max(w["enter"] for w in pair)<min(w["exit"] for w in pair),name+" simultaneidad")
            for w in pair:
                require(w["proof"]==total(w["cpu"],launch) and w["phase"]==3 and
                        w["consumed"]==64 and w["event"]==512 and w["calls"]==193 and
                        0<w["enter"]<w["exit"],name+" recibo")
        require(max(w["exit"] for w in row["first"])<min(w["enter"] for w in row["workers"]),name)
        a,b = row["workers"]
        require(values[12:]==[a["ticks"],b["ticks"],a["wait_ipi"],b["wait_ipi"]] and
                all(w["ack"]==1 and not w["trap"] for w in (a,b)),name+" baja")
        if name in ("lost_ipi","no_receipt"):
            require(not any(w["wait_ipi"] or w["first_wait_ipi"] for w in (a,b)),name)
            if name=="no_receipt":
                require(row["first"][1]["ipi"]>0,"IPI sin recibo")
        else:
            require(b["first_wait_ipi"] and b["wait_ipi"] and b["halts"] and row["first"][1]["halts"],name)
    elif name in ("wrong_stamp","stale_epoch","no_reference"):
        require(values[1]==ord("X") and values[5]!=4095,name+" rechazo")
    elif name in ("stepping","no_smt","bad_wp"):
        require(values[1]==ord("C") and not any(values[3:]),name)
    elif status=="7":
        require(values[1]==ord("D") and values[4:6]==[4095,4095],name+" revocacion")
        a,b = row["workers"]
        if name in ("bad_job","bad_sum","bad_end"):
            failed,peer,count = {"bad_job":(b,a,1),"bad_sum":(a,b,2),"bad_end":(b,a,64)}[name]
            require(failed["trap"]==6 and failed["ack"]==0xfffffffe and failed["consumed"]==count
                    and peer["ack"]==1 and peer["phase"]==(3 if count==64 else 4),name+" par")
        else:
            trap = dict(io=13,foreign_page=14,stack_nx=14,write_rx=14,bad_stack=2,bad_launch=6)[name]
            require(all(w["ack"]==0xfffffffe and w["trap"]==trap and not w["proof"]
                        and not w["consumed"] for w in (a,b)),name+" aislamiento")
    else:
        require(values[1]==0 and not any(values[3:]),name+" prevalidacion")


def evidence(case,files,blob,row,l):
    actual = {p.name:sha256(p.read_bytes()) for p in (case/"esp/EFI/BMO-X2").iterdir()}
    require(actual==dict(files,**{"entry.elf":sha256(blob)}),"ESP "+case.name)
    require((case/"debug.log").read_text("ascii")==row["debug"],"debug")
    if "values" in row:
        require(validate_screen(case,blob,l,row["values"])==row["screen_sha256"],"pantalla")
    return dict(**row,amdvi_events=(case/"trace").read_text().count("amdvi_"))


def verify(folder):
    built = assemble(folder/"first",True,True)
    require(built==assemble(folder/"second",True,True),"enlace")
    elf,l,h,client = built
    pin,sites = analyze(*built,True,True)
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    require(pin==manifest["ryzen_rust"] and sites.encode()==(ROOT/pin["sites"]).read_bytes(),"contrato")
    files = {"entry.elf":pin["sha256"],"BOOTX64.EFI":sha256((ROOT/EFI).read_bytes()),
             "limine.conf":sha256(CONFIG.read_bytes())}
    cases = controls(elf,l)
    require(files["BOOTX64.EFI"]==manifest["bootloader"]["efi_sha256"] and
            all(m["negative"] in cases for m in pin["modules"].values()),"EFI o controles")
    tests = [68,124,180,236,292,2*PAGE+48,3*PAGE,4*PAGE,5*PAGE,6*PAGE+3,6*PAGE+16]
    tests += [pos(l[k]) for k in (*pin["modules"],"release.send","mp_span","draw.store","local_irq",
              "timer_open.progress","timer_open.pulse","arm_timer","local_irq.count_ipi","gate_b",
              "start_service.root","switch_out","wait_woke","notify_peer.send","take_word.stamp",
              "retire","flush_all","final_ack","remap_pair","release_second","report.pair")]
    for start in tests:
        bad = bytearray(elf)
        bad[start] ^= 1
        try:
            other,_ = analyze(bytes(bad),l,h,client,True,True)
        except ValueError:
            continue
        require(other!=pin,"mutacion aceptada")
    header = dict(profile="ryzen_rust",state="qemu",machine="Q35 TCG 6x2",files=files,
                  elf_bytes=len(elf),bytes=pin["bytes"],critical_bytes=pin["critical_bytes"],
                  data_bytes=pin["data_bytes"],rust_bytes=len(client),user_pages=3,mutations=len(tests),
                  permissions=[],frozen=False,cpu_w=None,cpu_c=None)
    return header,l,cases


def versions():
    return dict(nasm=run("nasm","-v"),rust=run("rustc","-V"),
                qemu=run(LLVM.parent.parent/"qemu/qemu-system-x86_64.exe","--version").splitlines()[0])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--record",action="store_true")
    mode.add_argument("--review",action="store_true")
    parser.add_argument("--media",type=Path,help="Solo lectura")
    args = parser.parse_args()
    source_lines(ROOT)
    host = ROOT/"build/host"
    host.mkdir(parents=True,exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="rust04-",dir=host)).relative_to(ROOT)
    print(folder,flush=True)
    header,l,cases = verify(folder)
    if args.review:
        report = json.loads(REPORT.read_bytes())
        require(all(report[k]==v for k,v in header.items()) and set(report["cases"])==set(cases)
                and sha256(SCREEN.read_bytes())==report["cases"]["normal"]["screen_sha256"],"informe")
    else:
        report = dict(**header,**versions(),cases={})
    require(report["nasm"].startswith("NASM version 3.02 "),"NASM")
    for name,(blob,status) in cases.items():
        if not args.review:
            def observe(m,c,p):
                return inspect(m,c,p,blob,l)
            case = (folder/name).resolve()
            row = boot(case,blob,observe,local=True,configure_machine=machine,survey="rust")
            report["cases"][name] = evidence(case,header["files"],blob,row,l)
            print(name,row["debug"],flush=True)
        check(name,report["cases"][name],blob,status)
    if not args.review:
        if args.record:
            shutil.copyfile(folder/"normal/screen.png",SCREEN)
        target = REPORT if args.record else folder/"report.json"
        target.write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    if args.media:
        verify_media(args.media,header["files"])
    print("GREEN QEMU SONDA 04",len(cases),"casos. Metal pendiente.")


if __name__=="__main__":
    main()
