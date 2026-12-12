"""Contrato de la sonda independiente ACPI/xAPIC. El ELF base no se parchea."""
import os
import struct
import subprocess
from pathlib import Path

import capstone as cs
from verify import ROOT, sha256

H = 0xffffffff80000000
PAGE = 4096
LLVM = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "LLVM/bin"
ASM = "kernel/platform/boot.asm"
LD = "kernel/platform/boot.ld"
RS = "ring3/probes/platform.rs"
RLD = "ring3/probes/platform.ld"
MODULES = [
    ("_start", ASM, "Validar entrega y marcar entrada"),
    ("install_paging_root", "kernel/memory/paging_root.inc", "Aislar cliente y dejar guardas"),
    ("domain_map", "kernel/platform/tables.inc", "Validar mapa y copiar solo MADT"),
    ("map_platform", "kernel/platform/map.inc", "Restringir las ventanas y la pantalla"),
    ("install_early_tables", "kernel/cpu/early_tables.inc", "Cargar GDT IDT y TSS"),
    ("wake_fault", "kernel/platform/gate.inc", "Retirar prestamo y proteger la puerta"),
    ("arm_local", "kernel/platform/tick.inc", "Validar y retirar xAPIC, comprobar la IRQ en IST3"),
    ("calibrate", "kernel/platform/sleep.inc", "Calibrar con PM Timer, cancelar y dormir hasta el plazo"),
]


def require(condition, why):
    if not condition:
        raise ValueError(why)


def run(*args):
    return subprocess.check_output(args, cwd=ROOT, text=True).strip()


def compile_one(directory):
    directory.mkdir()
    obj = directory / "kernel.o"
    raw = directory / "client.bin"
    blob = directory / "client.o"
    linker = LLVM / "ld.lld.exe"
    run("nasm", "-Wall", "-w-reloc-rel-dword", "-w-reloc-abs-dword", "-Werror",
        "-f", "elf64", "-I", "kernel/", "-MD", directory/"asm.d", "-MT", "kernel.o",
        "-o", obj, ASM)
    run("rustc", "--edition=2024", "--target", "x86_64-unknown-none", "-Dwarnings",
        "-Copt-level=z", "-Cpanic=abort", "-Clto=fat", "-Crelocation-model=static",
        "-Clink-arg=-T"+RLD, "-Clink-arg=--oformat=binary",
        f"--emit=dep-info={directory/'rust.d'},link={raw}", RS)
    run(linker, "-m", "elf_x86_64", "-r", "-b", "binary", "-o", blob, raw)
    args = ["-T", LD, "-z", "max-page-size=4096", "--build-id=none", obj, blob]
    symbols = directory/"symbols.elf"
    run(linker, *args, "-o", symbols)
    run(linker, *args, "--strip-all", "-o", directory/"entry.elf")
    labels = {}
    for line in run(LLVM/"llvm-nm.exe", "-n", symbols).splitlines():
        addr, kind, name = line.split()
        if not name.startswith("_binary_"):
            labels[name] = int(addr, 16)-H
    asm = (directory/"asm.d").read_text().replace(chr(92), " ").split()[2:]
    rust = (directory/"rust.d").read_text().splitlines()[0].rsplit(": ",1)[1].replace(chr(92), "/").split()
    require(set(rust) == {RS,"ring3/probes/madt.rs"}, "dependencias del cliente")
    files = sorted(asm + rust + [LD, RLD])
    require(all((ROOT/f).resolve().is_relative_to(ROOT) for f in files), "fuente externa")
    deps = {f: sha256((ROOT/f).read_bytes()) for f in files}
    return (directory/"entry.elf").read_bytes(), raw.read_bytes(), labels, deps


def analyze(image, client, labels, deps):
    require(image[:7] == b"\x7fELF\x02\x01\x01" and struct.unpack_from("<HHIQQ",image,16)
            == (2,62,1,H,64) and struct.unpack_from("<HHH", image,52) == (64,56,5), "ELF64")
    segments = [struct.unpack_from("<II6Q",image,64+56*i) for i in range(5)]
    length = segments[0][5]
    require(0 < length <= PAGE and 0 < len(client) <= PAGE, "exceso RX")
    for seg,(flags,off,va,n,b) in zip(segments,[
            (5,1,0,length,length),(6,2,1,1200,45056),(4,3,12,8192,8192),
            (6,5,14,0,PAGE),(4,5,15,PAGE,PAGE)]):
        require(seg == (1, flags, off*PAGE, H+va*PAGE, H+va*PAGE, n, b, PAGE), "mapa ELF")
    require(image[3*PAGE:5*PAGE] == client.ljust(2*PAGE,b"\0"), "cliente o pila distintos")
    require(labels["copy"] == 14*PAGE and labels["stack_top"] == 4*PAGE, "layout")
    cpu = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_64)
    cpu.detail = True
    code = image[PAGE:PAGE+length]
    ops = list(cpu.disasm(code,0))
    starts = {i.address for i in ops}
    require(sum(i.size for i in ops)==length, "codigo no decodificable")
    for n in range(256):
        name,ist = {8:("fatal",2), 14:("on_page",1), 224:("on_tick",3),
                    255:("spurious",0)}.get(n,("fatal",0))
        gate = struct.pack("<HHBBHII", labels[name],8,ist,0x8e,0x8000,0xffffffff,0)
        require(labels[name] in starts and image[5*PAGE+16*n:5*PAGE+16*n+16] == gate, "puerta IDT")
    require([i.address+2 for i in cpu.disasm(client[:166],0x400000) if i.mnemonic=="syscall"]
            == [0x400029,0x400035,0x40004c,0x40005d,0x400068,0x40007a,0x400091], "continuaciones")
    writes, special, edges = [], [], []
    for i in ops:
        op, pos = i.mnemonic,i.address
        if i.group(cs.CS_GRP_JUMP) or op in ("call","loop"):
            a = i.operands[0]
            require(a.type == cs.CS_OP_IMM and a.imm in starts, "destino indirecto o interior")
            edges.append(f"{pos}>{a.imm}")
        if op in ("push","call","rep movsb","rep stosq","rep stosd","stosq") or any(
                a.type == cs.CS_OP_MEM and a.access & cs.CS_AC_WRITE for a in i.operands):
            writes.append(f"{pos} {op} {i.op_str}".strip())
        if op in ("in","out","cli","sti","hlt","div","cpuid","invlpg","lgdt","lidt","ltr","rdmsr","wrmsr",
                  "fxrstor64","iretq","ret","pause") or "cr" in i.op_str:
            special.append(f"{pos} {op} {i.op_str}".strip())
        if op == "in":
            require(i.bytes == b"\xed" and code[pos-5:pos] == bytes.fromhex("ba08060000")
                    and pos>=labels["calibrate"], "lectura fuera del PM Timer")
        if op == "out":
            require(i.bytes == bytes.fromhex("e6e9"), "puerto externo")
    require(sum(i.mnemonic=="sti" for i in ops)==1 and labels["_start"]==0, "ventana IRQ")
    idle = labels["idle_local"]
    require(code[idle:idle+3]==bytes.fromhex("fbf4fa") and labels["resumed"]==idle+2
            and sum(i.mnemonic=="in" for i in ops)==2 and not any(i.mnemonic=="pause" for i in ops),
            "reposo o referencia de calibracion incorrectos")
    modules = {}
    limits = [labels[key] for key,_,_ in MODULES]+[length]
    for (key, source, purpose), start, end in zip(MODULES, limits, limits[1:]):
        require(start in starts and 0 < end-start <= (512 if not start else 2048), "presupuesto")
        modules[key] = dict(source=source, offset=start, bytes=end-start, sha256=sha256(code[start:end]),
                            purpose=purpose, allowed=sorted({i.mnemonic for i in ops if start<=i.address<end}))
    return dict(profile="platform", base_revision=4, source=ASM, binary="entry.elf",
                evidence="Reports/platform.json", negative="RSDP ausente, MADT corrupta, token ajeno, PM invalido, cuenta nula y cancelacion tardia",
                image_sha256=sha256(image), bytes=length, data_bytes=13*PAGE, client_bytes=len(client),
                client_sha256=sha256(client), dependencies=deps, modules=modules,
                writes=writes, special=special, edges=edges)


def variants(image, labels):
    def patch(at, expected, value):
        require(image[at:at+len(expected)]==expected and len(expected)==len(value), "control incompatible")
        return image[:at]+value+image[at+len(value):]

    # Corrupcion de la copia antes de la suma final, por mutacion del REP MOVSB a dos NOP.
    off = PAGE+labels["domain_map"]
    end = PAGE+labels["map_platform"]
    movsb = image.index(bytes.fromhex("f3a4"),off,end)
    timer = PAGE + labels["calibrate"]
    short = image.index(bytes.fromhex("c1e802"),timer)
    wait = PAGE+labels["dispatch.next"]
    load = image.index(bytes.fromhex("8b05"),wait,PAGE+labels["on_page"])
    port = image.index(bytes.fromhex("08060000"),off,end)
    # Reducir la cuenta a uno en Q35 antes de cancelar. El vector distinto no puede acreditar WAIT.
    return {
        "early": patch(load, image[load:load+6], bytes.fromhex("b80000100090")),
        "no_rsdp": patch(PAGE+labels["rsdp_response"]-24,b"\x43",b"\x42"),
        "bad_copy": patch(movsb,b"\xf3\xa4",b"\x90\x90"),
        "wrong_token": patch(3*PAGE+0x3c,b"\x05",b"\x06"),
        "no_pm": patch(port,struct.pack("<I",0x608),bytes(4)),
        "zero_count": patch(timer+1,struct.pack("<I",2097152),bytes(4)),
        "late_cancel": patch(short,bytes.fromhex("c1e802"),bytes.fromhex("c1e816")),
    }
