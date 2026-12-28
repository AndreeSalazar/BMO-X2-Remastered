"""Contrato de la sonda independiente ACPI/xAPIC. El ELF base no se parchea."""
import os
import struct
import subprocess
from pathlib import Path

import capstone as cs
from tools.verify import ROOT, sha256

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
    ("map_platform", "kernel/platform/map.inc", "Restringir las ventanas y la pantalla"),
    ("install_early_tables", "kernel/cpu/early_tables.inc", "Cargar GDT IDT y TSS"),
    ("wake_fault", "kernel/platform/gate.inc", "Retirar prestamo y proteger la puerta"),
    ("start_peer", "kernel/platform/peer.inc", "Separar dos pilas, contexto FX y concesiones"),
    ("arm_local", "kernel/platform/tick.inc", "Validar y retirar xAPIC, comprobar la IRQ en IST3"),
    ("start_slices", "kernel/platform/schedule.inc", "Alternar dos contextos CPL3 por IRQ y acotar el trabajo"),
    ("run_blocked", "kernel/platform/blocked.inc", "Aislar el fallo de B2 mientras A espera el reloj"),
    ("domain_map", "kernel/platform/tables.inc", "Validar mapa y copiar solo MADT"),
    ("watch_open", "kernel/platform/watch.inc", "Recuperar el plazo si falta la IRQ local"),
    ("clock_mmio", "kernel/platform/tick.inc", "Preparar y retirar las ventanas de los relojes"),
    ("arm_wait", "kernel/platform/sleep.inc", "Calibrar con PM Timer, cancelar y dormir hasta el plazo"),
]


# Cada caso queda bajo el mismo ELF, perfil de evidencia y mapa de sitios.
NEGATIVE = {
    "_start": "no_rsdp", "install_paging_root": "peer_kernel",
    "map_platform": "peer_rx", "install_early_tables": "peer_kernel",
    "wake_fault": "wrong_token", "start_peer": "peer_rx",
    "arm_local": "late_cancel", "arm_wait": "lost_repeat",
    "run_blocked": "busy_lost", "clock_mmio": "no_msi",
    "start_slices": "slice_limit", "domain_map": "bad_copy", "watch_open": "no_msi",
}


def require(condition, why):
    if not condition:
        raise ValueError(why)


def run(*args, env=None):
    return subprocess.check_output(args, cwd=ROOT, text=True, env=env).strip()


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


def file_offset(address):
    if 0 <= address < PAGE:
        return PAGE + address
    require(16*PAGE <= address < 17*PAGE, "direccion fuera de RX")
    return address - 10*PAGE


def check_slices(cpu, client, labels, code):
    require(labels["worker_fx"]==PAGE+1792 and labels["frame_a"]==labels["worker_fx"]+512
            and labels["frame_b"]==labels["frame_a"]+160
            and labels["prior_peer"]==labels["frame_b"]+160
            and labels["scratch_end"]==labels["prior_peer"]+40 <= 2*PAGE, "reserva de contextos")
    switch = code[labels["switch_task"]:labels["check_resume"]]
    for start,end,opcode,fmt in ((0x66,0x72,b"\xb9","<I"),(0x880,0x8a6,b"\x48\xb9","<Q"),
                                 (0x900,0x930,b"\x48\xb9","<Q")):
        ops = list(cpu.disasm(client[start:end],start))
        require(sum(i.size for i in ops)==end-start, "ventana CPL3 truncada")
        mask = sum(1 << (i.address-start) for i in ops)
        require(switch.count(opcode+struct.pack(fmt,mask))==1, "mascara de retorno CPL3")
    require(len(client)==0x930 and ops[-3].mnemonic=="je" and ops[-3].operands[0].imm==0x90d
            and all(i.mnemonic in ("movq","pcmpeqd","inc","mov","test") for i in ops[:-3])
            and client[0x921:]==bytes.fromhex("4d85ff74e7488b0425004040000f0b"),
            "bucle o acceso de B2 fuera de contrato")
    expiry = code[labels["worker_expiry"]:labels["retire_worker"]]
    require(expiry.count(opcode+struct.pack(fmt,mask))==1, "retorno B2 durante WAIT")


def analyze(image, client, labels, deps):
    require(image[:7] == b"\x7fELF\x02\x01\x01" and struct.unpack_from("<HHIQQ",image,16)
            == (2,62,1,H,64) and struct.unpack_from("<HHH", image,52) == (64,56,7), "ELF64")
    segments = [struct.unpack_from("<II6Q",image,64+56*i) for i in range(7)]
    length = segments[0][5]
    aux = segments[5][5]
    require(0 < aux <= PAGE and 0 < length <= PAGE and 0 < len(client) <= PAGE, "exceso RX")
    for seg,(flags,off,va,n,b) in zip(segments,[
            (5,1,0,length,length),(6,2,1,1792,45056),(4,3,12,8192,8192),
            (6,5,14,0,PAGE),(4,5,15,PAGE,PAGE),(5,6,16,aux,aux),(6,7,17,0,8192)]):
        require(seg == (1, flags, off*PAGE, H+va*PAGE, H+va*PAGE, n, b, PAGE), "mapa ELF")
    require(image[3*PAGE:5*PAGE] == client.ljust(2*PAGE,b"\0"), "cliente o pila distintos")
    require(labels["copy"] == 14*PAGE and labels["stack_top"] == 4*PAGE, "layout")
    cpu = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_64)
    cpu.detail = True
    code = image[PAGE:PAGE+length]
    ops = list(cpu.disasm(code,0))
    extra = image[6*PAGE:6*PAGE+aux]
    code = code.ljust(16*PAGE,b"\0")+extra
    ops.extend(cpu.disasm(extra,16*PAGE))
    require(labels["domain_map"]==16*PAGE and labels["other_pt"]==17*PAGE
            and labels["other_stack"]==18*PAGE, "limites de plataforma")
    starts = {i.address for i in ops}
    require(sum(i.size for i in ops)==length+aux, "codigo no decodificable")
    check_slices(cpu, client, labels, code)
    for n in range(256):
        name,ist = {8:("fatal",2), 14:("on_page",1), 208:("on_watch",3), 224:("on_tick",3),
                    226:("on_slice",3), 255:("spurious",0)}.get(n,("fatal",0))
        gate = struct.pack("<HHBBHII", labels[name],8,ist,0x8e,0x8000,0xffffffff,0)
        require(labels[name] in starts and image[5*PAGE+16*n:5*PAGE+16*n+16] == gate, "puerta IDT")
    require([i.address+2 for i in cpu.disasm(client[:185],0x400000) if i.mnemonic=="syscall"]
            == [0x40002e,0x40003e,0x400055,0x400066,0x400072,0x400084,0x40009b], "continuaciones")
    peer = list(cpu.disasm(client[2048:0x84f],0x400800))
    require([i.address+2 for i in peer if i.mnemonic=="syscall"] == [0x400837]
            and client[0x845:0x84f]==bytes.fromhex("488b0425004040000f0b"), "continuacion de B")
    writes, special, edges = [], [], []
    for i in ops:
        op, pos = i.mnemonic,i.address
        if i.group(cs.CS_GRP_JUMP) or op in ("call","loop"):
            a = i.operands[0]
            require(a.type == cs.CS_OP_IMM and a.imm in starts, "destino indirecto o interior")
            edges.append(f"{pos}>{a.imm}")
        if op in ("push","call","fxsave64","rep movsb","rep movsq","rep stosq","rep stosd","stosq") or any(
                a.type == cs.CS_OP_MEM and a.access & cs.CS_AC_WRITE for a in i.operands):
            writes.append(f"{pos} {op} {i.op_str}".strip())
        if op in ("in","out","cli","sti","hlt","div","cpuid","invlpg","lgdt","lidt","ltr","rdmsr","wrmsr",
                  "fxrstor64","fxsave64","iretq","ret","pause") or "cr" in i.op_str or i.op_str.startswith("ss,"):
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
    require(sum(i.op_str=="cr3, rax" for i in ops)==5 and
            sum(i.mnemonic=="fxsave64" for i in ops)==4, "cambio de espacio incompleto")
    modules = {}
    limits = [labels[key] for key,_,_ in MODULES]+[len(code)]
    for (key, source, purpose), start, end in zip(MODULES, limits, limits[1:]):
        if end == 16*PAGE:
            end = length
        require(start in starts and 0 < end-start <= (512 if not start else 2048), "presupuesto")
        modules[key] = dict(source=source, offset=start, bytes=end-start, sha256=sha256(code[start:end]),
                            binary="entry.elf", evidence="Reports/platform.json", negative=NEGATIVE[key],
                            purpose=purpose, allowed=sorted({i.mnemonic for i in ops if start<=i.address<end}))
    return dict(profile="platform", base_revision=4, source=ASM, binary="entry.elf",
                evidence="Reports/platform.json", negative="RSDP ausente, MADT corrupta, token ajeno, PM invalido, cuenta nula, cancelacion tardia, IRQ ausente, HPET sin MSI, acceso cruzado y limite de turnos",
                image_sha256=sha256(image), bytes=length+aux, critical_bytes=length, data_bytes=14*PAGE, client_bytes=len(client),
                client_sha256=sha256(client), dependencies=deps, modules=modules,
                writes=writes, special=special, edges=edges)


def variants(image, labels):
    def patch(at, expected, value):
        require(image[at:at+len(expected)]==expected and len(expected)==len(value), "control incompatible")
        return image[:at]+value+image[at+len(value):]

    def immediate(first, last, mnemonic, value):
        start, stop = file_offset(labels[first]), file_offset(labels[last])
        cpu = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_64)
        cpu.detail = True
        hits = [i.address+i.imm_offset for i in cpu.disasm(image[start:stop],start)
                if i.mnemonic==mnemonic and i.imm_size==4 and i.operands[-1].type==cs.CS_OP_IMM
                and i.operands[-1].imm==value]
        require(len(hits)==1, "control sin operando unico")
        return hits[0]

    # Corrupcion de la copia antes de la suma final, por mutacion del REP MOVSB a dos NOP.
    off = 6*PAGE
    end = off+labels["watch_open"]-16*PAGE
    movsb = image.index(bytes.fromhex("f3a4"),off,end)
    timer = file_offset(labels["calibrate"])
    short = image.index(bytes.fromhex("c1e802"),timer)
    wait = PAGE+labels["dispatch.next"]
    load = image.index(bytes.fromhex("8b05"),wait,PAGE+labels["on_page"])
    port = image.index(bytes.fromhex("08060000"),off,end)
    # Enmascarar solo la LVT del temporizador, sin alterar el comparador de respaldo.
    event = file_offset(labels["arm_wait"])+6
    mask = (struct.pack("<I",224),struct.pack("<I",0x100e0))
    lost_wait = patch(event,*mask)
    lost_sample = patch(timer+11,*mask)
    # Forzar la via HPET con 5 ms de respaldo para interrumpir incluso trabajos cortos.
    lvt = immediate("arm_slice","end_slices","mov",226)
    guard = immediate("watch_arm","watch_close","add",5000000)
    masked = patch(lvt,struct.pack("<I",226),struct.pack("<I",0x100e2))
    backup = patch(guard,struct.pack("<I",5000000),struct.pack("<I",500000))
    limit = immediate("switch_task","check_resume","cmp",128)
    # Mantener B2 ocupado tras bloquear A. Eliminar solo la condicion del salto.
    branch = 3*PAGE+0x924
    busy = patch(branch,bytes.fromhex("74e7"),bytes.fromhex("ebe7"))
    return {
        "busy_wait": busy,
        "busy_lost": busy[:event]+lost_wait[event:],
        "lost_slice": masked[:guard]+backup[guard:],
        "slice_limit": patch(limit,struct.pack("<I",128),struct.pack("<I",2)),
        "lost_wait": lost_wait,
        "lost_sample": lost_sample,
        "lost_repeat": lost_wait[:timer]+lost_sample[timer:],
        "peer_kernel": patch(3*PAGE+0x849,struct.pack("<I",0x404000),struct.pack("<I",0x80000000)),
        "peer_rx": patch(3*PAGE+0x845,bytes.fromhex("488b042500404000"),bytes.fromhex("4889042500004000")),
        "early": patch(load, image[load:load+6], bytes.fromhex("b80000100090")),
        "no_rsdp": patch(PAGE+labels["rsdp_response"]-24,b"\x43",b"\x42"),
        "bad_copy": patch(movsb,b"\xf3\xa4",b"\x90\x90"),
        "wrong_token": patch(3*PAGE+0x45,b"\x05",b"\x06"),
        "no_pm": patch(port,struct.pack("<I",0x608),bytes(4)),
        "zero_count": patch(timer+1,struct.pack("<I",2097152),bytes(4)),
        "late_cancel": patch(short,bytes.fromhex("c1e802"),bytes.fromhex("c1e816")),
    }
