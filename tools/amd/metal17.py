"""Alcance de un arranque de la sonda 17. El pin solo selecciona candidato."""
import json
from copy import deepcopy

from tools.amd import retire_media as media
from tools.platform.platform_contract import ROOT, require, sha256

PHOTO = "baaaad149ae19b25df906c1330392e14bc58cd3499e3c8b4866b1ea9b7dc224e"
TRANSCRIPT = "7ecb3af943711a271c73be1e4015b4a2d909f7cb1464450859379e8a9f9a9ca0"


def check(row,manifest,board):
    require(row["state"]=="metal" and row["profile"]=="ryzen_route"
            and row["commit"]=="86baba79f919d8b35712d5ed458667b3d563060d"
            and row["photo"]=="metal-86baba7.png"
            and sha256((ROOT/"Reports"/row["photo"]).read_bytes())==row["photo_sha256"]==PHOTO
            and row["files_checked_after_boot"]==media.expected(branch=True,owner=True,revoke=True,
                                                                 active=True,segment=True,route=True)
            and manifest["ryzen_route"]["sha256"]==media.ROUTE_PIN,"identidad 17")
    require(row["permissions"]==[] and all(row[k] is False for k in
            ("isolated","exclusive","usb_driver_active","delivery_verified","frozen"))
            and row["policy"]=="USB B DENEGADO / SIN DMA"
            and row["final"]=="FIN / 12 BAJAS / USB B BLOQ","alcance 17")
    o = row["observed"]
    require(o["stage_leaf"][0]=="00000009" and o["mp_ready"]==["00000FFF"]*2
            and o["rounds_ack"]==["00000001","0000000C"] and o["done_error"]==["00000FFF","00000000"]
            and o["scanned_reason"]==["00000101","00000000"]
            and sha256(json.dumps(o,sort_keys=True).encode())==TRANSCRIPT,"panel 17")
    group,packed = (int(s,16) for s in o["group_bme"])
    acs,port = (int(s,16) for s in o["acs_pending_b_unknown"])
    pin = packed>>24
    route = board["branches"][1]["apic_candidates"]
    io = board["routes"][1]
    require((group,packed&0xffff,acs,port,pin,(packed>>16)&255)==(0x11b,0x108,0x11b0000,0x01ff0000,3,255)
            and route["bridge"]=="GP13" and route["device"]=="XHC0" and route["package"]=="AR14"
            and io["id"]==route["ioapic_candidate"]==14 and io["address"]=="0xfec01000"
            and io["gsi_base"]==24,"grupo y tabla 17")
    gsi = route["pin_abcd"][pin-1]
    index = gsi-io["gsi_base"]
    require(gsi==39 and index==route["offsets"][pin-1]==15,"indice INTx")
    return dict(state="metal",elf=media.ROUTE_PIN,photo_sha256=PHOTO,private_page_ack=12,
                group=group,inherited_bme=packed&0xffff,acs_unverified=acs>>16,
                xhci_pin=pin,xhci_line=255,bridge_pin=port>>24,bridge_line=255,
                gsi_candidate=gsi,ioapic=io["id"],index=index,selectors=[16+2*index,17+2*index],
                confirmed_intx=None,permissions=[])


def audit(row,manifest,board):
    result = check(row,manifest,board)
    for key,value in (("delivery_verified",True),("permissions",["DMA"]),("photo_sha256",""),
                      ("done_error",["000007FF","00000000"]),("group_bme",["0000011B","02FF0108"])):
        bad = deepcopy(row)
        (bad if key in row else bad["observed"])[key] = value
        try:
            check(bad,manifest,board)
        except ValueError:
            continue
        raise ValueError("evidencia alterada aceptada "+key)
    return result
