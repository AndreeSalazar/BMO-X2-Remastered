"""IWAD real R/NX: primer consumidor dentro de Ring 3, solo QEMU."""
import argparse
import json
import os
import re
import struct
import tempfile
import time
from pathlib import Path

import capstone as cs
from tools.desktop.display_bench import machine, observe
from tools.desktop.display_contract import (CLIENT, KERNEL, USER, assemble, analyze, decode,
                                            inspect_ops, stack_depth)
from tools.doom.doom_host import LAB, IWAD
from tools.doom.native_c import (WAD_STDIO,compile_guest,compile_wad,display_client_script)
from tools.input.input_bench import boot
from tools.platform.platform_contract import H, LLVM, PAGE, ROOT, require, run, sha256

PH = struct.Struct("<II6Q")
SOURCE = "ring3/desktop/doom/doom_iwad.rs"
WAD = LAB/"freedoom-0.13.0/freedoom-0.13.0/freedoom2.wad"
NX = 1<<63
FIRST = 4
LIMIT = 32*1024*1024
RAM = 256*1024*1024
HEADER = b"P6\n800 600\n255\n"


def asset_machine(args,name,bridge):
    args = machine(args,name,bridge)
    args[args.index("-m")+1] = "256M"
    return args


def rust_client(folder, length, reader="rust", *, source=SOURCE, cfg=(), extra_objects=(), exports=()):
    c_mode = [] if reader=="rust" else ["--cfg",{"c":"bmo_c_reader","stdio":"bmo_c_stdio"}[reader]]
    objects = ([compile_wad(folder)] if c_mode else [])+list(extra_objects)
    if reader=="stdio":
        objects.extend(compile_guest(folder,f"tools/doom/{name}.c","-DBMO_STDIO_FIXTURE")
                       for name in ("wad_stdio","wad_stdio_probe"))
    old = os.environ.get("BMO_ASSET_BYTES")
    try:
        os.environ["BMO_ASSET_BYTES"] = str(length)
        run("rustc",*c_mode,*cfg,"--target=x86_64-unknown-none","--edition=2024","-Dwarnings",
            "--crate-type=staticlib","-Copt-level=s","-Cpanic=abort","-Crelocation-model=static",
            "-Cno-redzone=yes","-Cjump-tables=no","-Clto=fat",source,"-o",folder/"user.a")
    finally:
        if old is None:
            os.environ.pop("BMO_ASSET_BYTES",None)
        else:
            os.environ["BMO_ASSET_BYTES"] = old
    elf = folder/"user.elf"
    run(LLVM/"ld.lld.exe","-m","elf_x86_64","-T",display_client_script(folder),"--gc-sections",
        "--build-id=none",folder/"user.a",*objects,"-o",elf)
    run(LLVM/"llvm-objcopy.exe","-O","binary",elf,folder/"user.bin")
    raw = (folder/"user.bin").read_bytes()
    sizes = {p[0]:list(map(int,p[1:])) for line in run(LLVM/"llvm-size.exe","-A",elf).splitlines()
             if (p:=line.split()) and p[0].startswith(".") and not p[0].startswith(".debug")}
    text_n = sizes.get(".text",[0,0])[0]
    layout = {".text":[text_n,USER]}
    if ".rodata" in sizes:
        layout[".rodata"]=[len(raw)-3*PAGE,USER+3*PAGE]
    require(29<=text_n<=3*PAGE and len(raw)<=4*PAGE and sizes==layout and
            not any(raw[text_n:3*PAGE]) and (raw[:12]+raw[16:29]).hex()==
            "57524889f74889d64889cae85e5f89c2b8010000000f050f0b","cliente RX y constantes R/NX")
    cpu = cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    cpu.detail = True
    ops = decode(cpu,raw[:text_n],USER,CLIENT|{"setb","adc","setl","jno"})
    if c_mode or exports:
        symbols = run(LLVM/"llvm-nm.exe","--defined-only",elf)
        names = set(exports) | ({"bmo_wad_bind","bmo_wad_read"} if c_mode else set())
        if reader=="stdio":
            names |= WAD_STDIO
        require(names<={line.split()[-1] for line in symbols.splitlines() if " T " in line},
                "proveedor C no enlazado")
    sites,edges = inspect_ops(ops,True,raw)
    require(stack_depth(ops,edges)<PAGE and
            [i.address for i in ops if i.mnemonic=="syscall"]==[USER+25],"salida de usuario")
    (folder/"user.bin").write_bytes(raw.ljust(4*PAGE,b"\0"))
    return raw,sites


def image(folder, seed, normal, normal_labels):
    require(12<=len(seed)<=LIMIT,"longitud de activo")
    pages = (len(seed)+PAGE-1)//PAGE
    tables = (pages+511)//512
    (folder/"asset.bin").write_bytes(seed)
    original = (ROOT/"kernel/display/display.ld").read_text("ascii")
    tail = "    /DISCARD/"
    require(original.count(tail)==1 and original.count("buffers PT_LOAD FLAGS(6);")==1,
            "script de display distinto")
    script = original.replace("buffers PT_LOAD FLAGS(6);",
                              "buffers PT_LOAD FLAGS(6);\n    read_tables PT_LOAD FLAGS(6);\n    read_data PT_LOAD FLAGS(4);")
    script = script.replace(tail,'''    .asset_tables ALIGN(4096) (NOLOAD) : { *(.asset_tables) } :read_tables
    .asset ALIGN(4096) : { *(.asset) } :read_data
'''+tail)
    (folder/"asset.ld").write_text(script,"ascii",newline="\n")
    run("nasm",f"-DASSET_BYTES={len(seed)}","-Wall","-Werror","-w-reloc-rel-dword",
        "-w-reloc-abs-qword","-I","kernel/","-I",folder.as_posix()+"/","-f","elf64",
        "kernel/display/boot.asm","-o",folder/"kernel.o")
    opts = [LLVM/"ld.lld.exe","-T",folder/"asset.ld","-z","max-page-size=4096",
            "--build-id=none",folder/"kernel.o"]
    run(*opts,"-o",folder/"symbols.elf")
    run(*opts,"--strip-all","-o",folder/"entry.elf")
    labels = {}
    for ln in run(LLVM/"llvm-nm.exe","-n",folder/"symbols.elf").splitlines():
        addr,kind,name = ln.split()
        if kind.lower()!="a":
            labels[name] = int(addr,16)-H
    raw = (folder/"entry.elf").read_bytes()
    code = raw[PAGE:PAGE+labels["code_end"]]
    require(struct.unpack_from("<6H",raw,52)[:3]==(64,56,6) and len(code)<=PAGE,"ELF y presupuesto")
    for n,(flags,va,files,span) in enumerate((
            (5,0,len(code),len(code)),(6,PAGE,540,13*PAGE),(4,14*PAGE,4*PAGE,4*PAGE),
            (6,18*PAGE,0,471*PAGE),(6,489*PAGE,0,tables*PAGE),
            (4,(489+tables)*PAGE,pages*PAGE,pages*PAGE))):
        type_,access,off,v,p,f,m,align = PH.unpack_from(raw,64+n*56)
        require((type_,access,v,p,f,m,align)==(1,flags,H+va,H+va,files,span,PAGE)
                and off%PAGE==0 and off+f<=len(raw),"segmento "+str(n))
        if n==5:
            require(raw[off:off+files]==seed.ljust(files,b"\0"),"activo distinto")
    require(labels["map_read_asset"]>normal_labels["stop"] and
            labels["asset_pt"]==489*PAGE and labels["asset_start"]==(489+tables)*PAGE
            and labels["asset_end"]==(489+tables+pages)*PAGE,"posicion de reserva")
    cpu = cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    cpu.detail = True
    ops = decode(cpu,code,0,KERNEL)
    start = labels["map_read_asset"]
    added = [i for i in ops if i.address>=start]
    require(all(i.mnemonic not in {"out","wrmsr","rdmsr","iretq","retfq","hlt","sti"}
                and "cr" not in i.op_str.replace("cr3","") for i in added),"nueva autoridad")
    require(sum(i.mnemonic=="stosq" for i in added)==2 and
            [i.operands[1].imm for i in added if i.mnemonic=="mov" and i.op_str.startswith("ecx, ")]
            ==[tables,pages],"limite de tablas")
    base = normal[PAGE:PAGE+normal_labels["code_end"]]
    return raw,labels,dict(kernel_sha256=sha256(code),baseline_kernel_sha256=sha256(base),
                           code_bytes=len(code),added_bytes=len(code)-len(base),
                           pages=pages,tables=tables)


def oracle(wad):
    magic,count,at = struct.unpack_from("<4sII",wad)
    require(magic==b"IWAD" and 12<=at<=len(wad) and count<=(len(wad)-at)//16,"IWAD en host")
    entries = list(struct.iter_unpack("<II8s",wad[at:at+16*count]))
    require(all(pos+size<=len(wad) for pos,size,_ in entries),"entradas fuera de rango")
    ix = next(i for i,(_,size,name) in enumerate(entries) if not size and name==b"MAP01\0\0\0")
    old = {name.rstrip(b"\0"):(offset,length) for offset,length,name in entries[ix+1:ix+11]}
    pos,n = old[b"VERTEXES"]
    _,length = old[b"LINEDEFS"]
    digest = 0
    for point, in struct.iter_unpack("<I",wad[pos:pos+n]):
        digest = (((digest<<1)|(digest>>31))+point)&0xffffffff
    receipt = [count,ix,n//4,length//14,digest]
    shape = bytearray(800*600*3)
    for i,value in enumerate(receipt):
        shape[i*6:i*6+6] = (value&0xffffff).to_bytes(3,"big")+(value>>24).to_bytes(3,"big")
    points = list(struct.iter_unpack("<hh",wad[pos:pos+n]))
    x1,y1 = map(min,zip(*points))
    x2,y2 = map(max,zip(*points))
    span = max(1,x2-x1,y2-y1)
    projected = [(160+(x-x1)*479//span,60+(y2-y)*479//span) for x,y in points]
    p,count = old[b"LINEDEFS"]
    for i in range(p,p+count,14):
        a,b = struct.unpack_from("<HH",wad,i)
        x,y = projected[a]
        ex,ey = projected[b]
        dx,dy = abs(ex-x),abs(ey-y)
        xdir = 1 if x<ex else -1
        ydir = 1 if y<ey else -1
        balance = dx-dy
        while True:
            index = 3*(800*y+x)
            shape[index:index+3] = bytes.fromhex("66f2cb")
            if (x,y)==(ex,ey):
                break
            old = balance
            if 2*old >= -dy:
                x += xdir
                balance -= dy
            if 2*old <= dx:
                y += ydir
                balance += dx
    return receipt,bytes(shape)


def live_map(m,case,l,contract):
    end = time.monotonic()+12
    while not (case/"debug.log").read_bytes().startswith(b"."):
        require(time.monotonic()<end,"no se publico el recibo")
        time.sleep(.005)
    m.command("stop")
    regs = m.command("human-monitor-command",**{"command-line":"info registers"})
    base = int(re.search(r"CR3=([0-9a-fA-F]+)",regs)[1],16)-6*PAGE
    require(PAGE<=base<=RAM-l["asset_end"],"reserva de arranque")
    for label,count,out in (("low_l2",1,"low.bin"),("asset_pt",contract["tables"],"pt.bin")):
        m.command("pmemsave",val=base+l[label],size=count*PAGE,filename=out)
    dirs = struct.unpack("<512Q",(case/"low.bin").read_bytes())
    for i,pde in enumerate(dirs):
        if i==2:
            expected=base+l["low_pt"]+7
        elif FIRST<=i<FIRST+contract["tables"]:
            expected=NX+base+l["asset_pt"]+(i-FIRST)*PAGE+7
        else:
            expected=0
        require(pde&~(0x20 if expected else 0)==expected,"rama publicada "+str(i))
    ptes = (case/"pt.bin").read_bytes()
    for i,(pte,) in enumerate(struct.iter_unpack("<Q",ptes)):
        want = NX+base+l["asset_start"]+i*PAGE+5 if i<contract["pages"] else 0
        require(pte&~(0x20 if want else 0)==want,"activo sin R/NX "+str(i))
    m.command("cont")


def pixel_words(raw):
    require(raw.startswith(HEADER) and len(raw)==len(HEADER)+800*600*3,"recibo rgb")
    data = raw[len(HEADER):]
    return [int.from_bytes(data[i:i+3],"big")|(int.from_bytes(data[i+3:i+6],"big")<<24)
            for i in range(0,30,6)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--c-reader",dest="reader",action="store_const",const="c",
                       help="usar el lector C del motor en Ring 3")
    modes.add_argument("--stdio",dest="reader",action="store_const",const="stdio",
                       help="abrir el WAD prestado con fopen/fread en Ring 3")
    parser.set_defaults(reader="rust")
    args = parser.parse_args()
    wad = WAD.read_bytes()
    require(sha256(wad)==IWAD,"IWAD no fijado")
    expected,screen = oracle(wad)
    work = Path(tempfile.mkdtemp(prefix="doom-iwad-",dir=ROOT/"build/host")).relative_to(ROOT)
    print(work,flush=True)
    base,base_l,deps,raw = assemble(work/"base")
    pin,sites = analyze(base,base_l,deps,raw)
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    require(pin==manifest["desktop_display"] and
            (ROOT/pin["sites"]).read_bytes()==sites.encode(),"perfil normal distinto")
    stage = work/"link"
    stage.mkdir()
    client,client_sites = rust_client(stage,len(wad),args.reader)
    rows = {}
    # Conserva la longitud y el layout para que el rechazo dependa del invitado.
    at = struct.unpack_from("<I",wad,8)[0]
    line_at = next(p for p,n,key in struct.iter_unpack("<II8s",wad[at:]) if key==b"LINEDEFS")
    for name,seed,status in (
            ("iwad",wad,"S"),
            ("bad_directory",wad[:8]+struct.pack("<I",len(wad)-1)+wad[12:],"D"),
            ("bad_entry",wad[:at]+struct.pack("<II",len(wad)-1,4)+wad[at+8:],"D"),
            ("bad_line",wad[:line_at]+b"\xff\xff"+wad[line_at+2:],"D")):
        blob,l,pin = image(stage,seed,base,base_l)
        case = (work/name).resolve()
        def check(m,c,p):
            if status=="S":
                live_map(m,c,l,pin)
            row = observe(m,c,p,blob,l,status,ram=RAM)
            raw = (c/"screen.ppm").read_bytes()
            require(pixel_words(raw)==(expected if status=="S" else [0]*5),"recibo CPL3")
            require(raw[len(HEADER):]==(screen if status=="S" else bytes(len(screen))),"mapa RGB")
            require(row["turns"]==(1014 if status=="S" else 950),"publicacion o rechazo")
            if status=="S":
                m.command("screendump",filename="mapa01-ring3.png",format="png")
                row["capture_sha256"] = sha256((c/"mapa01-ring3.png").read_bytes())
            return row
        row = boot(case,blob,check,configure_machine=asset_machine)
        require("amdvi_" not in (case/"trace").read_text(),"DMA ajeno")
        rows[name] = row
        print(name,row["debug"],row["turns"],flush=True)
    (work/"report.json").write_text(json.dumps(dict(state="qemu",motor_in_guest=False,
        logical_bytes=len(wad),asset_sha256=IWAD,words=expected,contract=pin,
        wad_reader=args.reader,
        client_sha256=sha256(client),client_sites=client_sites,results=rows),indent=2)+"\n","ascii",newline="\n")
    print("GREEN QEMU: WAD real R/NX, MAP01 y tres corrupciones rechazadas.",expected)


if __name__=="__main__":
    main()
