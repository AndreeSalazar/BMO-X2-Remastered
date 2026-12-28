"""Probar la opcion manual 9 de la sonda 17. El medio de origen solo se lee."""
import argparse
import json
import tempfile
from pathlib import Path

from tools.amd import retire_media as media, route17
from tools.amd.master_menu import select, write_esp
from tools.amd.retire_bench import capture
from tools.input.input_bench import boot
from tools.metal.usb_b_controls import group
from tools.platform.platform_contract import ROOT, require, sha256

OLD = dict(branch=True,owner=True,revoke=True,active=True,segment=True)
NEW = dict(**OLD,route=True)
REPORT = ROOT/"Reports/ryzen-route-menu.json"


def package(source,image):
    installed = (source/media.ROUTE_ELF).exists()
    media.check_media(source,**(NEW if installed else OLD))
    content = {k:(source/k).read_bytes() for k in media.expected(**OLD)}
    if not installed:
        content[media.CONF] += media.ROUTE_OPTION
    content[media.ROUTE_ELF] = image
    media.check_package(content,**NEW)
    return content


def validate(report,board):
    require(report["state"]=="qemu" and report["physical_boot_verified"] is False
            and report["permissions"]==[] and report["files"]==media.expected(**NEW)
            and report["board"]==board and report["board"]["sha256"]==media.ROUTE_PIN
            and board["pci_writes_after_entry"]==0 and board["debug"]=="8"
            and board["values"][20:]==route17.branch.ACK+route17.branch.CLOSED,
            "menu 17 sin cotejo de placa")
    menu = report["menu"]
    require(menu["keys"]==["down"]*8+["ret"] and menu["waited_without_keys_ms"]>=3200
            and menu["default_sha256"]!=menu["selected_sha256"],"seleccion manual 17")


def exercise(folder,source,image,l):
    content = package(source,image)
    case = folder/"board"
    case.mkdir()
    receipt = {}
    def choose(m,c):
        receipt.update(select(m,c,"route"))
    def sample(m,c,p):
        row = capture(m,c,p,image,l,"8",branch=True)
        row["functions"] = group(m)
        return row
    def config(args,key,bridge):
        return route17.branch.config(args,key,bridge,l)
    sample_row = boot(case,image,sample,local=True,survey="route_menu",prepared=content,
                      before_boot=choose,configure_machine=config)
    media.check_media(case/"esp",**NEW)
    (case/"sample.json").write_text(json.dumps(sample_row),"ascii")
    row = route17.audit(case,image,l,"8")
    route17.branch.verify("board",row,image,"8",route_cases=route17.expected())
    write_esp(folder/"esp",content)
    media.check_media(folder/"esp",**NEW)
    return dict(state="qemu",physical_boot_verified=False,permissions=[],files=media.expected(**NEW),
                menu=receipt,board=row)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--source",type=Path)
    mode.add_argument("--media",type=Path)
    mode.add_argument("--review",action="store_true")
    parser.add_argument("--record",action="store_true")
    args = parser.parse_args()
    require(not args.record or args.source,"registrar solo tras probar el menu")
    folder = Path(tempfile.mkdtemp(prefix="menu17-",dir=ROOT/"build/host"))
    print(folder,flush=True)
    image,l,board = route17.review(folder)
    if args.source:
        report = exercise(folder,args.source,image,l)
        validate(report,board)
        path = REPORT if args.record else folder/"report.json"
        path.write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    else:
        validate(json.loads(REPORT.read_bytes()),board)
        if args.media:
            media.check_media(args.media,**NEW)
    print("Menu 17 cotejado. Opcion 9 manual, sin entrega de B.")


if __name__=="__main__":
    main()
