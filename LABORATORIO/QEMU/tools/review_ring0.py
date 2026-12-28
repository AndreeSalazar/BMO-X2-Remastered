"""Cotejar informes locales de Ring 0. No arranca QEMU ni certifica metal."""
import subprocess
import sys
import tempfile
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from SQGrafo import progress
from tools.platform import dte_plan
from tools.core import fault_contract
from tools.platform import platform_bench
from tools.platform.platform_contract import analyze, compile_one, variants, require
from tools.core.resources import source_lines
from tools.verify import ROOT, read_json, sha256


def report(name):
    return read_json(ROOT / "Reports" / (name + ".json"))


def physical_bsp():
    record = report("metal-5d0b3ae")
    require(record["state"]=="metal" and record["profile"]=="ryzen_survey"
            and record["photo"]=="metal-5d0b3ae.png" and not record["frozen"]
            and record["files_checked_after_boot"]==report("ryzen-survey")["files"]
            and sha256((ROOT/"Reports"/record["photo"]).read_bytes())==record["photo_sha256"]
            and record["final"]=="FIN / BSP VERIFICADO","foto o medio del BSP 01")
    values = {k:tuple(int(v,16) for v in pair) for k,pair in record["observed"].items()}
    require(values["stage_leaf"]==(9,0x8000001e) and values["signature_bsp"]==(0xa20f12,0)
            and values["apic"]==(0xfee00900,0) and values["madt_flags"]==(350,1)
            and values["on_off"]==(12,20) and values["mask_io"]==(4095,2)
            and values["id_core"]==(0,256) and values["node_smt"]==(0,2)
            and values["max_ecx"][0]>=0x8000001e and values["max_ecx"][1]&(1<<22)
            and values["edx_ext"][0]&0x07810261==0x07810261
            and values["edx_ext"][1]&0x20100800==0x20100800,"transcripcion BSP 01")
    ap = report("metal-dd39524")
    require(ap["state"]=="metal" and ap["profile"]=="ryzen_ap" and not ap["frozen"]
            and ap["photo"]=="metal-dd39524.png"
            and sha256((ROOT/"Reports"/ap["photo"]).read_bytes())==ap["photo_sha256"]
            and ap["files_checked_after_boot"]==report("ryzen-ap")["files"]
            and ap["observed"]==dict(record["observed"],mp_idle=["00000FFF","00000FFA"],
                                     target_id=["00000002","00000002"],core_ack=["00000001","00000001"])
            and ap["final"]=="FIN / MASTER + AP 02 OK","foto, medio o transcripcion AP 02")
    ipi = report("metal-ff64e32")
    require(ipi["state"]=="metal" and ipi["profile"]=="ryzen_ipi" and not ipi["frozen"]
            and ipi["commit"]=="ff64e3256f47d1a32d3184a408bcbdb0a0fb6286"
            and ipi["photo"]=="metal-ff64e32.png"
            and sha256((ROOT/"Reports"/ipi["photo"]).read_bytes())==ipi["photo_sha256"]
            and ipi["files_checked_after_boot"]==report("ryzen-ipi")["files"]
            and ipi["observed"]==dict(record["observed"],mp_ready=["00000FFF","00000FFF"],
                                       rounds_ipi=["00000008","00000058"],done_error=["00000FFE","00000000"])
            and ipi["final"]=="FIN / 12 HILOS + 88 IPI OK","foto, medio o transcripcion IPI 03")

    stopped = report("metal-d23af90")
    before = stopped["files_checked_after_boot"]
    require(stopped["state"]=="metal" and stopped["profile"]=="ryzen_rust" and not stopped["frozen"]
            and stopped["outcome"]=="rejected" and stopped["final"]=="PARADA / REVISAR FASE"
            and stopped["commit"]=="d23af9056129b2e00c7cb5d88045e8cbdc055b17"
            and stopped["photo"]=="metal-d23af90.png"
            and sha256((ROOT/"Reports"/stopped["photo"]).read_bytes())==stopped["photo_sha256"]
            and stopped["observed"]==["00000006","00000058","00000FFF","0429B17E"]+["00000000"]*12
            and before["entry.elf"]=="1a586900bbf302ef70b46437989f73dc9aa05a1670ba418e885d3e599015f531"
            and before["limine.conf"]=="0d67002717ae7001c656db8c713b5bad191e3af5ec98145bfc25a84a78c05781"
            and before["BOOTX64.EFI"]==ipi["files_checked_after_boot"]["BOOTX64.EFI"]
            and stopped["host_hpet"]["sha256"]==report("ryzen-host")["firmware"]["tables"]["HPET"]
            and stopped["host_hpet"]["event_timer_block_id"]=="10228201","rechazo de la sonda 04")

    success = report("metal-4e53616")
    require(success["state"]=="metal" and success["profile"]=="ryzen_rust" and not success["frozen"]
            and success["outcome"]=="passed" and success["final"]=="FIN / RUST 126 LOTES OK"
            and success["commit"]=="4e53616fdd5badb073018362ac922ac203f930d0"
            and success["photo"]=="metal-4e53616.png"
            and sha256((ROOT/"Reports"/success["photo"]).read_bytes())==success["photo_sha256"]
            and success["photo_sha256"]=="04258ceaa09c831a215479988eb9073976f48151573ead14f9fc5e67fbb4d68a"
            and success["files_checked_after_boot"]==report("ryzen-rust")["files"]
            and [int(v,16) for v in success["observed"]]==[
                9,82,4095,69841278,4095,4095,0x85c06080,0x85c06080,0xc4c06080,0xc4c06080,
                193,193,7,7,0,1,0x10228201,0x10228201,6,7],"foto o transcripcion de 04B")


def general(manifest):
    boot = report("ring0-entry")
    resources = report("resources")
    data = boot["byte_verification"]
    entry, = (m for m in manifest["modules"] if m["id"] == "entry")
    require(boot["state"] == "qemu" and boot["reproducible_elf"] is True
            and data["result"] == "GREEN" and not data["errors"]
            and entry["binary_sha256"] == data["binary_sha256"]
            and entry["bytes"] == data["bytes"]
            and data["image_sha256"] == boot["normal"]["image_sha256"] == resources["image_sha256"]
            and data["image_sha256"] == report("ring3-input")["qemu"]["ring0_elf_sha256"],
            "ELF general distinto")
    for path, digest in data["dependency_sha256"].items():
        require(sha256((ROOT / path).read_bytes()) == digest, "dependencia general " + path)
    require(resources["source_lines"] == source_lines(ROOT), "recuento de fuentes desactualizado")
    for lane in ("TCG", "WHPX"):
        cases = boot if lane == "TCG" else boot.get("whpx", {}).get("cases", {})
        missed = []
        for name, trap in fault_contract.BY_NAME.items():
            if name not in cases and lane == "WHPX":
                missed.append(name)
                continue
            row = cases[name]
            fault = row["sender_fault"]
            require(row["image_sha256"] == boot[name]["image_sha256"]
                    and fault["expected_vector"] == trap.vector
                    and fault["observed"] == (fault["vector"] == trap.vector), lane + " " + name)
            if not fault["observed"]:
                missed.append(name)
        print(lane, "AMARILLO sin observar " + ", ".join(missed) if missed else "vectores observados")


def platform(pin):
    data = report("platform")
    with tempfile.TemporaryDirectory(dir=ROOT / "build/host") as tmp:
        built = compile_one(Path(tmp) / "platform")
        image, _, labels, _ = built
        contract = analyze(*built)
        contract["controls"] = {k:sha256(b) for k,b in variants(image, labels).items()}
    require(contract == pin and data["state"] == "qemu" and data["repeat"] is True
            and data["files"]["entry.elf"] == pin["image_sha256"]
            and data["kernel_bytes"] == pin["bytes"] and data["data_bytes"] == pin["data_bytes"]
            and data["critical_bytes"] == pin["critical_bytes"], "plataforma distinta")
    require({k:(v["debug"], v["blocks"]) for k,v in data["cases"].items()} == platform_bench.CASES,
            "casos de plataforma")
    print("Plataforma QEMU,", len(data["cases"]), "marcas y recuentos verificados")


def capacity():
    pci = report("pci-host")
    for path, digest in pci["sources_lf"].items():
        require(sha256((ROOT / path).read_bytes().replace(b"\r\n", b"\n")) == digest,
                "fuente de inventario " + path)
    dte_plan.controls()
    efr = pci["dte"]["firmware_efr"]
    model = dte_plan.coverage([d["rid"] for d in pci["usb"]], pci["ivhd_ranges"],
                              pci["last_bus"], None if efr is None else int(efr, 16))
    require(pci["state"] == "host" and pci["permissions"] == [] and pci["dte"] == model,
            "inventario PCI o modelo de tabla incoherente")
    print("Host, modelo DTE minimo", model["minimum_model_bytes"] // 1024,
          "KiB. Reserva DTE Q35 con puente", model["q35_bridge_table_bytes"] // 1024, "KiB.")


def main():
    (ROOT / "build/host").mkdir(parents=True, exist_ok=True)
    def run(tool, *args):
        subprocess.run([sys.executable, "-B", "-m", "tools", tool, *args], cwd=ROOT, check=True)
    run("dependencies")
    run("verify", "--check-manifest")
    run("test_fault_contract")
    manifest = read_json(ROOT / "kernel/manifest.json")
    general(manifest)
    platform(manifest["platform"])
    capacity()
    run("input_review")
    run("input_review", "--bridge")
    require(manifest["input_pair"]["clients"] == manifest["input_bridge"]["clients"],
            "los clientes USB difieren entre topologias")
    run("services_bench", "--review")
    run("unified_bench", "--review")
    run("workspace_bench", "--review")
    run("live_bench", "--review")
    run("apps_bench", "--review")
    run("test_ryzen")
    run("ryzen_bench", "--review")
    run("metal_bench", "--review")
    run("usb_b_bench", "--review")
    run("quarantine_bench", "--review")
    run("amd_bench", "--review")
    run("master_bench", "--review")
    run("local_bench", "--review")
    run("pair_bench", "--review")
    run("pair_bench", "--dispatch", "--review")
    run("parked_bench", "--review")
    run("topology_gate", "--review")
    run("retirement", "--review")
    run("flush_audit", "--review")
    run("survey_bench", "--review")
    physical_bsp()
    run("survey_bench", "--ap", "--review")
    run("survey_bench", "--ipi", "--review")
    run("retire_bench", "--review")
    run("branch_bench", "--review")
    run("branch_bench", "--owner", "--review")
    run("branch_bench", "--revoke", "--review")
    run("active_bench", "--review")
    run("route_menu","--review")
    run("gsi_menu","--review")
    run("test_route17")
    run("usb11", "--review")
    run("usb12", "--review")
    run("usb13", "--review")
    run("core_guard", "--review")
    run("core_retire", "--review")
    run("usb14", "--review")
    run("usb15", "--review")
    run("usb16", "--review")
    run("group02", "--review")
    run("cpu02", "--review")
    run("smt02", "--review")
    run("combo02", "--review")
    run("group_claim02", "--review")
    run("active20", "--review")
    run("active20_menu", "--review")
    run("route02", "--review")
    run("rust_probe", "--review")
    run("resident_bench", "--review")
    run("tile_bench", "--review")
    run("surface_bench", "--review")
    run("display_bench", "--review")
    run("rust_probe", "--recovery", "--review")
    run("closure")
    run("phase02")
    run("phase03")
    run("dte_arena03", "--review")
    run("arena19", "--review")
    run("arena19_menu", "--review")
    run("metal19")
    progress.show(progress.check())
    require(manifest["unified"]["clients"]["driver"] == manifest["input_bridge"]["clients"]["driver"],
            "driver de servicios distinto del autorizado")
    print("Fotos cotejadas en metal. 03 con 88 IPI y 04B con dos parejas y 126 lotes sin DMA.")
    print("Recuperacion y perfil con entrada solo en QEMU. Pendiente integracion en metal.")


if __name__ == "__main__":
    main()
