"""Teclas USB Q35 hasta la seleccion de escritorio en Rust CPL3."""
import argparse
import json
import struct
import subprocess
import tempfile
import time
from pathlib import Path

from tools.core.resources import process_seconds
from tools.input.input_bench import boot, inspect, verify_trace
from tools.input.input_contract import assemble, analyze, dependencies, variants
from tools.services.abi_lock import enforce
from tools.services.driver_contract import admission
from tools.services.unified_contract import observe
from tools.platform.platform_contract import ROOT, PAGE, H, run, require, sha256

REPORT = ROOT/"Reports/workspaces.json"
# Tecla QMP, uso HID, pulsacion, pagina esperada (base cero).
STEPS = [
    ("kp_3",91,True,0), ("kp_3",91,False,0),
    ("meta_l",227,True,0), ("2",31,True,0), ("2",31,False,0),
    ("kp_2",90,True,1), ("kp_2",90,False,1),
    ("kp_2",90,True,1), ("kp_2",90,False,1),
    ("meta_r",231,True,1), ("meta_l",227,False,1),
    ("kp_3",91,True,2), ("kp_3",91,False,2),
    ("unplug",231,False,2),
    ("kp_1",89,True,2), ("kp_1",89,False,2),
    ("meta_r",231,True,2), ("kp_1",89,True,0),
    ("kp_1",89,False,0), ("meta_r",231,False,0),
]


def exercise(m, case, row, labels, proc):
    base = int(row["completion"]["address"],16)-PAGE-504

    def page(n):
        m.command("pmemsave",val=base+n*PAGE,size=PAGE,filename="view.bin")
        return (case/"view.bin").read_bytes()

    def wait(check, name):
        end = time.monotonic()+6
        while time.monotonic()<end:
            if check():
                return
            time.sleep(.008)
        raise ValueError("tiempo agotado "+name)

    def idle():
        regs = m.command("human-monitor-command", **{"command-line":"info registers"})
        return "HLT=1" in regs and f'RIP={H+labels["device_resume"]:016x}' in regs

    def ports(mask):
        wait(lambda: struct.unpack_from("<I",page(13),40)[0]==mask and idle(),"USB "+str(mask))

    n = row["reader_words"]
    trace = []
    elapsed = []
    start,cpu = time.perf_counter_ns(),process_seconds(proc)
    irqs = m.memory(H+labels["irq_count"])
    for key,code,down,_ in STEPS:
        began = time.perf_counter_ns()
        if key=="unplug":
            m.command("device_del",id="kbd")
            ports(2)
            m.command("device_add",driver="usb-kbd",id="kbd2",bus="input_xhci.0",port="1")
            ports(3)
        else:
            event = dict(type="key",data=dict(down=down,key=dict(type="qcode",data=key)))
            m.command("input-send-event", events=[event])
        n += 1
        wait(lambda: struct.unpack_from("<Q",page(23))[0]>=n and idle(),key)
        elapsed.append(round((time.perf_counter_ns()-began)/1e6,3))
        data = page(23)
        count = struct.unpack_from("<Q",data)[0]
        word = struct.unpack_from("<Q",data,256+8*((n-1)%128))[0]
        selected = struct.unpack_from("<Q",data,168)[0]
        require(count==n and word==0x10000 | (down<<8) | code,f"{key} {count} {word:x}")
        trace.append([key,word,selected & 0xffffffff,selected>>32])
    end = process_seconds(proc)
    row["navigation"] = dict(wall_seconds=round((time.perf_counter_ns()-start)/1e9,6),
        qemu_cpu_seconds=None if cpu is None or end is None else round(end-cpu,4),
        qmp_ms=elapsed, irq_delta=m.memory(H+labels["irq_count"])-irqs,
        sent=m.memory(H+labels["sent"]),received=m.memory(H+labels["received"]))
    wait(idle,"reposo final")
    require((case/"debug.log").read_bytes()==b"K","marca de salida")
    return trace


def trials(folder, image, labels):
    rows = {}
    for name,blob in (("workspaces",image),("reader_dma",variants(image,labels)["reader_dma"]),
                      ("shared_group",image)):
        def sample(m,c,p):
            row = inspect(m,c,p,name,labels)
            if name=="workspaces":
                row["keys"] = exercise(m,c,row,labels,p)
            observe(m,c,row,labels)
            return row
        row = boot(folder/name,blob,sample,True)
        verify_trace(folder/name,name,row)
        row["image_sha256"] = sha256(blob)
        rows[name] = row
        print(name,row["debug"],flush=True)
    return rows


def contract(pin, sites, base):
    # Heredar fuentes, limites e instrucciones del perfil. Solo varian
    # hashes de operandos comprobados, dependencias y cliente Rust.
    differences = {}
    for key,module in pin["modules"].items():
        prior = base["modules"][key]
        if module!=prior:
            require(module==dict(prior,sha256=module["sha256"]),"modulo distinto "+key)
            differences[key] = module["sha256"]
    require(set(differences)=={"schedule","find_usb","check_ivrs","bridge_route"}
            and set(pin["modules"])==set(base["modules"])
            and pin["clients"]["driver"]==base["clients"]["driver"]
            and all(pin[k]==base[k] for k in ("critical_bytes","bytes","data_bytes")),
            "deriva del perfil de entrada")
    return dict(base_sha256=base["image_sha256"],image_sha256=pin["image_sha256"],
                reader=pin["clients"]["reader"],module_hashes=differences,
                sites_sha256=sha256(sites),dependencies=json.loads(sites)["dependencies"],
                evidence="Reports/workspaces.json",negative=["reader_dma","shared_group"])


def build(folder):
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    spec = manifest["workspaces"]
    raw = (ROOT/spec["contract"]).read_bytes()
    require(spec["base"]=="unified" and sha256(raw)==spec["sha256"],"contrato de teclas")
    for part in ("first","repeat"):
        path = folder/part
        path.mkdir()
        image,clients,labels = assemble(path,True,True,workspaces=True)
        pin,sites = analyze(image,clients,labels,dependencies(path))
        require(contract(pin,sites,manifest["unified"])==json.loads(raw),"imagen de escritorios")
    admission(pin,folder/"first"/"driver.bin")
    lock = enforce(folder,image,labels)
    require(sha256((ROOT/"build/limine/limine-binary/BOOTX64.EFI").read_bytes())==
            manifest["bootloader"]["efi_sha256"],"cargador de escritorios")
    stats = dict(state="qemu",image_sha256=sha256(image),abi=lock,kernel_bytes=pin["bytes"],
                 critical_bytes=pin["critical_bytes"],data_bytes=pin["data_bytes"],
                 elf_bytes=len(image),reserved_bytes=30*PAGE,clients=pin["clients"],
                 state_page_free=2*PAGE-labels["state_end"],cpu_w=None,cpu_c=None)
    return stats,image,labels


def replay(folder, trace):
    lib = folder/"libdesktop.rlib"
    flags = ["rustc","--edition=2024","-Dwarnings","-Coverflow-checks=yes","-Copt-level=s"]
    run(*flags,"--crate-type=rlib","--crate-name","desktop","ring3/desktop/lib.rs","-o",lib)
    exe = folder/"replay.exe"
    run(*flags,"--extern","desktop="+str(lib),"tools/desktop/workspaces.rs","-o",exe)
    args = [str(word)+","+str(page+(changes<<32)) for _,word,page,changes in trace]
    raw = subprocess.check_output([exe,*args],cwd=folder)
    size = 800*600*3
    hashes = [sha256(raw[i:i+size]) for i in range(0,len(raw),size)]
    ref = json.loads((ROOT/"Reports/desktop-host.json").read_bytes())["rgb_sha256"]
    require(len(raw)==size*3 and hashes==[ref[2],ref[3],ref[0]],"cuadros de escritorio")
    return dict(state="host",rgb_sha256=hashes)


def verify(rows, image, labels):
    require(set(rows)=={"workspaces","reader_dma","shared_group"},"casos de navegacion")
    for name,row in rows.items():
        blob = variants(image,labels)["reader_dma"] if name=="reader_dma" else image
        require(row["image_sha256"]==sha256(blob),"ELF de prueba")
    negative = rows["reader_dma"]
    require(negative["debug"]=="KPZ" and negative["services"]==dict(active=0,clean=4)
            and negative["invalidations"]==1 and negative["dma_leaves"]==0
            and negative["handles"]==0,"retiro DMA de escritorios")
    group = rows["shared_group"]
    require(group["debug"]=="KP!" and not group["authorized"] and group["invalidations"]==0,
            "grupo compartido")
    live = rows["workspaces"]
    require(live["debug"]=="K" and live["irq_count"]>0 and live["idle"]["ticks"]>0
            and live["before"]==live["after"] and not live["rejected_dma"]
            and live["services"]==dict(active=2,handles=[0x20010,0x20011],
                                        deliveries=[2+len(STEPS),3],fault=0),"estado de servicios")
    timing = live["navigation"]
    require(timing["sent"]==timing["received"]==live["reader_words"]+len(STEPS)
            and timing["irq_delta"]>0 and len(timing["qmp_ms"])==len(STEPS)
            and min(timing["qmp_ms"])>0 and timing["wall_seconds"]>0,f"balance de entrada {timing}")
    page = count = 0
    expected = []
    for key,code,down,target in STEPS:
        count += int(target!=page)
        page = target
        expected.append([key,0x10000 | (down<<8) | code,page,count])
    require(live["keys"]==expected,"diario HID o cambio de pagina")
    return expected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--record",action="store_true")
    mode.add_argument("--review",action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir=ROOT/"build/host") as tmp:
        folder = Path(tmp)
        report,image,labels = build(folder)
        saved = json.loads(REPORT.read_bytes()) if args.review else None
        rows = saved["cases"] if args.review else trials(folder,image,labels)
        trace = verify(rows,image,labels)
        report.update(cases=rows,compositor=replay(folder,trace))
        if args.review:
            require(report==saved,"informe de escritorios")
        if args.record:
            REPORT.write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    print("GREEN QEMU",len(trace),"eventos USB, tres cambios en CPL3. Cuadros en host")


if __name__=="__main__":
    main()
