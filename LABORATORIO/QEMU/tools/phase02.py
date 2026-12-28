"""Auditar las dos condiciones de 0.2 sin promover sondas ni sumar arranques."""
import argparse
import json
from copy import deepcopy

from tools.amd import metal17
from tools.amd.amd_bench import host_check, physical
from tools.amd.ryzen_inventory import capture, review as inventory
from tools.closure import check_host, read
from tools.core import core_lock
from tools.input import route02, smt02, usb15, usb16
from tools.platform.platform_contract import ROOT, require, run, sha256

REPORT = ROOT/"Reports/phase02.json"


def evidence(manifest,active,segment,lab,branch,host,reference):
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
    segment_image = pin(segment,"usb_b","0e8dd33","segment14","usb14")
    image = lab["files"]["entry.elf"]
    require(lab["state"]=="qemu" and lab["profile"]=="usb16" and lab["metal"] is False
            and lab["frozen"] is False and lab["permissions_metal"]==[]
            and image==manifest["usb16"]["image_sha256"] and len({cpu,segment_image,image})==3,
            "mezcla de perfiles")
    require(set(lab["cases"])==set(usb16.CASES) and set(lab["denied"])==set(usb15.DENY)
            and all(row["after"]["debug"]==usb16.CASES[k] for k,row in lab["cases"].items()),
            "faltan casos del laboratorio")
    obs = active["observed"]
    host_check(host)
    order = host["madt_order"]
    ids = sorted(row["apic"] for row in host["rows"])
    mask = sum(1<<i for i in ids)
    require(reference["madt_order"]==order and reference["apic_ids"]==ids
            and obs["signature_bsp"]==[f'{host["rows"][0]["signature"]:08X}',"00000000"]
            and obs["mask_io"]==[f"{mask:08X}","00000002"]
            and obs["on_off"]==["0000000C","00000014"],"identidades de active10")
    normal = lab["cases"]["retire"]
    require(normal["before"]["ids"]==normal["after"]["ids"]==ids
            and normal["before"]["ready"]==normal["after"]["ready"]==mask
            and normal["after"]["done"]==(mask|0x1000),"mascara de laboratorio")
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
    group = reference["usb_b"]
    bits = (8,0,1,3,4)
    require(group["group"]==branch["members"] and group["isolated"] is False
            and group["reset_allowed"] is False and group["permissions"]==[]
            and obs["group_bme"]==["0000011B",f"{bme:08X}"]
            and obs["scanned_reason"]==["00000101","00000000"],"grupo de active10")
    for field,value in (("inherited",bme),("acs_incomplete",gaps)):
        require(group[field]==[rid for rid,bit in zip(branch["members"],bits,strict=True) if value>>bit&1],
                "grupo de referencia "+field)
    members = {}
    for rid,bit in zip(branch["members"],bits,strict=True):
        name = f"{rid>>8:02x}:{(rid>>3)&31:02x}.{rid&7}"
        members[name] = dict(bus_master=bool(bme>>bit&1),acs_incomplete=bool(gaps>>bit&1))
    return dict(lab=dict(profile="usb16",elf=image,state="qemu",
                         cases={k:v["after"]["debug"] for k,v in lab["cases"].items()}),
                cpu_diagnostic=dict(elf=cpu,photo=active["photo"],acks=int(obs["rounds_ack"][1],16),
                                    driver_active=active["usb_driver_active"]),
                host_cpu=dict(madt_order=order,cpuid_order=[r["apic"] for r in host["rows"]],
                              madt_slot_by_apic=[order.index(i) for i in ids],mask=mask),
                pci_diagnostic=dict(elf=segment_image,photo=segment["photo"],members=members),
                host_route_candidates=branch["apic_candidates"],confirmed_intx=branch["intx_gsi"])


def route_evidence(report,lab):
    require(report["state"]=="qemu" and report["target"]=="0.2" and report["profile"]=="usb16"
            and report["files"]==lab["files"] and report["permissions_metal"]==[]
            and report["confirmed_intx_metal"] is None and report["exclusive"] is False
            and set(report["cases"])==set(route02.KEYS),"alcance de ruta")
    for key,result in report["cases"].items():
        for stage in ("before","after"):
            sample = result[stage]
            route02.verify_route(sample,key,stage=="after")
            require(route02.ownership(sample)==report["branch"],"condiciones de la rama")
        after = result["after"]
        usb16.verify_order(result["events"],key)
        require(after["debug"]==usb16.marker(key) and after["done"]==8191 and after["receipt"]==64
                and after["grants"]==lab["cases"]["retire"]["after"]["grants"]
                and not any(after["grants"].values()),"retirada de ruta")
    normal = report["cases"]["retire"]["before"]["route"]
    return dict(state="qemu",elf=report["files"]["entry.elf"],direct_line=normal["line"],
                branch_line=normal["devices"][4][5],denied=report["branch"],
                permissions_metal=[],confirmed_intx_metal=None)


def assess(live=False,live_host=False):
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    core_lock.check_manifest(manifest)
    check_host(read("acpi-host"),read("pci-host"))
    board = inventory()
    branch = board["branches"][1]
    active,segment,lab = (read(k) for k in ("metal-839d0ab","metal-0e8dd33","usb16"))
    host = read("amd-mp")["host"]
    if live or live_host:
        require(physical()==host,"Cambio de MADT o CPUID en el anfitrion")
    if live_host:
        rows = json.loads(run("pwsh.exe","-NoProfile","-NonInteractive","-File","tools/amd/ryzen_topology.ps1"))
        require(capture(rows)==board,"Cambio de inventario PCI, tablas ACPI o rutas de HOST")
        metal17.live_links(board)
    reference = read("topology-gate")["reference"]
    inputs = [active,segment,lab,branch,host,reference]
    sources = evidence(manifest,*inputs)
    sources["route17_metal"] = metal17.audit(read("metal-86baba7"),manifest,board)
    sources["route_lab"] = route_evidence(read("route02"),lab)
    sources["smt_lab"] = smt02.summary(read("smt02"),host,lab)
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
            ("wrong_bsp",0,("observed","signature_bsp",1),"00000001"),
            ("wrong_mask",0,("observed","mask_io",0),"000017FF"),
            ("wrong_bme",0,("observed","group_bme",1),"00000008"),
            ("duplicate_madt",4,("madt_order",1),0),
            ("duplicate_cpuid",4,("rows",1,"apic"),0),
            ("wrong_extended",4,("rows",1,"extended"),2),
            ("slot_as_id",5,("madt_order",),list(range(12))),
            ("old_group",5,("usb_b","inherited"),[65]),
            ("virtual_id",2,("cases","retire","after","ids",11),10),
            ("ownership_by_label",0,("exclusive",),True),
            ("missing_member",3,("members",),branch["members"][:-1]),
            ("candidate_as_route",3,("intx_gsi",),37)):
        args = deepcopy(inputs)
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
    parser.add_argument("--live-cpu",action="store_true",help="Cotejar MADT y CPUID actuales en HOST")
    parser.add_argument("--live-host",action="store_true",help="Cotejar tambien PCI y ACPI de HOST")
    args = parser.parse_args()
    report = assess(args.live_cpu,args.live_host)
    if args.record:
        REPORT.write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    require(report==read("phase02"),"cambio en la evidencia de 0.2")
    print("0.2 pendiente en metal",*report["blockers"])
    if args.require_metal and report["blockers"]:
        raise SystemExit(2)


if __name__=="__main__":
    main()
