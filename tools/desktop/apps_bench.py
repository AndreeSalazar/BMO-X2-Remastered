"""Compositor Q35 y nueve instancias aisladas por turno en CPL3."""
import argparse
import json
import tempfile
from pathlib import Path

from tools.core.resources import source_lines
from tools.desktop.apps_contract import probes
from tools.desktop.apps_qemu import trials, canvas, recovery_demo, exercise
from tools.desktop.live_bench import build
from tools.desktop.refresh import compare, swap_test, unchanged_kernel
from tools.input.input_bench import boot
from tools.input.input_contract import analyze, assemble, dependencies
from tools.platform.platform_contract import LLVM, ROOT, PAGE, run, require, sha256

REPORT = ROOT/"Reports/apps.json"


def verify(rows,image,l):
    controls = dict(apps=image,regions=image,**probes(image,l))
    require(controls.keys()==rows.keys(),"cantidad de casos")
    for name,blob in controls.items():
        row = rows[name]
        require(row["image_sha256"]==sha256(blob),"control distinto")
        if name=="half_frame":
            require(row["debug"]=="KLQRZ" and row["tag"]==0x180000000 and not row["lines"]
                    and row["top_sha256"]==rows["apps"]["top_sha256"],"cuadro incompleto confirmado")
            continue
        if name=="bad_pitch":
            require(row["debug"]=="KB!","pitch")
            continue
        if name=="reader_video":
            require(row["debug"]=="KPZ" and row["fault"]=="0xffffffff8002b000","video")
            continue
        require(not row["rejected_dma"] and not row["invalidations"] and
                row["completion"]["observed"]==32,"DMA fuera de contrato")
        if name in ("worker_map","manager_map"):
            worker = name=="worker_map"
            require(row["debug"]=="K" and row["leaves"]==4 and row["writable"]==worker
                    and row["stack_frame"]==(23 if worker else 20),"mapa de servicio")
            continue
        require(row["idle_ticks"]>0 and row["expired"]==0 and row["irq_count"]>0
                and row["sent"]==row["received"]==row["events"],"entrada USB")
        if name=="regions":
            require(row["debug"]=="K" and not row["last_fault"] and row["changed_rows"]==60
                    and row["screens"]==[sha256(canvas(2,True,21)[1])]
                    and row["presentations"]==6 and row["events"]==15,"barra o cierre sin cambios")
        elif name!="apps":
            fault = name=="worker_dma"
            require(row["error"]==(-5 if name=="worker_spin" else -6)
                    and row["last_fault"]==(0x405000 if fault else 0)
                    and row["debug"]==("KP" if fault else "K") and row["events"]==11,
                    "fallo sin recuperar")
    row = rows["apps"]
    require(row["debug"]=="K" and not row["last_fault"] and row["events"]==164 and
            row["presentations"]==62 and row["denied"]==116,"balance")
    require(row["handles"]==list(range(0x10010,0x10019))
            and row["renewed"]==list(range(0x20010,0x20019)),"generaciones")
    edited = [sha256(canvas(1+j%2,True)[1]) for j in range(9)]
    expected = edited.copy()
    for j in reversed(range(9)):
        expected.extend([edited[j],sha256(canvas(2-j%2,False)[1])])
    require(row["screens"]==expected and set(row["pictures"])=={"pixel","bars"},"capturas")


def build_recovery_demo(folder,image,original_labels):
    baseline = json.loads((ROOT/"Reports/apps-baseline.json").read_bytes())
    unchanged_kernel(image,baseline)
    cases = []
    for name in ("demo-first","demo-repeat"):
        stage = folder/name
        stage.mkdir()
        candidate,clients,labels = assemble(stage,apps=True,apps_recovery=True)
        pin,_ = analyze(candidate,clients,labels,dependencies(stage))
        require(pin["critical_bytes"]==PAGE and pin["bytes"]==8176 and pin["data_bytes"]==57344,
                "presupuesto Ring 0 de la demo")
        require(labels["reader_limit"]==original_labels["reader_limit"],"posicion del lector distinta")
        unchanged_kernel(candidate,baseline)
        cases.append((candidate,labels))
    require(cases[0]==cases[1],"demo no reproducible")
    return cases[0]


def build_night(folder,graphite_atlas=None):
    base=json.loads((ROOT/"Reports/apps-baseline.json").read_bytes())
    seq=[]
    for name in ("first","repeat"):
        stage=folder/name
        stage.mkdir()
        image,clients,labels=assemble(stage,apps=True,night=True,graphite_atlas=graphite_atlas)
        pin,sites=analyze(image,clients,labels,dependencies(stage))
        unchanged_kernel(image,base)
        seq.append((image,labels,pin,json.loads(sites)["user"]["stack_bytes"]))
    require(seq[0][:2]==seq[1][:2],"dos enlaces distintos")
    return seq[0]


def session_demo(folder,show=False,fetch=False,primary=False,breeze=False):
    from tools.desktop.graphite_font import prepare
    atlas,font_sha=prepare(folder,fetch,labels=("BMO","Texto","Barras","Cerrar"))
    base=json.loads((ROOT/"Reports/apps-baseline.json").read_bytes())
    cursor=None
    rows=None
    if breeze:
        from tools.desktop.breeze_assets import cache,cursor_rows
        resources=cache()
        rows=cursor_rows(resources/"BreezeX-Dark.tar.xz")
        cursor=folder/"workspace-cursor.rs"
        require(all((r&255)==0 and r>>8<65536 for r in rows),"recorte del origen BreezeX")
        # Las columnas 0..3 son transparentes; x=4 es el punto de clic.
        cursor.write_text(repr([r>>8 for r in rows]),"ascii")
        (folder/"GPL-BreezeX.txt").write_bytes((resources/"LICENSE").read_bytes())
    candidates=[]
    for name in ("first","repeat"):
        stage=folder/name
        stage.mkdir()
        image,clients,labels=assemble(stage,apps=True,desktop_session=atlas,session_cursor=cursor)
        pin,sites=analyze(image,clients,labels,dependencies(stage))
        unchanged_kernel(image,base)
        candidates.append((image,labels,pin,json.loads(sites)["user"]["stack_bytes"]))
    require(candidates[0][:2]==candidates[1][:2],"enlace de sesion distinto")
    image,l,pin,stack=candidates[0]
    if show:
        title="Arranque_Principal / Q35" if primary else "Texto y Barras"
        boot(folder/"live",image,None,interactive=True,interactive_title="BMO-X2_R / "+title,main_config=primary)
        return
    stats=boot(folder/"session",image,lambda m,c,p:exercise(m,c,p,l,"session",rows),
               main_config=primary)
    if primary:
        installed=(folder/"session/esp/limine.conf").read_bytes()
        require(installed==(ROOT/"kernel/boot/arranque_principal.conf").read_bytes() and
                [row for row in installed.splitlines() if row.startswith(b"/")]==[b"/Arranque_Principal"],
                "el menu debe contener solo Arranque_Principal")
    require(stats["events"]==stats["sent"]==stats["received"] and not stats["last_fault"]
            and stats["debug"]=="K" and stats["idle_ticks"]>0,"continuidad de la sesion")
    report=dict(state="qemu",same_boot=True,entry="Arranque_Principal" if primary else None,
                cursor="BreezeX Dark local" if breeze else "Menta",clients=pin["clients"], stack_bytes=stack,font_atlas_sha256=font_sha,**stats)
    (folder/"report.json").write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    print("GREEN Q35: Texto y Barras aislados en una sola sesion.")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    for name in ("show","review","record"):
        group.add_argument("--"+name,action="store_true")
    group.add_argument("--recovery-demo",action="store_true",
                       help="una app vence su plazo y la vecina conserva su superficie")
    parser.add_argument("--night",action="store_true",help="Estilo Noche opcional en el escritorio de apps")
    parser.add_argument("--graphite",action="store_true",help="Grafito con IBM Plex Sans")
    parser.add_argument("--fetch-fonts",action="store_true",help="Descargar IBM Plex y su licencia")
    parser.add_argument("--workspace",action="store_true",help="Texto y Barras en el mismo arranque")
    parser.add_argument("--primary",action="store_true",help="Arranque_Principal en una ESP virtual Q35")
    parser.add_argument("--breeze",action="store_true",help="Puntero BreezeX Dark privado para la sesion")
    args = parser.parse_args()
    if args.breeze and not (args.workspace or args.primary):
        parser.error("--breeze requiere --workspace o --primary")
    if args.workspace or args.primary:
        if any((args.night,args.graphite,args.review,args.record,args.recovery_demo)) or (args.workspace and args.primary):
            parser.error("--workspace solo se combina con --show y --fetch-fonts")
        folder=Path(tempfile.mkdtemp(prefix="desktop-session-",dir=ROOT/"build/host"))
        print(folder,flush=True)
        session_demo(folder,args.show,args.fetch_fonts,args.primary,args.breeze)
        return
    if (args.night and args.graphite) or (args.fetch_fonts and not args.graphite):
        parser.error("elige un estilo; --fetch-fonts requiere --graphite")
    if args.night or args.graphite:
        if args.review or args.record or args.recovery_demo:
            parser.error("el estilo opcional no se combina con review, record o recovery-demo")
        theme="graphite" if args.graphite else "night"
        title="Grafito" if args.graphite else "Noche"
        folder=Path(tempfile.mkdtemp(prefix="desktop-"+theme+"-",dir=ROOT/"build/host"))
        print(folder,flush=True)
        atlas=None
        font_sha=None
        if args.graphite:
            from tools.desktop.graphite_font import prepare
            atlas,font_sha=prepare(folder,args.fetch_fonts)
        image,l,pin,stack=build_night(folder,atlas)
        if args.show:
            boot(folder/"live",image,None,interactive=True,interactive_title="BMO-X2_R / Escritorio "+title)
            return
        stats=boot(folder/theme,image,lambda m,c,p:exercise(m,c,p,l,theme))
        require(stats["events"]==stats["sent"]==stats["received"] and not stats["last_fault"]
                and stats["debug"]=="K" and stats["idle_ticks"]>0,"continuidad del escritorio Noche")
        report=dict(state="qemu",style=title,clients=pin["clients"],stack_bytes=stack,font_atlas_sha256=font_sha,**stats)
        (folder/"report.json").write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
        print("GREEN Q35",title,": foco, hover, controles y espacios conservan su estado.")
        return
    source_lines(ROOT)
    if args.recovery_demo:
        folder = Path(tempfile.mkdtemp(prefix="ring3-recovery-",dir=ROOT/"build/host"))
        _,image,original_labels = build(folder,apps=True)
        fixture,l = build_recovery_demo(folder,image,original_labels)
        demo = recovery_demo(folder,image,fixture,l)
        out = folder/"report.json"
        out.write_text(json.dumps(demo,indent=2)+"\n","ascii",newline="\n")
        print("GREEN QEMU: Pixel conserva su estado, Barras reabre y responde.")
        print(out)
        return
    with tempfile.TemporaryDirectory(dir=ROOT/"build/host") as tmp:
        folder = Path(tmp)
        report,image,l = build(folder,apps=True)
        report.update(pool_bytes=18*PAGE,application_slots=9,tile_bytes=PAGE,
                      rx_pages_shared=2,stack_margin=824-report["stack_bytes"])
        if args.show:
            boot(folder/"live",image,None,interactive=True)
            return
        report["swap"] = swap_test(folder)
        if args.review:
            recorded = json.loads(REPORT.read_bytes())
            require(all(recorded[k]==v for k,v in report.items()),"costes de aplicaciones")
            rows = recorded["cases"]
        else:
            rows = trials(folder,image,l)
        verify(rows,image,l)
        report["damage"] = compare(rows["apps"],image)
        if args.review:
            require(report["damage"]==recorded["damage"],"medicion de regiones")
        for name,digest in rows["apps"]["pictures"].items():
            target = ROOT/"Reports"/("apps-"+name+".png")
            source = target if args.review else folder/"apps"/(name+".png")
            data = source.read_bytes()
            require(sha256(data)==digest,"captura "+name)
            if args.record:
                target.write_bytes(data)
        if args.record:
            report.update(cases=rows,nasm=run("nasm","-v"),rustc=run("rustc","-V"),
                          qemu=run(LLVM.parent.parent/"qemu/qemu-system-x86_64.exe","--version").splitlines()[0])
            REPORT.write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
        print("GREEN QEMU 9 superficies, 66 estados RGB, 16560 filas. Intercambio local en host.")


if __name__=="__main__":
    main()
