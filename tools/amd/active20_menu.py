"""Copia de menu 19 con SONDA 20. Seleccion QEMU; no modifica A:."""
import argparse
import json
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path

from tools.amd import branch_bench as branch
from tools.amd.active20 import assemble, inspect
from tools.amd.master_menu import capture_menu, write_esp
from tools.amd.retire_media import CONF, SHADOW_CONFIGS
from tools.core.qmp import Monitor
from tools.input.usb_bench import controller_args
from tools.metal.arena19_menu import check_installed
from tools.platform.platform_contract import ROOT, LLVM, H, require, sha256

ELF="EFI/BMO-X2/active20.elf"
OPTION=b"""
/12 - SONDA 20 - Rust CPL3 y 12 bajas - sin DMA
    protocol: limine
    path: boot():/EFI/BMO-X2/active20.elf
    resolution: 800x600x32
"""
REPORT=ROOT/"Reports/active20-menu.json"


def exercise(folder,labels):
    q=LLVM.parent.parent/"qemu/qemu-system-x86_64.exe"
    for name,src in [("code","edk2-x86_64-code.fd"),("vars","edk2-i386-vars.fd")]:
        shutil.copyfile(q.parent/"share"/src,folder/(name+".fd"))
    (folder/"esp/startup.nsh").write_bytes(b"fs0:\\EFI\\BMO-X2\\BOOTX64.EFI\r\n")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
    args=branch.config(controller_args(q),"board",True,labels)+["-nic","none","-display","none","-no-shutdown","-trace","enable=amdvi_*,file=trace",
          "-qmp",f"tcp:127.0.0.1:{port},server=on,wait=off"]
    with subprocess.Popen(args,cwd=folder,creationflags=getattr(subprocess,"BELOW_NORMAL_PRIORITY_CLASS",0)) as proc:
        try:
            until=time.monotonic()+45
            while True:
                try:
                    conn=socket.create_connection(("127.0.0.1",port),timeout=5);break
                except ConnectionRefusedError:
                    require(time.monotonic()<until and proc.poll() is None,"QMP");time.sleep(.1)
            with conn,conn.makefile("rwb") as stream:
                m=Monitor(stream)
                digest=None
                while time.monotonic()<until:
                    digest=capture_menu(m,folder)
                    if digest:
                        time.sleep(.25)
                        if capture_menu(m,folder)==digest:break
                        digest=None
                    time.sleep(.2)
                require(digest is not None,"menu no aparece")
                log=folder/"debug.log"
                time.sleep(3.2)
                require(capture_menu(m,folder)==digest and not log.stat().st_size,"menu no espera")
                selected=digest
                for i in range(11):
                    m.command("send-key",keys=[{"type":"qcode","data":"down"}],**{"hold-time":60})
                    end=time.monotonic()+5;old=selected
                    while time.monotonic()<end:
                        image=capture_menu(m,folder)
                        if image and image!=old:
                            time.sleep(.15)
                            if capture_menu(m,folder)==image:selected=image;break
                        time.sleep(.12)
                    require(selected!=old,"seleccion "+str(i))
                m.command("screendump",filename="selected.png",format="png")
                m.command("send-key",keys=[{"type":"qcode","data":"ret"}],**{"hold-time":60})
                until=time.monotonic()+45
                while not log.stat().st_size:
                    require(time.monotonic()<until and proc.poll() is None,"entrada");time.sleep(.05)
                time.sleep(.2)
                require(log.read_text("ascii")=="8","ELF de placa debe rechazar MCFG virtual")
                row=branch.capture(m,folder,proc,(folder/"esp"/ELF).read_bytes(),labels,"8",branch=True)
                m.command("quit")
            proc.wait(timeout=5)
        finally:
            if proc.poll() is None:proc.terminate()
    body=branch.cpu_trace((folder/"trace").read_text("ascii"))
    require(row["values"][16:18]==[0,0] and row["values"][31]==0x70,"servicio abierto en placa sobre Q35")
    return dict(default_sha256=digest,selected_sha256=selected,keys=["down"]*11+["ret"],
                waited_without_keys_ms=3200,board=row,pci_writes_after_entry=0)


def verify(row,pin):
    old=json.loads((ROOT/"Reports/arena19-menu.json").read_bytes())["files"]
    require(row["state"]=="qemu" and row["physical_boot_verified"] is False and row["permissions"]==[]
            and row["files_before"]==old and set(row["files"])==set(old)|{ELF}
            and all(row["files"][k]==v for k,v in old.items() if k!=CONF)
            and row["files"][ELF]==pin["sha256"] and row["menu"]["keys"]==["down"]*11+["ret"]
            and row["menu"]["board"]["debug"]=="8"
            and row["menu"]["board"]["values"][16:18]==[0,0] and row["menu"]["pci_writes_after_entry"]==0,
            "menu 20")


def check_media(root):
    root=root.resolve(strict=True);report=json.loads(REPORT.read_bytes())
    pin=json.loads((ROOT/"kernel/manifest.json").read_bytes())["active20"];verify(report,pin)
    for path in (*SHADOW_CONFIGS,"limine.conf"):
        require(not (root/path).exists(),"config ajena")
    for k,want in report["files"].items():
        p=(root/k).resolve(strict=True)
        require(p.is_relative_to(root) and p.is_file() and sha256(p.read_bytes())==want,"archivo "+k)
    return report["files"]


def main():
    p=argparse.ArgumentParser(description=__doc__);g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--source",type=Path);g.add_argument("--review",action="store_true");g.add_argument("--media",type=Path)
    a=p.parse_args();manifest=json.loads((ROOT/"kernel/manifest.json").read_bytes());pin=manifest["active20"]
    if a.review or a.media:
        row=json.loads(REPORT.read_bytes());verify(row,pin)
        if a.media:print("Menu 12 cotejado",len(check_media(a.media)),"archivos, sin arranque fisico.")
        else:print("Menu 12 verificado en copia QEMU.")
        return
    old=check_installed(a.source)
    folder=Path(tempfile.mkdtemp(prefix="active20-menu-",dir=ROOT/"build/host"))
    image,l,deps=assemble(folder/"symbols")
    require(sha256(image)==pin["sha256"],"ELF")
    content={k:(a.source/k).read_bytes() for k in old}
    require({k:sha256(v) for k,v in content.items()}==old,"medio cambio")
    content[CONF]+=OPTION;content[ELF]=image
    write_esp(folder/"esp",content)
    print(folder,flush=True)
    row=dict(state="qemu",permissions=[],physical_boot_verified=False,core=manifest["unified"]["image_sha256"],
             files_before=old,files={k:sha256(v) for k,v in content.items()},menu=exercise(folder,l))
    verify(row,pin)
    require(all(sha256((folder/"esp"/k).read_bytes())==v for k,v in row["files"].items()),"copia cambio")
    require(check_installed(a.source)==old,"medio cambio")
    REPORT.write_text(json.dumps(row,indent=2)+"\n","ascii",newline="\n")
    print("Menu 12 probado; medio fisico no modificado.")


if __name__=="__main__":main()
