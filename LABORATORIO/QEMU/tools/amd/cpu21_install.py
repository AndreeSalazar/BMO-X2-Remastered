import datetime as dt
import json
from pathlib import Path
import os
import shutil
from tools.platform.platform_contract import ROOT, require, sha256
from tools.amd.active20_menu import check_media
from tools.amd.cpu21 import ELF, CONF, OPTION

def write_new(path,data):
    with path.open("xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    require(sha256(path.read_bytes())==sha256(data),"escritura")

def main():
    media=Path("A:/").resolve()
    require(str(media).upper()=="A:\\","volumen")
    report=json.loads((ROOT/"Reports/cpu21.json").read_bytes())
    closure=json.loads((ROOT/"Reports/closure.json").read_bytes())
    old=check_media(media)
    prior=json.loads((ROOT/"Reports/active20-install.json").read_bytes())
    entry="EFI/BMO-X2/entry.elf"
    require(old==prior["files"] and sha256((media/entry).read_bytes())==prior["entry_sha256"],"entrada principal")
    wanted=report["files"]
    require(old==report["files_before"] and set(wanted)==set(old)|{ELF},"lista")
    require(all(wanted[k]==v for k,v in old.items() if k!=CONF),"cambio ajeno")
    require(report["state"]=="qemu" and report["permissions"]==[] and
            report["elf_sha256"]==wanted[ELF] and report["menu"]["keys"]==["down"]*12+["ret"],"estado")
    for name in ["cpu21","repeat"]:
        require(report["cases"][name]["values"][20:]==[4095,4095,1,12,4095,80],"rechazo")
    require(report["cases"]["normal"]["values"][20:]==[4095,4095,1,12,4095,0] and
            report["menu"]["sample"]["values"][20:]==[4095,4095,1,12,4095,80],"menu")
    candidate=(ROOT/report["candidate"]).resolve(strict=True)
    require(candidate.is_relative_to((ROOT/"build/host").resolve()) and
            {k:sha256((candidate/k).read_bytes()) for k in wanted}==wanted,"copia")
    require((candidate/CONF).read_bytes()==(media/CONF).read_bytes()+OPTION,"menu agregado")
    require(not (media/ELF).exists(),"ELF previo")
    stamp=dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    backup=ROOT/"build/backups"/("efi20-before-cpu21-"+stamp)
    backup.mkdir(parents=True)
    for name,digest in old.items():
        src=(media/name).resolve(strict=True)
        require(src.is_relative_to(media),"ruta")
        dst=backup/name
        dst.parent.mkdir(parents=True,exist_ok=True)
        write_new(dst,src.read_bytes())
        require(sha256(dst.read_bytes())==digest,"respaldo")
    write_new(backup/entry,(media/entry).read_bytes())
    require(check_media(media)==old and sha256((backup/entry).read_bytes())==sha256((media/entry).read_bytes())==prior["entry_sha256"],"medio cambio")
    conf=media/CONF
    tmp=conf.with_name("limine.cpu21.tmp")
    restore=conf.with_name("limine.cpu21.restore.tmp")
    require(not tmp.exists() and not restore.exists(),"tmp previo")
    elf=media/ELF
    require(not elf.exists(),"ELF existente")
    swapped=False
    try:
        write_new(elf,(candidate/ELF).read_bytes())
        write_new(tmp,(candidate/CONF).read_bytes())
        require(sha256(conf.read_bytes())==old[CONF],"menu cambio")
        os.replace(tmp,conf)
        swapped=True
        actual={k:sha256((media/k).read_bytes()) for k in wanted}
        require(actual==wanted and sha256((media/entry).read_bytes())==prior["entry_sha256"],"cotejo despues")
        actual[entry]=prior["entry_sha256"]
    except BaseException:
        if swapped and sha256(conf.read_bytes())==wanted[CONF]:
            write_new(restore,(backup/CONF).read_bytes())
            os.replace(restore,conf)
        if tmp.exists() and sha256(tmp.read_bytes())==wanted[CONF]:
            tmp.unlink()
        # Si el ELF quedo completo, sin menu, permanece inalcanzable.
        raise
    install=dict(profile="cpu21",state="installed_not_booted",physical_boot_verified=False,
        permissions=[],programmed=False,core=closure["image_sha256"],
        backup=backup.relative_to(ROOT).as_posix(),backup_hashes=dict(old,**{entry:prior["entry_sha256"]}),files=actual,
        entry_sha256=actual["EFI/BMO-X2/entry.elf"],menu_option=13,
        installed_utc=dt.datetime.now(dt.timezone.utc).isoformat())
    (ROOT/"Reports/cpu21-install.json").write_text(json.dumps(install,indent=2)+"\n","ascii")
    report["core"]=closure["image_sha256"]
    (ROOT/"Reports/cpu21.json").write_text(json.dumps(report,indent=2)+"\n","ascii")
    # Captura QMP real del menu de prueba y el panel final.
    for name,dest in (("screen.png","cpu21.png"),("selected.png","cpu21-menu.png")):
        p=candidate.parent/name
        shutil.copyfile(p,ROOT/"Reports"/dest)
        require(sha256(p.read_bytes())==sha256((ROOT/"Reports"/dest).read_bytes()),"captura")
    print("A: SONDA 21 opcion 13; respaldo",len(old),"huellas verificadas",len(actual),flush=True)

if __name__=="__main__":
    main()

