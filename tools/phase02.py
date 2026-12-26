"""Auditar las dos condiciones de 0.2 sin promover sondas ni sumar arranques."""
import argparse
import json
from copy import deepcopy

from tools.amd.ryzen_inventory import review as inventory
from tools.closure import check_host, read
from tools.core import core_lock
from tools.input import usb15, usb16
from tools.platform.platform_contract import ROOT, require, sha256

REPORT = ROOT/"Reports/phase02.json"


def evidence(manifest,active,segment,lab,branch):
    # Comprobar la identidad del ELF que se arranco. Hay varios ELF en cada medio.
    def pin(record,profile,commit,name,contract):
        photo = "metal-"+commit+".png"
        digest = record["files_checked_after_boot"]["EFI/BMO-X2/"+name+".elf"]
        require(record["state"]=="metal" and record["profile"]==profile
                and record["commit"].startswith(commit) and record["photo"]==photo
                and sha256((ROOT/"Reports"/photo).read_bytes())==record["photo_sha256"]
                and digest==manifest[contract]["sha256"],"identidad de "+name)
        return digest

    cpu = pin(active,"ryzen_active","839d0ab","active10","ryzen_active")
    group = pin(segment,"usb_b","0e8dd33","segment14","usb14")
    image = lab["files"]["entry.elf"]
    require(lab["state"]=="qemu" and lab["profile"]=="usb16" and lab["metal"] is False
            and lab["frozen"] is False and lab["permissions_metal"]==[]
            and image==manifest["usb16"]["image_sha256"] and len({cpu,group,image})==3,
            "mezcla de perfiles")
    require(set(lab["cases"])==set(usb16.CASES) and set(lab["denied"])==set(usb15.DENY)
            and all(row["after"]["debug"]==usb16.CASES[k] for k,row in lab["cases"].items()),
            "faltan casos del laboratorio")
    obs = active["observed"]
    require(obs["mp_ready"]==["00000FFF"]*2 and obs["rounds_ack"]==["00000001","0000000C"]
            and obs["done_error"]==["00000FFF","00000000"] and obs["rid_model"]==["00002B03","149C1022"]
            and active["usb_driver_active"] is False and active["permissions"]==[]
            and active["isolated"] is False and active["exclusive"] is False,"alcance de active10")
    panel = segment["panel_hex"]
    require(panel["fase_perfil"]=="09 01" and panel["en_bases"]=="00 00"
            and panel["chk_dec"]=="11B 108" and panel["b_bme_acs"]=="108 11B","panel de segment14")
    require(branch["port"]==0x41 and branch["usb"]==0x2b03 and
            branch["members"]==[0x41,0x2b00,0x2b01,0x2b03,0x2b04] and
            branch["intx_gsi"] is None and branch["private"] is False and
            branch["acs_verified"] is False,"inventario fisico distinto")
    bme, gaps = [int(s,16) for s in panel["b_bme_acs"].split()]
    members = {}
    for rid,bit in zip(branch["members"],(8,0,1,3,4),strict=True):
        name = f"{rid>>8:02x}:{(rid>>3)&31:02x}.{rid&7}"
        members[name] = dict(bus_master=bool(bme>>bit&1),acs_incomplete=bool(gaps>>bit&1))
    return dict(lab=dict(profile="usb16",elf=image,state="qemu",
                         cases={k:v["after"]["debug"] for k,v in lab["cases"].items()}),
                cpu_diagnostic=dict(elf=cpu,photo=active["photo"],acks=int(obs["rounds_ack"][1],16),
                                    driver_active=active["usb_driver_active"]),
                pci_diagnostic=dict(elf=group,photo=segment["photo"],members=members),
                host_route_candidates=branch["apic_candidates"],confirmed_intx=branch["intx_gsi"])


def assess():
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    core_lock.check_manifest(manifest)
    check_host(read("acpi-host"),read("pci-host"))
    branch = inventory()["branches"][1]
    active,segment,lab = (read(k) for k in ("metal-839d0ab","metal-0e8dd33","usb16"))
    sources = evidence(manifest,active,segment,lab,branch)
    closure = read("closure")
    gates = ["madt_single_bsp","pci_group"]
    require(closure["version"]=="0.1" and closure["profile"]=="unified" and
            closure["image_sha256"]==manifest["unified"]["image_sha256"] and
            all(g in closure["blockers"] for g in gates),"revisar candidato y criterios de 0.2")
    negatives = []
    for name,index,path,value in (
            ("qemu_as_metal",2,("state",),"metal"),
            ("other_elf",2,("files","entry.elf"),sources["cpu_diagnostic"]["elf"]),
            ("other_photo",1,("photo",),active["photo"]),
            ("stale_ack",0,("observed","done_error",0),"000007FF"),
            ("ownership_by_label",0,("exclusive",),True),
            ("missing_member",3,("members",),branch["members"][:-1]),
            ("candidate_as_route",3,("intx_gsi",),37)):
        args = deepcopy([active,segment,lab,branch])
        target = args[index]
        for part in path[:-1]:
            target = target[part]
        target[path[-1]] = value
        try:
            evidence(manifest,*args)
        except ValueError:
            negatives.append(name)
            continue
        raise ValueError("mezcla aceptada "+name)
    return dict(state="host",version=closure["version"],target="0.2",blockers=gates,
                candidate=closure["image_sha256"],sources=sources,permissions=[],rejected=negatives)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record",action="store_true")
    parser.add_argument("--require-metal",action="store_true")
    args = parser.parse_args()
    report = assess()
    if args.record:
        REPORT.write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    require(report==read("phase02"),"cambio en la evidencia de 0.2")
    print("0.2 pendiente en metal",*report["blockers"])
    if args.require_metal and report["blockers"]:
        raise SystemExit(2)


if __name__=="__main__":
    main()
