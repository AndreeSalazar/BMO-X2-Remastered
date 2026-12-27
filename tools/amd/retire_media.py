"""Rutas y huellas para el ensayo manual 06. Solo lectura."""
import json

from tools.amd.active_contract import PIN as ACTIVE_PIN

from tools.amd.master_compare import LOADER, MENU_CONFIG, SHADOW_CONFIGS, menu_reference, references
from tools.amd.retire_contract import PIN, BRANCH_PIN, OWNER_PIN, REVOKE_PIN, ROUTE_PIN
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


BRANCH_ELF = BASE+"branch07.elf"
BRANCH_OPTION = b"""
/4 - USB B 07 - solo lectura
    protocol: limine
    path: boot():/EFI/BMO-X2/branch07.elf
    resolution: 800x600x32
"""


OWNER_ELF = BASE+"owner08.elf"
OWNER_OPTION = b"""
/5 - USB B 08 - permisos y pendientes
    protocol: limine
    path: boot():/EFI/BMO-X2/owner08.elf
    resolution: 800x600x32
"""


REVOKE_ELF = BASE+"revoke09.elf"
REVOKE_OPTION = b"""
/6 - USB B 09 - retirada ECAM
    protocol: limine
    path: boot():/EFI/BMO-X2/revoke09.elf
    resolution: 800x600x32
"""


ACTIVE_ELF = BASE+"active10.elf"
ACTIVE_OPTION = b"""
/7 - USB B 10 - servicios CPL3
    protocol: limine
    path: boot():/EFI/BMO-X2/active10.elf
    resolution: 800x600x32
"""


SEGMENT_ELF = BASE+"segment14.elf"
SEGMENT_PIN = "141e7f17dfc26277a24043b5ae1007cd0ced4a938ac5941c6d402475a922d85c"
SEGMENT_OPTION = b"""
/8 - SONDA 14 - AMD-Vi y USB B - solo lectura
    protocol: limine
    path: boot():/EFI/BMO-X2/segment14.elf
    resolution: 800x600x32
"""


ROUTE_ELF = BASE+"route17.elf"
ROUTE_OPTION = b"""
/9 - SONDA 17 - INTx y 12 CPU - solo lectura
    protocol: limine
    path: boot():/EFI/BMO-X2/route17.elf
    resolution: 800x600x32
"""


GSI_ELF = BASE+"gsi18.elf"
GSI_PIN = "3d2ae7376979637cea635af6298648c4b2a921f964e56bc68ac534062e97ea24"
GSI_OPTION = b"""
/10 - SONDA 18 - GSI 39 - sin entrega
    protocol: limine
    path: boot():/EFI/BMO-X2/gsi18.elf
    resolution: 800x600x32
"""


def expected(branch=False,owner=False,revoke=False,active=False,segment=False,route=False,gsi=False):
    require(not gsi or route,"menu 18 requiere 17")
    require(not route or segment,"menu 17 requiere 14")
    require(not segment or active,"menu 14 requiere 10")
    require(not active or revoke,"menu 10 requiere 09")
    require(not revoke or owner,"menu 09 requiere 08")
    require(not owner or branch,"menu 08 requiere 07")
    data = menu_reference(references())
    require(data==json.loads((ROOT/"Reports/amd-master-menu.json").read_bytes())["files"],"menu previo")
    data[BOOT] = data.pop(LOADER)
    del data["limine.conf"]
    data[ELF] = PIN
    if branch:
        data[BRANCH_ELF] = BRANCH_PIN
    if owner:
        data[OWNER_ELF] = OWNER_PIN
    if revoke:
        data[REVOKE_ELF] = REVOKE_PIN
    if active:
        data[ACTIVE_ELF] = ACTIVE_PIN
    if segment:
        data[SEGMENT_ELF] = SEGMENT_PIN
    if route:
        data[ROUTE_ELF] = ROUTE_PIN
    if gsi:
        data[GSI_ELF] = GSI_PIN
    data[CONF] = sha256(MENU_CONFIG.read_bytes()+OPTION+(BRANCH_OPTION if branch else b"")
                        +(OWNER_OPTION if owner else b"")+(REVOKE_OPTION if revoke else b"")
                        +(ACTIVE_OPTION if active else b"")+(SEGMENT_OPTION if segment else b"")
                        +(ROUTE_OPTION if route else b"")+(GSI_OPTION if gsi else b""))
    return data


def check_package(content,branch=False,owner=False,revoke=False,active=False,segment=False,route=False,gsi=False):
    require({k:sha256(v) for k,v in content.items()}==expected(branch,owner,revoke,active,segment,route,gsi),"archivos de menu")


def check_media(root,branch=False,owner=False,revoke=False,active=False,segment=False,route=False,gsi=False):
    root = root.resolve(strict=True)
    for path in (*SHADOW_CONFIGS,"limine.conf"):
        require(not (root/path).exists(),"otra configuracion "+path)
    for path,wanted in expected(branch,owner,revoke,active,segment,route,gsi).items():
        p = root/path
        require(p.resolve().is_relative_to(root) and p.is_file() and sha256(p.read_bytes())==wanted,
                "archivo distinto "+path)
