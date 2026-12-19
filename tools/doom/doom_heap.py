"""Prueba el asignador y sus cuatro funciones C dentro de CPL3, solo QEMU."""
import json
import struct
import tempfile
from pathlib import Path

import capstone as cs
from tools.desktop.display_bench import build, machine, observe
from tools.desktop.display_contract import CLIENT, USER, decode, inspect_ops, stack_depth
from tools.doom.native_c import compile_guest
from tools.input.input_bench import boot
from tools.platform.platform_contract import LLVM, PAGE, ROOT, require, run, sha256

ENTRY = "ring3/desktop/doom_heap_entry.asm"
GATE = "57524889f74889d64889cae85e5f89c2b8010000000f050f0b"
WRAPPERS = {"malloc","calloc","realloc","free"}


def client(folder):
    objects = [compile_guest(folder,p,"-DBMO_HEAP_FIXTURE")
               for p in ("tools/doom/heap.c","tools/doom/heap_runtime.c","tools/doom/heap_probe.c")]
    entry = folder/"entry.o"
    run("nasm","-f","elf64","-Wall","-Werror","-w-reloc-rel-dword",ENTRY,"-o",entry)
    elf = folder/"user.elf"
    run(LLVM/"ld.lld.exe","-m","elf_x86_64","-T","ring3/desktop/display.ld","--gc-sections",
        "--build-id=none",entry,*objects,"-o",elf)
    run(LLVM/"llvm-objcopy.exe","-O","binary",elf,folder/"user.bin")
    raw = (folder/"user.bin").read_bytes()
    sizes = {p[0]:list(map(int,p[1:])) for line in run(LLVM/"llvm-size.exe","-A",elf).splitlines()
             if (p:=line.split()) and p[0].startswith(".") and not p[0].startswith(".debug")}
    require(len(raw)<=PAGE and sizes=={".text":[len(raw),USER]} and
            (raw[:12]+raw[16:29]).hex()==GATE,"seccion RX o puerta de CPL3")
    exports = run(LLVM/"llvm-nm.exe","--defined-only",elf).splitlines()
    require(WRAPPERS<={ln.split()[-1] for ln in exports if " T " in ln},"rutas C descartadas")
    cpu = cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    cpu.detail = True
    ops = decode(cpu,raw,USER,CLIENT|{"setb","seta","adc","cmova","cmovbe"})
    sites,edges = inspect_ops(ops,True,raw)
    depth = stack_depth(ops,edges)
    require(depth<PAGE and [i.address for i in ops if i.mnemonic=="syscall"]==[USER+25],
            "pila o puerta adicional")
    return raw,dict(stack_bytes=depth,sites=sites,rx_bytes=len(raw))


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
    folder = Path(tempfile.mkdtemp(prefix="doom-heap-",dir=ROOT/"build/host")).relative_to(ROOT)
    print(folder,flush=True)
    stats,l,cases = build(folder)
    data,client_pin = client(folder)
    normal = cases["home"][0]
    good = candidate(normal,data,0,l)
    lean = candidate(normal,data,1,l)
    rgb = bytes.fromhex("b01280100000000080") + bytes(800*600*3-9)
    rows = {}
    for name,blob,mark,pixels,turns in (("heap",good,"S",rgb,1014),
                                        ("quota",lean,"D",bytes(len(rgb)),950)):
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
        normal_sha256=stats["sha256"],client=client_pin,arena=1024*1024,slots=128,cases=rows),
        indent=2)+"\n","ascii",newline="\n")
    print("GREEN QEMU: malloc/free/calloc/realloc en Ring 3; agotamiento sin publicar.")


if __name__=="__main__":
    main()
