"""Politica independiente sobre operandos y rangos del ELF residente."""
import struct
import subprocess

import capstone as cs
from tools.platform.platform_contract import ROOT, PAGE, require


def inspect_kernel(ops,l):
    # Las dos pilas de usuario empiezan tras Rust y terminan antes de la politica.
    require([l["stack_a"],l["stack_b"],l["channel"]]==[25*PAGE,26*PAGE,27*PAGE],"pilas")
    # Exigir direccion efectiva, numero de elementos y orden de cada REP.
    def target(i):
        m = i.operands[1].mem
        require(i.mnemonic=="lea" and m.base==cs.x86.X86_REG_RIP and not m.index,"base RIP")
        return i.address+i.size+m.disp

    slot = l["slots"]
    start = next(index for index,i in enumerate(ops) if i.address==l["flush_all.wipe"])
    require(ops[start].bytes.hex()=="31c0","cero de limpieza")
    for j,(dst,count) in enumerate(((25*PAGE,1024),(slot+2*PAGE+480,4),(slot+4*PAGE+480,4))):
        base,length,wipe = ops[start+1+j*3:start+4+j*3]
        require(target(base)==dst and base.op_str.startswith("rdi,") and
                length.bytes==b"\xb9"+struct.pack("<I",count) and wipe.bytes.hex()=="f348ab",
                "limite de pilas o celdas")
    begin = next(index for index,i in enumerate(ops) if i.address==l["reopen.worker"])
    require(target(ops[begin-2])==slot+2*PAGE and target(ops[begin-1])==slot+3248,
            "dueno del historial")
    # Los dos historiales del BSP son de 128 B. Copia 112 mas dos palabras.
    sequence = bytes.fromhex(
        "488d7340 b90e000000 f348a5 488b83e8000000 48ab 488b83cc000000 48ab 4889fa 31c0 "
        "8903 48894340 48894348 894350 89435c 488d7b70 b90b000000 f3ab "
        "488983a0000000 488983a8000000 488983cc000000 488983e8000000 "
        "488983f0000000 488983f8000000 488983d8000000 4889d7 4881c300200000")
    if "inventory" in l:
        sequence = sequence.replace(bytes.fromhex("89435089435c"),bytes.fromhex("89435089435489435c"))
    block = [i for i in ops if l["reopen.worker"]<=i.address<l["reopen.ready"]]
    require(b"".join(i.bytes for i in block[4:-3])==sequence and
            target(block[-3])==slot+4*PAGE and block[-2].bytes.hex()=="4839cb" and
            block[-1].mnemonic=="je" and block[-1].operands[0].imm==l["reopen.worker"],
            "copia, escritura o avance de puesto")
    # Canal y buzones. Solo una palabra atomica de aviso en la pagina del par.
    stores = []
    for i in ops:
        if l["check_retired"]<=i.address<l.get("surface_gate",l.get("inventory",l["policy_end"])):
            require(i.mnemonic in {"xor","lea","mov","or","jne","cmp","test","shr","jb","sub",
                                   "ja","je","jmp","add"} and not any(
                o.type==cs.CS_OP_MEM and o.access&cs.CS_AC_WRITE for o in i.operands),
                "evaluacion de baja no es de solo lectura")
        if not l["channel"]<=i.address<l["rendezvous"]:
            continue
        for o in i.operands:
            if o.type==cs.CS_OP_MEM and (o.access&cs.CS_AC_WRITE or i.mnemonic.startswith("lock ")):
                stores.append((i.mnemonic,i.op_str))
    duration = "rsi" if "inventory" in l else "rcx"
    require(stores==[
        ("mov","qword ptr [r9 + 0xe8], rcx"),("mov","qword ptr [r9 + 0x48], "+duration),
        ("lock bts","dword ptr [r9 + 0x40], 2"),("mov","dword ptr [r9 + 0xcc], eax"),
        ("lock cmpxchg","dword ptr [r9 + 0x40], edx"),("lock cmpxchg","dword ptr [r9 + 0x40], edx"),
        ("mov","byte ptr [r9 + 0x78], 2"),("mov","qword ptr [r9 + 0x80], rdx"),
        ("lock btr","dword ptr [r9 + 0x40], 2"),("mov","qword ptr [r9 + 0x60], 0"),
        ("mov","byte ptr [r9 + 0x78], 4"),("inc","dword ptr [r9 + 0xd0]"),
        ("inc","dword ptr [r9 + 0x88]"),("mov","qword ptr [r9 + rcx + 0x1e0], rdx"),
        ("mov","qword ptr [r9 + rcx + 0x1e8], rdi"),("mov","byte ptr [r9 + 0x78], 1"),
        ("lock add","dword ptr [r11 + 0x40], 8"),("inc","dword ptr [r9 + 0x70]"),
        ("inc","dword ptr [r9 + 0x74]"),("mov","qword ptr [r9 + 0x60], rax"),
        ("mov","byte ptr [r9 + 0x78], 0"),("mov","qword ptr [r9 + 0x60], 0"),
        ("mov","byte ptr [r9 + 0x78], 3")],"escritura ajena en IPC "+str(stores))


def compile_fail(folder,source,board=False,surface=False):
    # Ensamblar con definiciones reales, forzando un solo cambio en cada caso.
    guards = ROOT/"kernel/guards/resident.inc"
    text = guards.read_text("ascii")
    trials = [("clear_worker TOKEN, 8","sin contrato"),("clear_worker ACK, 8","sin contrato"),
              ("clear_worker 3, 4","estado escalar"),("clear_lease 112, 160","fuera del tramo"),
              ("wipe_owned stack_a, 1025","dos pilas"),("wipe_owned mail_a, 5","celdas de A"),
              ("wipe_owned rdi, 4","no pertenece")]
    changes = [("CALL_LIMIT 800","CALL_LIMIT 801","cuota"),("","%undef THREADS\n%define THREADS 13\n","reserva"),
               ("","%undef HISTORY_A\n%define HISTORY_A 3000\n","historia")]
    if board:
        changes += [("","%undef AMD_RECOVERY\n","perfil fisico"),
                    ("","%undef RETRIES\n%define RETRIES 92\n","contador IPI")]
    if surface:
        require(not board,"superficie solo Q35")
        for key,value in (("MESSAGES",3),("SURFACE_KEY",80),("SURFACE_SEAL",88),
                          ("SURFACE_ALIAS","H+29*PAGE"),("SURFACE_PTE",8208)):
            changes.append(("",f"%undef {key}\n%define {key} {value}\n","superficie fuera"))
    out = folder/"guards"
    out.mkdir()
    prefix = (source/"asm.d").read_text().split(" : ",1)[1]
    require("kernel/guards/resident.inc" in prefix,"guardian omitido")
    args = ["nasm","-Wall","-Werror","-w-reloc-rel-dword","-DAMD_MASTER=1","-DAMD_LOCAL=1",
            "-DAMD_PAIR=1","-DAMD_DISPATCH=1","-DAMD_RESIDENT=1",
            *(["-DAMD_SURFACE=1"] if surface else []),
            *(["-DAMD_BOARD=1","-DAMD_RECOVERY=1"] if board else []),"-I",out.as_posix()+"/",
            "-I","kernel/","-I",source.as_posix()+"/","-f","elf64",
            "kernel/cpu/amd/ryzen_5_5600x/bootstrap/boot.asm","-o",str(out/"control.o")]
    (out/"guards").mkdir()
    for code,why in ([(text+"\n"+snippet+"\n",why) for snippet,why in trials]+
                     [(text.replace(a,b) if a else b+text,why) for a,b,why in changes]):
        (out/"guards/resident.inc").write_bytes(code.encode("ascii"))
        p = subprocess.run(args,cwd=ROOT,capture_output=True)
        require(p.returncode and why.encode() in p.stderr,"NASM acepto "+why)
    return len(trials)+len(changes)
