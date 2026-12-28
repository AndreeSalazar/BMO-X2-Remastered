"""Stage and verify a passive Sonda 22 menu addition; install only when explicit."""
import argparse
import datetime as dt
import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path
from tools.amd.master_menu import capture_menu, write_esp
from tools.amd.master_compare import SHADOW_CONFIGS
from tools.core.qmp import Monitor
from tools.platform.platform_contract import ROOT, LLVM, require, sha256

BASE="EFI/BMO-X2/"
CONF=BASE+"limine.conf"
ELF=BASE+"sonda22.elf"
MODULE=BASE+"sonda22.bin"
REPORT=ROOT/"Reports/sonda22-menu.json"
INSTALL=ROOT/"Reports/sonda22-install.json"
MEDIA=Path("A:/")
OPTION=b"\n/14 - SONDA 22 - CPU + reserva sin DMA\n    protocol: limine\n    path: boot():/EFI/BMO-X2/sonda22.elf\n    module_path: boot():/EFI/BMO-X2/sonda22.bin\n    resolution: 800x600x32\n"


def prior():
    old=json.loads((ROOT/"Reports/cpu21-install.json").read_bytes())["files"]
    require(len(old)==17 and CONF in old and str(MEDIA.resolve()).upper()=="A:\\","medio")
    require(all(not (MEDIA/p).exists() for p in SHADOW_CONFIGS),"config duplicada")
    for k,h in old.items():
        p=(MEDIA/k).resolve(strict=True)
        require(p.is_relative_to(MEDIA.resolve()) and sha256(p.read_bytes())==h,"medio distinto: "+k)
    require(not(MEDIA/ELF).exists() and not(MEDIA/MODULE).exists(),"sonda ya presente")
    return old


def qemu_menu(folder):
    esp=folder/"esp"
    (esp/"startup.nsh").write_bytes(b"fs0:\\EFI\\BMO-X2\\BOOTX64.EFI\r\n")
    q=LLVM.parent.parent/"qemu/qemu-system-x86_64.exe"
    for name,src in [("code","edk2-x86_64-code.fd"),("vars","edk2-i386-vars.fd")]:
        shutil.copyfile(q.parent/"share"/src,folder/(name+".fd"))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0)); port=sock.getsockname()[1]
    args=[q,"-machine","q35,accel=tcg","-cpu","qemu64","-smp","12","-m","256M",
          "-nodefaults","-device","VGA","-nic","none","-display","none","-no-reboot","-no-shutdown",
          "-debugcon","file:debug.log","-drive","if=pflash,format=raw,readonly=on,file=code.fd",
          "-drive","if=pflash,format=raw,file=vars.fd","-drive","if=none,id=esp,format=raw,file=fat:rw:esp",
          "-device","ide-hd,drive=esp,bootindex=1","-qmp",f"tcp:127.0.0.1:{port},server=on,wait=off"]
    with subprocess.Popen(args,cwd=folder,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)|getattr(subprocess,"BELOW_NORMAL_PRIORITY_CLASS",0)) as proc:
        try:
            deadline=time.monotonic()+75
            while True:
                try: conn=socket.create_connection(("127.0.0.1",port),timeout=2); break
                except ConnectionRefusedError:
                    require(time.monotonic()<deadline and proc.poll() is None,"QMP")
                    time.sleep(.1)
            with conn,conn.makefile("rwb") as stream:
                m=Monitor(stream)
                log=folder/"debug.log"
                digest=None
                while time.monotonic()<deadline and proc.poll() is None:
                    d=capture_menu(m,folder)
                    if d:
                        time.sleep(.3)
                        if capture_menu(m,folder)==d: digest=d; break
                    time.sleep(.2)
                require(digest is not None,"menu no aparece")
                time.sleep(1)
                require(capture_menu(m,folder)==digest and not log.stat().st_size,"menu no espera")
                selected=digest
                for i in range(13):
                    m.command("send-key",keys=[{"type":"qcode","data":"down"}],**{"hold-time":60})
                    end=time.monotonic()+6; old=selected
                    while time.monotonic()<end:
                        d=capture_menu(m,folder)
                        if d and d!=old:
                            time.sleep(.15)
                            if capture_menu(m,folder)==d: selected=d; break
                        time.sleep(.1)
                    require(selected!=old,"seleccion "+str(i))
                m.command("screendump",filename="selected.png",format="png")
                m.command("send-key",keys=[{"type":"qcode","data":"ret"}],**{"hold-time":60})
                end=time.monotonic()+50
                while not log.stat().st_size:
                    require(time.monotonic()<end and proc.poll() is None,"sin entrada")
                    time.sleep(.1)
                time.sleep(.2)
                require(log.read_text("ascii")=="9","fase incorrecta")
                m.command("screendump",filename="screen.png",format="png")
                m.command("quit")
            proc.wait(timeout=5)
        finally:
            if proc.poll() is None: proc.terminate()
    return {"selected_option":14,"phase":9,"menu_sha256":selected,
            "screen_sha256":sha256((folder/"screen.png").read_bytes())}


def stage():
    require(not REVIEW_exists(),"informe previo")
    old=prior()
    proof=json.loads((ROOT/"Reports/sonda22.json").read_bytes())
    require(proof["state"]=="qemu" and proof["permissions"]==[] and not proof["device_programming"],"alcance")
    package=ROOT/"build/candidate-sonda22"
    content={k:(MEDIA/k).read_bytes() for k in old}
    require(all(sha256(v)==old[k] for k,v in content.items()),"lectura")
    content[ELF]=(package/"arena.elf").read_bytes()
    content[MODULE]=(package/"arena.bin").read_bytes()
    require(sha256(content[ELF])==proof["elf_sha256"] and len(content[MODULE])==2097152,"candidato")
    content[CONF]+=OPTION
    folder=Path(tempfile.mkdtemp(prefix="sonda22-menu-",dir=ROOT/"build/host"))
    write_esp(folder/"esp",content)
    menu=qemu_menu(folder)
    require(prior()==old,"medio cambio")
    row={"profile":"sonda22_passive","state":"qemu","physical_boot_verified":False,
         "permissions":[],"old":old,"new":{k:sha256(v) for k,v in content.items()},
         "candidate":str(folder.relative_to(ROOT)/"esp"),"menu":menu}
    with REPORT.open("x",encoding="ascii") as f: json.dump(row,f,indent=2)
    for name,target in [("selected.png","sonda22-menu.png"),("screen.png","sonda22-menu-result.png")]:
        shutil.copyfile(folder/name,ROOT/"Reports"/target)
    print("Menu virtual: 14, fase 09; se conservaron todas las opciones anteriores.")


def REVIEW_exists():
    return REPORT.exists() or INSTALL.exists()


def write_new(path,data):
    with path.open("xb") as f:
        f.write(data);f.flush();os.fsync(f.fileno())
    require(sha256(path.read_bytes())==sha256(data),"escritura")


def install():
    require(not INSTALL.exists(),"recibo previo")
    old=prior()
    row=json.loads(REPORT.read_bytes())
    require(row["state"]=="qemu" and row["permissions"]==[] and row["old"]==old
            and row["menu"]["selected_option"]==14 and row["menu"]["phase"]==9,"sin prueba de menu")
    wanted=row["new"]
    require(set(wanted)==set(old)|{ELF,MODULE} and all(wanted[k]==h for k,h in old.items() if k!=CONF),"cambio ajeno")
    candidate=(ROOT/row["candidate"]).resolve(strict=True)
    require(candidate.is_relative_to((ROOT/"build/host").resolve()),"candidato")
    content={k:(candidate/k).read_bytes() for k in wanted}
    require(all(sha256(v)==wanted[k] for k,v in content.items()) and content[CONF]==(MEDIA/CONF).read_bytes()+OPTION,"huella")
    stamp=dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    backup=ROOT/"build/backups"/("efi-before-sonda22-"+stamp)
    backup.mkdir(parents=True)
    for k,h in old.items():
        dst=backup/k;dst.parent.mkdir(parents=True,exist_ok=True)
        write_new(dst,(MEDIA/k).read_bytes());require(sha256(dst.read_bytes())==h,"respaldo")
    require(prior()==old,"medio cambio")
    conf=MEDIA/CONF; tmp=conf.with_name("limine.sonda22.tmp"); restore=conf.with_name("limine.sonda22.restore.tmp")
    require(not tmp.exists() and not restore.exists(),"tmp previo")
    swapped=False
    try:
        write_new(MEDIA/ELF,content[ELF]);write_new(MEDIA/MODULE,content[MODULE]);write_new(tmp,content[CONF])
        require(sha256(conf.read_bytes())==old[CONF],"menu cambio")
        os.replace(tmp,conf);swapped=True
        actual={k:sha256((MEDIA/k).read_bytes()) for k in wanted}
        require(actual==wanted,"cotejo despues")
    except BaseException:
        if swapped and sha256(conf.read_bytes())==wanted[CONF]:
            write_new(restore,(backup/CONF).read_bytes());os.replace(restore,conf)
        raise
    receipt={"profile":"sonda22_passive","state":"installed_not_booted","physical_boot_verified":False,
             "permissions":[],"backup":str(backup.relative_to(ROOT)),"backup_hashes":old,
             "files":actual,"menu_option":14,"installed_utc":dt.datetime.now(dt.timezone.utc).isoformat()}
    with INSTALL.open("x",encoding="ascii") as f: json.dump(receipt,f,indent=2)
    print("SONDA 22, opcion 14 instalada; 17 respaldos; 19 huellas cotejadas.")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--install",action="store_true")
    install() if p.parse_args().install else stage()