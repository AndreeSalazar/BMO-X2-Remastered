"""Registra fotos de MASTER 5/10/11 y compara tres pares de arranques fisicos."""
import argparse
import hashlib
import json
import re
import statistics
import tempfile
from pathlib import Path

from tools.platform.platform_contract import ROOT, require

ORDER=("spin","rest","rest","spin","spin","rest")
LABEL={"spin":"PAUSE","rest":"REPOSO"}
WIDTHS=(5,10,11)
TITLE="CPUID AMD / TSC HEX"
FOOTER="FIN / SIN USB AUDIO DMA"
PAYLOAD="EFI/BMO-X2/entry.elf"
ROUNDS=324
CONTROL_ROWS={"BSP / ALTA":(0,0xfff),"CPU / FUENTE":(0xa20f12,0),
              "SMT / MUESTR":(1,108),"BLOQ / SUMA":(110,396478720)}
REST_ROWS=("NATIVO / NAP","RACE / VACIO","PAUSE / MOD")
LOADER="EFI/BOOT/BOOTX64.EFI"
KNOWN={LOADER,"limine.conf",PAYLOAD}
MENU_CONFIG=ROOT/"kernel/boot/ryzen_timing_menu.conf"
MENU_ENTRIES={"spin":"EFI/BMO-TEST/pause.elf","rest":"EFI/BMO-TEST/reposo.elf"}
MENU_LEGENDS={"spin":"RESERVA ACTIVA / SIN IRQ","rest":"REPOSO ACOTADO / SIN IRQ"}
# Configuraciones que Limine puede leer antes que /limine.conf en el volumen EFI.
SHADOW_CONFIGS=("EFI/BOOT/limine.conf","boot/limine/limine.conf",
                "boot/limine.conf","limine/limine.conf","EFI/limine/limine.conf")
ROOT_SESSION=ROOT/"build/host"


def read_json(path):
    return json.loads(path.read_bytes())


def references():
    a=read_json(ROOT/"Reports/amd-master-timing.json")
    b=read_json(ROOT/"Reports/amd-master-rest.json")
    require(a["state"]==b["state"]=="qemu" and
            a["rounds"]==b["rounds"]==ROUNDS and a["samples_per_mode"]==b["samples_per_mode"]==108
            and b["spin_baseline_sha256"]==a["elf_sha256"],"referencias de sondas distintas")
    records={"spin":a["media"],"rest":b["package"]}
    require(all(set(entry)==KNOWN and entry[PAYLOAD]==row["elf_sha256"]
                for entry,row in zip(records.values(),(a,b))),"archivos no corresponden al contrato")
    require(len({a["elf_sha256"],b["elf_sha256"],b["model_sha256"]})==3,
            "ELF del modelo no es prueba fisica")
    return records


def menu_reference(refs):
    require(refs["spin"][LOADER]==refs["rest"][LOADER],"cargadores de prueba distintos")
    out={LOADER:refs["spin"][LOADER],"limine.conf":hashlib.sha256(MENU_CONFIG.read_bytes()).hexdigest()}
    out.update({path:refs[mode][PAYLOAD] for mode,path in MENU_ENTRIES.items()})
    return out


def checked_media(root,refs):
    root=root.resolve()
    actual={}
    require(not any((root/p).exists() for p in SHADOW_CONFIGS),
            "otro limine.conf tiene prioridad; usar un medio limpio")
    require(not (root/"startup.nsh").exists(),"el medio contiene un arranque alternativo startup.nsh")
    if (root/"EFI/BMO-TEST").exists():
        expected={"menu":menu_reference(refs)}
        require(not (root/PAYLOAD).exists(),"medio mezclado con el ELF de la sonda individual")
    else:
        expected=refs
    for rel in sorted(next(iter(expected.values()))):
        p=(root/rel).resolve()
        require(p.is_relative_to(root) and p.is_file(),"falta archivo de prueba: "+rel)
        require(0<p.stat().st_size<=4*1024**2,"tamano de medio incompatible: "+rel)
        actual[rel]=hashlib.sha256(p.read_bytes()).hexdigest()
    for mode,files in expected.items():
        if actual==files:
            return mode,actual
    raise ValueError("el medio no coincide con PAUSE ni REPOSO aprobados; no usar el modelo QEMU")


def hex_pair(text):
    words=text.upper().split()
    require(len(words)==2 and all(re.fullmatch(r"[0-9A-F]{1,8}",w) for w in words),
            "escribe dos valores hexadecimales (ejemplo: 00000001 0000006C)")
    return tuple(int(w,16) for w in words)


def rows_for(mode):
    return ("BSP / ALTA","CPU / FUENTE","SMT / MUESTR",
            *(f"{w} P50 / P99" for w in WIDTHS),*(f"ESP {w} 50/99" for w in WIDTHS),
            "BLOQ / SUMA",*(REST_ROWS if mode=="rest" else ()))


def normalized(text):
    return " ".join(text.upper().split())


def validate_panel(mode,panel):
    require(type(panel) is dict and set(panel) in ({"title","footer","rows"},
                {"title","footer","rows","legend"}),"formato de transcripcion")
    if "legend" in panel:
        require(normalized(panel["legend"])==MENU_LEGENDS[mode],"la foto muestra la otra variante")
    title=normalized(panel["title"])
    footer=normalized(panel["footer"])
    require(title==TITLE,"no es la pantalla AMD nativa; no admitir QEMU / MODELO")
    require(footer==FOOTER,"falta el FIN de la sonda")
    rows=panel["rows"]
    require(type(rows) is dict and set(rows)==set(rows_for(mode)),"faltan filas para "+LABEL[mode])
    for pair in rows.values():
        require(type(pair) is list and len(pair)==2 and all(type(v) is int and 0<=v<=0xffffffff for v in pair),
                "valor fuera de la palabra del panel")
    for name,expected in CONTROL_ROWS.items():
        require(tuple(rows[name])==expected,"no coincide "+name+" (BSP, fuente o carga distinta)")
    for w in WIDTHS:
        a,b=rows[f"{w} P50 / P99"]
        c,d=rows[f"ESP {w} 50/99"]
        require(0<c<=d and 0<a<=b and c<=a and d<=b,"percentiles incoherentes en "+str(w))
    if mode=="rest":
        native,entered=rows["NATIVO / NAP"]
        race,empty=rows["RACE / VACIO"]
        fallback,model=rows["PAUSE / MOD"]
        require(native==0xffe and entered>0 and empty<=entered and race<=6*108+108 and
                fallback==model==0,
                "no acredita reposo nativo comparable: mascara FFE, NAP>0 y sin PAUSE/MOD")
    return rows


def photo_bytes(path):
    require(path.is_file() and 0<path.stat().st_size<=20*1024**2,"falta la foto o excede 20 MiB")
    raw=path.read_bytes()
    if len(raw)>32 and raw.startswith(b"\x89PNG\r\n\x1a\n") and raw[12:16]==b"IHDR":
        suffix="png"
    elif len(raw)>32 and raw.startswith(b"\xff\xd8\xff") and raw.endswith(b"\xff\xd9"):
        suffix="jpg"
    else:
        raise ValueError("adjunta la foto en PNG o JPG")
    return raw,suffix,hashlib.sha256(raw).hexdigest()


def session_root(path):
    resolved=path.resolve()
    require(resolved.is_relative_to(ROOT_SESSION.resolve()) and resolved!=ROOT_SESSION.resolve()
            and resolved.is_dir(),"usa una carpeta creada por master_compare init")
    return resolved


def read_session(path,refs):
    card=read_json(path/"runs.json")
    require(type(card) is dict and card.get("schema")==1 and card.get("source")=="operator_transcribed_metal"
            and card.get("order")==list(ORDER) and card.get("references")==refs
            and type(card.get("setup")) is str and bool(card["setup"].strip()),
            "no es una sesion de fotos y medios fisicos verificados")
    runs=card.get("runs")
    require(type(runs) is list and len(runs)<=len(ORDER),"registro de arranques incompatible")
    seen=set()
    panels=set()
    for i,run in enumerate(runs,1):
        mode=ORDER[i-1]
        menu=PAYLOAD not in run["media"]
        require(run["run"]==i and run["mode"]==mode and run["cold_boot"] is True and
                run["media"]==(menu_reference(refs) if menu else refs[mode]) and
                (not menu or "legend" in run["panel"]),"medio, leyenda, orden o arranque frio no confirmado")
        values=validate_panel(mode,run["panel"])
        key=json.dumps(values,sort_keys=True)
        require(key not in panels,"dos lecturas identicas; revisar antes de contarlas como independientes")
        panels.add(key)
        name=run["photo"]
        require(name in (f"boot-{i:02}.png",f"boot-{i:02}.jpg"),"nombre de evidencia invalido")
        shot=(path/name).resolve()
        require(shot.parent==path,"foto fuera de la sesion")
        _,_,digest=photo_bytes(shot)
        require(digest==run["photo_sha256"] and digest not in seen,"foto duplicada o modificada")
        seen.add(digest)
    return card


def sample_stats(values):
    return dict(median=statistics.median(values),min=min(values),max=max(values),per_boot=values)


def compare(card):
    runs=card["runs"]
    require(len(runs)==len(ORDER),"faltan arranques: se requieren 3 por variante")
    output={}
    for w in WIDTHS:
        total=f"{w} P50 / P99"
        collect=f"ESP {w} 50/99"
        modes={}
        for mode in LABEL:
            rows=[r["panel"]["rows"] for r in runs if r["mode"]==mode]
            modes[mode]=dict(p50=sample_stats([r[total][0] for r in rows]),
                             p99=sample_stats([r[total][1] for r in rows]),
                             collect_p99=sample_stats([r[collect][1] for r in rows]))
        spin,rest=modes["spin"]["p99"],modes["rest"]["p99"]
        pairs=[]
        for i in range(0,len(ORDER),2):
            pair={row["mode"]:row["panel"]["rows"][total][1] for row in runs[i:i+2]}
            pairs.append(round(100*(pair["rest"]-pair["spin"])/pair["spin"],2))
        verdict=("reposo_menor" if rest["max"]<spin["min"] and all(x<0 for x in pairs)
                 else "pause_menor" if spin["max"]<rest["min"] and all(x>0 for x in pairs)
                 else "sin_separacion")
        output[str(w)]=dict(**modes,delta_p99_percent=round(100*(rest["median"]-spin["median"])/spin["median"],2),
                            paired_delta_percent=pairs,verdict=verdict)
    return dict(schema=1,source="operator_transcribed_metal",physical_origin_attested_not_proven=True,
                workload="synthetic_110x256",unit="BSP_TSC_ticks",
                comparison="median_of_per_boot_percentiles_not_pooled",
                setup=card["setup"],evidence=[dict(run=r["run"],mode=r["mode"],
                photo=r["photo"],photo_sha256=r["photo_sha256"],elf_sha256=r["media"].get(
                    PAYLOAD,r["media"].get(MENU_ENTRIES[r["mode"]])))
                for r in runs],workers=output)


def save(path,data):
    temporary=path.with_suffix(".tmp")
    with temporary.open("x",encoding="ascii",newline="\n") as f:
        json.dump(data,f,indent=2)
        f.write("\n")
    temporary.replace(path)


def read_panel(mode,menu=False):
    title=input("Titulo debajo de MASTER RYZEN: ")
    require(normalized(title)==TITLE,"no copiar una pantalla de QEMU o del modelo")
    footer=input("Ultima linea (FIN ...): ")
    require(normalized(footer)==FOOTER,"falta FIN")
    legend=normalized(input("Linea RESERVA o REPOSO: ")) if menu else None
    if menu:
        require(legend==MENU_LEGENDS[mode],"la foto muestra la otra variante")
    rows={}
    for name in rows_for(mode):
        rows[name]=list(hex_pair(input(name+" (dos HEX): ")))
        if name in CONTROL_ROWS:
            require(tuple(rows[name])==CONTROL_ROWS[name],"no coincide "+name)
    result=dict(title=normalized(title),footer=normalized(footer),rows=rows)
    if menu:
        result["legend"]=legend
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    op=p.add_subparsers(dest="command",required=True)
    init=op.add_parser("init",help="Crear plan de seis arranques bajo build/host")
    init.add_argument("--setup",required=True,help="Identificador comun de placa, BIOS y configuracion")
    media=op.add_parser("media",help="Verificar los tres archivos del medio sin escribir")
    media.add_argument("directory",type=Path)
    add=op.add_parser("add",help="Cotejar medio y transcribir una foto de un arranque")
    add.add_argument("session",type=Path)
    add.add_argument("--media",required=True,type=Path)
    add.add_argument("--photo",required=True,type=Path)
    report=op.add_parser("compare",help="Comparar 3 arranques por variante")
    report.add_argument("session",type=Path)
    args=p.parse_args()
    try:
        refs=references()
        if args.command=="init":
            require(bool(args.setup.strip()),"describe el equipo y configuracion igual para los seis arranques")
            ROOT_SESSION.mkdir(parents=True,exist_ok=True)
            path=Path(tempfile.mkdtemp(prefix="master-compare-",dir=ROOT_SESSION)).resolve()
            save(path/"runs.json",dict(schema=1,source="operator_transcribed_metal",
                order=list(ORDER),references=refs,setup=args.setup.strip(),runs=[]))
            print(path.relative_to(ROOT))
            print("Orden:",", ".join(map(LABEL.get,ORDER)))
        elif args.command=="media":
            mode,files=checked_media(args.directory,refs)
            if mode=="menu":
                print("MENU PAUSE / REPOSO; solo lectura")
                for name,entry in MENU_ENTRIES.items():
                    print(LABEL[name],files[entry])
            else:
                print(LABEL[mode],files[PAYLOAD],"; solo lectura")
        else:
            path=session_root(args.session)
            card=read_session(path,refs)
            if args.command=="add":
                i=len(card["runs"])+1
                require(i<=len(ORDER),"la sesion ya tiene seis arranques")
                detected,files=checked_media(args.media,refs)
                mode=ORDER[i-1]
                require(detected in ("menu",mode),"medio fuera de orden: toca "+LABEL[mode])
                if detected=="menu":
                    print("Para este arranque debe verse "+MENU_LEGENDS[mode])
                raw,suffix,digest=photo_bytes(args.photo)
                require(digest not in {r["photo_sha256"] for r in card["runs"]},"foto ya usada en la sesion")
                require(normalized(input(f"Confirma arranque {i} en frio de BMO con ese medio, misma configuracion (SI/NO): "))=="SI",
                        "arranque frio sin confirmar")
                panel=read_panel(mode,detected=="menu")
                values=validate_panel(mode,panel)
                require(all(values!=r["panel"]["rows"] for r in card["runs"]),"lectura repetida")
                name=f"boot-{i:02}.{suffix}"
                with (path/name).open("xb") as f:
                    f.write(raw)
                card["runs"].append(dict(run=i,mode=mode,cold_boot=True,media=files,
                                         photo=name,photo_sha256=digest,panel=panel))
                try:
                    save(path/"runs.json",card)
                except OSError:
                    (path/name).unlink(missing_ok=True)
                    raise
                print(f"Guardado {i}/{len(ORDER)}.",
                      "Siguiente: "+LABEL[ORDER[i]] if i<len(ORDER) else "Ya puedes ejecutar compare.")
            else:
                summary=compare(card)
                output=path/"comparison.json"
                save(output,summary)
                print("HILOS     P99 PAUSE     P99 REPOSO     DELTA     LECTURA")
                for w,r in summary["workers"].items():
                    print(f"{w:>5} {r['spin']['p99']['median']:>13} {r['rest']['p99']['median']:>14} "
                          f"{r['delta_p99_percent']:+8.2f}%     {r['verdict']}")
                print("Ticks TSC; mediana de p99 por arranque. No prueba de FPS, audio ni energia.")
                print(output.relative_to(ROOT))
    except (ValueError,TypeError,AttributeError,EOFError,KeyError,IndexError,OSError) as e:
        p.error(str(e))


if __name__=="__main__":
    main()
