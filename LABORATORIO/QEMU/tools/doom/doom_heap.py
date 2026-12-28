"""Prueba componentes C de Doom dentro de CPL3, solo QEMU."""
import argparse
import json
import struct
import tempfile
from pathlib import Path

import capstone as cs
from tools.desktop.display_bench import build, machine, observe
from tools.desktop.display_contract import CLIENT, USER, decode, inspect_ops, stack_depth
from tools.doom.native_c import DIAG, DIAG_UNITS, DOOM_PORT, LIBC, PORTABLE, compile_guest, display_client_script
from tools.input.input_bench import boot
from tools.platform.platform_contract import LLVM, PAGE, ROOT, require, run, sha256

ENTRY = "ring3/desktop/doom/doom_heap_entry.asm"
GATE = "57524889f74889d64889cae85e5f89c2b8010000000f050f0b"
WRAPPERS = {"malloc","calloc","realloc","free"}


def client(folder, use_libc, use_diag=False, use_port=False):
    target = "doom_port_probe" if use_port else "diag_probe" if use_diag else "libc_probe" if use_libc else "heap_probe"
    units = (f"tools/doom/{target}.c",)
    flags = ["-DBMO_HEAP_FIXTURE"]
    if use_port:
        units += ("tools/doom/doom_port.c",)
        flags += ["-DBMO_DG_FIXTURE","-ffunction-sections","-fno-jump-tables"]
    elif use_diag:
        units += DIAG_UNITS+(PORTABLE[0],PORTABLE[1],"tools/doom/heap.c","tools/doom/heap_runtime.c")
        flags += ["-DBMO_DIAG_FIXTURE","-ffunction-sections","-fno-jump-tables"]
    else:
        units += ("tools/doom/heap.c","tools/doom/heap_runtime.c")
        if use_libc:
            units += PORTABLE
    objects = [compile_guest(folder,p,*flags) for p in units]
    entry = folder/"entry.o"
    run("nasm","-f","elf64","-Wall","-Werror","-w-reloc-rel-dword",f"-DCLIENT_PROBE={target}",ENTRY,"-o",entry)
    elf = folder/"user.elf"
    script = display_client_script(folder)
    run(LLVM/"ld.lld.exe","-m","elf_x86_64","-T",script,"--gc-sections",
        "--build-id=none",entry,*objects,"-o",elf)
    run(LLVM/"llvm-objcopy.exe","-O","binary",elf,folder/"user.bin")
    raw = (folder/"user.bin").read_bytes()
    sizes = {p[0]:list(map(int,p[1:])) for line in run(LLVM/"llvm-size.exe","-A",elf).splitlines()
             if (p:=line.split()) and p[0].startswith(".") and not p[0].startswith(".debug")}
    text_n = sizes.get(".text",[0,0])[0]
    sections = {".text":[text_n,USER]}
    if ".rodata" in sizes:
        sections[".rodata"] = [len(raw)-3*PAGE,USER+3*PAGE]
    require(29<=text_n<=3*PAGE and len(raw)<=12904 and sizes==sections and
            not any(raw[text_n:3*PAGE]) and (raw[:12]+raw[16:29]).hex()==GATE,
            "seccion RX, constantes R/NX o puerta de CPL3")
    available = {ln.split()[-1] for ln in
                 run(LLVM/"llvm-nm.exe","--defined-only",elf).splitlines() if " T " in ln}
    needed = DOOM_PORT if use_port else DIAG if use_diag else LIBC|{"malloc","free"} if use_libc else WRAPPERS
    require(needed<=available,"rutas C descartadas")
    cpu = cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    cpu.detail = True
    allowed = CLIENT|{"setb","seta","adc","cmova","cmovbe","jno"}
    if use_diag:
        allowed |= {"sets"}
    ops = decode(cpu,raw[:text_n],USER,allowed)
    sites,edges = inspect_ops(ops,True,raw)
    depth = stack_depth(ops,edges)
    require(depth<PAGE and [i.address for i in ops if i.mnemonic=="syscall"]==[USER+25],
            "pila o puerta adicional")
    return raw,dict(stack_bytes=depth,sites=sites,rx_bytes=text_n,exports=sorted(needed))


def candidate(base,data,mode,l):
    # La mutacion solo sustituye el cliente del banco; el supervisor es igual.
    img = bytearray(base)
    img[3*PAGE:7*PAGE] = data.ljust(4*PAGE,b"\0")
    if mode:
        # La palabra ya existe como argumento para el cliente display.
        pos = PAGE+l["scroll"]
        require(img[pos:pos+4]==bytes(4),"parametro ocupado")
        struct.pack_into("<I",img,pos,mode)
    require(img[:2*PAGE]==base[:2*PAGE],"deriva RX del supervisor")
    return bytes(img)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--port",action="store_true",help="probar los seis callbacks contra servicios de prueba")
    group.add_argument("--diag",action="store_true",help="probar el registro privado con formatos acotados")
    group.add_argument("--libc",action="store_true",help="probar el subconjunto de memoria y cadenas")
    args = p.parse_args()
    prefix = "doom-port-" if args.port else "doom-diag-" if args.diag else "doom-libc-" if args.libc else "doom-heap-"
    folder = Path(tempfile.mkdtemp(prefix=prefix,dir=ROOT/"build/host")).relative_to(ROOT)
    print(folder,flush=True)
    stats,l,cases = build(folder)
    data,client_pin = client(folder,args.libc,args.diag,args.port)
    normal = cases["home"][0]
    good = candidate(normal,data,0,l)
    lean = candidate(normal,data,1,l)
    rgb = bytes.fromhex("b01280100000000080") + bytes(800*600*3-9)
    rows = {}
    trials = (("heap",good,"S",rgb,1014),("quota",lean,"D",bytes(len(rgb)),950))
    if args.libc:
        rgb = bytes.fromhex("c01742000040000011")+bytes(len(rgb)-9)
        trials = (("libc",good,"S",rgb,1014),)
    if args.diag:
        rgb = bytes.fromhex("c01742000018000012")+bytes(len(rgb)-9)
        trials = (("diag",good,"S",rgb,1014),)
    if args.port:
        rgb = bytes.fromhex("3f80c0000001000003")+bytes(len(rgb)-9)
        trials = (("port",good,"S",rgb,1014),)
    for name,blob,mark,pixels,turns in trials:
        case = (folder/name).resolve()
        def watch(m,c,p):
            row = observe(m,c,p,blob,l,mark)
            require(row["rgb_sha256"]==sha256(pixels) and row["turns"]==turns and row["cleared"],
                    "cuota, recibo o retiro")
            return row
        rows[name] = boot(case,blob,watch,configure_machine=machine)
        require("amdvi_" not in (case/"trace").read_text(),"DMA no esperado")
        print(name,mark,turns,flush=True)
    (folder/"report.json").write_text(json.dumps(dict(state="qemu",motor_in_guest=False,
        normal_sha256=stats["sha256"],client=client_pin,arena=0 if args.diag or args.port else 64 if args.libc else 1024*1024,
        slots=128,cases=rows),
        indent=2)+"\n","ascii",newline="\n")
    if args.port:
        print("GREEN QEMU: seis callbacks CPL3 con reloj, entrada y compositor simulados.")
    elif args.diag:
        print("GREEN QEMU: diagnostico CPL3, formato SysV y rechazo de escritura fuera del registro.")
    elif args.libc:
        print("GREEN QEMU: 17 rutinas de memoria, cadenas y enteros ejercitadas en Ring 3.")
    else:
        print("GREEN QEMU: malloc/free/calloc/realloc en Ring 3; agotamiento sin publicar.")


if __name__=="__main__":
    main()
