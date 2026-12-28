"""Sonda 06 en QEMU. No toca medios fisicos ni publica permisos."""
import argparse
import json
import re
import shutil
import struct
import tempfile
from pathlib import Path

from tools.amd.retire_contract import PROFILE, REPORT, CONFIG, analyze
from tools.amd.survey_bench import machine, probes, validate
from tools.core.qmp import registers
from tools.core.resources import source_lines
from tools.input.input_bench import boot
from tools.metal.metal_bench import validate_screen
from tools.metal.metal_contract import EFI, assemble
from tools.platform.platform_contract import H, PAGE, ROOT, LLVM, require, run, sha256


def build(folder):
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    image,l,deps = assemble(folder/"first",survey=True,ap=True,ipi=True,retire=True)
    require((image,l,deps)==assemble(folder/"second",survey=True,ap=True,ipi=True,retire=True),
            "enlace 06 distinto")
    pin,sites = analyze(image,l,deps)
    require(pin==manifest[PROFILE] and sites==(ROOT/pin["sites"]).read_bytes(),"contrato 06")
    cases = probes(image,l,True,True,True)
    require(all(m["negative"] in cases for m in pin["modules"].values()),"negativos incompletos")
    mutations = [68,124,2*PAGE+48,2*PAGE+1000]+[PAGE+l[key] for key in (
        *pin["modules"],"slot","open_local.remove","open_local.reload","open_local.read",
        "confirm_fault.accept","confirm_fault.next","close_map","terminal","draw.store")]
    for n in mutations:
        altered = bytearray(image)
        altered[n] ^= 1
        try:
            analyze(bytes(altered),l,deps)
        except ValueError:
            continue
        raise ValueError("cambio aceptado en "+str(n))
    files = {"entry.elf":pin["sha256"],"BOOTX64.EFI":sha256((ROOT/EFI).read_bytes()),
             "limine.conf":deps[CONFIG]}
    require(files["BOOTX64.EFI"]==manifest["bootloader"]["efi_sha256"],"cargador")
    return dict(profile=PROFILE,state="qemu",frozen=False,permissions=[],files=files,
                mutations=len(mutations),code_bytes=pin["bytes"],critical_bytes=pin["critical_bytes"],
                data_bytes=pin["data_bytes"],elf_bytes=len(image)),l,cases


def capture(m,c,p,image,l,status,*,branch=False):
    m.command("stop")
    debug = (c/"debug.log").read_text("ascii")
    require(debug==status,c.name+" fase "+debug)
    cpus = sorted(m.command("query-cpus-fast"),key=lambda cpu:cpu["cpu-index"])
    require(len(cpus)==(1 if c.name=="single" else 12),"CPU")
    row = dict(debug=debug,sha256=sha256(image))
    for i,cpu in enumerate(cpus):
        regs = registers(m,i)
        def reg(key):
            return int(re.search(key+"=([0-9a-fA-F]+)",regs)[1],16)
        if not i:
            require("CPL=0" in regs and "HLT=1" in regs and not reg("RFL")&0x600
                    and reg("RIP")==H+l["halt.idle"]+1 and reg("RSP")==H+l["stack_top"],"BSP")
            if status=="F":
                return row
            base = m.memory(m.memory(H+l["executable_address_response"])+8)
            length = (15 if "monitor" in l else 13)*PAGE
            require(base%PAGE==0 and 0x100000<=base<=128*1024*1024-length,"base")
            m.command("pmemsave",val=base,size=length,filename="ram.bin")
            mem = (c/"ram.bin").read_bytes()
            require(len(mem)==length and mem[:l["code_end"]]==image[PAGE:PAGE+l["code_end"]],"RAM")
            if "observe_b.ext17" in l:
                require(base+15*PAGE<=128*1024*1024,"rango del panel")
                size = l["aux_end"]-14*PAGE
                m.command("pmemsave",val=base+14*PAGE,size=size,filename="panel.bin")
                require((c/"panel.bin").read_bytes()==image[3*PAGE:3*PAGE+size],"panel RX de la sonda 17")
            row["values"] = list(struct.unpack_from("<32I" if branch else "<26I",mem,l["results"]))
            for ext in ("ppm","png"):
                m.command("screendump",filename="screen."+ext,format=ext)
            row["screen_sha256"] = validate_screen(c,image,l,row["values"])
        if status=="9" or (branch and row["values"][20:26]==[4095,4095,1,12,4095,0]):
            require(m.command("qom-get",path=cpu["qom-path"],property="apic-id")==i
                    and reg("CR2")==H+l["loan"] and not reg("CR4")&0x21080
                    and "CPL=0" in regs and "HLT=1" in regs and not reg("RFL")&0x600,
                    "retiro de LAPIC "+str(i))
            if i:
                require(reg("CR3")==base+l["root"] and reg("RIP")==H+l["terminal"]+1,
                        "raiz AP "+str(i))
            else:
                require(not base<=reg("CR3")<base+(15 if "observe_b.ext17" in l else 13)*PAGE,"raiz del cargador")
    return row


def run_cases(folder,head,l,cases):
    for name,(blob,status) in cases.items():
        case = folder/name
        def sample(m,c,p):
            return capture(m,c,p,blob,l,status)
        def config(args,key,bridge):
            start = H+l["open_local.reload"]
            return machine(args,key,bridge)+["-d","exec,nochain","-dfilter",f"{start:#x}+0x19"]
        row = boot(case,blob,sample,local=True,configure_machine=config,survey="retire")
        actual = {p.name:sha256(p.read_bytes()) for p in (case/"esp/EFI/BMO-X2").iterdir()}
        require(actual==dict(head["files"],**{"entry.elf":sha256(blob)}),"ESP "+name)
        row["amdvi_events"] = (case/"trace").read_text().count("amdvi_")
        validate(name,row,blob,status,ap=True,retire=True)
        (case/"sample.json").write_text(json.dumps(row),"ascii")
        print(name,status,row.get("values",[])[20:],flush=True)


def audit_ram(mem,l,trace):
    active = "monitor" in l
    length = (15 if active else 13)*PAGE
    require(len(mem)==length,"tamano del volcado")
    base = struct.unpack_from("<Q",mem,l["root_pa"])[0]-9*PAGE
    require(base%PAGE==0 and 0x100000<=base<=128*1024*1024-length,"base en RAM")
    expect = [0]*2048
    for pos,n in ((511,10),(1022,11),(1024,12)):
        expect[pos] = base+n*PAGE+(7 if active else 3)
    expect[1536] = base+1
    for n in (*range(1,8),12):
        expect[1536+n] = (base+n*PAGE+3)|(1<<63)
    if active:
        expect[1536+14] = base+14*PAGE+5
        expect[1536+15] = (base+8*PAGE+7)|(1<<63)
        expect[1536+16] = (base+8*PAGE+3)|(1<<63)
    actual = struct.unpack_from("<2048Q",mem,l["root"])
    require(all((a&~0x60 if b else a)==b for a,b in zip(actual,expect)),"mapa final")
    box = struct.pack("<3I",0x1011b,0xd1b36,1) if active else struct.pack("<I",0x600d)
    require(mem[8*PAGE:9*PAGE]==box.ljust(PAGE,bytes(1)),"pagina reutilizada")
    # TCG anuncia el bloque antes de decidir si puede entrar. Descontar
    # solo un intento cancelado seguido del mismo bloque en la misma CPU.
    trace = re.sub(r"^(Trace \d+: ([0-9a-f]+) \[[0-9a-f]+/([0-9a-f]+)/[^\n]+)\n"
                   r"Stopped execution of TB chain before \2 \[\3\] *\n(?=\1$)",
                   "",trace,flags=re.M)
    require("Stopped execution" not in trace,"traza ambigua")
    events = re.findall(r"^Trace (\d+): [0-9a-f]+ \[[0-9a-f]+/([0-9a-f]+)/",trace,re.M)
    reload_pc = H+l["open_local.reload"]
    if active:
        seq = [(int(cpu),int(pc,16)-H) for cpu,pc in events]
        points = [l[k] for k in ("monitor","open_local.remove","monitor.report","task_return","open_local.reload")]
        require(len(seq)==31 and seq.count((0,points[1]))==1,"traza de retirada activa")
        for ap in (1,2):
            path = [(ap,points[0]),(0,points[1])]+[(ap,pc) for pc in points[2:]]
            require(all(seq.count(e)==1 for e in path) and
                    [e for e in seq if e in path]==path,"actividad CPL3 "+str(ap))
        events = [(cpu,pc) for cpu,pc in events if int(pc,16) in (reload_pc,reload_pc+6)]
    require(len(events)==24,"bloques de recarga")
    for i in range(12):
        require([int(pc,16) for cpu,pc in events if int(cpu)==i]==[reload_pc,reload_pc+6],
                "recarga de CR3 en CPU "+str(i))
        slot = l["slots"]+2048*i
        require(struct.unpack_from("<4I",mem,slot)==(2,1,i,0),"acuse "+str(i))
        require(struct.unpack_from("<3Q",mem,slot+32)==(0,0x00af9b000000ffff,0x00cf93000000ffff)
                and mem[slot+61]==0x8b,"GDT/TSS")
        tables = ((210,32),(220,448)) if active else ((74,32),(84,448))
        if active:
            require(struct.unpack_from("<2Q",mem,slot+72)==(0x00affb000000ffff,0x00cff3000000ffff)
                    and struct.unpack_from("<H",mem,slot+208)==(55,),"segmentos de usuario")
            if i in (1,2):
                rip,cs,flags,rsp,ss = struct.unpack_from("<5Q",mem,slot+1728-40)
                require((rip,cs,rsp,ss)==(H+l["monitor.stop"],43,H+16*PAGE,51)
                        and not flags&0x3700,"marco de servicio")
        for offset,delta in (*tables,(100,2048),(132,1152),(140,1344),(148,1536),(156,1728)):
            require(struct.unpack_from("<Q",mem,slot+offset)[0]==H+slot+delta,"pila o tabla privada")
        for vector in range(32):
            target = l["confirm_fault" if vector==14 else "fault"]
            ist = {2:3,8:2}.get(vector,1)
            access = 0x8e
            if active and vector==31:
                target,ist,access = l["task_return"],4,0xee
            start = slot+448+16*vector
            require(mem[start:start+16]==struct.pack("<HHBBHII",target,8,ist,access,0x8000,
                                                     0xffffffff,0),"puerta "+str(vector))
        error,rip,cs,flags,rsp,ss = struct.unpack_from("<6Q",mem,slot+1152-48)
        require((error,rip,cs,rsp,ss)==(0,H+l["open_local.read"],8,H+slot+2048,16)
                and not flags&0x600,"marco de fallo "+str(i))
    return dict(reloaded=list(range(12)),faults=12,loan_present=False,reused=False)


def review_case(case,head,l,blob,status):
    row = json.loads((case/"sample.json").read_bytes())
    trace = (case/"trace").read_text("ascii")
    require("amdvi_" not in trace and (case/"debug.log").read_text("ascii")==status,"traza")
    files = {p.name:sha256(p.read_bytes()) for p in (case/"esp/EFI/BMO-X2").iterdir()}
    require(files==dict(head["files"],**{"entry.elf":sha256(blob)}),"medio de prueba")
    if status!="F":
        mem = (case/"ram.bin").read_bytes()
        require(mem[:l["code_end"]]==blob[PAGE:PAGE+l["code_end"]]
                and list(struct.unpack_from("<26I",mem,l["results"]))==row["values"],"resultados")
        require(validate_screen(case,blob,l,row["values"])==row["screen_sha256"]
                ==sha256((case/"screen.png").read_bytes()),"panel")
        if status=="9":
            row["retirement"] = audit_ram(mem,l,trace)
        if case.name=="kept":
            require(struct.unpack_from("<Q",mem,l["pt"]+64)[0]&1,"control de hoja presente")
    return row


def verify_row(name,row,blob,status):
    validate(name,row,blob,status,ap=True,retire=True)
    if status=="9":
        require(row["values"][20:]==[4095,4095,1,12,4095,0] and
                row["retirement"]==dict(reloaded=list(range(12)),faults=12,loan_present=False,reused=False),
                "cierre incompleto")
    if name in ("wrong_frame","kept","stale","missing"):
        values = row["values"][20:]
        require(values[:3]==[4095,4095,1] and values[5]==(96 if name=="missing" else 80),name)
        if name in ("missing","stale"):
            require(values[3:5]==[12,0 if name=="missing" else 4095],"control "+name)
        else:
            require(values[3:5]==[0,0],"acuse indebido")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--review",action="store_true")
    mode.add_argument("--record",action="store_true")
    parser.add_argument("--review-run",type=Path,help="Contrastar volcados y trazas de una corrida")
    if (args:=parser.parse_args()).review and args.review_run:
        parser.error("elegir informe publicado o corrida local")
    source_lines(ROOT)
    host = ROOT/"build/host"
    host.mkdir(parents=True,exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="retire06-",dir=host))
    print(folder,flush=True)
    head,l,cases = build(folder)
    target = ROOT/REPORT
    screen = target.with_suffix(".png")
    source = args.review_run or folder
    if args.review:
        report = json.loads(target.read_bytes())
        require(all(report[k]==v for k,v in head.items()) and set(report["cases"])==set(cases)
                and sha256(screen.read_bytes())==report["cases"]["normal"]["screen_sha256"],"informe")
    else:
        report = dict(**head,nasm=run("nasm","-v"),
                      qemu=run(LLVM.parent.parent/"qemu/qemu-system-x86_64.exe","--version").splitlines()[0],
                      cases={})
        if not args.review_run:
            run_cases(folder,head,l,cases)
    require(report["nasm"].startswith("NASM version 3.02 "),"NASM")
    for name,(blob,status) in cases.items():
        if not args.review:
            report["cases"][name] = review_case(source/name,head,l,blob,status)
        verify_row(name,report["cases"][name],blob,status)
    require(report["cases"]["normal"]==report["cases"]["repeat"],"repeticion")
    if not args.review:
        if args.record:
            shutil.copyfile(source/"normal/screen.png",screen)
        else:
            target = folder/"report.json"
        target.write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    print("GREEN QEMU 06",len(cases),"casos. Sin USB ni DMA. Evidencia fisica separada en topology_gate.")


if __name__=="__main__":
    main()
