"""Experimental Q35 USB16 with a loader-reserved full DTE arena."""
import json
import struct
import tempfile
from pathlib import Path

import capstone as cs
from tools.input import usb15,usb16
from tools.input.input_contract import dependencies
from tools.platform.platform_contract import ROOT,LLVM,H,PAGE,require,run,sha256
from tools.platform.dte_plan import DENIED

SOURCE="tools/input/arena22_check.inc"
SIZE=2*1024*1024
PAYLOAD=DENIED*65536

def once(s,a,b):
    require(s.count(a)==1,"overlay ambiguo "+a[:50])
    return s.replace(a,b)

def generate(folder):
    changes={}
    def read(path):
        return (ROOT/path).read_text("ascii")
    def set_(path,body):
        p=folder/path.removeprefix("kernel/")
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(body,"ascii",newline="\n")
        changes[path]=sha256(p.read_bytes())
    path="kernel/input/pci.inc"
    s=read(path)
    s=once(s,"    cfg_select DEVICE+4\n    mov ax, 0x402","    call arena22_check\n    cfg_select DEVICE+4\n    mov ax, 0x402")
    s=once(s,"    lea rdi, [devices]","    mov rdi, [arena22_pa]\n    add rdi, r11")
    set_(path,s)
    path="kernel/memory/domain.inc"
    s=read(path)
    s=once(s,"    lea rax, [r14 + 16*PAGE]\n%endif\n    mov [_start + 12*PAGE], rax",
           "    mov rax, [arena22_pa]\n    or ax, 511\n%endif\n    mov [_start + 12*PAGE], rax")
    s=once(s,"devices:\n%ifdef INPUT_PROBE13","%ifdef INPUT_PROBE13")
    a=s.index("%ifdef INPUT_PROBE13")
    b=s.index("io_pt:",a)
    s=s[:a]+"; The previous 4 KiB DTE frame holds Limine requests only.\n"+s[b:]
    set_(path,s)
    path="kernel/entry/requests.inc"
    s=read(path)
    s=once(s,"    dq 0xadc0e0531bb10d03, 0x9572709f31764c62","request module_response, 0x3e7e279702be32af, 0xca1c4f3bd1280cee\n    dq 0xadc0e0531bb10d03, 0x9572709f31764c62")
    set_(path,s)
    path="kernel/input/boot.asm"
    s=read(path)
    s=once(s,"critical_end:","%include \"arena22_check.inc\"\ncritical_end:")
    s=once(s,"%include \"entry/requests.inc\"","%include \"entry/requests.inc\"\nsection .state_padding progbits alloc write\n times 320 db 0")
    s=once(s,"branch_end:","branch_end:\narena22_pa: dq 0")
    set_(path,s)
    path="kernel/input/boot.ld"
    s=read(path)
    s=once(s,"    .limine_requests : { KEEP(*(.limine_requests)) } :data","    .state_padding : { *(.state_padding) } :data")
    s=once(s,"    .domain ALIGN(4096) : { *(.domain) } :domain",
           "    .limine_requests ALIGN(4096) : { devices = .; KEEP(*(.limine_requests)) } :domain\n    . = devices + 4096;\n    .domain ALIGN(4096) : { *(.domain) } :domain")
    set_(path,s)
    (folder/"arena22_check.inc").write_bytes((ROOT/SOURCE).read_bytes())
    changes[SOURCE]=sha256((ROOT/SOURCE).read_bytes().replace(b"\r\n",b"\n"))
    return changes

def audit_dependencies(folder,base_folder,overlay,changes):
    def paths(d):
        data=(d/"asm.d").read_text().replace("\\\n"," ").replace("\\ ","<SPACE>")
        return [(ROOT/x.replace("<SPACE>"," ")).resolve() for x in data.split()[2:]]
    base_deps=dependencies(base_folder)
    expected=[]
    for p in paths(base_folder):
        if p.is_relative_to(base_folder):
            expected.append("artifact:"+p.name)
        else:
            expected.append(p.relative_to(ROOT).as_posix())
    actual=[]
    for p in paths(folder):
        if p.is_relative_to(overlay):
            name=p.relative_to(overlay).as_posix()
            key=SOURCE if name=="arena22_check.inc" else "kernel/"+name
            require(key in changes,"overlay sin declarar")
            digest=sha256(p.read_bytes().replace(b"\r\n",b"\n"))
            require(digest==changes[key],"overlay cambiado durante el enlace")
        elif p.is_relative_to(base_folder):
            key="artifact:"+p.name
            require(p.name in ("driver.bits","reader.bits","driver.bin","reader.bin"),"artefacto ajeno")
            changes[key]=sha256(p.read_bytes())
        else:
            require(p.is_relative_to(ROOT/"kernel"),"dependencia fuera del laboratorio")
            key=p.relative_to(ROOT).as_posix()
            require(key in base_deps and sha256(p.read_bytes())==base_deps[key],"fuente compartida alterada")
            changes["shared:"+key]=sha256(p.read_bytes().replace(b"\r\n",b"\n"))
        actual.append(key)
    require(actual.count(SOURCE)==1 and [k for k in actual if k!=SOURCE]==expected,
            "grafo NASM distinto")
    require(set(k for k in actual if k in changes and not k.startswith("artifact:"))==
            set(k for k in changes if not k.startswith(("artifact:","shared:")))-{"kernel/input/boot.ld"},
            "overlay no consumido")
    changes["shared:kernel/input/boot.ld"]=sha256((ROOT/"kernel/input/boot.ld").read_bytes().replace(b"\r\n",b"\n"))
    return changes


def assemble(folder,base_folder,base_labels,manifest):
    folder.mkdir()
    overlay=folder/"overlay";overlay.mkdir()
    changes=generate(overlay)
    obj=folder/"kernel.o"
    flags=["-DINPUT_PROBE11=1","-DINPUT_PROBE12=1","-DINPUT_PROBE15=1","-DINPUT_PROBE16=1","-DINPUT_PARKED=1"]
    for role in ("driver","reader"):
        rows=[line.split() for line in (base_folder/(role+".map")).read_text().splitlines()]
        text,=[r for r in rows if len(r)==5 and r[4]==".text"]
        flags.append(f"-D{role.upper()}_BYTES={16+int(text[2],16)}")
    run("nasm",*flags,"-Wall","-Werror","-w-reloc-rel-dword","-w-reloc-abs-dword","-f","elf64",
        "-I",overlay.as_posix()+"/","-I", "kernel/","-I",base_folder.as_posix()+"/",
        "-MD",folder/"asm.d","-MT","kernel.o","-o",obj,overlay/"input/boot.asm")
    changes=audit_dependencies(folder,base_folder,overlay,changes)
    args=[LLVM/"ld.lld.exe","-T",overlay/"input/boot.ld","-z","max-page-size=4096","--build-id=none",obj]
    run(*args,"-o",folder/"symbols.elf")
    run(*args,"--strip-all","-o",folder/"entry.elf")
    labels={name:int(addr,16)-H for addr,kind,name in
            (row.split() for row in run(LLVM/"llvm-nm.exe","-n",folder/"symbols.elf").splitlines())}
    labels["rust_retire"]=base_labels["rust_retire"]
    image=(folder/"entry.elf").read_bytes()
    return image,labels,changes

def examine(image,l,base,bl):
    critical,aux=l["critical_end"],l["aux_end"]-l["aux_begin"]
    require(critical<=4096 and aux<=4096 and critical+aux<=8192,"cuota")
    require(l["dma_receipt"]==bl["dma_receipt"]==PAGE+504 and l["io_pt"]==bl["io_pt"]
            and l["arena22_pa"]==2*PAGE-8 and l["aux_begin"]==bl["aux_begin"],"layout")
    segments=[struct.unpack_from("<II6Q",image,64+56*i) for i in range(6)]
    old=[struct.unpack_from("<II6Q",base,64+56*i) for i in range(6)]
    require(segments[1]==old[1][:5]+(PAGE,)+old[1][6:] and all(segments[i]==old[i] for i in (2,3,4)),"segmentos de datos/clientes")
    for i in (0,5):
        require(segments[i][:5]==old[i][:5] and segments[i][5]==segments[i][6] and segments[i][-1]==PAGE,
                "segmento RX")
    require(image[3*PAGE:6*PAGE]==base[3*PAGE:6*PAGE] and image[10*PAGE:13*PAGE]==base[10*PAGE:13*PAGE],
            "cliente modificado")
    cpu=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64);cpu.detail=True
    ops=list(cpu.disasm(image[PAGE+l["arena22_check"]:PAGE+l["arena22_end"]],l["arena22_check"]))
    require(sum(i.size for i in ops)==l["arena22_end"]-l["arena22_check"],"RX incompleto")
    for i in ops:
        require(i.mnemonic not in ("wrmsr","in","invlpg","iretq","syscall","vmcall","vmrun") and
                not any("cr"+str(n) in i.op_str for n in range(9)),"instruccion ajena")
        if i.mnemonic=="out":require(i.op_str=="0xe9, al","puerto")
        for o in i.operands:
            if o.type==cs.CS_OP_MEM and o.access&cs.CS_AC_WRITE:
                require(o.mem.base==cs.x86.X86_REG_RIP and i.address+i.size+i.disp==l["arena22_pa"],
                        "escritura fuera de arena_pa")
    return dict(critical=critical,auxiliary=aux,rx=critical+aux,external_bytes=SIZE,
                arena_code_bytes=l["arena22_end"]-l["arena22_check"])

def main():
    folder=Path(tempfile.mkdtemp(prefix="arena22-",dir=ROOT/"build/host"))
    print(folder,flush=True)
    m=json.loads((ROOT/"kernel/manifest.json").read_bytes())
    base,bl,files,_=usb15.build(folder,m,"usb16",usb16.LAYOUT)
    first=assemble(folder/"candidate",folder/"first",bl,m)
    print("sizes",first[1]["critical_end"],first[1]["aux_end"]-first[1]["aux_begin"],flush=True)
    require(first==assemble(folder/"repeat",folder/"first",bl,m),"enlace distinto")
    stats=examine(first[0],first[1],base,bl)
    print(stats,flush=True)
    (folder/"arena.bin").write_bytes(PAYLOAD)
    (folder/"design.json").write_text(json.dumps(dict(stats=stats,elf=sha256(first[0]),sources=first[2],base=files),indent=2)+"\n","ascii")
    print("Candidate build only, no runtime evidence",flush=True)

if __name__=="__main__":
    main()

