"""MASTER del Ryzen. Solo banco QEMU, sin IRQ, DMA ni entrega de CPL3."""
import argparse
import json
import re
import struct
import tempfile
from pathlib import Path

from tools.amd.amd_bench import configure, host_check
from tools.amd.amd_contract import analyze, assemble
from tools.core.qmp import registers
from tools.core.resources import process_seconds, source_lines
from tools.input.input_bench import boot
from tools.platform.platform_contract import H, LLVM, PAGE, ROOT, require, run, sha256

REPORT = ROOT/"Reports/amd-master.json"
ROUNDS = 8
JOBS = 55
WORDS = 256
TOTAL = sum(range(JOBS*WORDS))
SCALING_JOBS = 110
SCALING_TOTAL = sum(range(SCALING_JOBS*WORDS))
WIDTHS = (5,10,11,5,10,11,10,11)
WORKERS = {5:tuple(range(2,12,2)),10:tuple(range(2,12)),11:tuple(range(1,12))}


def machine(args,name,bridge):
    args = configure(args,name,bridge)
    if name=="stepping":
        pos = args.index("-cpu")+1
        args[pos] = args[pos].replace("stepping=2","stepping=1")
    return args


def probes(image,l):
    def patch(key,offset,before,after):
        pos = PAGE+l[key]+offset
        end = pos+len(before)//2
        require(len(before)==len(after) and image[pos:end].hex()==before,key)
        return image[:pos]+bytes.fromhex(after)+image[end:]
    scaling = "dispatch.width_ten" in l
    idle = "partition.idle_sleep" in l
    return dict(normal=(image,"M"),repeat=(image,"M"),single=(image,"N"),
                no_smt=(image,"C"),two_sockets=(image,"N"),stepping=(image,"C"),
                model=(image,"C"),vendor=(image,"C"),no_topology=(image,"C"),
                duplicate=(patch("_start.unique",-8,"8b4704","31c090"),"N"),
                missing=(patch("release.send",0,"48894710","0f1f4000"),"T"),
                wrong_rank=(patch("dispatch.base_rank" if scaling else "dispatch.next",
                                  0 if scaling else 2,"ffc8","9090"),"D"),
                future=(patch("dispatch.pack",3,"c1e210","c1e211"),"D"),
                second_width=((patch("dispatch.width_ten",1,"0a","0b") if scaling else
                               patch("dispatch.next",4,"b40b","b409" if idle else "b40a")),"D"),
                **({"wrong_total":(patch("collect.sum_terms",3,"6e","6d"),"E"),
                    "wrong_sibling":(patch("dispatch.smt_without_master",2,"01","02"),"D")}
                   if scaling else {}),
                wrong_sum=(patch("partition.sum",0,"01c2","29c2"),"E"),
                wrong_count=(patch("partition.done",4,"41897120","0f1f4000"),"E"))


def expected(lapic,turn,scaling=False):
    # Modelo independiente. Recorrer cada entero por bloque y por propietario.
    workers = WORKERS[WIDTHS[turn-1] if scaling else (5 if turn%2 else 11)]
    jobs = SCALING_JOBS if scaling else JOBS
    if lapic==0:
        return [SCALING_TOTAL if scaling else TOTAL,jobs]
    blocks = [b for b in range(jobs) if workers[b%len(workers)]==lapic]
    return [sum(sum(range(b*WORDS,(b+1)*WORDS)) for b in blocks),len(blocks)]


def capture(m,c,p,l,status):
    m.command("stop")
    debug = (c/"debug.log").read_text("ascii")
    require(debug==status and m.memory(H+l["leader"])==ord(status)<<32,c.name+" "+repr(debug))
    cpus = m.command("query-cpus-fast")
    row = dict(debug=debug,cpu_seconds=process_seconds(p),cpus=len(cpus))
    if status=="M":
        require(len({t["thread-id"] for t in cpus})==12,"ejecutores distintos")
        for t in cpus:
            i = t["cpu-index"]
            props = t["props"]
            require(props["socket-id"]==0 and (props["core-id"],props["thread-id"])==divmod(i,2),
                    "nucleo e hilo")
            regs = registers(m,i)
            def reg(key):
                return int(re.search(key+"=([0-9a-fA-F]+)",regs)[1],16)
            require("CPL=0" in regs and "HLT=1" in regs and not reg("RFL")&0x600
                    and reg("RIP")==H+l["park"]+1 and reg("RSP")==H+l["slots"]+(i+1)*PAGE,
                    "parada del LAPIC "+str(i))
        row["halted"] = 12
    m.command("memsave",val=H+l["slots"],size=12*PAGE,filename="slots.bin")
    ram = (c/"slots.bin").read_bytes()
    require(len(ram)==12*PAGE,"captura incompleta")
    row["completed"] = struct.unpack_from("<I",ram)[0]
    row["master"] = [list(t) for t in struct.iter_unpack("<II",ram[128:192])]
    row["commands"] = [struct.unpack_from("<I",ram,i*PAGE+64)[0] for i in range(12)]
    if status=="M":
        row["threads"] = []
        for i in range(12):
            slot = ram[i*PAGE:(i+1)*PAGE]
            ack,signature,extended,core,source,last,stack,count = struct.unpack_from("<6IQI",slot)
            require((ack,signature,extended,core,source,stack)==
                    (ROUNDS,0xa20f12,i,256+i//2,0xb0000,H+l["slots"]+(i+1)*PAGE),"identidad y pila")
            require(not any(slot[36:64]+slot[68:128]+slot[192:]),"escritura fuera de registro")
            history = [list(t) for t in struct.iter_unpack("<II",slot[128:192])]
            require([last,count]==(history[-1] if i else [0,0]),"ultimo resultado")
            row["threads"].append(dict(lapic=i,core=core&255,smt=i%2,history=history))
    if status=="D":
        require(any(struct.unpack_from("<I",ram,i*PAGE)[0]==0xfffffffe for i in range(1,12)),
                "falta rechazo local")
    return row


def check(name,row,elf,status):
    done = ROUNDS if status=="M" else int(name in ("second_width","wrong_sibling"))
    require(row["debug"]==status and row["sha256"]==sha256(elf)
            and row["cpus"]==(1 if name=="single" else 12) and row["completed"]==done
            and row["master"]==[[SCALING_TOTAL,SCALING_JOBS]]*done+[[0,0]]*(ROUNDS-done),name+" compromiso")
    commands = row["commands"]
    require(len(commands)==12 and commands[0]==0,name+" buzon BSP")
    if status in ("N","C","T"):
        require(not any(commands),name+" despacho prematuro")
    if status=="M":
        require(row["halted"]==12 and len(row["threads"])==12,name)
        width = WIDTHS[-1]
        workers = WORKERS[width]
        for i,t in enumerate(row["threads"]):
            last = ROUNDS<<16|width<<8|(workers.index(i) if i in workers else 255) if i else 0
            require(t==dict(lapic=i,core=i//2,smt=i%2,
                            history=[expected(i,n,True) for n in range(1,ROUNDS+1)])
                    and commands[i]==last,name+" reparto "+str(i))


def show(row):
    print("LAPIC   CORE   SMT     5/RONDA    10/RONDA    11/RONDA")
    for t in row["threads"]:
        counts = [t["history"][WIDTHS.index(width)][1] for width in (5,10,11)]
        print(f'{t["lapic"]:5} {t["core"]:6} {t["smt"]:5} '+''.join(f'{n:12}' for n in counts))
    print("LAPIC 0 comprueba bloques; no ejecuta los lotes.")


def report_text(report):
    # Conservar las 96 observaciones de cada corrida, una lista corta por fila.
    lines = json.dumps(report,indent=2)
    return re.sub(r"\[\s+(\d+),\s+(\d+)\s+\]",r"[\1, \2]",lines)+"\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--record",action="store_true")
    mode.add_argument("--review",action="store_true")
    parser.add_argument("--show",action="store_true",help="tabla de trabajo y causa por hilo")
    args = parser.parse_args()
    source_lines(ROOT)
    host_check(json.loads((ROOT/"Reports/amd-mp.json").read_bytes())["host"])
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    host = ROOT/"build/host"
    host.mkdir(parents=True,exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="master-",dir=host))
    print(folder,flush=True)
    image,l,h = assemble(folder/"first",True)
    require((image,l,h)==assemble(folder/"second",True),"ELF distinto")
    pin,sites = analyze(image,l,h,True)
    require(pin==manifest["amd_master"] and sites.encode()==(ROOT/pin["sites"]).read_bytes(),"contrato")
    require(sha256((ROOT/"build/limine/limine-binary/BOOTX64.EFI").read_bytes())==
            manifest["bootloader"]["efi_sha256"],"EFI")
    cases = probes(image,l)
    require(all(m["negative"] in cases for m in pin["modules"].values()),"negativos")
    changes = [68,124,2*PAGE+72]+[PAGE+l[k] for k in (*pin["modules"],"release.send","dispatch.issue",
               "collect.check","collect.sum_terms","partition.changed","partition.done","partition.ack","park")]
    for pos in changes:
        altered = bytearray(image)
        altered[pos] ^= 1
        try:
            other,_ = analyze(bytes(altered),l,h,True)
        except ValueError:
            continue
        require(other!=pin,"mutacion aceptada")
    header = dict(state="qemu",profile="amd_master",machine="Q35 TCG 6x2, CPUID 0Bh",bsp=0,
                  sha256=pin["sha256"],bytes=pin["bytes"],data_bytes=pin["data_bytes"],
                  elf_bytes=len(image),rounds=ROUNDS,widths=list(WIDTHS),blocks=SCALING_JOBS,
                  words=WORDS,mutations=len(changes),
                  permissions=[],frozen=False,cpu_w=None,cpu_c=None)
    if args.review:
        report = json.loads(REPORT.read_bytes())
        require(all(report[k]==v for k,v in header.items()) and set(report["cases"])==set(cases),"informe")
    else:
        report = dict(**header,cases={},nasm=run("nasm","-v"),
                      qemu=run(LLVM.parent.parent/"qemu/qemu-system-x86_64.exe","--version").splitlines()[0])
    require(report["nasm"].startswith("NASM version 3.02 "),"NASM")
    for name,(elf,status) in cases.items():
        if not args.review:
            def observe(m,c,p):
                return capture(m,c,p,l,status)
            row = boot(folder/name,elf,observe,configure_machine=machine)
            report["cases"][name] = dict(**row,sha256=sha256(elf))
            print(name,row["debug"],row["completed"],flush=True)
        check(name,report["cases"][name],elf,status)
    if not args.review:
        target = REPORT if args.record else folder/"report.json"
        target.write_text(report_text(report),"ascii",newline="\n")
    if args.show:
        show(report["cases"]["normal"])
    print("GREEN QEMU MASTER",len(cases),"casos, 8 rondas, 12 CPU. Metal pendiente.")


if __name__=="__main__":
    main()
