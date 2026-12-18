"""Teclado USB y escritorio persistente en una sola imagen Q35."""
import argparse
import json
import subprocess
import tempfile
from pathlib import Path

from tools.core.resources import source_lines
from tools.desktop.live_qemu import trials, STEPS, SHOTS
from tools.desktop.pointer_qemu import plan
from tools.desktop.live_contract import probes
from tools.input.input_bench import boot
from tools.input.input_contract import analyze, assemble, dependencies
from tools.platform.platform_contract import LLVM, ROOT, PAGE, run, require, sha256

REPORT = ROOT/"Reports/live.json"


def build(folder,apps=False):
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    spec = manifest["apps" if apps else "live"]
    data = (ROOT/spec["contract"]).read_bytes()
    require(sha256(data)==spec["sha256"],"contrato de escritorio")
    expected = json.loads(data)
    for phase in ("first","repeat"):
        stage = folder/phase
        stage.mkdir()
        image,clients,l = assemble(stage,live=not apps,apps=apps)
        deps = dependencies(stage)
        pin,sites = analyze(image,clients,l,deps)
        require(pin==expected and sites==(ROOT/pin["sites"]).read_bytes(),"imagen o sitios distintos")
    require(pin["clients"]["driver"]==manifest["input_pair"]["clients"]["driver"]
            and pin["data_bytes"]==57344 and pin["bytes"]<=8192 and pin["critical_bytes"]<=PAGE,
            "coste o driver Q35")
    require(sha256((ROOT/"build/limine/limine-binary/BOOTX64.EFI").read_bytes())==
            manifest["bootloader"]["efi_sha256"],"cargador")
    positions = {}
    for key,module in pin["modules"].items():
        a = module["offset"]
        positions["mutation_"+key] = a+PAGE if a<PAGE else a-9*PAGE
    positions.update(door=10*PAGE,driver=3*PAGE,header=68,receipt=PAGE+l["dma_receipt"],
                     idt=PAGE+l["idt"]+14*16,bitmap=(-9 if apps else 1)*PAGE+l["reader_limit"]+4)
    for name,offset in positions.items():
        changed = bytearray(image)
        changed[offset] ^= 1
        try:
            other,listing = analyze(bytes(changed),clients,l,deps)
        except ValueError:
            continue
        require(other!=pin or listing!=sites,"mutacion aceptada "+name)
    stats = dict(state="qemu",frozen=False,machine="Q35 TCG 128 MiB, BSP, xHCI directo, AMD-Vi",
                 image_sha256=sha256(image),elf_bytes=len(image),reserved_bytes=(42 if apps else 23)*PAGE,
                 code_bytes=pin["bytes"],critical_bytes=pin["critical_bytes"],data_bytes=pin["data_bytes"],
                 state_free=2*PAGE-l["state_end"],clients=pin["clients"],mutations=positions,
                 display_bytes=1920000,scanline_bytes=3200,stack_bytes=json.loads(sites)["user"]["stack_bytes"],
                 cpu_w=None,cpu_c=None)
    return stats,image,l


def frames(folder):
    # Crear referencias en un proceso separado. Ninguna llega al invitado.
    exe = folder/"ref.exe"
    run("rustc","--edition=2024","-Dwarnings","-Coverflow-checks=yes","-Copt-level=s",
        "tools/desktop/live_preview.rs","-o",exe)
    views = sorted({0,*(view for _,view in STEPS)})
    rgb = subprocess.check_output([exe,*map(str,views)],cwd=folder)
    n = 800*600*3
    require(len(rgb)==len(views)*n,"tamano RGB")
    hashes = {v:sha256(rgb[j*n:j*n+n]) for j,v in enumerate(views)}
    require(len(set(hashes.values()))==len(views) and set(range(9))<=set(views),"vistas distintas")
    coords = sorted({target for _,target,_,_ in plan()[0]})
    for start in range(0,len(coords),8):
        batch = coords[start:start+8]
        args = [f"{view},{x},{y}" for view,x,y in batch]
        raw = subprocess.check_output([exe,*args],cwd=folder)
        require(len(raw)==len(batch)*n,"RGB de raton")
        for j,point in enumerate(batch):
            hashes[point] = sha256(raw[j*n:(j+1)*n])
    return hashes


def verify(rows,image,l,hashes):
    variants = dict(live=image,**probes(image,l))
    require(rows.keys()==variants.keys(),"casos de escritorio")
    for name,data in variants.items():
        require(rows[name]["image_sha256"]==sha256(data),"ELF de control")
    require(rows["bad_pitch"]["debug"]=="KB!" and rows["reader_video"]["debug"]=="KPZ"
            and rows["reader_video"]["fault"]=="0xffffffff80020000","cierre de video")
    dma = rows["reader_dma"]
    require(dma["debug"]=="KPZ" and dma["invalidations"]==1
            and dma["dma_leaves"]==dma["handles"]==0,"baja DMA")
    row = rows["live"]
    views = [0]+[view for _,view in STEPS]
    count = 3+sum(1 if key=="unplug" or key[0] in "+-" else 2 for key,_ in STEPS)
    pointer = row["pointer"]
    actions,totals = plan()
    require(all(pointer[k]==v for k,v in totals.items()) and pointer["irq_delta"]>0,
            "balance de raton")
    require(len(pointer["screens"])==len(actions),"capturas de raton")
    for j,(_,point,_,_) in enumerate(actions):
        require(pointer["screens"][j]==hashes[point],f"RGB del raton en paso {j+1} {point}")
    count += totals["messages"]
    require(row["debug"]=="K" and row["events"]==row["sent"]==row["received"]==count
            and row["irq_count"]>0 and row["denied"]>=8 and row["expired"]==row["last_fault"]==0
            and not row["rejected_dma"] and not row["invalidations"] and row["idle"]["ticks"]>0
            and len(row["load"]["qmp_ms"])==len(STEPS),"balance USB")
    require(row["presentations"]==1+sum(a!=b for a,b in zip(views,views[1:]))+totals["updates"]>64
            and set(row["pictures"])==set(SHOTS.values()),"persistencia")
    require(len(row["screens"])==len(views),"faltan capturas")
    for j,(view,screen) in enumerate(zip(views,row["screens"])):
        require(screen==[view,hashes[view]],f"RGB de vista {view} en paso {j}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--show",action="store_true",help="Escritorio interactivo en QEMU")
    group.add_argument("--review",action="store_true")
    group.add_argument("--record",action="store_true")
    args = parser.parse_args()
    source_lines(ROOT)
    with tempfile.TemporaryDirectory(dir=ROOT/"build/host") as tmp:
        folder = Path(tmp)
        report,image,l = build(folder)
        if args.show:
            boot(folder/"live",image,None,interactive=True)
            return
        if args.review:
            recorded = json.loads(REPORT.read_bytes())
            require(all(recorded[k]==v for k,v in report.items()),"costes de escritorio")
            rows = recorded["cases"]
        else:
            rows = trials(folder,image,l)
        verify(rows,image,l,frames(folder))
        row = rows["live"]
        for name,digest in dict(row["pictures"],pointer=row["pointer"]["png"]).items():
            target = ROOT/"Reports"/("live-"+name+".png")
            source = target if args.review else folder/"live"/(name+".png")
            require(sha256(source.read_bytes())==digest,"captura "+name)
            if args.record:
                target.write_bytes(source.read_bytes())
        if args.record:
            report.update(cases=rows,nasm=run("nasm","-v"),rustc=run("rustc","-V"),
                          qemu=run(LLVM.parent.parent/"qemu/qemu-system-x86_64.exe","--version").splitlines()[0])
            REPORT.write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
        print("GREEN QEMU USB + escritorio",row["events"],"mensajes",row["presentations"],"cuadros")


if __name__=="__main__":
    main()
