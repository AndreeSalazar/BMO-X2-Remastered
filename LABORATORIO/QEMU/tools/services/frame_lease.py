"""Variante Q35 de servicios: prestamo fijo de 250 paginas y retirada."""
import json
import re
import struct
import tempfile
import time

import capstone as cs
from pathlib import Path

from tools.input.input_bench import boot
from tools.platform.platform_contract import H, LLVM, PAGE, ROOT, require, run, sha256
from tools.services.services_contract import ASM, CLIENT, LD, offset

PIXEL_PAGES=250
POOL_PAGES=251
NX=1<<63


def overlay(folder):
    # Copias en build, nunca modifica los fuentes ni la imagen normal.
    d=folder/"services"
    d.mkdir()
    edits={
        "map.inc":[("4*PAGE","251*PAGE"),("mov ecx, 4\n.alias:","mov ecx, 251\n.alias:")],
        "switch.inc":[("4*PAGE/8","251*PAGE/8"),
            ("    mov [client_pt+32], rdx\n    mov qword [client_pt+40], 0",
             "    frame_map 1"),
            ("    mov [rdi], rdx\n    xor edx, edx\n    cmp qword [rcx+Slot_size+Slot.meta], META_CHANNEL\n"
             "    jne .second\n    mov rdx, [pool_pa]\n    add rdx, 3*PAGE+7\n    bts rdx, 63\n.second:\n"
             "    mov [rdi+8], rdx","    frame_map 0")],
        "gate.inc":[("    cmp ebx, 2\n    jb .select","    cmp ebx, 1\n    jb .select"),
            ("    mov [rdi+rbx*8], rcx\n    mov rcx, cr3\n    mov cr3, rcx",
             "    mov rdx, rcx\n    frame_map 1\n    mov rcx, cr3\n    mov cr3, rcx\n.mapped:\n"
             "    mov rdx, [rbp+Slot.token]")],
        "recover.inc":[("    mov ecx, 6\n    rep stosq","    mov ecx, 254\n    rep stosq"),
            ("    mov ecx, 2*PAGE/8","    mov ecx, 251*PAGE/8"),
            ("    mov ecx, 4*PAGE/8","    mov ecx, 251*PAGE/8")],
    }
    for name,pairs in edits.items():
        src=(ROOT/"kernel/services"/name).read_text("ascii")
        for a,b in pairs:
            require(src.count(a)==(2 if name=="recover.inc" and a.startswith("    mov ecx, 6\n") else 1),
                    "cambio la base: "+name+" "+a)
            src=src.replace(a,b)
        (d/name).write_text(src,"ascii",newline="\n")
    macro="""%macro frame_map 1
    lea rdi, [client_pt+32]
    mov r10d, 250
%%next:
    mov [rdi], rdx
    add rdi, 8
%if %1
    add rdx, PAGE
%else
    test rdx, rdx
    jz %%zero
    add rdx, PAGE
%%zero:
%endif
    dec r10d
    jnz %%next
%endmacro
"""
    file=folder/"frame.asm"
    file.write_text(macro+(ROOT/ASM).read_text("ascii"),"ascii",newline="\n")
    return file


def assemble(folder):
    folder.mkdir()
    src=overlay(folder)
    for role in ("manager","worker"):
        file=folder/(role+".o")
        raw=folder/(role+".bin")
        run("rustc","--edition=2024","--target=x86_64-unknown-none","--crate-type=lib",
            "-Dwarnings","-Copt-level=z","-Cpanic=abort","-Crelocation-model=static",
            f"--emit=obj={file}",f"ring3/services/frame_{role}.rs")
        run(LLVM/"ld.lld.exe","-m","elf_x86_64","--defsym=base=0x400000","-T",CLIENT,
            "--oformat=binary","--gc-sections",file,"-o",raw)
        client=raw.read_bytes()
        require(16<len(client)<=PAGE and client[:6]==bytes.fromhex("4889c80f05c3"),"cliente CPL3")
    obj=folder/"frame.o"
    run("nasm","-Wall","-w-reloc-rel-dword","-w-reloc-abs-dword","-Werror","-f","elf64",
        "-I",folder.as_posix()+"/","-I","kernel/","-o",obj,src)
    cmd=[LLVM/"ld.lld.exe","-T",LD,"-z","max-page-size=4096","--build-id=none",obj]
    run(*cmd,"-o",folder/"symbols.elf")
    run(*cmd,"--strip-all","-o",folder/"entry.elf")
    labels={}
    for line in run(LLVM/"llvm-nm.exe","-n",folder/"symbols.elf").splitlines():
        addr,kind,name=line.split()
        if kind.lower()!="a":
            labels[name]=int(addr,16)-H
    raw=(folder/"entry.elf").read_bytes()
    aux=labels["aux_end"]-16*PAGE
    critical=labels["critical_end"]
    require(critical<=PAGE and critical+aux<=8192,"presupuesto RX")
    require(labels["client_pt"]<13*PAGE and labels["data_end"]<2*PAGE,"presupuesto de tablas")
    cpu=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    for at,size in ((0,critical),(16*PAGE,aux)):
        code=raw[offset(at):offset(at)+size]
        ops=list(cpu.disasm(code,at))
        require(sum(i.size for i in ops)==size,"RX supervisor no auditable")
    for role in ("manager","worker"):
        client=(folder/(role+".bin")).read_bytes()
        require(client.count(bytes.fromhex("0f05"))==1,"puerta adicional")

    return raw,labels,(critical,aux)


def observe(m,case,l,stage):
    marker={"writer":"factory.mapped","reader":"run_worker.initial","closed":"halt","no_pool":"halt"}[stage]
    end=time.monotonic()+8
    while time.monotonic()<end:
        s=m.command("human-monitor-command",**{"command-line":"info registers"})
        if "HLT=1" in s and "CPL=0" in s and f'RIP={H+l[marker]+1:016x}' in s:
            break
        time.sleep(.005)
    else:
        raise ValueError(stage+" "+(case/"debug.log").read_text("ascii"))
    if stage=="no_pool":
        debug=(case/"debug.log").read_text("ascii")
        require(debug=='KA!',"reserva insuficiente no rechazada")
        return dict(debug=debug,frame_pages=0,flags=0)
    base=int(re.search(r"CR3=([0-9a-fA-F]+)",s)[1],16)-5*PAGE
    require(PAGE<=base<128*1024*1024-17*PAGE,"base fisica")
    def ram(pa,size):
        require(0<pa<=128*1024*1024-size and size<=POOL_PAGES*PAGE,"RAM de prueba")
        m.command("pmemsave",val=pa,size=size,filename="memory.bin")
        return (case/"memory.bin").read_bytes()
    pool=m.memory(H+l["pool_pa"])
    origin=m.memory(H+l["pool_source"])
    start,length,kind=struct.unpack("<3Q",ram(origin,24))
    require(start==pool and kind==0 and length>=POOL_PAGES*PAGE and
            pool%PAGE==0 and (pool+POOL_PAGES*PAGE<=base or pool>=base+17*PAGE),"pool fisico")
    table=struct.unpack("<512Q",ram(base+l["client_pt"],PAGE))
    flag=0 if stage=="closed" else 7 if stage=="writer" else 5
    for i in range(PIXEL_PAGES):
        want=(pool+(1+i)*PAGE)|NX|flag if flag else 0
        require(table[i+4]&~0x60==want,f"hoja {i} de {stage}: {table[i+4]:#x}")
    require(table[3]==0 and not any(table[254:]),"guarda del prestamo")
    debug=(case/"debug.log").read_text("ascii")
    if stage=="closed":
        require(debug=='KMZ' and ram(pool,POOL_PAGES*PAGE)==bytes(POOL_PAGES*PAGE),
                "cierre o limpieza")
        require(m.memory(H+l["created"])==m.memory(H+l["dropped"])==2 and
                m.memory(H+l["answered"])==2,"reapertura no probada")
    return dict(debug=debug,frame_pages=PIXEL_PAGES,flags=flag)


def main():
    p=Path(tempfile.mkdtemp(prefix="frame-lease-",dir=ROOT/"build/host")).relative_to(ROOT)
    print(p,flush=True)
    raw,l,budget=assemble(p/"build")
    repeated,names,again=assemble(p/"repeat")
    require((raw,l,budget)==(repeated,names,again),"variante no reproducible")
    cpu=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    cpu.detail=True
    start=l["map_services.candidate"]
    spec=[i for i in cpu.disasm(raw[offset(start):offset(l["aux_end"])],start)
          if i.mnemonic=="cmp" and i.op_str=="qword ptr [rsi + 8], 0xfb000"]
    require(len(spec)==1 and spec[0].imm_size==4,"limite de reserva no verificable")
    bound=offset(spec[0].address)+spec[0].imm_offset
    cases={}
    for name,label in (("writer","factory.mapped"),("reader","run_worker.initial"),("closed",None),("no_pool",None)):
        binary=raw
        if name=="no_pool":
            binary=raw[:bound]+struct.pack("<I",0x7fffffff)+raw[bound+4:]
        if label is not None:
            at=offset(l[label])
            require(raw[at]!=0xf4,"punto de captura")
            binary=raw[:at]+b"\xf4"+raw[at+1:]
        cases[name]=boot((p/name).resolve(),binary,lambda m,c,proc:observe(m,c,l,name))
        print(name,cases[name],flush=True)
    (p/"report.json").write_text(json.dumps(dict(state="qemu",experimental=True,frame_bytes=250*PAGE,
        dma=False,display=False,engine=False,critical_bytes=budget[0],aux_bytes=budget[1],
        image_sha256=sha256(raw),cases=cases),indent=2)+"\n","ascii",newline="\n")
    print("GREEN QEMU: 250 hojas RW/NX y R/NX, dos generaciones y retiro completo.")


if __name__=="__main__":
    main()
