"""Contrato v0.1. HOST revisa necesidades. NASM conserva toda autoridad."""
import copy
import json
import subprocess
import tempfile

from tools.input.input_dma import BLOCKED
from tools.platform.platform_contract import ROOT, require, run, sha256

REQUEST = "ring3/drivers/xhci/contract.json"
HOST = "tools/host/Cargo.toml"
TARGET = "build/host/cargo-v01"
ABI = "ring3/drivers/contract.rs"


def admission(pin, binary=None):
    driver = pin["clients"]["driver"]
    digest = driver["sha256"]
    if binary is not None:
        data = binary.read_bytes()
        require(sha256(data)==digest and len(data)==driver["bytes"],"driver distinto del enlace")
    result = run("cargo","run","--quiet","--locked","--offline","--manifest-path",HOST,
                 "--target-dir",TARGET,"--","check-driver",REQUEST)
    require(result==f"GREEN HOST 0.1 unified {digest} sin concesiones","contrato de entrada")
    return digest


def check_types():
    # Ninguna de estas pruebas ejecuta instrucciones privilegiadas.
    prelude = '''#![allow(dead_code)]
mod call {
    pub struct Reply;
    pub fn request(_:u64,_:u64,_:u64,_:u64)->Reply { Reply }
}
''' + '#[path="'+(ROOT/ABI).as_posix()+'"] mod contract;\nuse contract::*;\n'
    probes = [
        ("Interrupt(1).wait(); Publisher(2).send(0);",None),
        ("Interrupt(1).send(0);","E0599"),
        ("Publisher(2).finish();","E0599"),
        ("Cancellation(3).wait();","E0599"),
        ("let r=Reset(4); r.finish(); r.finish();","E0382"),
    ]
    with tempfile.TemporaryDirectory(dir=ROOT/"build/host") as tmp:
        for body,code in probes:
            result = subprocess.run(["rustc","--edition=2024","--emit=metadata","--out-dir",tmp,
                                     "--error-format=json","-"],cwd=ROOT,text=True,
                                    input=prelude+"fn main(){"+body+"}",capture_output=True)
            errors = [json.loads(s) for s in result.stderr.splitlines() if s.startswith("{")]
            codes = [row["code"]["code"] for row in errors if row.get("code") and row["level"]=="error"]
            require((not result.returncode and code is None) or
                    (result.returncode and codes==[code]),"control de tipo "+body)
    return len(probes)-1


def witnesses(cases):
    live = cases["persistent"]
    hw = live["hardware"]
    group = hw["group"]
    require(group["members"]==[hw["rid"]] and group["first"]<=hw["rid"]<=group["last"]
            and group["dte_pages"]==4 and hw["irq"]==10 and live["irq_count"]>0
            and live["before"]==live["after"] and live["after"]["dma"]==1
            and live["after"]["handles"]==4 and live["after"]["pendientes"]==0
            and live["completion"]["observed"]==32 and len(live["frames"])==1
            and live["sent"]==live["received"] and min(live["services"]["deliveries"])>0,
            "dominio, IRQ o entrega")
    for key in ("shared_group","bad_rid","alias_mmio","no_ivrs"):
        row = cases[key]
        require(row["authorized"] is False and not row["invalidations"] and "completion" not in row,key)
    silent = cases["silent"]
    require(silent["irq_count"]==0 and silent["services"]["deliveries"]==[2,3],"respaldo sin INTx")
    for key in (*BLOCKED,"dma_pending","reset_dma","reset_live","reader_dma","reader_mmio"):
        row = cases[key]
        require(row["debug"].endswith("Z") and row["services"]==dict(active=0,clean=4)
                and row["handles"]==row["user_leaves"]==row["dma_leaves"]==0,key+" baja")
        if key in BLOCKED:
            require(row["completion"]["stopped_at"]==BLOCKED[key][0] and row["halted"] is True
                    and row["completion"]["observed"]==BLOCKED[key][0]-32,key+" recibo")
    restart = cases["restart"]
    require(restart["debug"]=="KQR" and len(set(restart["frames"]))==len(restart["frames"])==2
            and restart["completion"]["observed"]==96 and restart["invalidations"]==2
            and not set(live["services"]["handles"]).intersection(restart["services"]["handles"])
            and restart["after"]["dma"]==1 and restart["retired_dma"],"reapertura")
    require(cases["quota"]["ipc"]["quota_denied"]==2 and cases["worker_usb"]["services"]["fault"]==7
            and cases["worker_bar"]["service_cr2"]=="0x406000","cuota o aislamiento")


def qualify(pin, report):
    cargo = ["cargo","test","--locked","--offline","--manifest-path",HOST,"--target-dir",TARGET]
    run(*cargo)
    digest = pin["clients"]["driver"]["sha256"]
    cases = report["cases"]
    witnesses(cases)
    mutations = [
        ("persistent","irq_count",0),("silent","irq_count",1),("shared_group","authorized",True),
        ("no_receipt","dma_leaves",1),("stale_reopen","handles",1),("dma_pending","user_leaves",1),
        ("restart","frames",[4096,4096]),("quota","ipc",{"quota_denied":0}),
    ]
    for case,key,value in mutations:
        altered = copy.deepcopy(cases[case])
        altered[key] = value
        try:
            witnesses({**cases,case:altered})
        except ValueError:
            continue
        raise ValueError("evidencia incoherente aceptada "+case)
    inputs = (HOST,"tools/host/Cargo.lock","tools/host/src/main.rs","tools/host/src/driver.rs",
              REQUEST,ABI,"ring3/input/driver.rs","tools/services/driver_contract.py")
    return dict(version="0.1",state="qemu",profile="unified",driver_sha256=digest,
                checks_lf={k:sha256((ROOT/k).read_bytes().replace(b"\r\n",b"\n")) for k in inputs},
                resources=[v["kind"] for v in json.loads((ROOT/REQUEST).read_bytes())["resources"]],
                negative_types=check_types(),negative_evidence=len(mutations),dynamic_grants=False,
                metal=False)
