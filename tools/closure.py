"""Comparar el candidato unificado con el Ryzen. No autoriza despliegue."""
import argparse
import json
import tempfile
from pathlib import Path

if __package__ in (None, ""):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.platform.dte_plan import layout
from tools.services.driver_contract import qualify
from tools.services.abi_lock import RX
from tools.services.unified_bench import build, verify_cases
from tools.platform.platform_contract import ROOT, PAGE, require, sha256

OUT = ROOT/"Reports/closure.json"


def read(name):
    return json.loads((ROOT/"Reports"/(name+".json")).read_bytes())


def check_twelve(folder,image):
    from tools.input.input_bench import boot
    from tools.input.input_inventory import configure
    def machine(args,name,bridge):
        args = configure(args,name,bridge)
        args[args.index("-smp")+1] = "12,sockets=1,cores=6,threads=2"
        return args
    def sample(m,c,p):
        m.command("stop")
        regs = m.command("human-monitor-command",**{"command-line":"info registers","cpu-index":0})
        require("HLT=1" in regs and "CPL=0" in regs,"parada del BSP")
        cores = sorted((t["props"]["core-id"],t["props"]["thread-id"])
                       for t in m.command("query-cpus-fast"))
        require(cores==[divmod(i,2) for i in range(12)],"geometria de control")
        return (c/"debug.log").read_text("ascii")
    case = folder/"twelve"
    marker = boot(case,image,sample,True,configure_machine=machine)
    trace = (case/"trace").read_text()
    require(marker=="KA!" and "amdvi_mmio_write" not in trace and
            "amdvi_translation_result" not in trace,"se admitio la topologia")
    return dict(state="qemu",sha256=sha256(image),debug=marker,cores=6,threads=12,amdvi_writes=0)


def assess(control,manifest,run):
    pin = manifest["unified"]
    cases = run["cases"]
    image = pin["image_sha256"]
    require(control==dict(state="qemu",sha256=image,debug="KA!",cores=6,threads=12,amdvi_writes=0),
            "control MADT de doce procesadores")
    variant = read("parked")
    parked = manifest["parked"]
    samples = variant["cases"]
    require(variant["state"]=="qemu" and variant["bsp"]==0 and variant["ap_ids"]==list(range(1,12))
            and parked["image_sha256"]==variant["image_sha256"]==samples["persistent"]["image_sha256"]
            and parked["image_sha256"]!=image and parked["clients"]==pin["clients"]
            and parked["data_bytes"]==pin["data_bytes"] and parked["critical_bytes"]<=4096
            and parked["bytes"]<=8192 and samples["persistent"]["services"]==cases["persistent"]["services"]
            and samples["shared_group"]["debug"]=="KP!" and not samples["shared_group"]["authorized"]
            and all(samples[k]["debug"]=="KA!" and not samples[k]["authorized"]
                    for k in ("vendor","short","extra","duplicate","flags")),"variante de BSP")
    alternate = dict(profile="parked",state="qemu",sha256=parked["image_sha256"],
                     qemu_cases=len(samples),critical_free=4096-parked["critical_bytes"],
                     code_free=8192-parked["bytes"],active=1,parked=11,metal_verified=False)
    hw = cases["persistent"]["hardware"]
    bridge = hw["group"]
    ryzen = read("ryzen-host")
    b = read("metal-e007276")
    cpu = read("acpi-host")["madt"]
    v = b["observed"]
    controls = read("usb-b")["controls"]
    require(run["state"]=="qemu" and run["repeat"] and cases["persistent"]["image_sha256"]==image
            and controls["usb_b"]["sha256"]==image and controls["usb_b"]["debug"]=="KP!"
            and not controls["usb_b"]["amdvi_writes"],"rechazo de grupo")
    require(all(k in cases for k in ("dual","preempt","cancel_equal","cancel_after","stale_reopen",
                                    "worker_bar","worker_usb","wrong_reply","no_receipt","restart"))
            and len(cases)==73 and len(run["captures"])==2,"evidencia unificada incompleta")
    require(b["state"]=="metal" and b["profile"]=="usb_b" and v["stage"]==[9,1] and
            b["files_checked_after_boot"]["entry.elf"]==manifest["usb_b"]["sha256"]
            and sha256((ROOT/"Reports"/b["photo"]).read_bytes())==b["photo_sha256"],"foto USB B")
    require([branch["usb"] for branch in ryzen["branches"]]==v["rid"]
            and [len(branch["members"]) for branch in ryzen["branches"]]==v["members"],"ramas")
    plan = layout(ryzen["represented"],8)
    require(plan["bytes"]==int(v["pages_denied"][0],16)*PAGE==int(v["pages_denied"][1],16)*32,
            "reserva de la sonda")
    require(run["data_bytes"]==pin["data_bytes"]==69632 and run["kernel_bytes"]==pin["bytes"]<=8192
            and run["critical_bytes"]==pin["critical_bytes"]<=4096,"limites v1")
    table = bridge["dte_pages"]*PAGE
    # Escenario contable. Sustituir las DTE de Q35 por la reserva de la sonda
    # deja fuera las necesidades futuras de cobertura, colas y remapeo.
    reasons = []
    if cpu["enabled"]!=1:
        reasons.append("madt_single_bsp")
    if any(len(r["members"])!=2 or not r["private"] or not r["acs_verified"]
           for r in ryzen["branches"]):
        reasons.append("pci_group")
    if any(not bridge["first"]<=r<=bridge["last"] for r in v["rid"]) or table<plan["bytes"]:
        reasons.append("rid_and_dte")
    if not b["permissions"] or not int(v["control"][0],16)&1:
        reasons.append("dma_and_drain")
    if all(int(x,16)&0x10000 for x in v["rte"]) and all(not int(x,16)&3 for x in v["irq_flags"]):
        reasons.append("irq_delivery")
    # Estos informes solo observan diagnosticos. Nunca conceder un cierre
    # por presencia de una captura o por cambiar el nombre de un perfil.
    reasons.append("integrated_metal_cases")
    return dict(version="0.1",target="1.0",unified_rx_lock=RX,driver_contract=qualify(pin,run),
                twelve_cpu_control=control,twelve_cpu_variant=alternate,profile="unified",state="qemu",frozen=False,image_sha256=image,
                contracts={n:sha256((ROOT/"Doc"/n).read_bytes().replace(b"\r\n",b"\n"))
                           for n in ("ABI.md","INVOKE.md","Rule-RING0.md","Rule-RING3.md",
                                     "Arquitectura/CIERRE-V1.md","Dispositivos/DRIVERS-RING3.md")},
                qemu_cases=len(cases),captures=len(run["captures"]),critical_free=4096-pin["critical_bytes"],
                code_free=8192-pin["bytes"],data_bytes=pin["data_bytes"],q35_dte_bytes=table,
                q35_rids=[bridge["first"],bridge["last"]],metal_rids=v["rid"],metal_enabled=cpu["enabled"],
                observed_dte_bytes=plan["bytes"],projected_data_bytes=pin["data_bytes"]-table+plan["bytes"],
                blockers=reasons)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record",action="store_true")
    parser.add_argument("--require-frozen",action="store_true",help="fallar si falta evidencia de cierre")
    args = parser.parse_args()
    host = ROOT/"build/host"
    host.mkdir(parents=True,exist_ok=True)
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    report = read("unified")
    with tempfile.TemporaryDirectory(prefix="closure-",dir=host) as directory:
        folder = Path(directory)
        header,image,labels,controls = build(folder,manifest)
        require(all(report[k]==v for k,v in header.items() if k not in ("nasm","rustc","qemu")),
                "medida unificada")
        verify_cases(report,manifest["unified"],controls,image,labels)
        control = check_twelve(folder,image) if args.record else read("closure")["twelve_cpu_control"]
        result = assess(control,manifest,report)
    if args.record:
        OUT.write_text(json.dumps(result,indent=2)+"\n","ascii",newline="\n")
    require(result==read("closure"),"actualizar evidencia de cierre")
    print("GREEN v0.1 QEMU contrato unified",result["qemu_cases"],"casos")
    print("ROJO congelacion v1.0"," ".join(result["blockers"]))
    if args.require_frozen and (not result["frozen"] or result["blockers"]):
        raise SystemExit(2)


if __name__=="__main__":
    main()
