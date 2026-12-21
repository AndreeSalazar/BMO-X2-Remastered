"""Sonda 13. Cuota DTE privada del Ryzen. Ejecucion solo en Q35."""
import json
import re
import struct

from tools.amd.ryzen_inventory import review
from tools.input import usb12
from tools.platform.dte_plan import DENIED, measure
from tools.platform.platform_contract import ROOT, PAGE, require, sha256

REPORT = ROOT/"Reports/usb13.json"
PAGES = [7,23,1,1,1,1,1,1]
MEMBERS = [[11,768,769,770,8224,8232,8240,8248,9472],[65,11008,11009,11011,11012]]


def reservation(manifest):
    def read(name):
        return json.loads((ROOT/"Reports"/(name+".json")).read_bytes())
    prior = read("metal-e007276")
    obs = prior["observed"]
    fw = read("pci-host")["dte"]
    efr = int("".join(reversed(obs["efr"])),16)
    require(prior["state"]=="metal" and prior["profile"]=="usb_b" and
            sha256((ROOT/"Reports"/prior["photo"]).read_bytes())==prior["photo_sha256"] and
            prior["files_checked_after_boot"]["entry.elf"]==read("usb-b")["files"]["entry.elf"] and
            obs["pages_denied"]==["24","1200"] and obs["stage"]==[9,1] and
            efr==int(fw["firmware_efr"],16) and (efr>>38)&3==3 and
            fw["advertised_segments"]==8,"evidencia de reserva")
    branches = review()["branches"]
    require([b["usb"] for b in branches]==obs["rid"]==[768,11011] and
            [b["members"] for b in branches]==MEMBERS and
            [len(b["members"]) for b in branches]==obs["members"]==[9,5],"inventario")
    rids = sorted(r for b in branches for r in b["members"])
    plans = [measure(rids,n) for n in (1,2,4,8)]
    plan = min(plans,key=lambda p:p["bytes"])
    require(plan["pages"]==PAGES and plan["bytes"]==fw["minimum_model_bytes"]==36*PAGE
            and manifest["usb13"]["data_bytes"]==manifest["usb12"]["data_bytes"]+35*PAGE==49*PAGE,
            "cuota de datos")
    for row in plan["offsets"]:
        n = row["segment"]
        row["pool_offset"] = sum(PAGES[:n])*PAGE+row["byte"]
    offsets = [row["pool_offset"] for row in plan["offsets"]]
    require(len(set(offsets))==len(rids) and 40*32 not in offsets and
            all(0<=v<=36*PAGE-32 and v%32==0 for v in offsets),"colision DTE")
    return dict(model="Ryzen 5 5600X",reference="metal-e007276",efr=hex(efr),
                segment_support_verified=False,segments_programmed=False,
                candidate_bytes=[p["bytes"] for p in plans],other_bytes=13*PAGE,
                additional_bytes=35*PAGE,q35_published_pages=1,private_plan=plan)


def build(folder,manifest):
    report,l,tests = usb12.build(folder,manifest,reserve=True)
    report["reservation"] = reservation(manifest)
    report["q35_rejection"] = report.pop("physical")
    report["samples"] = [k for k in tests if k not in usb12.lab.DENY and k not in usb12.EARLY]
    require(l["devices"]==16*PAGE and l["io_pt"]==52*PAGE and l["dma_frame"]==53*PAGE
            and l["clock_open"]==57*PAGE,"solapamiento de reserva")
    for key in ("clients","bytes","critical_bytes"):
        require(manifest["usb13"][key]==manifest["usb12"][key],"deriva "+key)
    return report,l,tests


def check_pool(data,base):
    # Solo existe un xHCI virtual directo en 00:05.0. Ni el puente
    # fisico ni los trece RID restantes reciben permisos en el banco.
    require(0<base<=2**32-58*PAGE and base%PAGE==0,"base fisica")
    expected = bytearray(DENIED*4608)
    struct.pack_into("<QQ",expected,40*32,0x6000000000000203+base+52*PAGE,1)
    require(data==expected,"DTE ajena, truncada o con permisos")
    # Calcular cada indice de nuevo desde el RID completo del inventario.
    # La entrada de Q35 debe ser la unica diferencia frente a la reserva.
    for branch in MEMBERS:
        for rid in branch:
            segment = rid >> 13
            slot = rid & 8191
            off = sum(PAGES[:segment])*PAGE+slot*32
            require(slot*32<PAGES[segment]*PAGE and data[off:off+32]==DENIED,"permiso heredado")


def audit(case,name,blob,l,row,files):
    usb12.audit(case,name,blob,l,row,files)
    if name in usb12.lab.DENY or name in usb12.EARLY:
        return
    root = struct.unpack_from("<Q",(case/f'read{l["remote_root"]}.bin').read_bytes())[0]
    base = root-5*PAGE
    check_pool((case/f'read{l["devices"]}.bin').read_bytes(),base)
    trace = (case/"trace").read_text("ascii")
    published = re.findall(r"amdvi_mmio_write AMDVI_MMIO_DEVICE_TABLE write addr 0x0, size 8, val (0x[0-9a-f]+)",trace)
    require(published==([] if name=="no_msi" else [hex(base+16*PAGE)]),"publicacion fuera de Q35")


def main():
    usb12.run_probe("usb13",REPORT,__doc__,build,audit)


if __name__=="__main__":
    main()
