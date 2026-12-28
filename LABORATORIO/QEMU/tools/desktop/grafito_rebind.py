"""Cotejar el mismo ELF Grafito tras un cambio de ruta ajeno al renderer."""
import json
import tempfile
from pathlib import Path

from tools.desktop.grafito_shell import atlas
from tools.desktop.grafito_windows import LABELS
from tools.desktop.refresh import unchanged_kernel
from tools.input.input_contract import assemble, analyze, dependencies
from tools.platform.platform_contract import ROOT, require, sha256

PROFILES = (
    ("grafito-bmo-shell.json","shell"),
    ("grafito-windows.json","windows"),
    ("grafito-render-service.json","render"),
)


def normalized(path):
    return sha256(path.read_bytes().replace(b"\r\n",b"\n"))


def main():
    folder=Path(tempfile.mkdtemp(prefix="grafito-rebind-",dir=ROOT/"build/host"))
    baseline=json.loads((ROOT/"Reports/apps-baseline.json").read_bytes())
    records={}
    for report,mode in PROFILES:
        oldpath=ROOT/"Reports"/report
        old=json.loads(oldpath.read_bytes())
        current={p:normalized(ROOT/p) for p in old["source_hashes"]}
        changed={p for p,h in current.items() if old["source_hashes"][p]!=h}
        require(changed=={"tools/input/input_contract.py"},"cambio Grafito excede ruta de Terminal")
        bank=folder/mode;bank.mkdir()
        font=atlas(bank,LABELS) if mode=="windows" else atlas(bank)
        if "atlas_sha256" in old:
            require(sha256(font.read_bytes())==old["atlas_sha256"],"atlas distinto")
        args={"grafito_windows_atlas":font} if mode=="windows" else {"grafito_shell_atlas":font}
        if mode=="render":args["grafito_render_service"]=True
        builds=[]
        for name in ("image","repeat"):
            stage=bank/name;stage.mkdir()
            image,clients,labels=assemble(stage,apps=True,**args)
            deps=dependencies(stage)
            _,sites=analyze(image,clients,labels,deps)
            unchanged_kernel(image,baseline)
            require(sha256(image)==old["image_sha256"],mode+" ELF distinto")
            require(len(clients["reader"])==old["reader_bytes"],"lector distinto")
            require(json.loads(sites)["user"]["stack_bytes"]==old["stack_bytes"],"pila distinta")
            builds.append((image,labels,deps))
        require(builds[0]==builds[1],"reproducibilidad")
        records[report]={"evidence_sha256":normalized(oldpath),"image_sha256":old["image_sha256"],
                         "source_hashes":current,"dependencies":builds[0][2],"repeat":True,
                         "changed_sources":sorted(changed),"qemu_boot_executed":False}
        print("GREEN",mode,old["image_sha256"],flush=True)
    result={"state":"host_reconstruction","metal":False,"ring0_integrated_bytes_added":0,
            "verifier_sha256":normalized(Path(__file__)),"profiles":records}
    target=folder/"grafito-rebind.json"
    with target.open("x",encoding="ascii",newline="\n") as out:
        json.dump(result,out,indent=2);out.write("\n")
    print(target,flush=True)


if __name__=="__main__":
    main()
