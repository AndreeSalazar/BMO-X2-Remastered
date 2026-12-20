"""Rutas y huellas para el ensayo manual 06. Solo lectura."""
import json

from tools.amd.master_compare import LOADER, MENU_CONFIG, SHADOW_CONFIGS, menu_reference, references
from tools.amd.retire_contract import PIN
from tools.platform.platform_contract import ROOT, require, sha256

BASE = "EFI/BMO-X2/"
BOOT = BASE+"BOOTX64.EFI"
CONF = BASE+"limine.conf"
ELF = BASE+"retire06.elf"
OPTION = b"""
/3 - RETIRADA 06 - doce CPU
    protocol: limine
    path: boot():/EFI/BMO-X2/retire06.elf
    resolution: 800x600x32
"""


def expected():
    data = menu_reference(references())
    require(data==json.loads((ROOT/"Reports/amd-master-menu.json").read_bytes())["files"],"menu previo")
    data[BOOT] = data.pop(LOADER)
    del data["limine.conf"]
    return dict(data,**{CONF:sha256(MENU_CONFIG.read_bytes()+OPTION),ELF:PIN})


def check_package(content):
    require({k:sha256(v) for k,v in content.items()}==expected(),"archivos de menu 06")


def check_media(root):
    root = root.resolve(strict=True)
    for path in (*SHADOW_CONFIGS,"limine.conf"):
        require(not (root/path).exists(),"otra configuracion "+path)
    for path,wanted in expected().items():
        p = root/path
        require(p.resolve().is_relative_to(root) and p.is_file() and sha256(p.read_bytes())==wanted,
                "archivo distinto "+path)
