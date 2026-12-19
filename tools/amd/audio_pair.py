"""Audio Ring 3 en dos contextos SMP, solo QEMU y sin Doom."""
import json
import struct
import tempfile
import time
from pathlib import Path

import capstone as cs

from tools.amd.pair_bench import machine, pages
from tools.amd.pair_contract import DIR, PAIR, CLIENT, analyze, assemble
from tools.core.qmp import registers
from tools.input.input_bench import boot
from tools.platform.platform_contract import H, LLVM, PAGE, ROOT, require, run, sha256

SOURCE="ring3/services/audio_pair.rs"
PH=struct.Struct("<II6Q")
USER=0x400000


def build(folder):
    base,labels,deps,normal=assemble(folder/"baseline")
    analyze(base,labels,deps,normal)
    work=folder/"probe"
    work.mkdir()
    src=ROOT/(PAIR+"entry.inc")
    original=src.read_text("ascii")
    old="%define USER_DEPTH 80"
    require(original.count(old)==1,"presupuesto de pila base")
    overlay=work/(PAIR.removeprefix("kernel/")+"entry.inc")
    overlay.parent.mkdir(parents=True)
    overlay.write_text(original.replace(old,"%define USER_DEPTH 3072"),"ascii",newline="\n")
    o=work/"audio.o"
    run("rustc","--edition=2024","--target=x86_64-unknown-none","--crate-type=lib",
        "-Copt-level=2","-Cpanic=abort","-Cno-redzone=yes","-Crelocation-model=static",
        "-Cjump-tables=no","-Dwarnings",f"--emit=obj={o}",SOURCE)
    elf=work/"client.elf"
    run(LLVM/"ld.lld.exe","-m","elf_x86_64","--defsym=base=0x400000","-T",CLIENT,
        "--gc-sections","--no-undefined",o,"-o",elf)
    raw=work/"pair.bin"
    run(LLVM/"llvm-objcopy.exe","-O","binary",elf,raw)
    client=raw.read_bytes()
    require(client[:16]==normal[:16] and len(client)<=PAGE,"marco del cliente audio")
    # El servicio conserva la unica puerta. El rodata no se disensambla.
    cpu=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    text_size=next(int(p[1]) for ln in run(LLVM/"llvm-size.exe","-A",elf).splitlines()
                   if (p:=ln.split()) and p[0]==".text")
    instructions=list(cpu.disasm(client[16:16+text_size],USER+16))
    forbidden={"hlt","cli","sti","in","out","rdmsr","wrmsr","syscall","sysenter","int",
               "iret","iretq","lgdt","lidt","cpuid"}
    require(sum(x.size for x in instructions)==text_size and
            not forbidden&{i.mnemonic for i in instructions},"RX del cliente audio")
    asm=work/"kernel.o"
    run("nasm","-Wall","-Werror","-w-reloc-rel-dword","-DAMD_MASTER=1","-DAMD_LOCAL=1","-DAMD_PAIR=1",
        "-I",work.as_posix()+"/","-I","kernel/","-f","elf64","-MD",work/"kernel.d",DIR+"bootstrap/boot.asm","-o",asm)
    require(overlay.as_posix() in (work/"kernel.d").read_text("ascii"),"no se uso el marco QEMU")
    kernel=work/"entry.elf"
    elf_symbols=work/"symbols.elf"
    args=(LLVM/"ld.lld.exe","-T",PAIR+"boot.ld","-z","max-page-size=4096",
          "--build-id=none",asm)
    run(*args,"-o",elf_symbols)
    run(*args,"--strip-all","-o",kernel)
    positions={}
    for line in run(LLVM/"llvm-nm.exe","-n",elf_symbols).splitlines():
        addr,kind,name=line.split()
        if kind.lower()!="a":
            positions[name]=int(addr,16)-H
    image=kernel.read_bytes()
    before=[PH.unpack_from(base,64+i*PH.size) for i in range(5)]
    after=[PH.unpack_from(image,64+i*PH.size) for i in range(5)]
    require(all(a[:5]==b[:5] and a[-1]==b[-1] for a,b in zip(before,after))
            and before[1]==after[1] and before[3]==after[3]
            and after[2][5:7]==(len(client),len(client)) and after[2][1]==4,
            "perfil QEMU altero el mapa de Ring 0")
    for idx,end in ((0,"code_end"),(4,"policy_end")):
        off,va,span=after[idx][2],after[idx][3],after[idx][5]
        old_off,old_va,old_span=before[idx][2],before[idx][3],before[idx][5]
        old=list(cpu.disasm(base[old_off:old_off+old_span],old_va))
        new=list(cpu.disasm(image[off:off+span],va))
        require(sum(i.size for i in new)==span and span<=PAGE and
                [i.mnemonic for i in old]==[i.mnemonic for i in new] and
                positions[end]==va-H+span,"politica del supervisor distinta: "+end)
    require(all(positions[name]==labels[name] for name in ("slots","root_pa","stack_a","stack_b")),
            "testigos desplazados")
    return image,positions,client


def observe(m,c,p,l):
    limit=time.monotonic()+5
    read=lambda pos:m.memory(H+pos)
    while read(l["stack_b"])!=8:
        if time.monotonic()>=limit:
            for cpu_id in (2,4):
                offset=l["slots"]+cpu_id*PAGE
                print(cpu_id,registers(m,cpu_id)[:510])
                print({i:hex(read(offset+i)) for i in (64,112,120,128,136,144,152,160,168,200,232)})
            raise ValueError("no avanzo el consumidor: "+(c/"debug.log").read_text("ascii"))
        time.sleep(.002)
    m.command("stop")
    root=read(l["root_pa"])
    base=root-13*PAGE
    require(base%PAGE==0 and PAGE<=base<=128*1024*1024-28*PAGE,"raices SMP")
    m.command("pmemsave",val=base,size=28*PAGE,filename="audio-pair.bin")
    raw=(c/"audio-pair.bin").read_bytes()
    pages(raw,base,True)
    fields=lambda cpu,n,k="I":struct.unpack_from("<"+k,raw,l["slots"]+PAGE*cpu+n)[0]
    require(fields(2,152)==3 and fields(4,152)==12 and fields(4,204)>=500_000,
            "llamadas o espera del consumidor")
    require(read(l["stack_a"])==0x50524f44,"productor no suspendio sus envios")
    proof=[]
    for i in range(8):
        peaks,frame=struct.unpack_from("<QQ",raw,l["stack_b"]+16+i*16)
        expected=32512 if i<3 else 0
        require(peaks==(32512<<32)|expected and frame==(32512<<16)|expected,
                "pistas no independientes en bloque "+str(i))
        proof.append([peaks&0xffffffff,peaks>>32])
    cpl=[]
    for idx in (2,4):
        live="CPL=3" in registers(m,idx)
        saved=fields(idx,240,"Q")
        require(fields(idx,184,"B")==1 and (live or USER<=saved<USER+PAGE),
                "sin contexto CPL3 activo")
        cpl.append("live" if live else "saved")
    return dict(state="qemu",game=False,producer_lapic=2,consumer_lapic=4,producer_calls=3,
                waits=8,frame_count=1920,track_peaks=proof,contexts=cpl,mixer="rust",device=False)


def main():
    folder=Path(tempfile.mkdtemp(prefix="audio-pair-",dir=ROOT/"build/host")).relative_to(ROOT)
    print(folder,flush=True)
    image,l,client=build(folder)
    row=boot((folder/"run").resolve(),image,lambda m,c,p:observe(m,c,p,l),configure_machine=machine)
    row.update(elf_sha256=sha256(image),client_bytes=len(client),client_sha256=sha256(client))
    (folder/"report.json").write_text(json.dumps(row,indent=2)+"\n","ascii")
    print("GREEN audio CPL3: ocho bloques con productor detenido",row)


if __name__=="__main__":
    main()
