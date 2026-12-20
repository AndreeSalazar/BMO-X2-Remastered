"""Menu de tres ensayos. Prepara solo en build/host o coteja un medio sin escribir."""
import argparse
import json
import tempfile
from pathlib import Path

from tools.amd import master_timing as timing
from tools.amd.master_compare import MENU_CONFIG, MENU_ENTRIES
from tools.amd.master_menu import select, write_esp as write_package
from tools.amd.master_preflight import capture_package
from tools.amd.retire_bench import build, capture, audit_ram, machine, verify_row
from tools.amd.retire_contract import REPORT
from tools.amd.retire_media import BOOT, CONF, ELF, OPTION, check_package, check_media, expected
from tools.input.input_bench import boot
from tools.metal.metal_contract import EFI
from tools.platform.platform_contract import H, ROOT, require

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--media",type=Path)
    args = parser.parse_args()
    if args.media:
        check_media(args.media)
        print("Menu 06 cotejado. Este comando solo verifica archivos.")
        return
    folder = Path(tempfile.mkdtemp(prefix="menu06-",dir=ROOT/"build/host"))
    print(folder,flush=True)
    head,l,cases = build(folder)
    report = json.loads((ROOT/REPORT).read_bytes())
    require(all(report[k]==v for k,v in head.items()),"revisar banco 06")
    blob = cases["normal"][0]
    content = {ELF:blob,BOOT:(ROOT/EFI).read_bytes(),CONF:MENU_CONFIG.read_bytes()+OPTION}
    labels = {}
    for mode,path in MENU_ENTRIES.items():
        content[path],labels[mode] = timing.assemble(folder/(mode+"-symbols"),mode=="rest")
        timing.inspect(content[path],labels[mode],mode=="rest")
    check_package(content)
    rows = {}
    for mode,path in dict(MENU_ENTRIES,retire=ELF).items():
        case = folder/mode
        case.mkdir()
        receipt = {}
        def choose(m,c):
            receipt.update(select(m,c,mode))
        def config(args,key,bridge):
            start = H+l["open_local.reload"]
            return machine(args,"normal",bridge)+["-d","exec,nochain","-dfilter",f"{start:#x}+0x19"]
        def observe(m,c,p):
            if mode=="retire":
                return capture(m,c,p,blob,l,"9")
            return capture_package(m,c,labels[mode],mode)
        row = boot(case,content[path],observe,local=True,survey="retire_menu",prepared=content,
                   before_boot=choose,configure_machine=config if mode=="retire" else timing.machine)
        check_media(case/"esp")
        if mode=="retire":
            trace = (case/"trace").read_text("ascii")
            row["amdvi_events"] = trace.count("amdvi_")
            row["retirement"] = audit_ram((case/"ram.bin").read_bytes(),l,trace)
            verify_row("normal",row,blob,"9")
            require(row==report["cases"]["normal"],"panel o retirada distintos")
        rows[mode] = dict(menu=receipt,screen_sha256=row["screen_sha256"])
        print("GREEN QEMU",mode,flush=True)
    require(len({r["menu"]["default_sha256"] for r in rows.values()})==1 and
            len({r["menu"]["selected_sha256"] for r in rows.values()})==3,"selector")
    write_package(folder/"esp",content)
    check_media(folder/"esp")
    result = dict(state="qemu",physical_boot_verified=False,files=expected(),variants=rows)
    (folder/"report.json").write_text(json.dumps(result,indent=2)+"\n","ascii")


if __name__=="__main__":
    main()
