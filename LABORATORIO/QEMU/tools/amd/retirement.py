"""Retirada local en Q35. El registro de TCG no es un acuse remoto."""
import argparse
import json
import re
import struct
import tempfile
from pathlib import Path

from tools.amd.parked_bench import machine, parked
from tools.core.qmp import registers
from tools.input.input_bench import boot, inspect, verify_trace
from tools.input.input_inventory import configure
from tools.platform.platform_contract import H, PAGE, ROOT, require, sha256
from tools.services.unified_bench import build, workload
from tools.services.unified_contract import observe

REPORT = ROOT/"Reports/retirement.json"
CASES = {"reader_dma":"KPZ","reader_spin":"KZ","driver_spin":"KFQZ","no_receipt":"KDZ"}


def sites(blob,labels):
    # LEA RDI,[client_pt], XOR EAX,EAX, MOV ECX,9, REP STOSQ, leer y recargar CR3.
    start = labels["terminal"]
    code = blob[PAGE+start:PAGE+start+96]
    tail = bytes.fromhex("31c0 b909000000 f348ab 0f20d8 0f22d8")
    require(code.count(tail)==1,"secuencia terminal")
    at = code.index(tail)
    require(at>=7 and code[at-7:at-4]==bytes.fromhex("488d3d")
            and start+at+struct.unpack_from("<i",code,at-4)[0]==labels["client_pt"]==11*PAGE,
            "destino del borrado")
    require(code[at-23:at-21]==bytes.fromhex("740e"),"salto sin espera")
    return [start,start+at-7,start+at+10,start+at+len(tail),labels["domain_stop.halt"]]


def trace_users(trace,points):
    blocks = [(int(cpu),int(pc,16)-H) for cpu,pc in re.findall(
        r"^Trace (\d+): [0-9a-f]+ \[[0-9a-f]+/([0-9a-f]+)/",trace,re.M)]
    require(blocks and {cpu for cpu,_ in blocks}=={0},"ejecutor ausente o AP sin acuse")
    # Con WAIT pendiente, el bloque que limpia la espera incluye el borrado.
    pending = points[1]-14
    observed = [points[1] if pc==pending else pc for _,pc in blocks if pc in points or pc==pending]
    require(observed==points,"orden de borrado, recarga o parada")
    return [0]


def exercise(folder,blob,labels,name,multi,points):
    def config(args,key,bridge):
        base = machine if multi else configure
        return base(args,key,bridge)+["-d","exec,nochain","-dfilter",f"{H:#x}+0x2000"]

    def capture(m,c,p):
        before = parked(m) if multi else {}
        row = inspect(m,c,p,name,labels)
        observe(m,c,row,labels)
        m.command("stop")
        if multi:
            require(parked(m)==before,"cambio de AP durante la muestra")
        else:
            cpus = m.command("query-cpus-fast")
            require(len(cpus)==1 and m.command("qom-get",path=cpus[0]["qom-path"],property="apic-id")==0,
                    "BSP inesperado")
        regs = registers(m,0)
        def reg(key):
            return int(re.search(key+"=([0-9a-fA-F]+)",regs)[1],16)
        root = reg("CR3")
        require("HLT=1" in regs and "CPL=0" in regs and reg("RIP")==H+points[-1]+1
                and not reg("CR4") & (1<<17) and root%PAGE==0,"estado final del BSP")
        require(all(ap[2]!=root for ap in before.values()),"AP con raiz del BSP")
        base = int(row["completion"]["address"],16)-PAGE-504
        require(root==base+5*PAGE and row["debug"]==CASES[name],"raiz o salida distinta")
        for index in (11,20):
            m.command("pmemsave",val=base+index*PAGE,size=PAGE,filename="retired.bin")
            require((c/"retired.bin").read_bytes()==bytes(PAGE),"hojas residuales")
        require(row["handles"]==row["user_leaves"]==row["dma_leaves"]==0,"autoridad residual")
        return row

    case = folder/name
    row = boot(case,blob,capture,True,configure_machine=config,parked=multi)
    verify_trace(case,name,row)
    trace_users((case/"trace").read_text("ascii"),points)
    require(row["invalidations"]==int(name!="no_receipt"),"invalidaciones")
    return row["debug"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--review",action="store_true")
    mode.add_argument("--record",action="store_true")
    args = parser.parse_args()
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    report = dict(state="qemu",remote_ack_verified=False,metal=False,profiles={})
    host = ROOT/"build/host"
    host.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=host,prefix="retirement-") as tmp:
        for profile in ("unified","parked"):
            multi = profile=="parked"
            folder = Path(tmp)/profile
            folder.mkdir()
            head,image,labels,_ = build(folder,manifest,parked=multi)
            probes = workload(image,labels)
            saved = json.loads((ROOT/"Reports"/(profile+".json")).read_bytes())
            points = sites(image,labels)
            cases = {}
            for name,debug in CASES.items():
                blob = probes[name]
                require(sites(blob,labels)==points and sha256(blob)==saved["cases"][name]["image_sha256"],
                        "variante distinta "+name)
                if not args.review:
                    debug = exercise(folder,blob,labels,name,multi,points)
                    print(profile,name,debug,flush=True)
                cases[name] = dict(image_sha256=sha256(blob),debug=debug)
            report["profiles"][profile] = dict(base_sha256=sha256(image),qemu=head["qemu"],
                blocks=points,executors=[0],parked=list(range(1,12)) if multi else [],
                terminal_handles=0,terminal_user_leaves=0,terminal_dma_leaves=0,cases=cases)
    if args.record:
        REPORT.write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    else:
        require(report==json.loads(REPORT.read_bytes()),"evidencia de retirada distinta")
    print("Revision" if args.review else "QEMU","8 retiradas locales. Acuse remoto pendiente.")


if __name__=="__main__":
    main()
