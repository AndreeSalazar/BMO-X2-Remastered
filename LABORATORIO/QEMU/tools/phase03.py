"""0.3 en HOST. Cobertura privada de RID y contraste de retiradas Q35."""
import argparse
import json
from copy import deepcopy

from tools.amd.ryzen_inventory import review as inventory
from tools.closure import check_host, read
from tools.core import core_guard, core_lock, core_retire
from tools.input import usb16
from tools.platform.dte_plan import DENIED, PER_PAGE, layout, verify
from tools.platform.platform_contract import ROOT, PAGE, require, sha256

REPORT = ROOT/"Reports/phase03.json"
GATES = ["rid_and_dte","dma_and_drain"]


def coverage(host,pci):
    # El inventario de funciones presentes y la union de rangos IVHD tienen
    # alcances distintos. Conservar el origen incluso cuando existe un alias.
    fw = host["firmware"]
    require(all(fw["tables"][k]==pci["tables"][k] for k in ("MCFG","IVRS"))
            and fw["efr"]==pci["dte"]["firmware_efr"],"firmware mezclado")
    observed = set(host["represented"])
    require(len(observed)==len(host["represented"])==42 and fw["unit"] in observed
            and all(r["source"] in observed for r in host["routes"]),"origen ausente")
    members = {rid for b in host["branches"] for rid in b["members"]}
    direct,aliases = set(),{}
    for group in pci["ivhd_ranges"]:
        first,last,target = (group[k] for k in ("first","last","alias"))
        require(type(first) is type(last) is int and 0<=first<=last<65536,"rango IVHD")
        span = range(first,last+1)
        if target is None:
            require(direct.isdisjoint(span),"rango directo repetido")
            direct.update(span)
        else:
            require(type(target) is int and target in observed and target not in members
                    and aliases.keys().isdisjoint(span) and members.isdisjoint(span),"alias ambiguo")
            aliases.update(dict.fromkeys(span,target))
    require(direct==set(range(8,65535)) and aliases==dict.fromkeys(range(65280,65536),165)
            and members<=observed and members<=direct,"alcance distinto de la captura IVRS")
    all_rids = observed | direct | set(aliases) | set(aliases.values())
    return observed,all_rids,dict(direct=len(direct),alias_sources=len(aliases),alias_target=165,
            overlapping_sources=len(direct.intersection(aliases)),required=len(all_rids),
            holes=sorted(set(range(65536))-all_rids))


def model(observed,required,segments):
    # Solo buffers privados de Python. No instalar bases ni crear DTE permisivas.
    small = layout(observed,segments)
    plan = layout(required,segments)
    tables = [DENIED*(pages*PER_PAGE) for pages in plan["pages"]]
    verify(plan,tables,required)
    require(all(len(t)==65536//segments*len(DENIED) for t in tables),"ultimo RID")
    # Contar cada RID por su indice local, sin inferir cobertura de una suma.
    missing = sum(1 for r in required if r%(65536//segments)>=
                  small["pages"][r//(65536//segments)]*PER_PAGE)
    return dict(segments=segments,observed_pages=small["pages"],observed_bytes=small["bytes"],
                outside_observed_tables=missing,full_pages=plan["pages"],full_bytes=plan["bytes"],
                denied_entries=sum(len(t)//len(DENIED) for t in tables),
                private_sha256=sha256(b"".join(tables)))


def check_transfer(row):
    # Un solo RID directo, una hoja temporal y una retirada sin reapertura.
    before,after = row["before"],row["after"]
    base = before["root"]-5*PAGE
    require(0<base<=2**32-23*PAGE and base%PAGE==0 and before["root"]==after["root"],"raiz")
    for sample,retired in ((before,False),(after,True)):
        require(sample["dte_pages"]==1 and sample["dte_sha256"]==sha256(core_guard.pool(base,usb16.LAYOUT))
                and sample["tables"]["17"]==({} if retired else {"1":hex((base+18*PAGE)|0x6000000000000001)})
                and sample["receipt"]==(64 if retired else 32),"DTE, hoja o recibo")
    require(row["dma"]==dict(hardware={"bdf":"00:05.0"},frames=[base+18*PAGE],invalidations=1,
                rejected_dma=[],completion=dict(address=hex(base+PAGE+504),observed=64,stopped_at=0))
            and row["pci"]==[f"pci_cfg_write qemu-xhci 00:05.0 @0x4 <- {v}" for v in ("0x402","0x6","0x400")]
            and before["grants"]==dict(zip(core_retire.HANDLES,(0x10003,0x10004,0x10005,0x10006,0)))
            and after["tables"]["11"]=={} and after["grants"]==dict.fromkeys(core_retire.HANDLES,0)
            and after["done"]==8191 and after["debug"]=="KZ","retirada incompleta")
    usb16.verify_order(row["events"],"retire")


def check_failures(rows,controls):
    expected = {
        "no_receipt":([0,32],[1026,1024],0,"KDZ"),
        "stale_dma":([32,64],[1026,6,1024,1024],1,"KFDZ"),
        "dma_pending":([64,0],[1026,6,1024,1024],1,"KFTZ"),
    }
    for name,(receipt,commands,count,debug) in expected.items():
        row = rows[name]
        require(row["image_sha256"]==controls[name] and row["receipt"]==receipt
                and row["command"]==commands and row["invalidations"]==count and row["debug"]==debug
                and row["handles"]==row["dma_leaves"]==row["user_leaves"]==0,"control DMA "+name)
    return {k:dict(elf=controls[k],receipt=rows[k]["receipt"],debug=rows[k]["debug"]) for k in expected}


def negatives(host,pci,row,rows,controls):
    rejected = []
    def reject(key,fn,*args):
        try:
            fn(*args)
        except ValueError:
            rejected.append(key)
            return
        raise ValueError("se acepto "+key)
    for name,update in (("short_range",dict(last=65534)),("alias_to_b",dict(alias=11011)),
                        ("alias_from_b",dict(first=11011))):
        bad = deepcopy(pci)
        bad["ivhd_ranges"][1].update(update)
        reject(name,coverage,host,bad)
    plan = layout([65535],8)
    tables = [DENIED*(n*PER_PAGE) for n in plan["pages"]]
    reject("short_table",verify,plan,tables[:-1]+[tables[-1][:-32]],[65535])
    for i in range(8):
        bad = tables.copy()
        bad[i] = bad[i][:-1]+b"\x01"
        reject("changed_segment_"+str(i),verify,plan,bad,[65535])
    for name,path,value in (("stale",("after","receipt"),32),("other_rid",("dma","hardware","bdf"),"01:00.3"),
                            ("alias",("after","tables","17","1"),"0x1"),
                            ("other_page",("dma","frames",0),0),("missing_ack",("after","done"),0x17ff),
                            ("stale_handle",("after","grants","domain_handle"),0x10003),
                            ("early_receipt",("events",17),["receipt",64])):
        bad = deepcopy(row)
        dest = bad
        for part in path[:-1]:
            dest = dest[part]
        dest[path[-1]] = value
        reject(name,check_transfer,bad)
    for key in ("no_receipt","stale_dma","dma_pending"):
        bad = deepcopy(rows)
        bad[key]["command"].append(6)
        reject("reopen_"+key,check_failures,bad,controls)
    return rejected


def assess():
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    core_lock.check_manifest(manifest)
    closure = read("closure")
    require(closure["image_sha256"]==manifest["unified"]["image_sha256"] and
            all(k in closure["blockers"] for k in GATES),"cambio de candidato o de alcance")
    host,pci = inventory(),read("pci-host")
    check_host(read("acpi-host"),pci)
    observed,required,scope = coverage(host,pci)
    models = [model(observed,required,n) for n in (1,2,4,8)]
    reserve = manifest["usb13"]["data_bytes"]-13*PAGE
    require(models[-1]["observed_bytes"]==reserve==36*PAGE and
            models[0]["full_bytes"]==pci["dte"]["ivrs_dense_bytes"],"cuota o alcance")
    base,prior = read("usb16"),read("usb13")
    require(all(r["profile"]==n and r["state"]=="qemu" and r["metal"] is False and r["permissions_metal"]==[]
                for r,n in ((base,"usb16"),(prior,"usb13")))
            and base["files"]["entry.elf"]==manifest["usb16"]["image_sha256"]
            and prior["image_sha256"]==manifest["usb13"]["image_sha256"],"perfiles DMA")
    sites = (ROOT/manifest["usb13"]["sites"]).read_bytes()
    require(sha256(sites)==manifest["usb13"]["sites_sha256"],"controles de usb13")
    controls = json.loads(sites)["controls"]
    row,rows = base["cases"]["retire"],prior["cases"]
    check_transfer(row)
    failures = check_failures(rows,controls)
    return dict(state="host",version=closure["version"],target="0.3",candidate=closure["image_sha256"],
                blockers=GATES,permissions=[],programmed=False,drain_verified=False,scope=scope,models=models,
                observed_rids=len(observed),usb13_reserved_bytes=reserve,
                full_extra_bytes=models[-1]["full_bytes"]-reserve,
                qemu_usb16=dict(elf=base["files"]["entry.elf"],case="retire",dma=row["dma"]),
                qemu_usb13_controls=failures,rejected=negatives(host,pci,row,rows,controls))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record",action="store_true")
    parser.add_argument("--require-metal",action="store_true")
    args = parser.parse_args()
    report = assess()
    if args.record:
        REPORT.write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    require(report==read("phase03"),"cambio en la evidencia de 0.3")
    print("0.3 HOST, RID observados",report["observed_rids"],"union",report["scope"]["required"],
          "controles",len(report["rejected"]),"metal pendiente",*report["blockers"])
    if args.require_metal and report["blockers"]:
        raise SystemExit(2)


if __name__=="__main__":
    main()
