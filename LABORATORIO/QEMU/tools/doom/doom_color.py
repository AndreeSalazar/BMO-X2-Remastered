"""Banco QEMU de presentacion Doom 640x400 XRGB por CPL3, sin motor invitado."""
import argparse
import json
import os
import struct
import subprocess
import tempfile
from pathlib import Path

from tools.desktop.display_bench import build, machine, observe
from tools.desktop.display_contract import CLIENT, USER, decode, inspect_ops, stack_depth
from tools.doom.doom_host import LAB
from tools.input.input_bench import boot
from tools.input.usb_bench import controller_args
from tools.platform.platform_contract import H, LLVM, PAGE, ROOT, require, run, sha256
import capstone as cs

CLIENT_SOURCE = "ring3/desktop/doom/doom_color.rs"
SOURCE_HEADER = b"P6\n640 400\n255\n"
TAG = 0x46524d31
LOAD = struct.Struct("<II6Q")


def compile_client(folder, bands=None):
    cfg = [] if bands is None else ["--cfg","band_probe"]
    env = None if bands is None else dict(os.environ,BMO_BAND_COUNT=str(bands))
    archive, elf, binary = [folder/("color."+e) for e in ("a","elf","bin")]
    run("rustc","--target=x86_64-unknown-none","--edition=2024","-Dwarnings",
        *cfg,"--crate-type=staticlib","-Copt-level=s","-Cpanic=abort","-Crelocation-model=static",
        "-Cno-redzone=yes","-Cjump-tables=no","-Clto=fat",CLIENT_SOURCE,"-o",archive,env=env)
    run(LLVM/"ld.lld.exe","-m","elf_x86_64","-T","ring3/desktop/qemu/display.ld","--gc-sections",
        "--build-id=none",archive,"-o",elf)
    sizes = {p[0]:list(map(int,p[1:])) for line in run(LLVM/"llvm-size.exe","-A",elf).splitlines()
             if (p:=line.split()) and p[0].startswith(".") and not p[0].startswith(".debug")}
    run(LLVM/"llvm-objcopy.exe","-O","binary",elf,binary)
    raw = binary.read_bytes()
    require(29<len(raw)<=PAGE and sizes=={".text":[len(raw),USER]},"RX de CPL3")
    require(raw[:29].hex()=="57524889f74889d64889cae80d0000005e5f89c2b8010000000f050f0b","puerta distinta")
    c = cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    c.detail = True
    ops = decode(c,raw,USER,CLIENT|{"cmova","movsxd","setb","imul"})
    require([i.address for i in ops if i.mnemonic=="syscall"]==[USER+25],"salida adicional")
    _,edges = inspect_ops(ops,True,raw)
    require(stack_depth(ops,edges)<PAGE,"pila invitada")
    return raw


def materialize(base, client, seed):
    # Reusar secciones y direcciones verificadas del perfil display. Solo
    # cambia el cargamento CPL3 y se inicializan bytes en su marco privado.
    cut = 7*PAGE
    at = 64+3*LOAD.size
    ph = LOAD.unpack_from(base,at)
    require(ph==(1,6,cut,H+18*PAGE,H+18*PAGE,0,471*PAGE,PAGE),"PT_LOAD de cuadro")
    require(len(seed)==640*400*4+4 and len(client)<=PAGE,"semilla")
    end = 2*PAGE+len(seed)
    result = bytearray(base[:cut])
    result[3*PAGE:7*PAGE] = client.ljust(4*PAGE,b"\0")
    LOAD.pack_into(result,at,*ph[:5],end,*ph[6:])
    # ELF ejecutable sin tabla de secciones, como admite el cargador. No
    # desplazar los tres segmentos de base ni convertir .buffers en RX.
    struct.pack_into("<Q",result,40,0)
    struct.pack_into("<HHH",result,58,0,0,0)
    result.extend(bytes(2*PAGE))
    result.extend(seed)
    require(result[PAGE:3*PAGE]==base[PAGE:3*PAGE] and
            result[64:at]==base[64:at] and len(result)==cut+end,"deriva del supervisor")
    return bytes(result)


def reference():
    folder = LAB/"ram-wad-output"
    data = (folder/"doom-frame.ppm").read_bytes()
    report = json.loads((folder/"report.json").read_bytes())
    require(report.get("state")=="host" and report.get("wad_source")=="read_only_memory"
            and report.get("frame_sha256")==sha256(data),"ejecutar primero doom_host --memory-wad")
    raw = data[len(SOURCE_HEADER):]
    require(data.startswith(SOURCE_HEADER) and len(raw)==640*400*3,"fuente RGB 640x400")
    seed = bytearray(len(raw)//3*4)
    seed[0::4],seed[1::4],seed[2::4] = raw[2::3],raw[1::3],raw[0::3]
    # Oraculo: solo lee la fuente RGB original, no el XRGB prestado.
    offsets = [(x*640//800)*3 for x in range(800)]
    rows = [raw[i:i+1920] for i in range(0,len(raw),1920)]
    lines = [b"".join(row[x:x+3] for x in offsets) for row in rows]
    expected = b"".join(lines[y*400//600] for y in range(600))
    return bytes(seed),expected,sha256(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--show",action="store_true",help="Abrir Q35 y presentar el cuadro al arrancar")
    parser.add_argument("--bands",action="store_true",help="Cotejar 1/5/10/11 bandas en serie")
    args = parser.parse_args()
    folder = Path(tempfile.mkdtemp(prefix="doom-color-",dir=ROOT/"build/host")).relative_to(ROOT)
    print(folder,flush=True)
    stats,labels,cases = build(folder)
    base = cases["home"][0]
    client = compile_client(folder)
    seed,rgb,source_hash = reference()
    candidate = materialize(base,client,seed+struct.pack("<I",TAG))
    bad = materialize(base,client,seed+bytes(4))
    rows = {}
    scenarios = [("color",candidate,"S",rgb,1014),
                 ("bad_color_seed",bad,"D",bytes(len(rgb)),950)]
    clients = {}
    if args.bands:
        for count in (1,5,10,11):
            client_dir = folder/f"client-{count}"
            client_dir.mkdir()
            code = compile_client(client_dir,count)
            image = materialize(base,code,seed+struct.pack("<I",TAG))
            clients[str(count)] = dict(size=len(code),sha256=sha256(code),
                                       elf_sha256=sha256(image))
            scenarios.append((f"bands_{count}",image,"S",rgb,1014))
            if count == 11:
                wrong = materialize(base,code,seed+bytes(4))
                scenarios.append(("bad_bands_seed",wrong,"D",bytes(len(rgb)),950))
    for name,image,mark,want,turns in scenarios:
        def check(m,c,p):
            row = observe(m,c,p,image,labels,mark)
            require(row["turns"]==turns and row["rgb_sha256"]==sha256(want),
                    "RGB o concesiones de CPL3")
            if name=="color":
                m.command("screendump",filename="doom-color-ring3.png",format="png")
                row["capture_sha256"] = sha256((c/"doom-color-ring3.png").read_bytes())
            return row
        case = (folder/name).resolve()
        rows[name] = boot(case,image,check,configure_machine=machine)
        require("amdvi_" not in (case/"trace").read_text(),"DMA ajeno al perfil")
        print(name,mark,turns,flush=True)
    record = dict(state="qemu",engine="host",motor_in_guest=False,profile="desktop_display",
                  source_frame_sha256=source_hash,source_size=[640,400],screen_size=[800,600],
                  source_colors=len(set(zip(seed[0::4],seed[1::4],seed[2::4]))),
                  source_bytes=len(seed),display_base_sha256=stats["sha256"],
                  candidate_sha256=sha256(candidate),client_sha256=sha256(client),cases=rows)
    if args.bands:
        record.update(band_clients=clients, band_execution="serial_single_vcpu")
    (folder/"report.json").write_text(json.dumps(record,indent=2)+"\n","ascii",newline="\n")
    print("GREEN QEMU: 480000 pixeles RGB comprobados; semilla invalida no publica.")
    if args.show:
        q = LLVM.parent.parent/"qemu/qemu-system-x86_64.exe"
        cmd = machine(controller_args(q),"home",False)
        subprocess.run([*cmd,"-name","BMO-X2_R / cuadro Doom 640x400","-global","hpet.msi=on"],
                       cwd=(folder/"color").resolve(),check=True)


if __name__=="__main__":
    main()
