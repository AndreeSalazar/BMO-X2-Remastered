"""Sonda 20: el contrato Rust se ejecuta en CPL3; no entrega PCI."""
import argparse
import json
import re
import shutil
import struct
import tempfile
from pathlib import Path

import capstone as cs
from tools.amd import active_bench, active_contract, branch_bench as branch
from tools.amd.retire_bench import audit_ram
from tools.input.input_bench import boot
from tools.metal.metal_bench import validate_screen
from tools.metal.metal_contract import ASM, EFI, SURVEY, assemble as prior_assemble
from tools.platform.platform_contract import H, LLVM, PAGE, ROOT, require, run, sha256

REPORT=ROOT/"Reports/active20.json"
FOLDER="kernel/usb_b/active20/"
RS="ring3/drivers/pci-group/metal_probe.rs"
LIB="ring3/drivers/pci-group/src/lib.rs"
LD=FOLDER+"boot.ld"
MONITOR=FOLDER+"monitor.inc"
OPTIONS=dict(survey=True,ap=True,ipi=True,retire=True,branch=True,revoke=True,active=True)


def replace(s,old,new):
    require(s.count(old)==1,"transformacion ambigua")
    return s.replace(old,new)


def generate(folder):
    # Un perfil nuevo, no cambiar fuentes de sondas archivadas.
    old="kernel/usb_b/active.inc"
    survey=SURVEY+"diagnostics/survey.inc"
    active=(ROOT/old).read_text("ascii")
    active=active.split("section .tasks progbits alloc exec nowrite align=1")[0]
    active=replace(active,"    xor r10d, r10d","    mov r10d, [models+4]")
    active=replace(active,"    or eax, 0x10000\n    cmp [abs BOX], eax",
        "    or eax, 0x10000\n    cmp dword [models+4], 0x14861022\n    jne .peer\n    or eax, 0x20000\n.peer:\n    cmp [abs BOX], eax")
    active=replace(active,"    cmp [abs BOX+4], eax\n    jne fault",
        "    cmp [abs BOX+4], eax\n    jne fault\n    xor ecx, ecx\n    cmp eax, 0x149c1022\n    sete cl\n    cmp [abs BOX+12], ecx\n    jne fault")
    active += '\n%include "'+MONITOR.removeprefix("kernel/")+'"\n'
    visual=(ROOT/survey).read_text("ascii")
    visual=replace(visual," SONDA 10 / CPL3 / ECAM         "," SONDA 20 / RUST / ECAM         ")
    visual=replace(visual," FIN / 2 CPL3 / 12 BAJAS / BLOQ "," FIN / RUST / 12 BAJAS / BLOQ   ")
    for name,s in ((old,active),(survey,visual)):
        p=folder/"overlay"/name.removeprefix("kernel/");p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(s,"ascii",newline="\n")
    return old,survey


def assemble(folder):
    folder.mkdir()
    old,survey=generate(folder)
    rlib=folder/"libbmo_pci_group.rlib"
    base=["rustc","--edition=2024","--target","x86_64-unknown-none","-Dwarnings",
          "-Copt-level=z","-Cpanic=abort","-Ccodegen-units=1","-Crelocation-model=static"]
    run(*base,"--crate-name","bmo_pci_group","--crate-type","rlib","-o",rlib,LIB)
    run(*base,"-Copt-level=3","-Adead_code","-Aunused_attributes","--crate-name","bmo_observer","--crate-type","lib","--emit=obj",
        "-o",folder/"rust.o",RS)
    opts=["-DCPU_SURVEY=1","-DCPU_AP=1","-DCPU_IPI=1","-DCPU_RETIRE=1","-DCPU_BRANCH=1","-DCPU_REVOKE=1","-DCPU_ACTIVE=1"]
    run("nasm","-Wall","-Werror","-w-reloc-rel-dword","-w-reloc-abs-dword","-w-reloc-abs-qword",
        *opts,"-f","elf64","-I",folder/"overlay","-I","kernel/","-MD",folder/"asm.d","-MT","kernel.o",
        "-o",folder/"kernel.o",ASM)
    deps=[x.replace("<SPACE>"," ") for x in (folder/"asm.d").read_text().replace("\\\n"," ").replace("\\ ","<SPACE>").split()[2:]]
    # NASM may emit absolute paths for generated sources.
    files={}
    for name in deps:
        p=(ROOT/name).resolve()
        if p.is_relative_to(folder/"overlay"):
            f="kernel/"+p.relative_to(folder/"overlay").as_posix()
            require(f in (old,survey),"overlay ajeno")
            files[f]=sha256((ROOT/f).read_bytes())
        else:
            require(p.is_relative_to(ROOT/"kernel"),"include ajeno")
            files[p.relative_to(ROOT).as_posix()]=sha256(p.read_bytes())
    for f in (LD,MONITOR,RS,LIB,"tools/amd/active20.py","kernel/boot/ryzen_active.conf"):
        files[f]=sha256((ROOT/f).read_bytes().replace(b"\r\n",b"\n"))
    import subprocess
    linker=LLVM/"ld.lld.exe"
    args=[linker,"-T",ROOT/LD,"-z","max-page-size=4096","--build-id=none","--gc-sections",
          "kernel.o","rust.o"]
    for name,more in (("symbols.elf",[]),("entry.elf",["--strip-all"])):
        subprocess.run([*args,*more,"-o",name],cwd=folder,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    l={}
    for line in run(LLVM/"llvm-nm.exe","-n",folder/"symbols.elf").splitlines():
        address,kind,name=line.split()
        if kind.lower()!="a" and int(address,16)>=H:l[name]=int(address,16)-H
    return (folder/"entry.elf").read_bytes(),l,files


def inspect(image,l,files):
    require(image[:7]==b"\x7fELF\x02\x01\x01" and struct.unpack_from("<HHIQQ",image,16)==(2,62,1,H,64)
            and struct.unpack_from("<HHH",image,52)==(64,56,4),"ELF")
    cpu=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64);cpu.detail=True
    ops=[];sizes=[];stores=[];user_sites=[]
    for n,(base,end) in enumerate(((0,"code_end"),(PAGE,"state_end"),(13*PAGE,"aux_end"),(14*PAGE,"tasks_end"))):
        size=l[end]-base;flags,mem=(6,12*PAGE) if n==1 else (5,size)
        seg=struct.unpack_from("<II6Q",image,64+n*56)
        require(0<size<=PAGE and seg==(1,flags,(n+1)*PAGE,H+base,H+base,size,mem,PAGE),"segmento "+end)
        if n!=1:
            ins=list(cpu.disasm(image[(n+1)*PAGE:(n+1)*PAGE+size],base))
            require(sum(i.size for i in ins)==size,"RX parcial")
            ops.extend(ins);sizes.append(size)
    require(sum(sizes)<=8192 and sizes[0]+sizes[2]<=4096,"cuota")
    entry=l["bmo_observe"];require(l["monitor"]==14*PAGE and l["monitor.stop"]<entry<l["tasks_end"],"Rust separado")
    starts={i.address for i in ops};indirect=[]
    user= [i for i in ops if i.address>=14*PAGE]
    core= [i for i in ops if i.address<14*PAGE]
    allowed=active_contract.ALLOWED|{"invlpg","repe cmpsq","int","iretq","ud2","sete"}
    for i in core:
        require(i.mnemonic in allowed,"supervisor "+i.mnemonic)
        if i.group(cs.CS_GRP_JUMP) or i.mnemonic in ("loop","call"):
            require(i.operands[0].type==cs.CS_OP_IMM and i.operands[0].imm in starts
                    and i.operands[0].imm<14*PAGE,"salto supervisor")
        for a in i.operands:
            if a.type!=cs.CS_OP_MEM or not (a.access&cs.CS_AC_WRITE or i.mnemonic.startswith("lock ") or i.mnemonic=="xchg"):continue
            if a.mem.base!=cs.x86.X86_REG_RIP:indirect.append(i.bytes.hex())
            else:
                dst=i.address+i.size+i.disp
                require((4464<=dst<=4616-a.size or (dst,a.size) in ((4712,8),(4728,1))
                         or (a.size==8 and dst in {40952,45040,45056,49152,49216,49248,49256,49264,49272,49280})),"escritura supervisor")
            stores.append([i.address,i.mnemonic,i.op_str,i.bytes.hex()])
    require(indirect==active_contract.INDIRECT[:-2],"destinos supervisor distintos")
    require([i.op_str for i in core if "cr" in i.op_str]==["r15, cr3","rax, cr0","rax, cr4","cr3, rax",
            "rax, cr3","cr3, rax","rax, cr2","cr3, r15"],"CR")
    require([i.op_str for i in core if i.mnemonic=="out"]==["0xe9, al"],"puerto")
    require([i.mnemonic for i in core].count("iretq")==1,"entrada CPL3")
    for i in user:
        require(i.mnemonic not in ("cli","sti","in","out","rdmsr","wrmsr","invlpg","hlt","syscall","iretq")
                and "cr" not in i.op_str and "dr" not in i.op_str,"instruccion CPL3")
        if i.group(cs.CS_GRP_JUMP) or i.mnemonic in ("loop","call"):
            require(i.operands[0].type==cs.CS_OP_IMM and i.operands[0].imm in starts
                    and i.operands[0].imm>=14*PAGE,"salto usuario")
        if i.address>=entry:
            require(i.mnemonic not in ("push","pop","call","int") and
                    all(a.type!=cs.CS_OP_MEM or i.mnemonic=="lea" for a in i.operands),"Rust debe ser hoja sin memoria")
        else:
            for a in i.operands:
                if a.type==cs.CS_OP_MEM and i.mnemonic!="lea":
                    off=a.mem.disp%(1<<64)-H
                    require((not a.mem.base and off in (15*PAGE,15*PAGE+4,15*PAGE+8,15*PAGE+12)) or
                        (a.mem.base==cs.x86.X86_REG_RSP and a.mem.disp==-8 and i.mnemonic=="mov"),
                        "acceso fuera del buzon")
        user_sites.append([i.address,i.mnemonic,i.op_str,i.bytes.hex()])
    require([i.operands[0].imm for i in user if i.mnemonic=="call"]==[entry]
            and [i.op_str for i in user if i.mnemonic=="int"]==["0x1f"]
            and any(i.mnemonic=="ret" for i in user if i.address>=entry),"contrato invocacion Rust")
    return dict(state="qemu",profile="active20",sha256=sha256(image),critical_bytes=sizes[0]+sizes[2],
                core_code_bytes=sizes[0]+sizes[1],rust_and_stub_bytes=sizes[2],data_bytes=12*PAGE,
                permissions=[],programmed=False,physical_boot_verified=False,
                dependencies=files,sites="kernel/usb_b/active20/sites.json",
                evidence="Reports/active20.json",modules={"supervisor":{"evidence":"Reports/active20.json"},
                "rust_observation":{"evidence":"Reports/active20.json"}}),dict(stores=stores,user=user_sites,labels=l)


def variants(image,l):
    table=struct.pack("<3Q9I",0,0xe0000000,0xff000000,11,40,1,0x51b36,0x51b36,0,0xd1b36,0x51b36,0xc1b36)
    at=active_bench.offset(l["board"])
    lab=image[:at]+table+image[at+len(table):]
    def patch(label,old,new,delta=0):
        start=active_bench.offset(l[label])+delta
        require(lab[start:start+len(old)]==old and len(old)==len(new),"control "+label)
        return lab[:start]+new+lab[start+len(old):]
    r=active_bench.offset(l["bmo_observe"])
    zero=lab[:r]+bytes.fromhex("31c0c3")+lab[r+3:]
    wrong=lab[:r]+bytes.fromhex("b81b010300c3")+lab[r+6:]
    stale=patch("confirm_fault.accept",bytes.fromhex("41c70102000000"),bytes.fromhex("41c70101000000"))
    return dict(normal=(lab,"9"),repeat=(lab,"9"),board=(image,"8"),
                usb_b_missing=(lab,"8"),usb_b_extra=(lab,"8"),substitute=(lab,"8"),
                rust_zero=(zero,"8"),rust_wrong=(wrong,"8"),cpu_stale=(stale,"8"))


def exercise(folder,l,cases):
    rows={}
    for name,(blob,status) in cases.items():
        case=folder/name
        def sample(m,c,p):
            row=branch.capture(m,c,p,blob,l,status,branch=True)
            row["functions"]=branch.group(m)
            return row
        def config(args,key,bridge):
            args=branch.config(args,key,bridge,l)
            idx=args.index("-dfilter")+1
            args[idx]+=f",{H+l['bmo_observe']:#x}+1"
            return args
        row=boot(case,blob,sample,local=True,survey="active",configure_machine=config)
        (case/"sample.json").write_text(json.dumps(row),"ascii")
        mem=(case/"ram.bin").read_bytes()
        require(len(mem)==15*PAGE and list(struct.unpack_from("<32I",mem,l["results"]))==row["values"],"RAM")
        for base,end in ((0,"code_end"),(13*PAGE,"aux_end"),(14*PAGE,"tasks_end")):
            pos=active_bench.offset(base)
            require(mem[base:l[end]]==blob[pos:pos+l[end]-base],"RX")
        branch.check_closed(mem,l)
        trace=branch.cpu_trace((case/"trace").read_text("ascii"))
        trace=re.sub(r"^(Trace \d+: ([0-9a-f]+) \[[0-9a-f]+/([0-9a-f]+)/[^\n]+)\nStopped execution of TB chain before \2 \[\3\] *\n(?=\1$)","",trace,flags=re.M)
        rust=f"/{H+l['bmo_observe']:x}/"
        hits=sorted(int(re.search(r"^Trace (\d+):",line)[1]) for line in trace.splitlines() if rust in line and line.startswith("Trace "))
        row.update(rust_cpu=hits,pci_writes_after_entry=0)
        if status=="9":
            require(hits==[1,2],"Rust no ejecutado por ambas CPU")
            filtered="\n".join(line for line in trace.splitlines() if rust not in line)+"\n"
            row["retirement"]=audit_ram(mem,l,filtered)
            row["tasks"]=[1,2]
        elif name in ("rust_zero","rust_wrong","cpu_stale"):
            require(row["values"][0]==8 and row["values"][16:18]!=[6,6] if name!="cpu_stale" else
                    row["values"][24]!=4095 or row["values"][25]!=0,"control no rechazado")
        require(validate_screen(case,blob,l,row["values"])==row["screen_sha256"],"panel")
        rows[name]=row
        print(name,status,"Rust",hits,"bajas",row["values"][24],flush=True)
    return rows


def validate(rows,l,cases):
    require(set(rows)==set(cases),"casos")
    for name,(blob,status) in cases.items():
        row=rows[name]
        require(row["sha256"]==sha256(blob) and row["debug"]==status and row["pci_writes_after_entry"]==0,"identidad")
        if name in ("rust_zero","rust_wrong","cpu_stale"):
            require(row["values"][0]==8 and row["values"][25]!=0,"control rechazo")
            if name.startswith("rust_"):
                require(row["rust_cpu"]==[1,2] and row["values"][16:18]!=[6,6],"Rust no rechazado")
        else:
            active_bench.verify(name,row,blob,status)
            require(row["rust_cpu"]==([1,2] if status=="9" else []),"traza Rust")
    require(rows["normal"]==rows["repeat"],"repeticion")


def main():
    p=argparse.ArgumentParser(description=__doc__);g=p.add_mutually_exclusive_group()
    g.add_argument("--build-only",action="store_true");g.add_argument("--record",action="store_true");g.add_argument("--review",action="store_true")
    a=p.parse_args()
    folder=Path(tempfile.mkdtemp(prefix="active20-",dir=ROOT/"build/host"))
    try:image,l,files=assemble(folder/"first")
    except __import__("subprocess").CalledProcessError as exc:
        print(exc.stderr.decode(errors="replace"));raise
    pin,sites=inspect(image,l,files)
    sites_raw=(json.dumps(sites,indent=2)+"\n").encode("ascii")
    pin["sites_sha256"]=sha256(sites_raw)
    print(folder,flush=True)
    require((image,l,files)==assemble(folder/"second"),"irreproducible")
    if a.build_only:return
    cases=variants(image,l)
    manifest=json.loads((ROOT/"kernel/manifest.json").read_bytes())
    head=dict(state="qemu",profile="active20",physical_boot_verified=False,permissions=[],isolated=False,
              exclusive=False,usb_driver_active=False,programmed=False,core=manifest["unified"]["image_sha256"],
              pin=pin,files={"entry.elf":pin["sha256"],"BOOTX64.EFI":sha256((ROOT/EFI).read_bytes()),
                             "limine.conf":files["kernel/boot/ryzen_active.conf"]},
              rust_sha256=sha256(image[4*PAGE+l["bmo_observe"]-14*PAGE:4*PAGE+l["tasks_end"]-14*PAGE]))
    if a.review:
        saved=json.loads(REPORT.read_bytes());rows=saved["cases"]
        require(manifest["active20"]==pin and (ROOT/pin["sites"]).read_bytes()==sites_raw and
                sha256(REPORT.with_suffix(".png").read_bytes())==rows["normal"]["screen_sha256"],"contrato 20")
    else:rows=exercise(folder,l,cases)
    validate(rows,l,cases)
    result=dict(**head,cases=rows)
    if a.review:require(saved==result,"informe 20")
    else:
        (folder/"report.json").write_text(json.dumps(result,indent=2)+"\n","ascii",newline="\n")
        if a.record:
            require("active20" not in manifest or manifest["active20"]==pin,"perfil previo distinto")
            if "active20" not in manifest:
                mp=ROOT/"kernel/manifest.json";raw=mp.read_text("ascii").rstrip()
                block=json.dumps(pin,indent=2).replace("\n","\n  ")
                mp.write_text(raw[:-1].rstrip()+',\n  "active20": '+block+"\n}\n","ascii",newline="\n")
            (ROOT/pin["sites"]).write_bytes(sites_raw)
            REPORT.write_text(json.dumps(result,indent=2)+"\n","ascii",newline="\n")
            shutil.copyfile(folder/"normal/screen.png",REPORT.with_suffix(".png"))
    print("Q35 Sonda 20: Rust real en AP1 y AP2, doce bajas, sin autoridad PCI.")


if __name__=="__main__":main()
