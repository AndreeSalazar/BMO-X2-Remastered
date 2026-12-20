"""Cruce 0.2 de identidades y grupo USB B. Solo host y Q35 sin passthrough."""
import argparse
import json
import tempfile
from pathlib import Path

from tools.amd.amd_bench import host_check, physical
from tools.amd.parked_bench import machine, parked, topology
from tools.amd.ryzen_inventory import review
from tools.core.qmp import registers
from tools.input.input_bench import boot, verify_rejection
from tools.metal.quarantine_bench import metal
from tools.metal.usb_b_controls import group
from tools.platform.platform_contract import ROOT, require, sha256
from tools.services.unified_bench import build

REPORT = ROOT/"Reports/topology-gate.json"
GROUPS = {"usb_b":[0,1,3,4], "usb_b_missing":[0,1,3], "usb_b_extra":[0,1,3,4,5]}
MARKERS = {"unified":"KA!", "parked":"KP!"}


def read(name):
    return json.loads((ROOT/"Reports"/(name+".json")).read_bytes())


def identities(host, probe, variant):
    host_check(host)
    ids = sorted(host["madt_order"])
    bsp = int(probe["signature_bsp"][1],16)
    mask = sum(1 << i for i in ids)
    require(bsp==variant["bsp"]==0 and variant["ap_ids"]==ids[1:], "identidad BSP o AP")
    require([int(v,16) for v in probe["mp_ready"]]==[mask,mask]
            and int(probe["mask_io"][0],16)==mask
            and [int(v,16) for v in probe["done_error"]]==[mask ^ (1<<bsp),0],
            "mascaras de la sonda IPI")
    return ids


def reference(manifest, live):
    host = read("amd-mp")["host"]
    if live:
        require(physical()==host,"MADT o CPUID actual distinto")
    ipi = read("metal-ff64e32")
    require(ipi["state"]=="metal" and ipi["profile"]=="ryzen_ipi"
            and ipi["files_checked_after_boot"]==read("ryzen-ipi")["files"]
            and ipi["photo"]=="metal-ff64e32.png"
            and sha256((ROOT/"Reports"/ipi["photo"]).read_bytes())==ipi["photo_sha256"],
            "procedencia de la sonda IPI")
    variant = read("parked")
    require(variant["state"]=="qemu" and variant["image_sha256"]==manifest["parked"]["image_sha256"]
            and variant["image_sha256"]!=manifest["unified"]["image_sha256"],"perfiles distintos")
    ids = identities(host,ipi["observed"],variant)
    branch = review()["branches"][1]
    seen = metal(manifest)
    require(branch["members"]==seen["group"]==[branch["port"]]+[0x2b00+fn for fn in GROUPS["usb_b"]]
            and not seen["isolated"] and not seen["permissions"],"grupo B de referencia")
    return dict(madt_order=host["madt_order"], apic_ids=ids, usb_b=seen)


def observe(case, image, profile):
    def capture(m,c,p):
        m.command("stop")
        ids = topology(m)
        if profile=="parked":
            require(sorted(parked(m,ids))==ids[1:],"AP fuera de reposo")
        regs = registers(m,0)
        require("HLT=1" in regs and "CPL=0" in regs,"BSP sin parada")
        return dict(apic_ids=ids, functions=group(m), debug=(c/"debug.log").read_text("ascii"))
    row = boot(case,image,capture,True,configure_machine=machine,parked=profile=="parked")
    verify_rejection((case/"trace").read_text("ascii"))
    row.update(invalidations=0,rejected_dma=[])
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--review",action="store_true")
    mode.add_argument("--record",action="store_true")
    args = parser.parse_args()
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    ref = reference(manifest,not args.review)
    report = dict(state="qemu", frozen=False, reference=ref, profiles={})
    host = ROOT/"build/host"
    host.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=host,prefix="topology-") as tmp:
        for profile,marker in MARKERS.items():
            folder = Path(tmp)/profile
            folder.mkdir()
            header,image,_,_ = build(folder,manifest,parked=profile=="parked")
            require(sha256(image)==manifest[profile]["image_sha256"],"ELF "+profile)
            cases = {}
            for name,functions in GROUPS.items():
                expected = dict(apic_ids=ref["apic_ids"],functions=functions,debug=marker,
                                invalidations=0,rejected_dma=[])
                if not args.review:
                    actual = observe(folder/name,image,profile)
                    require(actual==expected,f"{profile} {name}: {actual}")
                    print(profile,name,actual["debug"],flush=True)
                cases[name] = expected if args.review else actual
            report["profiles"][profile] = dict(image_sha256=sha256(image),qemu=header["qemu"],cases=cases)
    if args.record:
        REPORT.write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    if not args.record:
        require(report==read("topology-gate"),"evidencia 0.2 distinta")
    print("Revision" if args.review else "QEMU", "6 rechazos. Integracion en metal pendiente.")


if __name__=="__main__":
    main()
