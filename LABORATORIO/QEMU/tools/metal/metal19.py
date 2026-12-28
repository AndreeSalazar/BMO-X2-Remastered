"""Cotejar el arranque fisico visual de arena19 sin promover DMA ni CORE."""
import argparse
import json
from pathlib import Path
from tools.metal.arena19_menu import check_installed
from tools.platform.platform_contract import ROOT, PAGE, require, sha256

REPORT=ROOT/"Reports/metal-c47a325.json"


def audit():
    row=json.loads(REPORT.read_bytes())
    menu=json.loads((ROOT/"Reports/arena19-menu.json").read_bytes())
    install=json.loads((ROOT/"Reports/arena19-install.json").read_bytes())
    pin=json.loads((ROOT/"kernel/manifest.json").read_bytes())["arena19"]
    closure=json.loads((ROOT/"Reports/closure.json").read_bytes())
    require(row["state"]=="metal" and row["profile"]=="arena19"
            and row["commit"]=="c47a325"+row["commit"][7:] and len(row["commit"])==40
            and row["photo"]=="metal-c47a325.jpg"
            and sha256((ROOT/"Reports"/row["photo"]).read_bytes())==row["photo_sha256"]
            and row["files_checked_after_boot"]==install["files"]==menu["files"]
            and row["files_checked_after_boot"]["EFI/BMO-X2/arena19.elf"]==pin["sha256"]
            and row["core"]==install["core"]==closure["image_sha256"],"identidad de sonda 19")
    obs={k:tuple(int(v,16) for v in pair) for k,pair in row["observed"].items()}
    require(obs["fase_perfil"]==(9,1) and obs["base_lo_hi"]==(0xb18bd000,0)
            and obs["base_lo_hi"][0]%PAGE==0 and obs["pag_maptipo"]==(512,6)
            and obs["dte_grants"]==(65536,0) and row["reserved_bytes"]==512*PAGE
            and row["final"]=="FIN / RESERVA VERIFICADA","observacion de reserva")
    require(row["permissions"]==[] and row["programmed"] is False
            and row["drain_verified"] is False and row["isolated"] is False
            and row["integrated"] is False and row["frozen"] is False
            and {"rid_and_dte","dma_and_drain"}<=set(closure["blockers"]),"alcance de metal")
    return row


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--media",type=Path);a=p.parse_args()
    row=audit()
    if a.media:
        require(check_installed(a.media)==row["files_checked_after_boot"],"medio cambiado")
    print("METAL visual arena19: 512 paginas, 65536 DTE, sin programacion ni autoridad DMA. CORE sin cambio.")


if __name__=="__main__":main()
