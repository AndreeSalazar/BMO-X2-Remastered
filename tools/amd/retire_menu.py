"""Menu de tres a siete ensayos. Prepara solo en build/host o coteja un medio sin escribir."""
import argparse
import json
import tempfile
from pathlib import Path

from tools.amd.retire_media import ACTIVE_ELF, ACTIVE_OPTION
from tools.amd import active_bench, branch_bench, master_timing as timing
from tools.amd.retire_media import BRANCH_ELF, BRANCH_OPTION, OWNER_ELF, OWNER_OPTION, REVOKE_ELF, REVOKE_OPTION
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
    parser.add_argument("--branch",action="store_true",help="Anadir USB B 07 al menu manual")
    parser.add_argument("--owner",action="store_true",help="Anadir 07 y 08 al menu manual")
    parser.add_argument("--revoke",action="store_true",help="Anadir 07, 08 y 09 al menu manual")
    parser.add_argument("--active",action="store_true",help="Anadir la sonda 10 al menu completo")
    args = parser.parse_args()
    active = args.active
    revoke = args.revoke or active
    owner = args.owner or revoke
    branch = args.branch or owner
    if args.media:
        check_media(args.media,branch,owner,revoke,active)
        print("Menu cotejado. Este comando solo verifica archivos.")
        return
    folder = Path(tempfile.mkdtemp(prefix="menu10-" if active else "menu09-" if revoke else "menu08-" if owner else "menu07-" if branch else "menu06-",dir=ROOT/"build/host"))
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
    entries = dict(MENU_ENTRIES,retire=ELF)
    if branch:
        _,labels07,cases07 = branch_bench.build(folder/"branch-symbols")
        entries["branch"] = BRANCH_ELF
        content[BRANCH_ELF] = cases07["board"][0]
        content[CONF] += BRANCH_OPTION
    probes = {}
    if branch:
        probes["branch"] = labels07
    if owner:
        _,probes["owner"],cases08 = branch_bench.build(folder/"owner-symbols",owner=True)
        entries["owner"] = OWNER_ELF
        content[OWNER_ELF] = cases08["board"][0]
        content[CONF] += OWNER_OPTION
    if revoke:
        _,probes["revoke"],cases09 = branch_bench.build(folder/"revoke-symbols",revoke=True)
        entries["revoke"] = REVOKE_ELF
        content[REVOKE_ELF] = cases09["board"][0]
        content[CONF] += REVOKE_OPTION
    if active:
        _,probes["active"],cases10 = active_bench.build(folder/"active-symbols")
        entries["active"] = ACTIVE_ELF
        content[ACTIVE_ELF] = cases10["board"][0]
        content[CONF] += ACTIVE_OPTION
    check_package(content,branch,owner,revoke,active)
    rows = {}
    for mode,path in entries.items():
        case = folder/mode
        case.mkdir()
        receipt = {}
        def choose(m,c):
            receipt.update(select(m,c,mode))
        def config(args,key,bridge):
            start = H+l["open_local.reload"]
            return machine(args,"normal",bridge)+["-d","exec,nochain","-dfilter",f"{start:#x}+0x19"]
        def observe(m,c,p):
            if mode in probes:
                return capture(m,c,p,content[path],probes[mode],"8",branch=True)
            if mode=="retire":
                return capture(m,c,p,blob,l,"9")
            return capture_package(m,c,labels[mode],mode)
        setup = config if mode=="retire" else timing.machine
        if mode in probes:
            setup = lambda a,k,b:branch_bench.config(a,"board",b,probes[mode])
        row = boot(case,content[path],observe,local=True,
                   survey="active_menu" if active else "revoke_menu" if revoke else "owner_menu" if owner else "branch_menu" if branch else "retire_menu",prepared=content,
                   before_boot=choose,configure_machine=setup)
        check_media(case/"esp",branch,owner,revoke,active)
        if mode in probes:
            trace = branch_bench.cpu_trace((case/"trace").read_text("ascii"))
            mem = (case/"ram.bin").read_bytes()
            if mode in ("active","revoke"):
                branch_bench.check_closed(mem,probes[mode])
                prefix = branch_bench.REJECTED
            else:
                audit_ram(mem,probes[mode],trace)
                prefix = branch_bench.ACK
            require(row["values"][20:]==prefix+branch_bench.CLOSED,"rechazo de placa")
        if mode=="retire":
            trace = (case/"trace").read_text("ascii")
            row["amdvi_events"] = trace.count("amdvi_")
            row["retirement"] = audit_ram((case/"ram.bin").read_bytes(),l,trace)
            verify_row("normal",row,blob,"9")
            require(row==report["cases"]["normal"],"panel o retirada distintos")
        rows[mode] = dict(menu=receipt,screen_sha256=row["screen_sha256"])
        print("GREEN QEMU",mode,flush=True)
    require(len({r["menu"]["default_sha256"] for r in rows.values()})==1 and
            len({r["menu"]["selected_sha256"] for r in rows.values()})==len(entries),"selector")
    write_package(folder/"esp",content)
    check_media(folder/"esp",branch,owner,revoke,active)
    result = dict(state="qemu",physical_boot_verified=False,files=expected(branch,owner,revoke,active),variants=rows)
    (folder/"report.json").write_text(json.dumps(result,indent=2)+"\n","ascii")


if __name__=="__main__":
    main()
