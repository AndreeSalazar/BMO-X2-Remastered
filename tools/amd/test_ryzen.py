"""Controles fuera del ELF. La prueba local adicional requiere el mismo firmware."""
import argparse
import json
import sys
from copy import deepcopy

from tools.amd.metal17 import decode_pd14, live_links
from tools.amd.ryzen_inventory import capture, inventory, review
from tools.amd.ryzen_prt import decode
from tools.platform.pci_review import check as require


def reject(fn,*args):
    try:
        fn(*args)
    except ValueError:
        return
    raise ValueError("se admitio una captura alterada")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live",action="store_true")
    parser.add_argument("--pnp",action="store_true")
    args = parser.parse_args()
    snapshot = review()
    rows, fw = snapshot["rows"], snapshot["firmware"]
    if args.live or args.pnp:
        require(capture(json.load(sys.stdin) if args.pnp else rows)==snapshot,"inventario distinto")
        if args.live:
            live_links(snapshot)
    # Paquete sintetico, cuatro pines. Probar enlace, repeticion y longitud.
    package = bytes.fromhex("122c04 1209040bffff00000a20 1209040bffff01000a21 "
                            "120a040bffff0a02000a22 120a040bffff0a03000a23")
    require(decode(package)==[32,33,34,35],"pines")
    for bad in (package[:-1],package[:-1]+b"\x20",package[:-3]+b"\x01\x0a\x23"):
        reject(decode,bad)
    pic = bytes.fromhex("123404 120b040bffff004c4e4b4600 120b040bffff014c4e4b4700 "
                        "120c040bffff0a024c4e4b4800 120c040bffff0a034c4e4b4500")
    require(decode_pd14(pic)==["LNKF","LNKG","LNKH","LNKE"],"enlaces GP13")
    for bad in (pic[:-1],pic.replace(b"LNKH",b"LNKG"),pic[:-1]+b"\x01",package,
                pic.replace(b"\x0a\x02LNKH",b"\x0a\x03LNKH")):
        reject(decode_pd14,bad)
    reject(decode,pic)
    for pos in (24,28,31,36,44):
        bad = bytearray.fromhex(fw["scopes"])
        bad[pos] ^= 1
        reject(inventory,rows,dict(fw,scopes=bad.hex()))
    bad = deepcopy(fw)
    bad["prt"]["apic"][0].reverse()
    reject(inventory,rows,bad)
    for key,value in (("path","PCIROOT(0)#PCI(0004)"),("bus",128),("address",8)):
        reject(inventory,rows[:-1]+[dict(rows[-1],**{key:value})],fw)
    print("GREEN host Ryzen, 18 controles adicionales", "y firmware local" if args.live or args.pnp else "")


if __name__=="__main__":
    main()
