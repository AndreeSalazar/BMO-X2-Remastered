"""Sonda 21: control negativo explicito de acuse anterior, sin PCI ni DMA."""
import argparse
import json
import shutil
import socket
import struct
import subprocess
import tempfile
import time
from pathlib import Path

from tools.amd import active20_menu, retire_bench
from tools.amd.master_menu import capture_menu, write_esp
from tools.amd.survey_bench import machine, probes
from tools.core.qmp import Monitor
from tools.input.input_bench import boot, controller_args
from tools.metal.metal_contract import ASM, SURVEY
from tools.platform.platform_contract import ROOT, LLVM, H, PAGE, require, run, sha256

ELF = "EFI/BMO-X2/cpu21.elf"
CONF = "EFI/BMO-X2/limine.conf"
REPORT = ROOT/"Reports/cpu21.json"
OPTION = b"\n/13 - SONDA 21 - CPU acuse anterior - rechazo esperado\n    protocol: limine\n    path: boot():/EFI/BMO-X2/cpu21.elf\n    resolution: 800x600x32\n"
RETIRE = SURVEY+"diagnostics/retire.inc"
PANEL = SURVEY+"diagnostics/survey.inc"
OLD_TITLE = b" SONDA 06 / RETIRADA / HEX      "
NEW_TITLE = b" SONDA 21 / ACUSE ANTERIOR      "
OLD_END = b" PARADA / REVISAR FASE          "
NEW_END = b" RECHAZO ESPERADO / ERROR 50    "


def substitute(data, old, new):
    require(data.count(old)==1 and len(old)==len(new), "overlay ambiguo")
    return data.replace(old,new)


def assemble(folder, normal, labels, expected_deps):
    folder.mkdir()
    overlay = folder/"overlay"
    source = (ROOT/RETIRE).read_bytes().replace(b"\r\n",b"\n")
    visual = (ROOT/PANEL).read_bytes().replace(b"\r\n",b"\n")
    source = substitute(source,b"mov dword [r9+ACK], 2",b"mov dword [r9+ACK], 1")
    visual = substitute(substitute(visual,OLD_TITLE,NEW_TITLE),OLD_END,NEW_END)
    for path, data in ((RETIRE,source),(PANEL,visual)):
        dest = overlay/path.removeprefix("kernel/")
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(data)
    flags = ["-DCPU_SURVEY=1","-DCPU_AP=1","-DCPU_IPI=1","-DCPU_RETIRE=1"]
    obj = folder/"kernel.o"
    run("nasm","-Wall","-Werror","-w-reloc-rel-dword","-w-reloc-abs-dword","-w-reloc-abs-qword",
        *flags,"-f","elf64","-I",overlay,"-I","kernel/","-MD",folder/"asm.d","-MT","kernel.o","-o",obj,ASM)
    dep_tokens = (folder/"asm.d").read_text().replace("\\\n"," ").replace("\\ ","<SPACE>").split()[2:]
    seen = set()
    for dep in dep_tokens:
        p = (ROOT/dep.replace("<SPACE>"," ")).resolve()
        if p.is_relative_to(overlay):
            name = "kernel/"+p.relative_to(overlay).as_posix()
            require(name in (RETIRE,PANEL),"overlay ajeno")
        else:
            require(p.is_relative_to(ROOT/"kernel"),"fuente ajena")
            name = p.relative_to(ROOT).as_posix()
        seen.add(name)
    require(seen==set(expected_deps)-{SURVEY+"diagnostics/survey.ld","kernel/boot/ryzen_retire.conf"},"dependencias")
    args = [LLVM/"ld.lld.exe","-T",SURVEY+"diagnostics/survey.ld","-z","max-page-size=4096","--build-id=none",obj]
    run(*args,"-o",folder/"symbols.elf")
    run(*args,"--strip-all","-o",folder/"entry.elf")
    got = {}
    for line in run(LLVM/"llvm-nm.exe","-n",folder/"symbols.elf").splitlines():
        address,kind,name = line.split()
        if kind.lower()!="a":
            got[name] = int(address,16)-H
    require(got==labels,"layout distinto")
    image=(folder/"entry.elf").read_bytes()
    stale,status = probes(normal,labels,True,True,True)["stale"]
    require(status=="8","control previo")
    expected=substitute(substitute(stale,OLD_TITLE,NEW_TITLE),OLD_END,NEW_END)
    require(image==expected,"diferencia fuera del control y leyendas")
    return image,{"retire_overlay":sha256(source),"panel_overlay":sha256(visual)}


def check_sample(case,row,image,labels):
    require(row["debug"]=="8" and row["values"][20:]==[4095,4095,1,12,4095,80],"rechazo no acreditado")
    require("amdvi_" not in (case/"trace").read_text("ascii"),"traza AMD-Vi")
    mem=(case/"ram.bin").read_bytes()
    require(struct.unpack_from("<Q",mem,labels["pt"]+64)[0]==0,"hoja presente")
    for i in range(12):
        slot=labels["slots"]+2048*i
        ack,cmd,identity,_=struct.unpack_from("<4I",mem,slot)
        require((ack,cmd,identity)==((-2)&0xffffffff if i==0 else 1,1,i),"acuse anterior "+str(i))
    require(sha256((case/"screen.png").read_bytes())==row["screen_sha256"],"captura")
    return row


def config(args,key,bridge):
    return machine(args,"normal",bridge)+["-nic","none"]


def menu_trial(folder, content, image, labels):
    folder.mkdir()
    write_esp(folder/"esp",content)
    (folder/"esp/startup.nsh").write_bytes(b"fs0:\\EFI\\BMO-X2\\BOOTX64.EFI\r\n")
    q=LLVM.parent.parent/"qemu/qemu-system-x86_64.exe"
    for name,src in (("code","edk2-x86_64-code.fd"),("vars","edk2-i386-vars.fd")):
        shutil.copyfile(q.parent/"share"/src,folder/(name+".fd"))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        addr=sock.getsockname()
    args=config(controller_args(q),"normal",False)+["-display","none","-no-shutdown","-trace","enable=amdvi_*,file=trace",
        "-qmp",f"tcp:127.0.0.1:{addr[1]},server=on,wait=off"]
    with subprocess.Popen(args,cwd=folder,creationflags=getattr(subprocess,"BELOW_NORMAL_PRIORITY_CLASS",0)) as proc:
        try:
            until=time.monotonic()+45
            while True:
                try:
                    conn=socket.create_connection(addr,timeout=5)
                    break
                except ConnectionRefusedError:
                    require(time.monotonic()<until and proc.poll() is None,"QMP")
                    time.sleep(.1)
            with conn,conn.makefile("rwb") as stream:
                m=Monitor(stream)
                digest=None
                while time.monotonic()<until:
                    digest=capture_menu(m,folder)
                    if digest:
                        time.sleep(.25)
                        if capture_menu(m,folder)==digest:
                            break
                        digest=None
                    time.sleep(.2)
                require(digest is not None,"menu no aparece")
                log=folder/"debug.log"
                time.sleep(3.2)
                require(capture_menu(m,folder)==digest and not log.stat().st_size,"menu no espera")
                selected=digest
                for i in range(12):
                    m.command("send-key",keys=[{"type":"qcode","data":"down"}],**{"hold-time":60})
                    end=time.monotonic()+5
                    old=selected
                    while time.monotonic()<end:
                        new=capture_menu(m,folder)
                        if new and new!=old:
                            time.sleep(.15)
                            if capture_menu(m,folder)==new:
                                selected=new
                                break
                        time.sleep(.12)
                    require(selected!=old,"seleccion "+str(i))
                m.command("screendump",filename="selected.png",format="png")
                m.command("send-key",keys=[{"type":"qcode","data":"ret"}],**{"hold-time":60})
                until=time.monotonic()+45
                while not log.stat().st_size:
                    require(time.monotonic()<until and proc.poll() is None,"entrada")
                    time.sleep(.05)
                time.sleep(.25)
                row=retire_bench.capture(m,folder,proc,image,labels,"8")
                m.command("quit")
            proc.wait(timeout=5)
        finally:
            if proc.poll() is None:
                proc.terminate()
    return dict(default=digest,selected=selected,keys=["down"]*12+["ret"],
                sample=check_sample(folder,row,image,labels))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,required=True)
    args=parser.parse_args()
    old=active20_menu.check_media(args.source)
    folder=Path(tempfile.mkdtemp(prefix="cpu21-",dir=ROOT/"build/host"))
    print(folder,flush=True)
    sealed,labels,base_cases=retire_bench.build(folder/"base")
    # build devuelve cabecera, etiquetas y casos. El normal esta sellado.
    normal=base_cases["normal"][0]
    from tools.metal.metal_contract import assemble as original
    normal2,labels2,deps=original(folder/"base-check",survey=True,ap=True,ipi=True,retire=True)
    require(normal2==normal and labels2==labels,"base")
    image,overlays=assemble(folder/"first",normal,labels,deps)
    require((image,overlays)==assemble(folder/"repeat-build",normal,labels,deps),"enlace no reproducible")
    rows={}
    # El caso positivo conserva su prueba normal original. El control
    # negativo es independiente y no promueve la version integrada.
    for name,blob,status in (("normal",normal,"9"),("cpu21",image,"8"),("repeat",image,"8")):
        case=folder/name
        row=boot(case,blob,lambda m,c,p:retire_bench.capture(m,c,p,blob,labels,status),
                 local=True,survey="retire",configure_machine=config)
        if status=="8":
            check_sample(case,row,image,labels)
        else:
            require(row["values"][20:]==[4095,4095,1,12,4095,0],"control positivo")
            require("amdvi_" not in (case/"trace").read_text("ascii"),"traza AMD-Vi")
        rows[name]=row
        print(name,row["values"][20:],flush=True)
    content={k:(args.source/k).read_bytes() for k in old}
    require({k:sha256(v) for k,v in content.items()}==old,"medio cambio")
    require(ELF not in content and OPTION not in content[CONF],"entrada duplicada")
    content[CONF]+=OPTION
    content[ELF]=image
    menu=menu_trial(folder/"menu",content,image,labels)
    require(active20_menu.check_media(args.source)==old,"medio cambio")
    files={k:sha256(v) for k,v in content.items()}
    require(all(files[k]==v for k,v in old.items() if k!=CONF),"archivo previo")
    report=dict(profile="cpu21",state="qemu",permissions=[],physical_boot_verified=False,
                core=sealed.get("core"),base_sha256=sha256(normal),elf_sha256=sha256(image),
                code_bytes=sealed["code_bytes"],data_bytes=sealed["data_bytes"],source_dependencies=deps,
                overlays=overlays,files_before=old,files=files,cases=rows,menu=menu,
                candidate=str(folder.relative_to(ROOT)/"menu/esp"),scope="negative CPU receipt only")
    REPORT.write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    print("Sonda 21 lista en copia; A: no modificado.",flush=True)


if __name__=="__main__":
    main()

