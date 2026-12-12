"""Prueba ACPI y temporizador del APIC local. Nunca actualiza volumenes fisicos."""
import argparse
import json
import re
import shutil
import struct
import tempfile
from pathlib import Path

from platform_contract import H, PAGE, LLVM, ROOT, analyze, compile_one, variants, require, run, sha256
from resources import source_lines
from wake import boot, digest

CASES = {"native": ("KARTP", 6), "dual": ("KARTP", 6), "no_rsdp": ("K!", 1), "bad_copy": ("K!", 1),
         "wrong_token": ("KAX", 4), "timeout": ("KARC", 4)}


def paging(monitor, folder, root):
    base = root-5*PAGE
    require(0 < base < 2**32 and not base % PAGE, "CR3 inesperado")
    nx = 1 << 63
    leaves = {0: base+1}
    for va, pa in ((1,1),(3,3),(5,2),(7,4),(8,8),(11,11),(15,15)):
        leaves[va] = (base + pa*PAGE) | nx | (1 if va==15 else 3)
    leaves.update({16+n: (0x8000c000+n*PAGE) | nx | 0x1b for n in range(19)})
    tables = [{511:root+PAGE+3,0:base+9*PAGE+7},{510:root+2*PAGE+3},{0:root+3*PAGE+3},
              leaves,{0:base+10*PAGE+7},{2:base+11*PAGE+7},
              {0:base+12*PAGE+5,2:(base+13*PAGE+7)|nx}]
    for n, expected in enumerate(tables):
        name = f"table-{n}.bin"
        monitor.command("pmemsave",val=root+n*PAGE,size=PAGE,filename=name)
        for i,pte in enumerate(struct.unpack("<512Q",(folder/name).read_bytes())):
            if i in expected:
                pte &= ~(0x60 if n in (3,6) else 0x20)
            require(pte==expected.get(i,0), f"tabla {n} entrada {i} inesperada {pte:#x}")
    monitor.command("pmemsave",val=base+14*PAGE,size=PAGE,filename="copy.bin")
    raw = (folder/"copy.bin").read_bytes()
    length = int.from_bytes(raw[4:8],"little")
    require(44<=length<=PAGE and raw[:4]==b"APIC" and sum(raw[:length])%256==0
            and not any(raw[length:]), "copia MADT o cola incorrecta")
    return dict(entries_checked=3584, snapshot_present=False, lapic_present=False,
                madt_bytes=length, madt_sha256=sha256(raw[:length]))


def observe(name, labels, monitor, folder, regs, debug, elapsed):
    def reg(key):
        return int(re.search(rf"\b{key}=([0-9a-fA-F]+)",regs)[1],16)

    def field(key, width="g"):
        return monitor.memory(H+labels[key],width)

    expected,count = CASES[name]
    require(debug.decode()==expected and reg("CPL")==0 and not reg("RFL") & 512 and "HLT=1" in regs
            and reg("RIP")==H+labels["stop.halt"]+1, f"parada incorrecta {name} {debug!r} {regs[:465]}")
    header,dims,maxval,raw = (folder/"screen.ppm").read_bytes().split(b"\n",3)
    require((header,dims,maxval)==(b"P6",b"800 600",b"255") and len(raw)==1440000,"pantalla")
    blocks = []
    for n in range(6):
        color = bytes.fromhex("60ed94" if n else "24e8ce")
        hits = 0
        for y in range(16,40):
            start = 3*(800*y+16+64*n)
            hits += sum(raw[i:i+3] == color for i in range(start,start+144,3))
        blocks.append(hits)
    require(blocks==[1152]*count + [0]*(6-count), f"{name} marcas {blocks}")
    ticks = field("ticks")
    require(ticks==int(count==6) and field("armed","w")==0 and field("delivered","w")==ticks,
            "IRQ repetida o estado incompleto")
    result = dict(debug=expected, blocks=count, ticks=ticks, hlt=True, interrupts=False,
                  screenshot_sha256=digest(folder/"screen.png"), qemu_until_halt_ms=round(elapsed/1e6,2))
    if count==1:
        require(reg("R12")==reg("CR3") and field("snapshot_grant")==0x10004,"publicacion prematura")
        return result
    result.update(paging(monitor,folder,reg("CR3")))
    require(field("madt_size")==result["madt_bytes"] and field("lapic_pa")==0xfee00000,"MADT distinta")
    witness = monitor.memory(0x402000)
    cpus = 2 if name=="dual" else 1
    require(witness == (2 << 16 | 1 << 8 | cpus), f"inventario Rust {witness:#x}")
    result.update(enabled=witness&255, ioapics=witness>>8&255, irq0_gsi=witness>>16)
    require(monitor.memory(H+labels["snapshot_grant"]+8)==0 and
            monitor.memory(H+labels["timer_grant"]+8)==(0x10501 if name=="wrong_token" else 0),
            "derechos finales")
    if name in ("native","dual","timeout"):
        lapic = monitor.command("human-monitor-command",**{"command-line":"info lapic"})
        require("initial_count = 0 current_count = 0" in lapic and "masked" in
                next(line for line in lapic.splitlines() if line.startswith("LVTT")), "reloj activo")
        result["timer_stopped"] = True
    if count==6:
        frame = H+4*PAGE-1024-40
        ip = monitor.memory(frame)
        require(H+labels["arm_local.poll"] <= ip <= H+labels["arm_local.end"] and
                monitor.memory(frame+8)==8 and monitor.memory(frame+24)==H+4*PAGE-64, "marco IRQ")
        rsp = reg("RSP")
        require(rsp==H+6*PAGE-48 and reg("CR2")==0x404000 and
                [monitor.memory(rsp+k) for k in (0,8,16,32,40)]==[4,0x40004f,0x23,0x402ff0,0x1b],
                "marco #PF tras revocacion")
        result.update(irq_vector=224, irq_stack="IST3", fault="CPL3 #PF 4, CR2=0x404000, IST1")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record",action="store_true")
    args = parser.parse_args()
    source_lines(ROOT)
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    pinned = manifest["platform"]
    nasm = run("nasm","-v")
    require(nasm.startswith("NASM version 3.02 "), "NASM distinto")
    host = ROOT/"build/host"
    host.mkdir(parents=True,exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="platform-",dir=host))
    print(folder,flush=True)
    built = compile_one(folder/"first")
    require(built==compile_one(folder/"repeat"),"ensamblado no reproducible")
    image,client,labels,deps = built
    contract = analyze(*built)
    probes = variants(image,labels)
    contract["controls"] = {k:sha256(b) for k,b in probes.items()}
    require(contract==pinned, "bytes, dependencias o controles no autorizados")
    for offset in (68, PAGE+labels["dispatch"], 3*PAGE+0x23, 5*PAGE+224*16+4):
        changed = bytearray(image)
        changed[offset] ^= 1
        try:
            bad = analyze(bytes(changed),client,labels,deps)
        except ValueError:
            continue
        require(bad["image_sha256"]!=contract["image_sha256"] and bad["modules"]!=contract["modules"],
                "mutacion no detectada")
    efi = ROOT/"build/limine/limine-binary/BOOTX64.EFI"
    config = ROOT/"kernel/boot/diagnostic.conf"
    files = {"BOOTX64.EFI":manifest["bootloader"]["efi_sha256"],"entry.elf":contract["image_sha256"],
             "limine.conf":manifest["visual"]["config_sha256"]}
    require(digest(efi)==files["BOOTX64.EFI"] and digest(config)==files["limine.conf"],"cargador o ruta")
    qemu = LLVM.parent.parent/"qemu/qemu-system-x86_64.exe"
    firmware = qemu.parent/"share/edk2-x86_64-code.fd"
    variables = qemu.parent/"share/edk2-i386-vars.fd"
    report = dict(state="qemu", files=files, repeat=True, nasm=nasm, rustc=run("rustc","--version"),
                  qemu=run(qemu,"--version").splitlines()[0], machine="q35 TCG qemu64 1 BSP 128 MiB, segunda CPU solo en dual",
                  firmware_sha256=digest(firmware), variables_sha256=digest(variables),
                  kernel_bytes=pinned["bytes"], data_bytes=pinned["data_bytes"], elf_bytes=len(image),
                  client_bytes=len(client), reserved_bytes=16*PAGE, cpu_w=None, cpu_c=None,
                  modules={k:m["bytes"] for k,m in pinned["modules"].items()}, cases={})
    for name,blob in {"native":image,"dual":image,**probes}.items():
        case = folder/name/"isolated"
        result = boot(case,qemu,firmware,variables,efi,config,blob,{"early_cpu":{}}, "platform",
                      cpus=2 if name=="dual" else 1, observer=lambda *args: observe(name,labels,*args))
        report["cases"][name] = result
        print(name,result["debug"],result["blocks"],flush=True)
    results = report["cases"]
    require(results["native"]["madt_sha256"] != results["dual"]["madt_sha256"],
            "MADT sin cambio entre una y dos CPU")
    native = folder/"native/isolated"
    payload = native/"esp/EFI/BMO-X2"
    require({p.name:digest(p) for p in payload.iterdir()}==files, "distribucion incorrecta")
    target = ROOT/"Reports" if args.record else folder
    shutil.copyfile(native/"screen.png",target/"platform.png")
    (target/"platform.json").write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    if args.record:
        release = ROOT / "build/platform-BMO-X2_R" / files["entry.elf"][:12] / "EFI/BMO-X2"
        if not release.exists():
            shutil.copytree(payload, release)
        require({p.name:digest(p) for p in release.iterdir()}==files, "carpeta de salida modificada")
        payload = release
    print(f"GREEN QEMU. Solo perfil positivo en {payload}")


if __name__=="__main__":
    main()
