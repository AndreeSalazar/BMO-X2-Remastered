"""SONDAS 04B y 05. Comprobaciones de la imagen USB con dos servicios en QEMU."""
import argparse
import json
import re
import shutil
import struct
import tempfile
from pathlib import Path

from tools.amd.amd_bench import host_check, physical
from tools.amd.pair_bench import audit_first, machine, pages, total
from tools.amd.pair_contract import A, H, PAGE, ROOT, analyze, assemble
from tools.amd.survey_bench import verify_media
from tools.amd.probe_versions import versions
from tools.amd.recovery_checks import check_recovery, preflight_files, retirement_receipts
from tools.amd.resident_bench import history
from tools.amd.resident_guard import compile_fail
from tools.core.qmp import registers
from tools.core.resources import process_seconds, source_lines
from tools.input.input_bench import boot
from tools.metal.metal_bench import validate_screen
from tools.metal.metal_contract import EFI
from tools.platform.platform_contract import require, sha256

REPORT = ROOT/"Reports/ryzen-rust.json"
SCREEN = REPORT.with_suffix(".png")
CONFIG = ROOT/"kernel/boot/ryzen_rust.conf"


def pos(va):
    return PAGE+va if va<PAGE else 7*PAGE+va-A


def controls(image,l,recovery=False):
    cases = dict(normal=(image,"9"),repeat=(image,"9"),single=(image,"3"),
                 stepping=(image,"8"),no_smt=(image,"8"))
    def patch(name,start,before,after,status):
        end = start+len(before)//2
        require(len(before)==len(after) and image[start:end].hex()==before,name)
        cases[name] = image[:start]+bytes.fromhex(after)+image[end:],status
    def change(name,label,d,before,after,status):
        patch(name,pos(l[label])+d,before,after,status)
    change("no_fb","_start",23,"488b0542100000","31c0"+"90"*5,"F")
    change("no_rsdp","inventory.root",0,"488b057159feff" if recovery else "488b05705afeff","31c0"+"90"*5,"2")
    change("bad_hpet","survey.advance",image.index(bytes.fromhex("b80000d0fe"),pos(l["survey.advance"]))-
           pos(l["survey.advance"]),"b80000d0fe","b80010d0fe","4")
    change("duplicate","master_ap.unique",0,"410fabc5","4531ed90","8")
    change("bad_wp","check_local",7,"7357","7257","8")
    change("no_reference","timer_open.progress",0,"8b0425f0d00180","89d0"+"90"*5,"6")
    change("bad_revision","timer_open.capabilities",0,"8b0f","31c9","6")
    change("active_comparator","timer_open.compare",0,"8b06","b004","6")
    change("legacy_mode","timer_open.config",0,"8b4710","6a0258","6")
    change("bad_period","timer_open.reference",21,"8b4704","31c090","6")
    # Simular las dos lecturas de capacidades del Ryzen. QEMU conserva su frecuencia.
    def injected(name,changes):
        result = bytearray(image)
        for label,d,before,after in changes:
            start = pos(l[label])+d
            end = start+len(before)//2
            require(len(before)==len(after) and result[start:end].hex()==before,name)
            result[start:end] = bytes.fromhex(after)
        cases[name] = bytes(result),"9"
    injected("ryzen32",[
        ("timer_open.reference",14,"c60575190000018b4704","b87eb12904"+"90"*5),
        ("timer_open.capabilities",-7,"c6054f190000028b0f","b901822210"+"90"*4)])
    # Forzar el inicio a 16 ticks del desborde, sin cambiar los finales.
    injected("wrap",[
        ("timer_open.running",7,"8b1425f0d00180","baf0ffffff9090"),
        ("arm_timer.source",11,"8b0425f0d00180","b8f0ffffff9090"),
        ("wait_event",33,"8b0c25f0d00180","b9f0ffffff9090")])
    change("expired_wrap","start_service.root",92,"8b0425f0d00180","b8000000fc9090","7")
    change("lost_ipi","notify_peer.send",0,"41c7830003000032000000","90"*11,("7","8"))
    change("no_receipt","local_irq.count_ipi",14,"41ff4154","90"*4,"8")
    change("wrong_stamp","take_word",6,"01","00","7")
    change("stale_epoch","release_second",6,"00000400","00000000","8")
    if recovery:
        change("bad_proof","report.second",2,"8000007c03","8000007c02","8")
    else:
        change("bad_proof","report",86,"8060c08501","8160c08501","8")
    base = 6*PAGE
    for name,code in dict(io="e680",foreign_page="488b042500100080",stack_nx="b800204000ffe0",
                          write_rx="c604250000400001",bad_stack="31e4e9e9ffffff").items():
        patch(name,base+16,"5541574156415541"[:len(code)],code,"7")
    if recovery:
        patch("bad_launch",base+33,"4883fa02","4883fa01","7")
        patch("bad_cancel",base+654,"31d2","b201","7")
        patch("page_fault",base+645,"6a045e6a01594c89","488b042500104000","7")
        patch("cancel_late",base+256,"4881fb00200200","4881fb00200300","8")
        patch("no_cancel",base+256,"4881fb00200200","4881fb01200200","8")
        patch("cancel_early",base+256,"4881fb00200200","4881fb00000200","8")
        # Reemplazar un handle viejo por uno vigente. La sesion debe terminar.
        patch("current_token",base+136,"0000fcff","00000000","8")
        change("missing_flush","rendezvous.flush",5,"b001","b000","7")
        change("stale_flush","final_ack",7,"02","01","8")
        quota = image.index(bytes.fromhex("4181b99800000020030000"))+7
        patch("quota",quota,"20030000","20000000","7")
        return cases
    patch("bad_launch",base+35,"4883fa02","4883fa01","7")
    patch("bad_job",base+347,"4801ea","48ffc2","7")
    patch("bad_sum",base+277,"48c1e207","48c1e206","7")
    patch("bad_end",base+366,"6aff","6afe","7")
    return cases


def inspect(m,c,p,image,l,read_history=None):
    m.command("stop")
    debug = (c/"debug.log").read_text("ascii")
    row = dict(debug=debug,sha256=sha256(image),cpu_seconds=process_seconds(p))
    regs = registers(m,0)
    require("HLT=1" in regs and "CPL=0" in regs and
            int(re.search("RIP=([0-9a-fA-F]+)",regs)[1],16)==H+l["halt.idle"]+1,"fin BSP")
    if debug=="F":
        return row
    raw = b"".join(struct.pack("<Q",m.memory(H+i)) for i in range(l["results"],l["results_end"],8))
    row["values"] = list(struct.unpack("<20I",raw))
    for ext in ("ppm","png"):
        m.command("screendump",filename="screen."+ext,format=ext)
    row["screen_sha256"] = validate_screen(c,image,l,row["values"])
    if row["values"][5]!=4095 or row["values"][1] not in (68,82):
        return row
    base = m.memory(H+l["root_pa"])-13*PAGE
    require(base%PAGE==0 and 0x100000<=base<=128*1024*1024-28*PAGE,"direccion")
    m.command("pmemsave",val=base,size=28*PAGE,filename="final.bin")
    ram = (c/"final.bin").read_bytes()
    from_ram,actual_base = final_snapshot(ram,image,l,read_history,row["values"][1])
    require(actual_base==base,"raiz de RAM distinta")
    row.update(from_ram)
    for i in range(12):
        regs = registers(m,i)
        root = struct.unpack_from("<Q",ram,l["old_root"])[0] if not i else base+(20 if i==4 else 13)*PAGE
        require("HLT=1" in regs and "CPL=0" in regs and
                int(re.search("CR3=([0-9a-fA-F]+)",regs)[1],16)==root and
                not int(re.search("RFL=([0-9a-fA-F]+)",regs)[1],16)&0x600,"retiro "+str(i))
    return row


def final_snapshot(ram,image,l,read_history,exit_code):
    require(len(ram)==28*PAGE,"tamano del volcado final")
    base = struct.unpack_from("<Q",ram,l["root_pa"])[0]-13*PAGE
    require(base%PAGE==0 and 0x100000<=base<=128*1024*1024-28*PAGE,"direccion del volcado")
    pages(ram,base,False)
    require(not any(ram[25*PAGE:27*PAGE]) and
            ram[24*PAGE:25*PAGE]==image[6*PAGE:7*PAGE] and
            ram[:l["code_end"]]==image[PAGE:PAGE+l["code_end"]] and
            ram[A:l["policy_end"]]==image[7*PAGE:pos(l["policy_end"])],"imagen final")
    row = {}
    if read_history:
        retirement_receipts(ram,l["slots"])
        row["epoch"] = struct.unpack_from("<I",ram,l["slots"]+228)[0]
        if row["epoch"]==0x40000:
            row["first"] = read_history(ram,l)
    elif exit_code==82:
        row["first"] = audit_first(ram,l)
    row["workers"] = []
    for i in range(12):
        slot = l["slots"]+i*PAGE
        def word(n,kind="I"):
            return struct.unpack_from("<"+kind,ram,slot+n)[0]
        require(word(192)==i and word(156)==2 and word(200)>0 and
                not any(ram[slot+96:slot+112]+ram[slot+184:slot+192]+ram[slot+480:slot+512]+
                        ram[slot+1536:slot+2048]),"estado "+str(i))
        if i in (2,4):
            require(not any(ram[slot+2560:slot+3616]),"pila supervisora")
            extra = dict(refused=word(136),cr2=word(216,"Q")) if read_history else {}
            row["workers"].append(dict(**extra,cpu=i,ack=word(0),calls=word(152),consumed=word(112),phase=word(120),
                event=word(64),trap=word(140),proof=word(128,"Q"),ticks=word(200),halts=word(68),
                wait_ipi=word(84),wait_start=word(232),wait_ticks=word(204),enter=word(160,"Q"),exit=word(168,"Q"),
                first_wait_ipi=struct.unpack_from("<I",ram,l["slots"]+3248+128*(i==4)+20)[0]))
    return row,base


def check(name,row,blob,status,recovery=False):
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
    values = row["values"][:16]
    acpi,mmio,step,detail = row["values"][16:]
    require(len(values)==16 and values[0]==int(status) and len(row["screen_sha256"])==64,name)
    # La tabla Q35 y la lectura MMIO se comprueban por separado.
    if status in ("6","7","9") or values[3]:
        require(acpi==0x8086a201,name+" ACPI")
        if status=="6":
            at = dict(bad_period=1,bad_revision=2,active_comparator=3,legacy_mode=4,no_reference=5)[name]
            require(values[1]==88 and values[2]==4095 and not any(values[4:]) and
                    step==at and mmio==(acpi if at>=3 else 0) and
                    values[3]==(0 if at==1 else 10000000),name+" parada del reloj")
            if at==3:
                require(detail&4,name+" interrupcion activa")
            if at in (1,2,4):
                require(detail==(2 if at==4 else 0),name+" lectura")
            return
        require(step==6 and 0<detail<0x80000000 and
                mmio==(0x10228201 if name=="ryzen32" else acpi),name+" reloj")
    else:
        require(not (mmio or step or detail),name+" ingreso prematuro")
    if recovery and status in ("7","8","9") and values[3]:
        return check_recovery(name,row)
    if name=="lost_ipi" and values[1]==68:
        require(values[4:6]==[4095,4095] and values[14:]==[0,0] and
                all(not w["first_wait_ipi"] and not w["wait_ipi"] for w in row["workers"])
                and any(w["ack"]==0xfffffffe and w["trap"]==1 and ((w["exit"]-w["enter"])&0xffffffff)>=50000000
                        for w in row["workers"]),name+" plazo")
    elif name in ("normal","repeat","ryzen32","wrap","lost_ipi","no_receipt","bad_proof"):
        period = 0x0429b17e if name=="ryzen32" else 10000000
        require(values[1:12]==[82,4095,period,4095,4095,*([total(4,2)]*2),
                               *([total(2,3)]*2),193,193] and min(values[12:14])>0,name+" panel")
        # Orden relativo al primer inicio. Un cruce por cero no altera
        # el solapamiento de la pareja ni el orden de las dos tandas.
        origin = row["first"][0]["enter"]
        def relative(t):
            require(0<=t<=0xffffffff,name+" ancho de muestra")
            return ((t-origin+0x80000000)&0xffffffff)-0x80000000
        for launch,key in ((2,"first"),(3,"workers")):
            pair = row[key]
            require([w["cpu"] for w in pair]==[2,4] and
                    max(relative(w["enter"]) for w in pair)<min(relative(w["exit"]) for w in pair),name+" simultaneidad")
            for w in pair:
                require(w["proof"]==total(w["cpu"],launch) and w["phase"]==3 and
                        w["consumed"]==64 and w["event"]==512 and w["calls"]==193 and
                        0<relative(w["exit"])-relative(w["enter"])<50000000,name+" recibo")
        require(max(relative(w["exit"]) for w in row["first"])<
                min(relative(w["enter"]) for w in row["workers"]),name)
        a,b = row["workers"]
        require(values[12:]==[a["ticks"],b["ticks"],a["wait_ipi"],b["wait_ipi"]] and
                all(w["ack"]==1 and not w["trap"] for w in (a,b)),name+" baja")
        if name=="wrap":
            require(all(w["wait_start"]==0xfffffff0 and 16<=w["wait_ticks"]<25000000
                        for w in (a,b)),name+" vuelta de WAIT")
        if name in ("lost_ipi","no_receipt"):
            require(not any(w["wait_ipi"] or w["first_wait_ipi"] for w in (a,b)),name)
            if name=="no_receipt":
                require(row["first"][1]["ipi"]>0,"IPI sin recibo")
        else:
            require(b["first_wait_ipi"] and b["wait_ipi"] and b["halts"] and row["first"][1]["halts"],name)
    elif name in ("wrong_stamp","stale_epoch"):
        require(values[1]==ord("X") and values[5]!=4095,name+" rechazo")
    elif name in ("stepping","no_smt","bad_wp"):
        require(values[1]==ord("C") and not any(values[3:]),name)
    elif status=="7":
        require(values[1]==ord("D") and values[4:6]==[4095,4095],name+" revocacion")
        a,b = row["workers"]
        if name=="expired_wrap":
            require(any(w["enter"]==0xfc000000 and w["trap"]==1 and w["ack"]==0xfffffffe
                        and not w["consumed"] and not w["proof"] and w["exit"]<w["enter"]
                        for w in (a,b)),name+" plazo")
        elif name in ("bad_job","bad_sum","bad_end"):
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


def verify(folder,recovery=False):
    profile = "ryzen_recovery" if recovery else "ryzen_rust"
    built = assemble(folder/"first",True,True,recovery)
    require(built==assemble(folder/"second",True,True,recovery),"enlace")
    elf,l,h,client = built
    pin,sites = analyze(*built,True,True,recovery)
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    require(pin==manifest[profile] and sites.encode()==(ROOT/pin["sites"]).read_bytes(),"contrato")
    files = {"entry.elf":pin["sha256"],"BOOTX64.EFI":sha256((ROOT/EFI).read_bytes()),
             "limine.conf":sha256((CONFIG.with_name(profile+".conf")).read_bytes())}
    cases = controls(elf,l,recovery)
    require(files["BOOTX64.EFI"]==manifest["bootloader"]["efi_sha256"] and
            all(m["negative"] in cases for m in pin["modules"].values()),"EFI o controles")
    tests = [68,124,180,236,292,2*PAGE+48,3*PAGE,4*PAGE,5*PAGE,6*PAGE+3,6*PAGE+16]
    tests += [pos(l[k]) for k in (*pin["modules"],"release.send","mp_span","draw.store","local_irq",
              "timer_open.capabilities","timer_open.compare","timer_open.config","timer_open.running",
              "wait_check","wait_event","timer_open.progress","timer_open.pulse","arm_timer","local_irq.count_ipi","gate_b",
              "start_service.root","switch_out","wait_woke","notify_peer.send","take_word.stamp",
              "retire","flush_all","final_ack","remap_pair","release_second","report.pair")]
    if recovery:
        tests.extend(pos(l[k]) for k in ("cancel_self","check_retired","check_retired.failed",
                     "check_retired.done","reopen.worker","flush_all.wipe","report.second","report.failed"))
        tests += [6*PAGE+645,6*PAGE+136,160,272]
    for start in tests:
        bad = bytearray(elf)
        bad[start] ^= 1
        try:
            other,_ = analyze(bytes(bad),l,h,client,True,True,recovery)
        except ValueError:
            continue
        require(other!=pin,"mutacion aceptada")
    header = dict(profile=profile,state="qemu",machine="Q35 TCG 6x2",files=files,
                  elf_bytes=len(elf),bytes=pin["bytes"],critical_bytes=pin["critical_bytes"],
                  data_bytes=pin["data_bytes"],rust_bytes=len(client),user_pages=3,mutations=len(tests),
                  permissions=[],frozen=False,cpu_w=None,cpu_c=None)
    if recovery:
        header["guard_errors"] = compile_fail(folder,folder/"first",True)
    return header,l,cases


def preflight_recovery(media,report_path):
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    report = json.loads(report_path.read_bytes())
    cfg = CONFIG.with_name("ryzen_recovery.conf")
    files = preflight_files(report,manifest,sha256(cfg.read_bytes()))
    verify_media(media,files)
    host = physical()
    host_check(host)
    cores = {}
    for row in host["rows"]:
        cores.setdefault(row["ebx"]&255,[]).append(row["apic"])
    require(len(cores)==6 and all(len(ids)==2 for ids in cores.values()),"preflight: topologia 6C/12T")
    print("Anfitrion:",len(cores),"nucleos,",len(host["rows"]),"hilos; MADT coincide.")
    print("Pares LAPIC:",[sorted(ids) for _,ids in sorted(cores.items())])
    print("Medio preparado; falta el arranque en metal y su panel. No acredita el ELF integrado.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--record",action="store_true")
    mode.add_argument("--review",action="store_true")
    mode.add_argument("--preflight",action="store_true",help="comprobar medio y topologia sin arrancar QEMU")
    mode.add_argument("--review-run",type=Path,metavar="DIR",
                      help="Revisar una corrida local con report.json y capturas; sin arrancar QEMU")
    parser.add_argument("--media",type=Path,help="Solo lectura")
    parser.add_argument("--recovery",action="store_true",help="SONDA 05, baja y reapertura")
    args = parser.parse_args()
    review_run = args.review_run
    reviewing = args.review or review_run is not None
    if review_run is not None:
        out_path = review_run/"report.json"
        if not out_path.is_file():
            parser.error("sin report.json en "+str(review_run))
    recovery = args.recovery
    out_file = REPORT.with_name("ryzen-recovery.json") if recovery else REPORT
    if args.preflight:
        if not recovery or args.media is None:
            parser.error("--preflight exige --recovery y --media")
        return preflight_recovery(args.media,out_file)
    screen = out_file.with_suffix(".png")
    source_lines(ROOT)
    host = ROOT/"build/host"
    host.mkdir(parents=True,exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="rust05-" if recovery else "rust04-",dir=host)).relative_to(ROOT)
    print(folder,flush=True)
    header,l,cases = verify(folder,recovery)
    if reviewing:
        report = json.loads((out_path if review_run is not None else out_file).read_bytes())
        require(all(report.get(k)==v for k,v in header.items())
                and set(report["cases"])==set(cases),"informe: perfil, huellas o casos")
        if review_run is None:
            require(sha256(screen.read_bytes())==report["cases"]["normal"]["screen_sha256"],
                    "captura del informe publicado")
    else:
        report = dict(**header,**versions(),cases={})
    require(report["nasm"].startswith("NASM version 3.02 "),"NASM")
    audited_cpus = 0
    for name,(blob,status) in cases.items():
        if not reviewing:
            def observe(m,c,p):
                return inspect(m,c,p,blob,l,history if recovery else None)
            case = (folder/name).resolve()
            row = boot(case,blob,observe,local=True,configure_machine=machine,survey="recovery" if recovery else "rust")
            report["cases"][name] = evidence(case,header["files"],blob,row,l)
            print(name,row["debug"],flush=True)
        row = report["cases"][name]
        check(name,row,blob,status,recovery)
        if review_run is not None:
            case = review_run/name
            mark = case/"debug.log"
            require(mark.is_file() and mark.read_text("ascii")==row["debug"],
                    "marca distinta o ausente: "+name)
            if "screen_sha256" in row:
                capture = case/"screen.png"
                require(capture.is_file() and sha256(capture.read_bytes())==row["screen_sha256"],
                        "captura distinta o ausente: "+name)
            if recovery and "workers" in row:
                dump = case/"final.bin"
                require(dump.is_file(),"volcado final ausente: "+name)
                snapshot,_ = final_snapshot(dump.read_bytes(),blob,l,history,row["values"][1])
                require(snapshot=={k:row[k] for k in ("epoch","first","workers") if k in row},
                        "evidencia de retirada distinta: "+name)
                audited_cpus += 12
    if not reviewing:
        if args.record:
            shutil.copyfile(folder/"normal/screen.png",screen)
        target = out_file if args.record else folder/"report.json"
        target.write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    if args.media:
        verify_media(args.media,header["files"])
    if review_run is not None:
        captures = sum("screen_sha256" in row for row in report["cases"].values())
        print("Evidencia local QEMU:",len(cases),"marcas y",captures,"capturas verificadas.")
        if recovery:
            print("Retirada final:",audited_cpus//12,"volcados y",audited_cpus,
                  "acuses por LAPIC cotejados; no es evidencia de metal.")
    print("GREEN QEMU SONDA","05" if recovery else "04B",len(cases),"casos.")


if __name__=="__main__":
    main()
