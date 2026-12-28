"""Comparar el candidato unificado con el Ryzen. No autoriza despliegue."""
import argparse
import json
import tempfile
from pathlib import Path

if __package__ in (None, ""):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.amd.ryzen_inventory import review as review_inventory
from tools.platform.dte_plan import layout
from tools.services.driver_contract import qualify
from tools.services.abi_lock import RX
from tools.services.unified_bench import build, verify_cases
from tools.platform.platform_contract import ROOT, PAGE, require, sha256

OUT = ROOT/"Reports/closure.json"
# Son requisitos de metal, no inferencias de los diagnosticos auxiliares.
METAL_GATES = ("madt_single_bsp","pci_group","rid_and_dte","dma_and_drain",
               "irq_delivery","integrated_metal_cases")


def read(name):
    return json.loads((ROOT/"Reports"/(name+".json")).read_bytes())


def reviewed_closure(recorded, review, base_sha):
    """Admite solo la revision documental del cierre historico."""
    require(set(review)=={"base_sha256","contract","old_sha256","new_sha256","source_commit"},
            "recibo documental invalido")
    name = "Arquitectura/CIERRE-V1.md"
    require(review["base_sha256"]==base_sha and review["contract"]==name
            and recorded["contracts"][name]==review["old_sha256"]
            and recorded["state"]=="qemu" and recorded["frozen"] is False,
            "recibo documental ajeno al cierre historico")
    require(review["new_sha256"]!=review["old_sha256"],"revision documental vacia")
    return dict(recorded,contracts={**recorded["contracts"],name:review["new_sha256"]})


def check_qemu_scope(run,image):
    # El informe unified v0.1 anterior no declara "profile". La huella
    # se compara contra el manifiesto, nunca contra otro campo del informe.
    require(run.get("state")=="qemu" and run.get("profile","unified")=="unified"
            and run.get("frozen",False) is False and run.get("repeat") is True,
            "cierre: alcance unified QEMU requerido")
    row = run.get("cases",{}).get("persistent",{})
    require(row.get("image_sha256")==image,"cierre: ELF no es el candidato unified")


def check_scope_controls(manifest,run):
    image = manifest["unified"]["image_sha256"]
    check_qemu_scope(run,image)
    wrong_image = manifest["parked"]["image_sha256"]
    require(wrong_image!=image,"control: los ELF deben ser distintos")
    controls = {
        "parked": (read("parked"),"ELF"),
        "sonda05": (read("ryzen-recovery"),"alcance"),
        "perfil_rotulado": (dict(run,profile="parked"),"alcance"),
        "metal_rotulado": (dict(run,state="metal"),"alcance"),
        "freeze_manual": (dict(run,frozen=True),"alcance"),
        "elf_distinto": (dict(run,cases={"persistent":{"image_sha256":wrong_image}}),"ELF"),
        "sin_elf": (dict(run,cases={}),"ELF"),
    }
    for name,(sample,reason) in controls.items():
        try:
            check_qemu_scope(sample,image)
        except ValueError as exc:
            require(reason in str(exc),"control "+name+": causa distinta")
        else:
            raise ValueError("cierre: se acepto "+name)
    return len(controls)


def check_host(acpi,pci):
    require(acpi["state"]==pci["state"]=="host","alcance de inventario")
    cpu = acpi["madt"]
    require(cpu["enabled"]==12 and cpu["unparsed"]==0,"MADT de referencia incompleta")
    require(not pci["permissions"] and pci["dte"]["programmed"] is False
            and pci["dte"]["selected"] is None,"inventario PCI con autoridad")
    return cpu


def check_host_controls():
    acpi,pci = read("acpi-host"),read("pci-host")
    cpu = check_host(acpi,pci)
    controls = (
        (dict(acpi,state="metal"),pci),
        (dict(acpi,madt=dict(cpu,enabled=11)),pci),
        (dict(acpi,madt=dict(cpu,unparsed=1)),pci),
        (acpi,dict(pci,permissions=["dma"])),
        (acpi,dict(pci,dte=dict(pci["dte"],programmed=True))),
        (acpi,dict(pci,dte=dict(pci["dte"],selected=0))),
    )
    for sample in controls:
        try:
            check_host(*sample)
        except ValueError:
            continue
        raise ValueError("cierre: inventario alterado aceptado")
    return len(controls)


def check_twelve(folder,image):
    from tools.input.input_bench import boot, verify_rejection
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
    verify_rejection(trace)
    require(marker=="KA!","se admitio la topologia")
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
    ryzen = review_inventory()
    b = read("metal-e007276")
    cpu = check_host(read("acpi-host"),read("pci-host"))
    v = b["observed"]
    controls = read("usb-b")["controls"]
    check_qemu_scope(run,image)
    require(controls["usb_b"]["sha256"]==image and controls["usb_b"]["debug"]=="KP!"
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
    # Los diagnosticos permiten orientar el trabajo. No pueden levantar
    # ningun requisito hasta que exista un verificador del perfil en metal.
    return dict(version="0.1",target="1.0",unified_rx_lock=RX,driver_contract=qualify(pin,run),
                twelve_cpu_control=control,twelve_cpu_variant=alternate,profile="unified",state="qemu",frozen=False,image_sha256=image,
                contracts={n:sha256((ROOT/"Doc"/n).read_bytes().replace(b"\r\n",b"\n"))
                           for n in ("ABI.md","INVOKE.md","Rule-RING0.md","Rule-RING3.md",
                                     "Arquitectura/CIERRE-V1.md","Dispositivos/DRIVERS-RING3.md")},
                qemu_cases=len(cases),captures=len(run["captures"]),critical_free=4096-pin["critical_bytes"],
                code_free=8192-pin["bytes"],data_bytes=pin["data_bytes"],q35_dte_bytes=table,
                q35_rids=[bridge["first"],bridge["last"]],metal_rids=v["rid"],metal_enabled=cpu["enabled"],
                observed_dte_bytes=plan["bytes"],projected_data_bytes=pin["data_bytes"]-table+plan["bytes"],
                blockers=list(METAL_GATES))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--record",action="store_true")
    mode.add_argument("--self-test",action="store_true",help="controles de alcance sin enlazar ni arrancar QEMU")
    parser.add_argument("--require-frozen",action="store_true",help="fallar si falta evidencia de cierre")
    args = parser.parse_args()
    if args.self_test and args.require_frozen:
        parser.error("--self-test no es una prueba de congelacion")
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    report = read("unified")
    checked = check_scope_controls(manifest,report)
    if args.self_test:
        review_inventory()
        print("HOST: controles de alcance rechazados",check_host_controls())
        print("GREEN cierre: 1 informe admitido y",checked,"controles rechazados; sin evidencia de metal.")
        return
    host = ROOT/"build/host"
    host.mkdir(parents=True,exist_ok=True)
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
    expected=read("closure")
    if not args.record and result!=expected:
        review_path=ROOT/"Reports/Mantenimiento/maintenance-closure-doc-20261228.json"
        if review_path.is_file():
            review=json.loads(review_path.read_bytes())
            expected=reviewed_closure(expected,review,sha256(OUT.read_bytes().replace(b"\r\n",b"\n")))
    require(result==expected,"actualizar evidencia de cierre")
    print("GREEN v0.1 QEMU contrato unified",result["qemu_cases"],"casos")
    print("ROJO congelacion v1.0"," ".join(result["blockers"]))
    if args.require_frozen and (not result["frozen"] or result["blockers"]):
        raise SystemExit(2)


if __name__=="__main__":
    main()
