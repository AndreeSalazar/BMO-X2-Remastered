"""Dos bandas de un cuadro Freedoom en dos contextos CPL3, solo Q35."""
import argparse
import json
import struct
import tempfile
import time
from pathlib import Path

import capstone as cs

from tools.amd.audio_pair import overlay_source
from tools.amd import frame_bands_layout as layout
from tools.amd.pair_bench import machine, pages
from tools.amd.pair_contract import CLIENT, DIR, PAIR, analyze, assemble
from tools.doom.doom_color import reference
from tools.input.input_bench import boot
from tools.platform.platform_contract import H, LLVM, PAGE, ROOT, require, run, sha256

SOURCE="ring3/services/frame_bands_smp.rs"
PH=struct.Struct("<II6Q")
NX=1<<63
INPUT_FIRST, DRAFT_FIRST, FRONT_FIRST, LIMIT=30,32,34,36
PIXELS=800*4
OLD=bytes([0x5a])*2*PAGE

# Entradas 4/5 de ambos: misma semilla R/NX. Entrada 6: borrador
# exclusivo. Solo A puede leer el borrador de B y escribir el frente.
EXTRA={19:{4:(30,5),5:(31,5),6:(32,7),7:(33,5),8:(34,7),9:(35,7)},
       23:{4:(30,5),5:(31,5),6:(33,7)}}


def baseline(folder):
    image,labels,deps,client=assemble(folder)
    analyze(image,labels,deps,client)
    return image,labels,client


def build(folder, word, mode, base, full):
    normal,old_labels,old_client=base
    folder.mkdir()
    input_pages=layout.INPUT_PAGES if full else 2
    draft_pages=2*layout.BAND_PAGES if full else 2
    front_pages=layout.OLD_PAGES if full else 2
    limit=layout.LIMIT if full else LIMIT
    ram=256 if full else 128
    draft_first=INPUT_FIRST+input_pages
    old=OLD if not full else bytes([0x5a])*front_pages*PAGE
    (folder/"source.bin").write_bytes(word.ljust(input_pages*PAGE,b"\0"))
    (folder/"front.bin").write_bytes(old)
    asset=folder/"assets.asm"
    asset.write_text(f"""section .pixels_ro progbits alloc noexec nowrite align=4096
incbin "source.bin"
section .pixels_rw progbits alloc noexec write align=4096
times {draft_pages*PAGE} db 0
incbin "front.bin"
""","ascii")
    ld=(ROOT/(PAIR+"boot.ld")).read_text("ascii")
    ld=ld.replace("    policy PT_LOAD FLAGS(5);","""    policy PT_LOAD FLAGS(5);
    pixels_ro PT_LOAD FLAGS(4);
    pixels_rw PT_LOAD FLAGS(6);""").replace("    /DISCARD/", """    . = _start + 30*4096;
    .pixels_ro : { *(.pixels_ro) } :pixels_ro
    .pixels_rw : { *(.pixels_rw) } :pixels_rw
    /DISCARD/""")
    link=folder/"bands.ld"
    link.write_text(ld,"ascii")
    overlay_source(folder,PAIR+"entry.inc",("%define USER_DEPTH 80","%define USER_DEPTH 3072"))
    overlay_source(folder,DIR+"local/map.inc",("128*1024*1024-28*PAGE",f"{ram}*1024*1024-{limit}*PAGE"))
    overlay_source(folder,PAIR+"context.inc",("add rax, 50000000","add rax, 250000000"))
    overlay_source(folder,PAIR+"gate.inc",("    mov [rdi+16], rax\n%ifdef AMD_SURFACE",
         "    mov [rdi+16], rax\n    jmp bands_unmap\nbands_unmapped:\n%ifdef AMD_SURFACE"))
    lines=["bands_map:"]
    if full:
        lines.extend(layout.map_code())
    else:
        for leaf,items in EXTRA.items():
            side="low_a" if leaf==19 else "low_b"
            for index,(phys,rights) in items.items():
                lines.extend((f"    lea rax, [rbx+{phys}*PAGE+{rights}]","    bts rax, 63",
                              f"    mov [{side}+2*PAGE+{index*8}], rax"))
    lines.extend(("    jmp bands_mapped","bands_unmap:"))
    if full:
        lines.extend(layout.unmap_code())
    else:
        lines.extend(f"    mov [rdi+{i*8}], rax" for i in range(4,10))
    lines.append("    jmp bands_unmapped")
    overlay_source(folder,PAIR+"memory.inc",("    loop .space",
        "    loop .space\n    jmp bands_map\nbands_mapped:"))
    p=folder/(PAIR.removeprefix("kernel/")+"memory.inc")
    with p.open("a",encoding="ascii",newline="\n") as f:
        f.write("\nsection .policy progbits alloc exec nowrite align=4096\n"+"\n".join(lines)+"\nsection .text\n")
    cfg=[] if mode=="ok" else ["--cfg",mode+"_receipt"]
    if full:
        cfg.extend(("--cfg","full_frame"))
    obj=folder/"client.o"
    run("rustc",*cfg,"--target=x86_64-unknown-none","--edition=2024","--crate-type=lib",
        "-Dwarnings","-Copt-level=2","-Cpanic=abort","-Cno-redzone=yes",
        "-Crelocation-model=static","-Cjump-tables=no",f"--emit=obj={obj}",SOURCE)
    elf=folder/"client.elf"
    run(LLVM/"ld.lld.exe","-m","elf_x86_64","--defsym=base=0x400000","-T",CLIENT,
        "--gc-sections","--no-undefined",obj,"-o",elf)
    raw=folder/"pair.bin"
    run(LLVM/"llvm-objcopy.exe","-O","binary",elf,raw)
    client=raw.read_bytes()
    require(16<len(client)<=PAGE and client[:16]==old_client[:16],"marco CPL3")
    cpu=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    size=next(int(p[1]) for line in run(LLVM/"llvm-size.exe","-A",elf).splitlines()
              if (p:=line.split()) and p[0]==".text")
    ops=list(cpu.disasm(client[16:16+size],0x400010))
    require(sum(i.size for i in ops)==size and not {"hlt","cli","sti","in","out","rdmsr",
            "wrmsr","syscall","sysenter","int","iret","iretq","lgdt","lidt","cpuid"}
            & {i.mnemonic for i in ops},"RX cliente no auditable")
    asset_obj,asm=folder/"assets.o",folder/"kernel.o"
    args=("-I",folder.as_posix()+"/")
    run("nasm","-f","elf64",*args,"-o",asset_obj,asset)
    run("nasm","-Wall","-Werror","-w-reloc-rel-dword","-DAMD_MASTER=1","-DAMD_LOCAL=1",
        "-DAMD_PAIR=1",*args,"-I","kernel/","-f","elf64","-MD",folder/"kernel.d",
        DIR+"bootstrap/boot.asm","-o",asm)
    deps=(folder/"kernel.d").read_text("ascii")
    for file in ("pair/memory.inc","pair/gate.inc","pair/context.inc","pair/entry.inc","local/map.inc"):
        name=DIR.removeprefix("kernel/")+file
        require((folder/name).as_posix() in deps,"overlay ausente "+name)
    args=(LLVM/"ld.lld.exe","-T",link,"-z","max-page-size=4096","--build-id=none",asm,asset_obj)
    sym,entry=folder/"symbols.elf",folder/"entry.elf"
    run(*args,"-o",sym)
    run(*args,"--strip-all","-o",entry)
    image=entry.read_bytes()
    labels={name:int(addr,16)-H for line in run(LLVM/"llvm-nm.exe","-n",sym).splitlines()
            if (p:=line.split()) and len(p)==3 for addr,kind,name in [p] if kind.lower()!="a"}
    require(all(labels[k]==old_labels[k] for k in ("slots","root_pa","stack_a","stack_b")),"testigos movidos")
    require(struct.unpack_from("<H",image,56)[0]==7,"segmentos")
    headers=[PH.unpack_from(image,64+i*PH.size) for i in range(7)]
    old=[PH.unpack_from(normal,64+i*PH.size) for i in range(5)]
    for i,(a,b) in enumerate(zip(headers,old)):
        require(a[:2]==b[:2] and a[3:5]==b[3:5] and a[-1]==b[-1],"perfil base fuera de contrato")
        if i in (1,3):
            require(a[5:]==b[5:],"ampliacion de datos supervisor")
        if i in (0,4):
            code=image[a[2]:a[2]+a[5]]
            require(a[5]<=PAGE and sum(x.size for x in cpu.disasm(code,a[3]))==len(code),"RX supervisor")
    for h,first,num,flags in zip(headers[5:],(INPUT_FIRST,draft_first),(input_pages,draft_pages+front_pages),(4,6)):
        require(h[:2]==(1,flags) and h[3:]==(H+first*PAGE,H+first*PAGE,num*PAGE,num*PAGE,PAGE),
                "permiso o rango de segmento de ensayo")
    return image,labels,len(client)


def observe(m, case, labels, mode, source, expected, full):
    limit=layout.LIMIT if full else LIMIT
    ram=256 if full else 128
    until=time.monotonic()+8
    while True:
        status=m.memory(H+labels["stack_a"]+8)
        second=m.memory(H+labels["stack_b"])
        if status and second: break
        require(time.monotonic()<until,"sin recibo de banda: "+(case/"debug.log").read_text("ascii")+
                f" estado={status}/{second}")
        time.sleep(.002)
    m.command("stop")
    root=m.memory(H+labels["root_pa"])
    base=root-13*PAGE
    require(base%PAGE==0 and PAGE<=base<=ram*1024*1024-limit*PAGE,"raices")
    m.command("pmemsave",val=base,size=limit*PAGE,filename="bands.bin")
    raw=(case/"bands.bin").read_bytes()
    clean=bytearray(raw[:28*PAGE])
    for leaf,small in EXTRA.items():
        items=layout.ptes(leaf) if full else small
        for index in items:
            at=leaf*PAGE+index*8
            word=struct.unpack_from("<Q",raw,at)[0]
            phys,rights=items[index]
            want=NX|(base+phys*PAGE+rights)
            require(word&~0x60==want,"mapeo de banda")
            clean[at:at+8]=bytes(8)
    pages(clean,base,True)
    require(struct.unpack_from("<Q",raw,labels["stack_a"]+16)[0]==1,"no se compartio la banda pendiente")
    require(status==dict(ok=1,stale=2,missing=3)[mode],"resultado de recibo")
    if full:
        require(raw[INPUT_FIRST*PAGE:layout.DRAFT_FIRST*PAGE]==source,"origen cambiado")
        slot=layout.BAND_PAGES*PAGE
        drafts=raw[layout.DRAFT_FIRST*PAGE:layout.OLD_FIRST*PAGE]
        rendered=drafts[:layout.BAND_BYTES]+drafts[slot:slot+layout.BAND_BYTES]
        require(not any(drafts[layout.BAND_BYTES:slot]+drafts[slot+layout.BAND_BYTES:]),
                "relleno de banda alterado")
        old=raw[layout.OLD_FIRST*PAGE:layout.LIMIT*PAGE]
        require(old==bytes([0x5a])*layout.OLD_PAGES*PAGE,"frente anterior alterado")
        front_id=struct.unpack_from("<Q",raw,labels["stack_a"]+24)[0]
        require(front_id==int(mode=="ok"),"descriptor publicado antes del recibo")
        fronts=rendered if front_id else old
    else:
        require(raw[INPUT_FIRST*PAGE:DRAFT_FIRST*PAGE]==source.ljust(2*PAGE,b"\0"),"origen cambiado")
        rendered=b"".join(raw[n*PAGE:n*PAGE+PIXELS] for n in range(DRAFT_FIRST,FRONT_FIRST))
        fronts=raw[FRONT_FIRST*PAGE:LIMIT*PAGE]
        if mode=="ok":
            front=b"".join(fronts[n*PAGE:n*PAGE+PIXELS] for n in (0,1))
            require(front==expected and
                    all(fronts[n*PAGE+PIXELS:(n+1)*PAGE]==OLD[:PAGE-PIXELS] for n in (0,1)),
                    "frente publicado fuera de contrato")
        else:
            require(fronts==OLD,"frente anterior alterado")
    require(rendered==expected,"salida privada distinta del oraculo")
    for ap in (2,4):
        slot=labels["slots"]+ap*PAGE
        require(struct.unpack_from("<I",raw,slot+192)[0]==ap,"LAPIC no coincide")
    return dict(published=status==1, receipt_status=status, draft_sha256=sha256(rendered),
                front_sha256=sha256(fronts), two_private_maps=True, shared_pending_band=1, workers=[2,4])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full",action="store_true",help="Validar el cuadro completo en dos mitades")
    full=parser.parse_args().full
    source,rgb,frame_hash=reference()
    sample=source if full else source[:2*640*4]
    # El oraculo completo ya escala Y. Las filas destino 1 y 2
    # corresponden a las filas fuente 0 y 1.
    visible=rgb if full else rgb[800*3:3*800*3]
    expected=bytearray(len(visible)//3*4)
    expected[0::4],expected[1::4],expected[2::4]=visible[2::3],visible[1::3],visible[0::3]
    folder=Path(tempfile.mkdtemp(prefix="bands-smp-",dir=ROOT/"build/host")).relative_to(ROOT)
    print(folder,flush=True)
    host_test=folder/"share-test.exe"
    run("rustc","--edition=2024","-Dwarnings","--test","ring3/services/band_share.rs",
        "-o",host_test)
    print(run(host_test.resolve()),flush=True)
    base=baseline(folder/"baseline")
    cases={}

    def config(args,name,bridge):
        args=machine(args,name,bridge)
        if full:
            args[args.index("-m")+1]="256M"
        return args

    for mode in ("ok","stale","missing"):
        image,labels,size=build(folder/mode,sample,mode,base,full)
        check=lambda m,c,p:observe(m,c,labels,mode,sample,expected,full)
        cases[mode]=boot((folder/(mode+"-run")).resolve(),image,check,configure_machine=config)
        cases[mode].update(elf_sha256=sha256(image),client_bytes=size)
        print(mode,cases[mode],flush=True)
    report=dict(state="qemu",workload="freedoom_full" if full else "freedoom_two_rows",source_sha256=frame_hash,
                pixels=len(expected)//4,publication="descriptor" if full else "copy",guest_ram_mib=256 if full else 128,live_game=False,physical_timing=False,cases=cases)
    (folder/"report.json").write_text(json.dumps(report,indent=2)+"\n","ascii")
    print("GREEN Q35 SMP: dos bandas CPL3, recibo viejo o ausente conserva frente")


if __name__=="__main__":
    main()
