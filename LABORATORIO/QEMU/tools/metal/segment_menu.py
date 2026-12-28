"""Preparar y probar la opcion manual 8 en una copia de la EFI."""
import argparse
import json
import tempfile
from pathlib import Path

from tools.amd import retire_media as media
from tools.amd.master_menu import select, write_esp
from tools.input.input_bench import boot
from tools.input.input_inventory import configure
from tools.metal import usb14
from tools.platform.platform_contract import ROOT, H, require, sha256

OLD = dict(branch=True,owner=True,revoke=True,active=True)
NEW = dict(**OLD,segment=True)


def package(source,image):
    installed = (source/media.SEGMENT_ELF).exists()
    media.check_media(source,**(NEW if installed else OLD))
    content = {k:(source/k).read_bytes() for k in media.expected(**OLD)}
    if not installed:
        content[media.CONF] += media.SEGMENT_OPTION
    content[media.SEGMENT_ELF] = image
    media.check_package(content,**NEW)
    return content


def exercise(folder,source,image,l):
    content = package(source,image)
    rids,plan,offsets = usb14.prior.evidence()
    case = folder/"usb_b"
    case.mkdir()
    receipt = {}
    def choose(m,c):
        receipt.update(select(m,c,"segment"))
    def config(args,key,bridge):
        return configure(args,key,True)+["-trace","enable=pci_cfg_write","-d","exec,nochain","-dfilter",f"{H:#x}+1"]
    def sample(m,c,p):
        return usb14.prior.capture(m,c,p,image,l,"9",plan,rids,offsets)
    row = boot(case,image,sample,local=True,survey="segment_menu",prepared=content,
               before_boot=choose,configure_machine=config)
    media.check_media(case/"esp",**NEW)
    trace = (case/"trace").read_text()
    marker = f"/{H:x}/"
    require(trace.count(marker)==1 and "pci_cfg_write" in trace.split(marker)[0] and
            "pci_cfg_write" not in trace.split(marker)[1],"escritura PCI")
    row.update(sha256=sha256(image),amdvi_writes=trace.count("amdvi_mmio_write"),
               translations=trace.count("amdvi_translation_result"))
    usb14.validate("usb_b",row,image,"9",plan,offsets)
    require(receipt["keys"]==["down"]*7+["ret"],"seleccion")
    write_esp(folder/"esp",content)
    media.check_media(folder/"esp",**NEW)
    return dict(state="qemu",physical_boot_verified=False,files=media.expected(**NEW),
                menu=receipt,screen_sha256=row["screen_sha256"],pci_writes_after_entry=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--source",type=Path)
    group.add_argument("--media",type=Path)
    args = parser.parse_args()
    if args.media:
        media.check_media(args.media,**NEW)
        print("Menu 14 cotejado. Solo lectura.")
        return
    folder = Path(tempfile.mkdtemp(prefix="menu14-",dir=ROOT/"build/host"))
    print(folder,flush=True)
    image,l = usb14.build(folder)
    row = exercise(folder,args.source,image,l)
    (folder/"report.json").write_text(json.dumps(row,indent=2)+"\n","ascii",newline="\n")
    print("GREEN menu 14 en Q35. Espera manual y opcion 8.")


if __name__=="__main__":
    main()
