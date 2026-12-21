"""Cruce 0.2 de identidades y grupo USB B. Solo host y Q35 sin passthrough."""
import argparse
import json
import tempfile
from pathlib import Path

from tools.amd.amd_bench import host_check, physical
from tools.amd.parked_bench import machine, parked, topology
from tools.amd.retire_media import BRANCH_ELF, ELF, OWNER_ELF, REVOKE_ELF, ACTIVE_ELF, expected
from tools.amd.group_reservation import decode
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


def check_retirement(record,ids,manifest):
    files = expected()
    require(record["state"]=="metal" and record["profile"]=="ryzen_retire" and not record["frozen"]
            and record["commit"]=="377bee43e8abb3f07b471b245419fa2e7816eec8"
            and record["photo"]=="metal-377bee4.png"
            and sha256((ROOT/"Reports"/record["photo"]).read_bytes())==record["photo_sha256"]
            =="298de084743b3210611d7819c5255424d1fef1177c24e5ccdc062ace7089d566"
            and record["files_checked_after_boot"]==files==read("ryzen-retire-menu")["files"]
            and files[ELF]==manifest["ryzen_retire"]["sha256"]==read("ryzen-retire")["files"]["entry.elf"],
            "procedencia de retirada 06")
    mask = f"{sum(1 << i for i in ids):08X}"
    require(ids==list(range(12)) and record["final"]=="FIN / 12 BAJAS VERIFICADAS"
            and record["observed"]==dict(read("metal-5d0b3ae")["observed"],mp_ready=[mask,mask],
                rounds_ack=["00000001","0000000C"],done_error=[mask,"00000000"]),
            "acuses de retirada 06")


def check_branch(record,manifest,seen):
    files = expected(True)
    require(record["state"]=="metal" and record["profile"]=="ryzen_branch"
            and record["commit"]=="65b8eb4a13aafed783b9bc59e7fc878b23fc5e6e"
            and record["photo"]=="metal-65b8eb4.png"
            and sha256((ROOT/"Reports"/record["photo"]).read_bytes())==record["photo_sha256"]
            =="f39b8d0355f5e7d4ca1dad83e0ec73552c6a654cdea3c1a0ce7e4ee8a29c1f52"
            and record["files_checked_after_boot"]==files==read("ryzen-branch-menu")["files"]
            and files[BRANCH_ELF]==manifest["ryzen_branch"]["sha256"]==read("ryzen-branch")["files"]["entry.elf"],
            "procedencia de USB B 07")
    def mask(key):
        return f"{sum(1 << (8 if rid==65 else rid&7) for rid in seen[key]):08X}"
    require(record["observed"]==dict(read("metal-377bee4")["observed"],
            group_bme=[mask("group"),mask("inherited")],gap_acs=[mask("acs_incomplete"),"00000003"],
            scanned_reason=["00000101","00000000"]) and record["final"]=="FIN / 12 BAJAS / USB B BLOQ"
            and record["policy"]=="USB B DENEGADO / SIN DMA" and record["permissions"]==[]
            and record["isolated"] is False and record["frozen"] is False,"alcance de USB B 07")


def check_owner(record,manifest):
    files = expected(True,True)
    require(record["state"]=="metal" and record["profile"]=="ryzen_owner"
            and record["commit"]=="f80698e9159e577888ea58660b26e0a4b4a6bc9e"
            and record["photo"]=="metal-f80698e.png"
            and sha256((ROOT/"Reports"/record["photo"]).read_bytes())==record["photo_sha256"]
            =="01e92589cee5be763fec4078ddbb567d25738e1c2ca5f4d72f215378d3ea677c"
            and record["files_checked_after_boot"]==files==read("ryzen-owner-menu")["files"]
            and files[OWNER_ELF]==manifest["ryzen_owner"]["sha256"]==read("ryzen-owner")["files"]["entry.elf"],
            "procedencia de USB B 08")
    obs = record["observed"]
    require(obs==dict(read("metal-377bee4")["observed"],group_cmd=["0000011B","01080108"],
                      irqp_unknown=["011B0000","00000000"],scanned_reason=["00000101","00000000"])
            and record["final"]=="FIN / 12 BAJAS / USB B BLOQ"
            and record["policy"]=="USB B DENEGADO / SIN DMA" and record["permissions"]==[]
            and all(record[k] is False for k in ("isolated","exclusive","frozen")),"alcance de USB B 08")
    return decode([int(x,16) for k in ("group_cmd","irqp_unknown","scanned_reason") for x in obs[k]])


def check_revoke(record,manifest):
    files = expected(True,True,True)
    require(record["state"]=="metal" and record["profile"]=="ryzen_revoke"
            and record["commit"]=="182a99e46d2a11f0186c27cca56570d887742d59"
            and record["photo"]=="metal-182a99e.png"
            and sha256((ROOT/"Reports"/record["photo"]).read_bytes())==record["photo_sha256"]
            =="7948d6c5065c4c2c9c66594c90306c344749a25dbcb4f7f40e45a8ae128123a5"
            and record["files_checked_after_boot"]==files==read("ryzen-revoke-menu")["files"]
            and files[REVOKE_ELF]==manifest["ryzen_revoke"]["sha256"]==read("ryzen-revoke")["files"]["entry.elf"],
            "procedencia ECAM 09")
    require(record["observed"]==dict(read("metal-377bee4")["observed"],group_bme=["0000011B","00000108"],
            rid_model=["00002B03","149C1022"],scanned_reason=["00000101","00000000"])
            and record["final"]=="FIN / 12 BAJAS ECAM / USB BLOQ"
            and record["policy"]=="USB B DENEGADO / SIN DMA" and record["permissions"]==[]
            and all(record[k] is False for k in ("isolated","exclusive","frozen")),"alcance ECAM 09")


def check_active(record,manifest):
    files = expected(True,True,True,True)
    require(record["state"]=="metal" and record["profile"]=="ryzen_active"
            and record["commit"]=="839d0ab81f76ebb9db228cad3b05960b94ae3e80"
            and record["photo"]=="metal-839d0ab.png"
            and sha256((ROOT/"Reports"/record["photo"]).read_bytes())==record["photo_sha256"]
            =="64e0034ebd5283e5f948a9272e31307b564f383e0487bc0341a66297817afb37"
            and record["files_checked_after_boot"]==files==read("ryzen-active-menu")["files"]
            and files[ACTIVE_ELF]==manifest["ryzen_active"]["sha256"]==read("ryzen-active")["files"]["entry.elf"],
            "procedencia CPL3 10")
    # La fila ID CORE de la 09 se reutiliza para las dos mascaras de la 10.
    panel = dict(read("metal-182a99e")["observed"])
    del panel["id_core"]
    panel["cpl3_enter_return"] = ["00000006","00000006"]
    require(record["observed"]==panel and record["final"]=="FIN / 2 CPL3 / 12 BAJAS / BLOQ"
            and record["policy"]=="USB B DENEGADO / SIN DMA" and record["permissions"]==[]
            and all(record[k] is False for k in ("isolated","exclusive","usb_driver_active","frozen")),
            "alcance CPL3 10")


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
    check_retirement(read("metal-377bee4"),ids,manifest)
    branch = review()["branches"][1]
    seen = metal(manifest)
    check_branch(read("metal-65b8eb4"),manifest,seen)
    check_owner(read("metal-f80698e"),manifest)
    check_revoke(read("metal-182a99e"),manifest)
    check_active(read("metal-839d0ab"),manifest)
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
