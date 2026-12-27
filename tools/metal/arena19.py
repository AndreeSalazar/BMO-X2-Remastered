"""Sonda 19: modulo de 2 MiB reservado por Limine. QEMU sin DMA ni discos reales."""
import argparse
import hashlib
import json
import re
import shutil
import socket
import struct
import subprocess
import tempfile
import time
from pathlib import Path

import capstone as cs
from tools.core.qmp import Monitor
from tools.platform.platform_contract import H, LLVM, PAGE, ROOT, require, run, sha256
from tools.platform.dte_plan import DENIED

ASM="kernel/metal/arena19.asm"
LD="kernel/metal/arena19.ld"
SITES="kernel/metal/arena19-sites.json"
REPORT=ROOT/"Reports/arena19.json"
EFI=ROOT/"build/limine/limine-binary/BOOTX64.EFI"
SIZE=2*1024*1024
PAYLOAD=DENIED*65536
CONFIG="timeout: 0\nquiet: yes\n\n/BMO-X2_R - Reserva externa 2 MiB\n    protocol: limine\n    path: boot():/arena.elf\n    resolution: 800x600x32\n"
MODULE="    module_path: boot():/arena.bin\n"
FIXTURES={"spa":"TEST_SPA","overlap":"TEST_OVERLAP","map":"TEST_MAP"}
CASES={"spa":("3",PAYLOAD,1),"overlap":("3",PAYLOAD,1),"map":("4",PAYLOAD,1),"normal":("9",PAYLOAD,1),"absent":("2",b"",0),
       "short":("2",PAYLOAD[:-32],1),"duplicate":("2",PAYLOAD,2),
       "first":("5",bytes(32)+PAYLOAD[32:],1),
       "last":("5",PAYLOAD[:-1]+b"\x01",1)}


def assemble(folder,fixture=None):
    folder.mkdir()
    obj=folder/"arena.o"
    run("nasm","-Wall","-Werror","-w-reloc-rel-dword","-w-reloc-abs-dword","-f","elf64",
        "-I","kernel/",*(["-D"+fixture+"=1"] if fixture else []),"-o",obj,ASM)
    args=["-T",LD,"-z","max-page-size=4096","--build-id=none",obj]
    run(LLVM/"ld.lld.exe",*args,"-o",folder/"symbols.elf")
    run(LLVM/"ld.lld.exe",*args,"--strip-all","-o",folder/"arena.elf")
    labels={name:int(addr,16)-H for addr,kind,name in
            (ln.split() for ln in run(LLVM/"llvm-nm.exe","-n",folder/"symbols.elf").splitlines())
            if int(addr,16)>=H}
    return (folder/"arena.elf").read_bytes(),labels


def analyze(image,labels):
    require(image[:7]==b"\x7fELF\x02\x01\x01" and struct.unpack_from("<HHIQQ",image,16)==(2,62,1,H,64)
            and struct.unpack_from("<HHH",image,52)==(64,56,2),"ELF64")
    segments=[struct.unpack_from("<II6Q",image,64+56*i) for i in range(2)]
    n=segments[0][5]; data=segments[1][5]
    require(segments==[(1,5,PAGE,H,H,n,n,PAGE),
                      (1,6,2*PAGE,H+PAGE,H+PAGE,data,2*PAGE,PAGE)]
            and 0<n<=4096 and 0<data<=PAGE and labels["image_end"]==3*PAGE
            and labels["stack_top"]==3*PAGE and labels["code_end"]==n,"layout excluye arena")
    cpu=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64);cpu.detail=True
    ops=list(cpu.disasm(image[PAGE:PAGE+n],H));starts={x.address for x in ops}
    require(sum(x.size for x in ops)==n,"RX no decodificado")
    stores=[];special=[];branches=[]
    allowed={"je","movabs","cli","cld","lea","cmp","jne","mov","test","jz","jb","ja","jnz","imul","add","jc","jmp","out","hlt","sub","cpuid","movzx","shl","jbe","xor","jae","lodsq","loop","inc","or","rep movsb","lodsd","rol","and","dec","call","ret","div","shr","bt","cmovb","stosd","cmovc"}
    for x in ops:
        require(x.mnemonic in allowed,"instruccion fuera del contrato: "+x.mnemonic)
        require(x.mnemonic not in ("wrmsr","in","invlpg","iretq","syscall","vmcall","vmrun")
                and not any("cr"+str(i) in x.op_str for i in range(9)),"instruccion privilegiada ajena")
        if x.mnemonic in ("out","cpuid","cli","cld","hlt"):
            require(x.mnemonic!="out" or x.op_str=="0xe9, al","puerto ajeno")
            special.append([x.address-H,x.mnemonic,x.op_str,x.bytes.hex()])
        if x.group(cs.CS_GRP_JUMP) or x.group(cs.CS_GRP_CALL):
            require(len(x.operands)==1 and x.operands[0].type==cs.x86.X86_OP_IMM
                    and x.operands[0].imm%(1<<64) in starts,"salto fuera del RX")
            branches.append([x.address-H,x.mnemonic,x.operands[0].imm%(1<<64)-H,x.bytes.hex()])
        for op in x.operands:
            if op.type==cs.x86.X86_OP_MEM and op.access&cs.CS_AC_WRITE:
                b=op.mem.base
                if b==cs.x86.X86_REG_RIP:
                    address=x.address+x.size+op.mem.disp
                    require(H+PAGE<=address and address+op.size<=H+2*PAGE,"escritura fuera de datos")
                else:
                    require(b==cs.x86.X86_REG_RDI and (x.mnemonic in ("stosd","rep movsb","mov","inc"))
                            and labels["finish"]<=x.address-H,"escritura dinamica fuera del panel")
                stores.append([x.address-H,x.mnemonic,x.op_str,x.bytes.hex()])
    return dict(profile="arena19",state="qemu",sha256=sha256(image),critical_bytes=n,
                code_bytes=n,data_bytes=2*PAGE,external_module_bytes=SIZE,external_module_is_elf=False,
                permissions=[],programmed=False,physical_boot_verified=False,sites=SITES,
                source=ASM,evidence="Reports/arena19.json",allowed=sorted({x.mnemonic for x in ops}),
                dependencies={p:sha256((ROOT/p).read_bytes().replace(b"\r\n",b"\n"))
                    for p in (ASM,LD,"kernel/entry/limine.inc","kernel/metal/display.inc","kernel/metal/font.inc")}),dict(
                    stores=stores,special=special,branches=branches,labels=labels)


def exercise(folder,image,labels,name,expected,payload,count):
    folder.mkdir()
    esp=folder/"esp";(esp/"EFI/BOOT").mkdir(parents=True)
    shutil.copyfile(EFI,esp/"EFI/BOOT/BOOTX64.EFI")
    (esp/"arena.elf").write_bytes(image)
    (esp/"limine.conf").write_text(CONFIG+MODULE*count,"ascii",newline="\n")
    if count:
        (esp/"arena.bin").write_bytes(payload)
    q=LLVM.parent.parent/"qemu/qemu-system-x86_64.exe"
    for name_,src in [("code","edk2-x86_64-code.fd"),("vars","edk2-i386-vars.fd")]:
        shutil.copyfile(q.parent/"share"/src,folder/(name_+".fd"))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
    args=[q,"-machine","q35,accel=tcg","-cpu","qemu64","-m","128M","-smp","1","-nodefaults",
          "-device","VGA","-nic","none","-display","none","-no-reboot","-no-shutdown",
          "-debugcon","file:debug.log","-drive","if=pflash,format=raw,readonly=on,file=code.fd",
          "-drive","if=pflash,format=raw,file=vars.fd","-drive","if=none,id=esp,format=raw,file=fat:rw:esp",
          "-device","ide-hd,drive=esp,bootindex=1","-qmp",f"tcp:127.0.0.1:{port},server=on,wait=off"]
    with subprocess.Popen(args,cwd=folder,creationflags=getattr(subprocess,"BELOW_NORMAL_PRIORITY_CLASS",0)) as proc:
        try:
            until=time.monotonic()+30
            while True:
                try:
                    conn=socket.create_connection(("127.0.0.1",port),timeout=5);break
                except ConnectionRefusedError:
                    require(time.monotonic()<until and proc.poll() is None,"QMP");time.sleep(.05)
            with conn,conn.makefile("rwb") as stream:
                m=Monitor(stream)
                log=folder/"debug.log"
                while not log.exists() or not log.stat().st_size:
                    require(time.monotonic()<until and proc.poll() is None,"sin entrada "+name);time.sleep(.05)
                time.sleep(.15)
                debug=log.read_text("ascii")
                require(debug==expected,"fase "+name+" "+debug)
                regs=m.command("human-monitor-command",**{"command-line":"info registers"})
                require("HLT=1" in regs,"parada no estable")
                fields={k:m.memory(H+labels[k],width) for k,width in (
                    ("stage","w"),("profile","w"),("arena_base","g"),("arena_pages","w"),
                    ("map_type","w"),("arena_entries","w"),("grants","w"))}
                require(fields["stage"]==int(expected) and fields["grants"]==0,"concesion")
                if expected in ("5","9"):
                    base=fields["arena_base"]
                    require(base>0 and base%PAGE==0 and fields["map_type"]==6 and fields["arena_pages"]==512,"mapa")
                    m.command("pmemsave",val=base,size=SIZE,filename="actual.bin")
                    actual=(folder/"actual.bin").read_bytes()
                    require(actual==payload,"modulo en RAM distinto")
                    digest=sha256(actual)
                else:
                    require(fields["arena_pages"]==fields["map_type"]==0,"reserva prematura")
                    digest=None
                require(fields["arena_entries"]==(65536 if expected=="9" else 0),"cobertura")
                m.command("screendump",filename="screen.ppm")
                m.command("quit")
            proc.wait(timeout=5)
        finally:
            if proc.poll() is None:
                proc.terminate()
    return dict(debug=debug,fields=fields,ram_sha256=digest,screen_sha256=sha256((folder/"screen.ppm").read_bytes()),
                payload_bytes=len(payload),module_count=count,halted=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    g=p.add_mutually_exclusive_group();g.add_argument("--record",action="store_true");g.add_argument("--review",action="store_true")
    a=p.parse_args()
    folder=Path(tempfile.mkdtemp(prefix="arena19-",dir=ROOT/"build/host"))
    image,labels=assemble(folder/"a")
    require((image,labels)==assemble(folder/"b"),"ELF irreproducible")
    pin,sites=analyze(image,labels)
    sites_raw=(json.dumps(sites,indent=2)+"\n").encode("ascii")
    pin["sites_sha256"]=sha256(sites_raw)
    pin["negative_cases"]=[k for k in CASES if k!="normal"]
    names=["_start","arena_header","arena_map","arena_bytes","finish","code_end"]
    reasons=["framebuffer bounds; absent","module shape / short, duplicate, overlap, spa",
             "loader map type / map", "read all entries / first and last","display and halt / absent"]
    pin["modules"]={k:dict(offset=labels[k],bytes=labels[end]-labels[k],
        sha256=sha256(image[PAGE+labels[k]:PAGE+labels[end]]),source=ASM if k!="finish" else "kernel/metal/display.inc", evidence="Reports/arena19.json",negative=reasons[i])
        for i,(k,end) in enumerate(zip(names,names[1:]))}
    require(all(0<x["bytes"]<=2048 for x in pin["modules"].values()) and pin["modules"]["_start"]["bytes"]<=512,"modulo fuera de cuota")
    manifest=json.loads((ROOT/"kernel/manifest.json").read_bytes())
    report=dict(state="qemu",profile="arena19",pin=pin,core=manifest["unified"]["image_sha256"],
                bootloader_sha256=sha256(EFI.read_bytes()),arena_sha256=sha256(PAYLOAD),cases={},
                tools={p:sha256((ROOT/p).read_bytes().replace(b"\r\n",b"\n")) for p in ("tools/metal/arena19.py","tools/platform/dte_plan.py")},
                permissions=[],programmed=False,drain_verified=False,physical_boot_verified=False)
    fixture_images={}
    for name,flag in FIXTURES.items():
        elf,loc=assemble(folder/("fixture-"+name),flag)
        fp,_=analyze(elf,loc)
        require(fp["sha256"]!=pin["sha256"],"control no distinto")
        fixture_images[name]=(elf,loc)
    report["fixtures"]={name:sha256(value[0]) for name,value in fixture_images.items()}
    print(folder,flush=True)
    if a.review:
        past=json.loads(REPORT.read_bytes())
        require(manifest["arena19"]==pin and (ROOT/SITES).read_bytes()==sites_raw
                and past["pin"]==pin and set(past["cases"])==set(CASES)
                and report==dict(past,cases={}),"contrato/informe distinto")
        for k,(expected,payload,num) in CASES.items():
            row=past["cases"][k]
            require(row["image_sha256"]==report["fixtures"].get(k,pin["sha256"]),"identidad "+k)
            require(row["debug"]==expected and row["module_count"]==num and row["payload_bytes"]==len(payload)
                    and row["fields"]["stage"]==int(expected) and row["fields"]["grants"]==0 and row["halted"] is True
                    and row["fields"]["arena_entries"]==(65536 if expected=="9" else 0)
                    and row["fields"]["arena_pages"]==(512 if expected in ("5","9") else 0)
                    and row["fields"]["map_type"]==(6 if expected in ("5","9") else 0)
                    and row["ram_sha256"]==(sha256(payload) if expected in ("5","9") else None),"caso "+k)
        print("Arena 19 revisada: solo QEMU, sin DMA");return
    for k,(expected,payload,num) in CASES.items():
        elf,loc=fixture_images.get(k,(image,labels))
        report["cases"][k]=exercise(folder/k,elf,loc,k,expected,payload,num)
        report["cases"][k]["image_sha256"]=sha256(elf)
        print(k,report["cases"][k]["debug"],flush=True)
    (folder/"arena.bin").write_bytes(PAYLOAD)
    (folder/"report.json").write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    if a.record:
        require("arena19" not in manifest or manifest["arena19"]==pin,"contrato previo distinto")
        if "arena19" not in manifest:
            mp=ROOT/"kernel/manifest.json"
            raw=mp.read_text("ascii").rstrip()
            require(raw.endswith("}"),"manifiesto")
            block=json.dumps(pin,indent=2).replace("\n","\n  ")
            mp.write_text(raw[:-1].rstrip()+',\n  "arena19": '+block+"\n}\n","ascii",newline="\n")
        (ROOT/SITES).write_bytes(sites_raw)
        REPORT.write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    print("Arena 19: reserva externa 2097152 B, 65536 entradas, sin programacion DMA.")


if __name__=="__main__":
    main()
