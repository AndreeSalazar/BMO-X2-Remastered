"""Sonda USB B. Preparar la memoria en privado y comprobar el rechazo en Q35."""
import argparse
import json
import shutil
import struct
import tempfile
import zipfile
from pathlib import Path

from tools.platform.dte_plan import DENIED, layout, verify
from tools.input.input_bench import boot
from tools.metal.metal_bench import observe
from tools.metal.metal_cases import variants
from tools.metal.metal_contract import CONFIG, EFI, analyze, assemble
from tools.platform.platform_contract import ROOT, LLVM, PAGE, require, run, sha256
from tools.core.resources import source_lines
from tools.metal.usb_b_controls import group, run_controls, verify_controls

REPORT = ROOT/"Reports/usb-b.json"
SCREEN = ROOT/"Reports/usb-b.png"


def evidence():
    metal = json.loads((ROOT/"Reports/metal-e8fa91a.json").read_bytes())
    fw = json.loads((ROOT/"Reports/ryzen-host.json").read_bytes())
    seen = metal["observed"]
    previous = json.loads((ROOT/"Reports/metal-probe.json").read_bytes())
    require(sha256((ROOT/"Reports"/metal["photo"]).read_bytes())==metal["photo_sha256"]
            and metal["files_checked_after_boot"]["entry.elf"]==previous["files"]["entry.elf"]
            and seen["stage"]==[9,1] and seen["members"]==[9,5] and seen["bme"]==[8,2]
            and seen["acs_gaps"]==seen["members"] and seen["rid"]==[768,11011]
            and seen["pin"]==[1,3] and seen["gsi_candidate"]==[32,39]
            and seen["irq_flags"]==["38","38"] and not metal["permissions"] and not metal["frozen"],
            "observacion de metal")
    efr = int("".join(seen["efr"][::-1]),16)
    require(efr==int(fw["firmware"]["efr"],16) and efr>>38&3==3 and
            not int(seen["control"][0],16)&1,"EFR o control")
    members = fw["branches"][1]["members"]
    plan = layout(fw["represented"],8)
    require(members==[65,11008,11009,11011,11012] and plan["pages"]==[7,23,1,1,1,1,1,1],
            "plan de la placa")
    offsets = [sum(plan["pages"][:x["segment"]])*PAGE+x["byte"]
               for x in plan["offsets"] if x["rid"] in members]
    return fw["represented"],plan,offsets


def probes(image,labels):
    controls = variants(image,labels)
    cases = {k:controls[k] for k in ("no_fb","no_ivrs","bad_pin","guard","wrong_efr")}
    # Los casos base usan el xHCI de la funcion 0. Solo los nombres usb_b*
    # solicitan la topologia multifuncion al banco.
    cases.update(usb_b=(image,"9"),usb_b_extra=(image,"7"),usb_b_missing=(image,"7"),
                 shared_group=(image,"7"))
    def data(label,pos,raw):
        start = PAGE+labels[label]+pos
        require(image[start:start+len(raw)]!=raw,"parche inerte")
        return image[:start]+raw+image[start+len(raw):]
    cases["usb_b_short_segment"] = (data("segment_pages",1,b"\x16\x02"),"7")
    cases["usb_b_oversize"] = (data("segment_pages",7,b"\x02"),"7")
    cases["usb_b_alias"] = (data("target_rids",6,b"\xff\xff"),"7")
    cases["usb_b_bad_index"] = controls["bad_index"]
    return cases


def capture(m,case,proc,elf,labels,status,plan,rids,offsets):
    row = observe(m,case,proc,elf,labels,status)
    if status=="F":
        return row
    ram = (case/"ram.bin").read_bytes()
    pool = ram[9*PAGE:45*PAGE]
    row["pool_sha256"] = sha256(pool)
    if case.name.startswith("usb_b"):
        row["functions"] = group(m)
    if status=="9":
        def read(fmt,key):
            return list(struct.unpack_from("<"+fmt,ram,labels[key]))
        base, = read("Q","image_pa")
        bases = read("8Q","segment_pa")
        require(base==m.memory(0xffffffff80000000+labels["image_pa"]) and
                base+5*PAGE==m.memory(0xffffffff80000000+labels["closed_root"]),"origen de la reserva")
        require(bases==[base+PAGE*(9+sum(plan["pages"][:i])) for i in range(8)]
                and read("5I","target_offsets")==offsets,"base o desplazamiento")
        buffers = [ram[a-base:a-base+p*PAGE] for a,p in zip(bases,plan["pages"])]
        verify(plan,buffers,rids)
        row.update(base=base,bases=bases,offsets=offsets,commands=read("9H","commands"),
                   acs=read("9I","acs_values"))
    return row


def validate(name,row,elf,status,plan,offsets):
    require(row["debug"]==status and row["sha256"]==sha256(elf) and not row["amdvi_writes"]
            and not row["translations"],"publicacion o traza "+name)
    if status=="F":
        return
    values = row["values"]
    require(len(values)==38 and values[:2]==[int(status),0],"fase")
    if name.startswith("usb_b"):
        missing = name=="usb_b_missing"
        want = [0,1,3]+([] if missing else [4])+([5] if name=="usb_b_extra" else [])
        require(row["functions"]==want,"funciones de control")
    if status=="9":
        require(values[8:12]==[5,5,259,0xa01] and values[30:]==[0x11b,0x11b,0,0x13,0x11b,0,36,4608]
                and values[20]==values[30].bit_count() and values[26]==0x10000
                and row["acs"]==[0]*8+[0x5f] and row["offsets"]==offsets and
                row["bases"]==[row["base"]+PAGE*(9+sum(plan["pages"][:i])) for i in range(8)]
                and sum(1<<n for n,c in enumerate(row["commands"]) if c&4)==values[30],"estado B")
    else:
        require(values[-2:]==[0,0],"exito parcial")
    # Dos casos alteran la cobertura sin cambiar el total. Llegan a la
    # comprobacion del RID despues de inicializar las entradas privadas.
    prepared = status=="9" or name in ("usb_b_short_segment","usb_b_alias")
    expected = DENIED*4608 if prepared else bytes(36*PAGE)
    require(row["pool_sha256"]==sha256(expected),"tablas residuales "+name)


def check_local_boot(folder, image, labels, plan, rids, offsets):
    # La consola de OVMF sustituye a la seleccion manual de BMO-X2_R.
    # El banco no monta el medio del usuario.
    case = folder/"usb_b"
    def sample(m,c,p):
        return capture(m,c,p,image,labels,"9",plan,rids,offsets)
    row = boot(case,image,sample,bridge=True,local=True)
    trace = (case/"trace").read_text()
    row.update(sha256=sha256(image),amdvi_writes=trace.count("amdvi_mmio_write"),
               translations=trace.count("amdvi_translation_result"))
    validate("usb_b",row,image,"9",plan,offsets)
    require(row["screen_sha256"]==sha256(SCREEN.read_bytes()),"panel distinto en la entrada local")
    target = case/"esp/EFI/BMO-X2"
    old = json.loads((ROOT/"Reports/metal-e8fa91a.json").read_bytes())["files_checked_after_boot"]
    files = {p.name:sha256(p.read_bytes()) for p in target.iterdir()}
    require(files==dict(old,**{"entry.elf":sha256(image)}),"cargador o configuracion local")
    record = dict(state="qemu",directory="EFI/BMO-X2",files=files,result=row)
    (folder/"local.json").write_text(json.dumps(record,indent=2)+"\n","ascii")
    print("GREEN QEMU BMO-X2_R fase 09",row["sha256"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--review",action="store_true")
    mode.add_argument("--record",action="store_true")
    mode.add_argument("--local",action="store_true",help="verificar la ruta EFI/BMO-X2 en QEMU")
    args = parser.parse_args()
    source_lines(ROOT)
    rids,plan,offsets = evidence()
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    folder = Path(tempfile.mkdtemp(prefix="usb-b-",dir=ROOT/"build/host"))
    print(folder,flush=True)
    image,labels,deps = assemble(folder/"first",True)
    require((image,labels,deps)==assemble(folder/"repeat",True),"reproduccion")
    pin,sites = analyze(image,labels,deps,True)
    require(pin==manifest["usb_b"] and sites.encode()==(ROOT/pin["sites"]).read_bytes(),"contrato")
    require(run("nasm","-v").startswith("NASM version 3.02 "),"NASM")
    # Cotejar tambien los modelos y clases fisicos, que Q35 no reproduce.
    host = json.loads((ROOT/"Reports/ryzen-host.json").read_bytes())
    devices = {d["address"]:d for d in host["rows"] if d["bus"]==43}
    require(set(devices)=={0,1,3,4},"funciones Ryzen")
    for index,device in devices.items():
        vendor,model = (int(part,16) for part in device["model"].split(":"))
        def slot(name):
            return struct.unpack_from("<I",image,PAGE+labels[name]+4*index)[0]
        require(slot("models")==vendor|(model<<16) and slot("classes")==int(device["class"],16),
                "modelo o clase de USB B")
    changes = [64+4,120+40,176+4,PAGE+labels["map_page"],PAGE+labels["gdtr"],
               PAGE+labels["target_rids"],PAGE+labels["segment_pages"],3*PAGE,3*PAGE+pin["modules"]["record_member"]["bytes"]]
    for pos in changes:
        altered = bytearray(image)
        altered[pos] ^= 1
        try:
            other,_ = analyze(bytes(altered),labels,deps,True)
        except ValueError:
            continue
        require(other!=pin,"mutacion omitida")
    files = {"EFI/BOOT/BOOTX64.EFI":sha256((ROOT/EFI).read_bytes()),
             "limine.conf":sha256((ROOT/CONFIG).read_bytes()),"entry.elf":sha256(image)}
    require(files["EFI/BOOT/BOOTX64.EFI"]==manifest["bootloader"]["efi_sha256"],"EFI")
    head = dict(state="qemu",machine="Q35 TCG 128 MiB, puerto y funciones 0,1,3,4",files=files,
                bytes=pin["bytes"],critical_bytes=pin["critical_bytes"],state_bytes=pin["state_bytes"],
                data_bytes=pin["data_bytes"],elf_bytes=len(image),dte_bytes=plan["bytes"],
                panel_pixels=512*552,permissions=[],mutations=len(changes),cpu_w=None,cpu_c=None)
    cases = probes(image,labels)
    require(all(m["negative"] in cases for m in pin["modules"].values()),"caso negativo ausente")
    if args.local:
        return check_local_boot(folder,image,labels,plan,rids,offsets)
    if args.review:
        report = json.loads(REPORT.read_bytes())
        require(all(report[k]==v for k,v in head.items()) and set(report["cases"])==set(cases)
                and sha256(SCREEN.read_bytes())==report["cases"]["usb_b"]["screen_sha256"],"informe")
    else:
        report = dict(**head,cases={},nasm=run("nasm","-v"),
                      qemu=run(LLVM.parent.parent/"qemu/qemu-system-x86_64.exe","--version").splitlines()[0])
    for name,(elf,status) in cases.items():
        if not args.review:
            case = folder/name
            def sample(m,c,p):
                return capture(m,c,p,elf,labels,status,plan,rids,offsets)
            row = boot(case,elf,sample,True)
            trace = (case/"trace").read_text()
            report["cases"][name] = dict(**row,sha256=sha256(elf),amdvi_writes=trace.count("amdvi_mmio_write"),
                                         translations=trace.count("amdvi_translation_result"))
            print(name,row["debug"],flush=True)
        validate(name,report["cases"][name],elf,status,plan,offsets)
    if not args.review:
        report["controls"] = run_controls(folder/"unified",manifest)
    verify_controls(report["controls"],json.loads((ROOT/"Reports/unified.json").read_bytes())["cases"])
    if not args.review:
        archive = folder/"BMO-X2_R-USB-B.zip"
        with zipfile.ZipFile(archive,"w",zipfile.ZIP_DEFLATED) as z:
            for name in files:
                z.write(folder/"usb_b/esp"/name,name)
        with zipfile.ZipFile(archive) as z:
            require({n:sha256(z.read(n)) for n in z.namelist()}==files,"ZIP")
        target = REPORT if args.record else folder/"report.json"
        if args.record:
            shutil.copyfile(folder/"usb_b/screen.png",SCREEN)
        target.write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    print("GREEN QEMU USB B",len(cases),"casos privados, 4 controles del perfil integrado")


if __name__=="__main__":
    main()
