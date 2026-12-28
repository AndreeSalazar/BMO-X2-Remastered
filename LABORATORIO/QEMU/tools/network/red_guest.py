"""Q35 RED guest: actual Rust HTTP+REDZ in CPL3; no NIC or physical media."""
import argparse
import json
import re
import struct
import tempfile
import time
from pathlib import Path

import capstone as cs
from tools.input.input_bench import boot
from tools.platform.platform_contract import H, LLVM, PAGE, ROOT, require, run, sha256

APP="ring3/network/http/guest/"
ASM="kernel/doom_guest/boot.asm"
LD="kernel/doom_guest/boot.ld"
PH=struct.Struct("<II6Q")
NX=1<<63
RAM=128*1024*1024
STACK=64*1024
VIRTUAL=(0x400000,0x440000,0x480000,0x4a1000,0x4c0000)
PAYLOAD=("guest_code","guest_const","guest_data","guest_stack","guest_wad")
REPORT=ROOT/"Reports/red-guest.json"


def pages(n):
    return (n+PAGE-1)//PAGE


def symbols(path,base=0):
    out={}
    for row in run(LLVM/"llvm-nm.exe","-n",path).splitlines():
        parts=row.split()
        if len(parts)==3 and parts[1].lower()!="a":
            try:
                n=int(parts[0],16)
            except ValueError:
                continue
            if n>=base:out[parts[2]]=n-base
    return out


def compile_app(folder):
    folder.mkdir()
    flags=["rustc","--edition=2024","--target","x86_64-unknown-none","-Copt-level=z",
           "-Cpanic=abort","-Ccodegen-units=1","-Crelocation-model=static","-Dwarnings"]
    redz=folder/"libbmo_redz.rlib";http=folder/"libbmo_red_http.rlib"
    run(*flags,"--crate-name","bmo_redz","--crate-type","rlib","-o",redz,"REDZ/src/lib.rs")
    run(*flags,"--crate-name","bmo_red_http","--crate-type","rlib","--extern",f"bmo_redz={redz}",
        "-L",f"dependency={folder}","-o",http,"ring3/network/http/src/lib.rs")
    archive=folder/"guest.a"
    run(*flags,"--crate-name","red_guest","--crate-type","staticlib",
        "--extern",f"bmo_redz={redz}","--extern",f"bmo_red_http={http}","-L",f"dependency={folder}",
        "-o",archive,APP+"probe.rs")
    stub=folder/"entry.o"
    run("nasm","-f","elf64","-Wall","-Werror","-w-reloc-rel-dword","-o",stub,APP+"entry.asm")
    app=folder/"guest.elf"
    run(LLVM/"ld.lld.exe","-T",APP+"app.ld","-z","max-page-size=4096","--build-id=none",
        "--gc-sections","-o",app,stub,archive)
    raw=app.read_bytes()
    require(raw[:7]==b"\x7fELF\x02\x01\x01","ELF usuario")
    require(struct.unpack_from("<HHIQQ",raw,16)==(2,62,1,VIRTUAL[0],64)
            and struct.unpack_from("<HHH",raw,52)==(64,56,3),"cabecera usuario")
    segs=[]
    for i,flags in enumerate((5,4,6)):
        kind,f,off,va,pa,files,mem,align=PH.unpack_from(raw,64+i*PH.size)
        require((kind,f,va,pa,align)==(1,flags,VIRTUAL[i],VIRTUAL[i],PAGE) and
                off%PAGE==0 and 0<files<=mem and va+pages(mem)*PAGE<=VIRTUAL[i+1]-PAGE
                and off+files<=len(raw),"segmento usuario")
        segs.append((raw[off:off+files],mem))
    l=symbols(app)
    require(l["red_entry"]==VIRTUAL[0] and VIRTUAL[0]<=l["red_done"]<VIRTUAL[0]+len(segs[0][0])
            and VIRTUAL[2]<=l["red_witness"]<=VIRTUAL[2]+len(segs[2][0])-8,"simbolos")
    require(segs[0][0][l["red_done"]-VIRTUAL[0]:l["red_done"]-VIRTUAL[0]+2]==b"\x0f\x0b","UD2")
    require(segs[2][0][l["red_witness"]-VIRTUAL[2]:l["red_witness"]-VIRTUAL[2]+8]==bytes(8),"testigo inicial")
    return segs,l


def envelope(folder,segs,mode):
    """Reuse only the already measured isolated Doom guest supervisor."""
    folder.mkdir()
    for i,(data,_) in enumerate(segs):
        (folder/f"segment-{i}.bin").write_bytes(data)
    # Existing loader names its fifth RO fixture freedoom.wad. This is
    # precisely one synthetic byte, not a WAD or game.
    (folder/"freedoom.wad").write_bytes(bytes([mode]))
    entries=[]
    for va,(_,mem),flag in zip(VIRTUAL[:3],segs,(5,NX+5,NX+7)):
        entries.append((va,pages(mem),flag))
    entries.extend(((VIRTUAL[3],STACK//PAGE,NX+7),(VIRTUAL[4],1,NX+5)))
    directives=dict(USER_ENTRY=VIRTUAL[0],USER_STACK_TOP=VIRTUAL[3]+STACK,WAD_VA=VIRTUAL[4],
                    WAD_BYTES=1,DATA_MAP_BYTES=pages(segs[2][1])*PAGE,
                    DATA_FILE_BYTES=len(segs[2][0]),STACK_MAP_BYTES=STACK)
    (folder/"guest_sizes.inc").write_text("\n".join(f"%define {k} {v}" for k,v in directives.items())+"\n","ascii")
    (folder/"guest_plan.inc").write_text("guest_desc:\n"+"\n".join(
        f"    dq {va//PAGE}, {tag}, {n}, {flag}" for (va,n,flag),tag in zip(entries,PAYLOAD))+"\n","ascii")
    obj=folder/"guest.o"
    run("nasm","-f","elf64","-Wall","-Werror","-w-reloc-rel-dword","-w-reloc-abs-dword","-w-reloc-abs-qword",
        "-I",folder.as_posix()+"/","-I","kernel/","-p",folder/"guest_sizes.inc",ASM,"-o",obj)
    args=[LLVM/"ld.lld.exe","-T",LD,"-z","max-page-size=4096","--build-id=none",obj]
    run(*args,"-o",folder/"symbols.elf")
    run(*args,"--strip-all","-o",folder/"entry.elf")
    l=symbols(folder/"symbols.elf",H)
    raw=(folder/"entry.elf").read_bytes()
    head=PH.unpack_from(raw,64)
    require(head[:2]==(1,5) and head[2]==PAGE and head[3]==H,"RX supervisor")
    spec=json.loads((ROOT/"kernel/manifest.json").read_bytes())["doom_guest"]
    contract_raw=(ROOT/spec["contract"]).read_bytes()
    require(sha256(contract_raw)==spec["sha256"],"contrato supervisor fijado")
    contract=json.loads(contract_raw)
    require(head[5]==contract["critical_rx_bytes"]<=contract["max_critical_rx_bytes"] and
            l["guest_code"]-l["guest_pts"]==contract["guest_page_table_pages"]*PAGE,"presupuesto banco existente")
    cpu=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    ops=list(cpu.disasm(raw[PAGE:PAGE+head[5]],H))
    require(sum(i.size for i in ops)==head[5] and {i.mnemonic for i in ops}==set(contract["allowed"])
            and not any(i.mnemonic=="syscall" for i in ops),"supervisor no coincide")
    require(struct.unpack_from("<3H",raw,52)==(64,PH.size,7),"siete segmentos")
    for i,flags in enumerate((5,6,4,6,4,6,4)):
        typ,f,off,va,pa,files,mem,align=PH.unpack_from(raw,64+i*PH.size)
        require((typ,f,align)==(1,flags,PAGE) and va==pa and files<=mem and off+files<=len(raw),"layout supervisor")
    return raw,l,entries,head[5]


def machine(args,name,bridge):
    require(not bridge and name.startswith("red-"),"solo banco RED")
    # Remove every I/O device from the prior bench except VGA and virtual ESP.
    remove=("amd-iommu","qemu-xhci","usb-kbd","usb-mouse")
    result=[a for i,a in enumerate(args) if not str(a).startswith(remove)
            and not(a=="-device" and str(args[i+1]).startswith(remove))]
    result+=["-nic","none"]
    require("-nodefaults" in result and not any("hostfwd" in str(a) or "passthrough" in str(a) for a in result),"red cerrada")
    return result


def observe(m,case,l,entries,ul,expected):
    until=time.monotonic()+25
    while time.monotonic()<until:
        regs=m.command("human-monitor-command",**{"command-line":"info registers"})
        if "HLT=1" in regs and "CPL=0" in regs:break
        time.sleep(.02)
    else:raise ValueError("no llego al alto")
    debug=(case/"debug.log").read_text("ascii")
    require(debug=="KUT","trampa inesperada "+debug)
    base=int(re.search(r"CR3=([0-9a-fA-F]+)",regs)[1],16)-5*PAGE
    def grab(pa,n,name):
        require(0<pa<pa+n<=RAM,"rango QMP")
        m.command("pmemsave",val=pa,size=n,filename=name)
        b=(case/name).read_bytes();require(len(b)==n,"lectura");return b
    table=grab(base+l["guest_pts"],48*PAGE,"tables.bin")
    wanted={}
    for (va,n,flag),name in zip(entries,PAYLOAD):
        for p in range(n):wanted[va//PAGE+p]=(base+l[name]+p*PAGE)|flag
    for i,(pte,) in enumerate(struct.iter_unpack("<Q",table)):
        require(pte&~0x60==wanted.get(i,0),"hoja usuario distinta "+str(i))
    pd=grab(base+l["client_pd"],PAGE,"pd.bin")
    branches={i//512 for i in wanted}
    for i,(pde,) in enumerate(struct.iter_unpack("<Q",pd)):
        require(pde&~0x20==((base+l["guest_pts"]+i*PAGE)|7 if i in branches else 0),"rama usuario")
    high=grab(base+l["paging_pt"],PAGE,"supervisor.bin")
    require(all(pte&4==0 for pte, in struct.iter_unpack("<Q",high)),"alias supervisor CPL3")
    require(VIRTUAL[3]//PAGE-1 not in wanted,"guarda pila")
    cs_value=m.memory(H+l["seen_cs"]);rip=m.memory(H+l["seen_rip"])
    require(cs_value==0x23 and rip==ul["red_done"],"salida CPL3")
    addr=base+l["guest_data"]+ul["red_witness"]-VIRTUAL[2]
    value,=struct.unpack("<Q",grab(addr,8,"witness.bin"))
    require(value==expected,f"testigo {value:#x} esperado {expected:#x}")
    return dict(debug=debug,cpl3_cs=cs_value,rip=rip,witness=value,pte_count=len(wanted),pages_by_role=[v[1] for v in entries])


def source_hashes():
    files=[Path(ASM),Path(LD),Path("kernel/doom_guest/contract.json"),
           Path("kernel/entry/limine.inc"),Path("kernel/memory/paging_root.inc"),
           Path("kernel/cpu/early_tables.inc"),Path("kernel/entry/requests.inc"),
           Path("kernel/memory/boot_stack.inc"),Path("tools/network/red_guest.py")]
    files.extend(sorted(Path("REDZ/src").glob("*.rs")))
    files.extend(sorted(Path("ring3/network/http/src").rglob("*.rs")))
    files.extend(sorted(Path(APP).glob("*")))
    return {f.as_posix():sha256((ROOT/f).read_bytes().replace(b"\r\n",b"\n")) for f in files}


def review():
    row=json.loads(REPORT.read_bytes())
    require(row["state"]=="qemu" and row["metal"] is False and row["network"] is False
            and row["nic"] is False and row["ring0_integrated_bytes_added"]==0
            and row["source_hashes"]==source_hashes(),"evidencia RED desactualizada")
    require(row["images"]["red-run"]==row["images"]["red-repeat"] and
            row["cases"]["red-run"]==row["cases"]["red-repeat"],"repeticion")
    for key,value in (("red-run",0x13f),("red-repeat",0x13f),("red-denied",0x200),
                      ("red-version",0x300),("red-unknown",0x400)):
        c=row["cases"][key]
        require(c["debug"]=="KUT" and c["cpl3_cs"]==0x23 and c["witness"]==value and
                c["pte_count"]==sum(c["pages_by_role"]),"testigo "+key)
    print("RED QEMU: 5 arranques cotejados, sin NIC ni METAL.")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review",action="store_true")
    a=parser.parse_args()
    if a.review:
        review()
        return
    where=Path(tempfile.mkdtemp(prefix="red-cpl3-",dir=ROOT/"build/host"))
    print(where,flush=True)
    segs,ul=compile_app(where/"app")
    repeat,rl=compile_app(where/"app-repeat")
    require(segs==repeat and all(ul[k]==rl[k] for k in ("red_entry","red_done","red_witness")),"usuario no reproducible")
    rows={};images={}
    for name,mode,want in (("red-run",1,0x13f),("red-repeat",1,0x13f),
                           ("red-denied",2,0x200),("red-version",3,0x300),("red-unknown",255,0x400)):
        raw,l,entries,code=envelope(where/(name+"-image"),segs,mode)
        images[name]=sha256(raw)
        rows[name]=boot(where/name,raw,lambda m,c,p:observe(m,c,l,entries,ul,want),configure_machine=machine)
        print(name,rows[name],flush=True)
    require(images["red-run"]==images["red-repeat"] and rows["red-run"]==rows["red-repeat"],"no reproducible")
    result=dict(state="qemu",metal=False,network=False,nic=False,ring0_integrated_bytes_added=0,
                supervisor_source=ASM,supervisor_rx_bytes=code,guest_page_table_pages=48,
                user_segments=[dict(bytes=len(data),memory=mem,sha256=sha256(data)) for data,mem in segs],
                stack_bytes=STACK,images=images,cases=rows,scope="CPL3 CPU only; independent synthetic policy and HTTP; no actual transport",
                source_hashes=source_hashes(),
                core_sha256=json.loads((ROOT/"kernel/manifest.json").read_bytes())["unified"]["image_sha256"])
    if REPORT.exists():
        previous=json.loads(REPORT.read_bytes())
        require(all(result[k]==previous[k] for k in ("images","cases","user_segments")),"resultado anterior distinto")
    REPORT.write_text(json.dumps(result,indent=2)+"\n","ascii")
    print("GREEN QEMU REDZ/HTTP CPL3",len(rows))


if __name__=="__main__":
    main()
