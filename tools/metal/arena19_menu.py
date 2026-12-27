"""Preparar una copia del menu 18 y probar la opcion 11. Nunca escribir el medio."""
import argparse
import json
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path

from tools.amd import retire_media as media
from tools.amd.master_menu import capture_menu, write_esp
from tools.core.qmp import Monitor
from tools.metal.arena19 import assemble, analyze, PAYLOAD, SIZE
from tools.platform.platform_contract import H, LLVM, ROOT, require, sha256

OLD=dict(branch=True,owner=True,revoke=True,active=True,segment=True,route=True,gsi=True)
ELF="EFI/BMO-X2/arena19.elf"
DATA="EFI/BMO-X2/arena19.bin"
OPTION=b"""
/11 - SONDA 19 - Arena DTE 2 MiB - sin DMA
    protocol: limine
    path: boot():/EFI/BMO-X2/arena19.elf
    module_path: boot():/EFI/BMO-X2/arena19.bin
    resolution: 800x600x32
"""
REPORT=ROOT/"Reports/arena19-menu.json"


def exercise(folder,labels):
    q=LLVM.parent.parent/"qemu/qemu-system-x86_64.exe"
    for name,src in [("code","edk2-x86_64-code.fd"),("vars","edk2-i386-vars.fd")]:
        shutil.copyfile(q.parent/"share"/src,folder/(name+".fd"))
    (folder/"esp/startup.nsh").write_bytes(b"fs0:\\EFI\\BMO-X2\\BOOTX64.EFI\r\n")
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
                for i in range(10):
                    m.command("send-key",keys=[{"type":"qcode","data":"down"}],**{"hold-time":60})
                    end=time.monotonic()+5
                    prior=selected
                    while time.monotonic()<end:
                        image=capture_menu(m,folder)
                        if image and image!=prior:
                            time.sleep(.15)
                            if capture_menu(m,folder)==image:
                                selected=image;break
                        time.sleep(.12)
                    require(selected!=prior,"seleccion "+str(i))
                m.command("screendump",filename="selected.png",format="png")
                m.command("send-key",keys=[{"type":"qcode","data":"ret"}],**{"hold-time":60})
                until=time.monotonic()+25
                while not log.stat().st_size:
                    require(time.monotonic()<until and proc.poll() is None,"sin entrada");time.sleep(.05)
                time.sleep(.15)
                require(log.read_text("ascii")=="9","fase sonda 19")
                regs=m.command("human-monitor-command",**{"command-line":"info registers"})
                require("HLT=1" in regs,"sonda no detenida")
                values={k:m.memory(H+labels[k],size) for k,size in (
                    ("stage","w"),("arena_base","g"),("arena_pages","w"),("map_type","w"),
                    ("arena_entries","w"),("grants","w"))}
                require(values["stage"]==9 and values["arena_pages"]==512 and values["map_type"]==6
                        and values["arena_entries"]==65536 and values["grants"]==0,"recibo")
                m.command("pmemsave",val=values["arena_base"],size=SIZE,filename="arena-read.bin")
                require((folder/"arena-read.bin").read_bytes()==PAYLOAD,"RAM leida")
                m.command("screendump",filename="result.png",format="png")
                m.command("quit")
            proc.wait(timeout=5)
        finally:
            if proc.poll() is None:proc.terminate()
    return dict(default_sha256=digest,selected_sha256=selected,keys=["down"]*10+["ret"],
                waited_without_keys_ms=3200,fields=values,ram_sha256=sha256(PAYLOAD))


def check_installed(root):
    root=root.resolve(strict=True)
    prior=media.expected(**OLD)
    row=json.loads(REPORT.read_bytes())
    require(row["files_before"]==prior and set(row["files"])==set(prior)|{ELF,DATA},"menu previo")
    for path in (*media.SHADOW_CONFIGS,"limine.conf"):
        require(not (root/path).exists(),"otra configuracion "+path)
    for path,wanted in row["files"].items():
        f=(root/path).resolve(strict=True)
        require(f.is_relative_to(root) and f.is_file() and sha256(f.read_bytes())==wanted,"archivo distinto "+path)
    return row["files"]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    g=p.add_mutually_exclusive_group(required=True);g.add_argument("--source",type=Path);g.add_argument("--review",action="store_true");g.add_argument("--media",type=Path)
    a=p.parse_args()
    m=json.loads((ROOT/"kernel/manifest.json").read_bytes());pin=m["arena19"]
    prior=media.expected(**OLD)
    if a.review or a.media:
        row=json.loads(REPORT.read_bytes())
        require(row["state"]=="qemu" and row["physical_boot_verified"] is False and row["permissions"]==[]
                and row["files_before"]==prior and row["files"][ELF]==pin["sha256"]
                and row["files"][DATA]==sha256(PAYLOAD) and row["core"]==m["unified"]["image_sha256"]
                and all(row["files"][k]==v for k,v in prior.items() if k!=media.CONF)
                and set(row["files"])==set(prior)|{ELF,DATA}
                and row["menu"]["keys"]==["down"]*10+["ret"] and row["menu"]["fields"]["stage"]==9
                and row["menu"]["ram_sha256"]==sha256(PAYLOAD)
                and row["menu"]["fields"]["grants"]==0,"menu 19")
        if a.media:
            files=check_installed(a.media)
            print("Menu 11 instalado y cotejado:",len(files),"huellas; sin prueba fisica")
        else:
            print("Menu candidato 11 cotejado.")
        return
    media.check_media(a.source,**OLD)
    folder=Path(tempfile.mkdtemp(prefix="arena19-menu-",dir=ROOT/"build/host"))
    image,labels=assemble(folder/"symbols")
    require(sha256(image)==pin["sha256"],"ELF distinto")
    content={k:(a.source/k).read_bytes() for k in prior}
    require({k:sha256(v) for k,v in content.items()}==prior,"medio cambio")
    content[media.CONF]+=OPTION
    content[ELF]=image;content[DATA]=PAYLOAD
    write_esp(folder/"esp",content)
    print(folder,flush=True)
    row=dict(state="qemu",physical_boot_verified=False,permissions=[],core=m["unified"]["image_sha256"],
             files_before=prior,files={k:sha256(v) for k,v in content.items()},menu=exercise(folder,labels))
    require(all(sha256((folder/"esp"/k).read_bytes())==v for k,v in row["files"].items()),"copia modificada")
    media.check_media(a.source,**OLD)
    REPORT.write_text(json.dumps(row,indent=2)+"\n","ascii",newline="\n")
    shutil.copyfile(folder/"result.png",ROOT/"Reports/arena19.png")
    print("Menu 11 verificado; A: permanece en menu 18.")


if __name__=="__main__":main()
