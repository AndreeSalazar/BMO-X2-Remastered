"""Probar la opcion manual 10 sobre una copia del menu 17 o 18. Origen de solo lectura."""
import argparse
import json
import tempfile
from pathlib import Path

from tools.amd import retire_media as media
from tools.amd.master_menu import select, write_esp
from tools.amd.route_menu import NEW as OLD
from tools.metal import gsi18
from tools.platform.platform_contract import ROOT, require

NEW = dict(**OLD,gsi=True)
REPORT = ROOT/"Reports/gsi18-menu.json"


def exercise(folder,source,image,l):
    installed = (source/media.GSI_ELF).exists()
    media.check_media(source,**(NEW if installed else OLD))
    content = {k:(source/k).read_bytes() for k in media.expected(**OLD)}
    if not installed:
        content[media.CONF] += media.GSI_OPTION
    content[media.GSI_ELF] = image
    media.check_package(content,**NEW)
    receipt = {}
    def choose(m,c):
        receipt.update(select(m,c,"gsi"))
    case = folder/"normal"
    case.mkdir()
    row = gsi18.exercise(case,image,l,"9",local=True,survey="gsi_menu",prepared=content,before_boot=choose)
    media.check_media(case/"esp",**NEW)
    write_esp(folder/"esp",content)
    media.check_media(folder/"esp",**NEW)
    return dict(state="qemu",physical_boot_verified=False,delivery_verified=False,permissions=[],
                files=media.expected(**NEW),menu=receipt,board=row)


def validate(report,normal):
    require(report["state"]=="qemu" and report["physical_boot_verified"] is False
            and report["delivery_verified"] is False and report["permissions"]==[]
            and report["files"]==media.expected(**NEW) and report["board"]==normal
            and normal["sha256"]==media.GSI_PIN,"menu 18 sin cotejo")
    menu = report["menu"]
    require(menu["keys"]==["down"]*9+["ret"] and menu["waited_without_keys_ms"]>=3200
            and menu["default_sha256"]!=menu["selected_sha256"],"seleccion manual 18")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--source",type=Path)
    mode.add_argument("--media",type=Path)
    mode.add_argument("--review",action="store_true")
    parser.add_argument("--record",action="store_true")
    args = parser.parse_args()
    require(not args.record or args.source,"registrar solo con copia de menu")
    folder = Path(tempfile.mkdtemp(prefix="menu18-",dir=ROOT/"build/host"))
    print(folder,flush=True)
    image,l,normal = gsi18.review(folder)
    if args.source:
        row = exercise(folder,args.source,image,l)
        validate(row,normal)
        path = REPORT if args.record else folder/"report.json"
        path.write_text(json.dumps(row,indent=2)+"\n","ascii",newline="\n")
    else:
        validate(json.loads(REPORT.read_bytes()),normal)
        if args.media:
            media.check_media(args.media,**NEW)
    print("Menu 18 cotejado. Opcion 10 manual, sin entrega.")


if __name__=="__main__":
    main()
