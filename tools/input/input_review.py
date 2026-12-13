"""Contrastar evidencia de entrada con el ELF actual. Nunca promueve a metal."""
import argparse
import json
import random
import struct
import tempfile
from pathlib import Path

from tools.input.input_contract import ROOT, PAGE, analyze, assemble, dependencies, require, sha256
from tools.input.input_inventory import TOPOLOGIES, BRIDGE_TOPOLOGIES, REJECT
from tools.input.input_dma import BLOCKED
from tools.core.resources import source_lines


def journal(seed, restarted):
    # Reconstruir desde el protocolo y la semilla, sin usar el diario de QMP.
    boot = [0, (1 << 64) - 1, 0x10003]
    key = [0x10104, 0x10004]
    mouse = [0x20100, 0x3fc07, 0x20000]
    if seed == 0x5845:
        # Nuevo diario del lector. El estado perdido no se copia.
        words = [0x40000] + boot[:2] + [0x20003] + key + mouse
    elif restarted:
        # Al perder el emisor el lector libera tecla y boton por su cuenta.
        words = boot + key[:1] + mouse[:2] + key[1:] + mouse[2:] + boot[:2] + [0x20003] + key
    else:
        words = boot + key + mouse
    rng = random.Random(seed)
    for _ in range(1024):
        words.extend(key if rng.getrandbits(1) else mouse)
    return len(words), sha256(struct.pack(f"<{len(words)}Q", *words))


def review_dma(cases, extra):
    for name, row in cases.items():
        if name in REJECT or name == "no_msi":
            require("completion" not in row and (name == "no_msi" or row["authorized"] is False),
                    name + " sin dominio")
            continue
        receipt = row["completion"]
        address = int(receipt["address"], 16)
        stopped, marker = BLOCKED.get(name, (0, None))
        terminal = row["debug"].endswith("Z")
        expected = stopped or (128 if terminal and "R" in row["debug"] else
                               64 if terminal else 96 if "R" in row["debug"] else 32)
        require(0 < address - PAGE - 504 <= 0xfffe9000-extra*PAGE and address % PAGE == 504
                and receipt["stopped_at"] == stopped and row["invalidations"] == expected // 32 - 1
                and receipt["observed"] == expected - (32 if stopped else 0),
                name + " recibo AMD-Vi")
        require(("D" in row["debug"]) == bool(stopped), name + " fallo DMA inesperado")
        if stopped:
            require(len(row["frames"]) == {32: 0, 64: 1, 96: 1, 128: 2}[stopped]
                    and row["debug"] == marker and row["halted"] is True
                    and not any(row[k] for k in ("handles", "user_leaves", "dma_leaves"))
                    and not row["rejected_dma"], name + " autoridad tras parada")
        base = address - PAGE - 504
        frames = row.get("frames", [])
        require(all(frame in (base + (18+extra)*PAGE, base + (21+extra)*PAGE) for frame in frames),
                name + " recibo fuera del estado")


def review_ipc(cases):
    # Reconstruir la secuencia de Rust y verificar la conservacion de cada slot.
    first = [0, (1 << 64) - 1]
    events = [0x10104, 0x10004, 0x20100, 0x3fc07, 0x20000]
    for name, row in cases.items():
        if name in REJECT or name == "no_msi":
            continue
        ipc = row["ipc"]
        require(ipc["space_due"] == 0 and ipc["space_waits"] ==
                sum(ipc[k] for k in ("space_ok", "space_late", "space_cancel")), name + " TX")
        if "sent" in row:
            require(row["sent"] == row["received"] + ipc["discarded"] and
                    0 < ipc["overlap"] <= ipc["space_waits"] and not ipc["rx_abort"]
                    and not ipc["space_cancel"], name + " balance")
    for name, prefix in (("virgin", []), ("queued", [0]), ("paused", first)):
        row = cases[name]
        words = prefix + first + [0x20003] + events
        require(row["debug"] == "KFQR" and row["invalidations"] == 2
                and row["before"] == row["after"] and row["after"]["pendientes"] == 0
                and row["ipc"]["resumed"] == int(name == "paused")
                and row["cancelled"] == row["ipc"]["discarded"] == int(name == "queued")
                and row["received"] == row["reader_words"] == len(words)
                and row["reader_digest"] == sha256(struct.pack(f"<{len(words)}Q", *words)),
                name + " recuperacion")
    quota = cases["quota"]
    words = first + [0x10003] + list(range(0x80000000, 0x80000000 + 61)) + events
    require(quota["ipc"]["quota_denied"] == 2 and quota["sent"] == quota["received"] == 69
            and quota["reader_digest"] == sha256(struct.pack("<69Q", *words)), "cuota TX")
    for name in ("space_equal", "space_after", "space_tick"):
        row = cases[name]
        ipc = row["ipc"]
        require(ipc["space_late"] == ipc["rust_timeouts"] > 0 and row["received"] == 8
                and (row["timing"]["preempt_reader"] > 0 if name == "space_tick" else not ipc["space_ok"]),
                name + " plazo")
    for name in ("bridged", "mixed_bridge", "empty_bridge"):
        if name not in cases:
            continue
        bridge = cases[name]
        require(bridge["root_usb"] == int(name != "bridged")
                and bridge["secondary_usb"] == int(name != "empty_bridge")
                and (name == "empty_bridge" or 0 < bridge["usb_bus"] <= 255), name)
    require(cases["other_xhci"]["root_usb"] == 2
            and cases["other_xhci"]["extra_model"] == "1033:0194", "xHCI de otro fabricante")
    for name in ("renew_reader", "renew_stall"):
        row = cases[name]
        require(row["debug"] == "KLQR" and row["ipc"]["replaced"] == 5 and row["invalidations"] == 2
                and row["expired"] == int(name == "renew_stall") and row["timing"]["receiver"] == 1
                and row["timing"]["external"] == 2 and row["before"] == row["after"]
                and row["sent"] == row["received"] == row["reader_words"] + 4 and row["cancelled"] == 0
                and len(set(row["frames"])) == len(row["frames"]) == 2
                and row["retired_dma"] and not row["rejected_dma"], name + " lector renovado")
    stall = [0x40000, *first, 0x20003, *events]
    require(cases["renew_stall"]["reader_digest"] == sha256(struct.pack("<9Q", *stall)),
            "diario tras bloqueo")
    twice = cases["reader_twice"]
    require(twice["replaced"] == 5 and twice["reader_words"] == 6, "segunda baja del lector")
    require(cases["reader_gp"]["ipc"]["space_cancel"] == 1 and
            cases["reset_dma"]["ipc"]["rx_abort"] == 1, "retirada de esperas")


def review_cpu(cases):
    for name in ("dual", "no_mmx", "no_syscall", "phenom", "nehalem"):
        row = cases[name]
        cpu = row["cpu"]
        require(cpu["count"] == 1+(name=="dual") and cpu["mmx"] is (name!="no_mmx")
                and cpu["syscall"] is (name!="no_syscall"), name+" CPUID")
        if name in ("phenom","nehalem"):
            vendor = "AuthenticAMD" if name=="phenom" else "GenuineIntel"
            require(cpu["vendor"]==vendor and name in cpu["model"].lower()
                    and row["debug"]=="K" and row["sent"]==row["received"]==8
                    and len(row["frames"])==1 and not row["rejected_dma"], name+" entrada USB")
        else:
            require(row["authorized"] is False and "frames" not in row, name+" CPU admitida")


def review(report, pin, controls):
    cases = report["cases"]
    unified = pin["sites"] == "kernel/unified/sites.json"
    bridge = unified or pin["sites"] == "kernel/input/bridge-sites.json"
    extra = 3 if bridge else 0
    topology = BRIDGE_TOPOLOGIES if bridge else TOPOLOGIES
    expected = dict.fromkeys(("persistent", "no_msi", *topology), pin["image_sha256"])
    expected.update(controls, relocated_restart=controls["restart"], moved_fault=controls["active_fault"])
    require(report["state"] == "qemu" and report["repeat"] is True, "perfil o repeticion")
    require({k: v["image_sha256"] for k,v in cases.items()} == expected, "casos o imagenes")
    require(report["clients"] == pin["clients"] and report["kernel_bytes"] == pin["bytes"] <= 8192
            and report["critical_bytes"] == pin["critical_bytes"] <= PAGE
            and report["data_bytes"] == pin["data_bytes"] == (14+extra)*PAGE
            and report["reserved_bytes"] == (23+extra+4*int(unified))*PAGE, "coste o cliente")
    review_cpu(cases)
    review_dma(cases, extra)
    for name in ("dma_pending","lost_cap"):
        row = cases[name]
        require(row["debug"]=="KFTZ" and row["invalidations"]==1 and row["cancelled"]==1
                and len(row["frames"])==1 and not row["rejected_dma"]
                and row["completion"]["observed"]==64 and not row["completion"]["stopped_at"]
                and not any(row[k] for k in ("handles","dma_leaves","user_leaves")),
                name+" reentrada sin confirmar PCIe")
    if bridge:
        require(cases["shared_group"]["group_functions"] == [0,1] and cases["shared_group"]["ports"]==1
                and cases["two_ports"]["ports"]==2 and cases["two_ports"]["group_functions"]==[0]
                and cases["no_bridge"]["ports"]==0 and cases["no_bridge"]["root_usb"]==1, "grupo rechazado")
    for name, row in cases.items():
        if name in REJECT or name=="no_msi":
            continue
        hw = row["hardware"]
        if bridge:
            group = hw["group"]
            lo, hi = group["window"]
            moved = name in ("relocated","relocated_restart","moved_fault")
            require(hw["rid"]==256 and hw["bdf"]=="01:00.0" and group["port"]==(48 if moved else 40)
                    and group["members"]==[256] and (group["first"],group["last"],group["dte_pages"])==(256,511,4)
                    and 0<lo<=hi<2**32 and not (lo | (hi+1))%2**20
                    and (hw["bar"] is None or lo<=int(hw["bar"],16)<=hi+1-4*PAGE), name+" grupo DMA")
        else:
            require("group" not in hw and 0<=hw["rid"]<128, name+" bus raiz")
    review_ipc(cases)
    for name, marker in {**REJECT, "no_msi": "KC!"}.items():
        if name not in expected:
            continue
        row = cases[name]
        require(row["debug"] == marker and not row["invalidations"] and not row["rejected_dma"], name)
    for name, seed, marker in (("persistent", 0x5842, "K"), ("active_spin", 0x5843, "KFQR"),
                               ("moved_fault", 0x5844, "KGFQR"), ("renew_reader", 0x5845, "KLQR")):
        row = cases[name]
        restarted = name != "persistent"
        count, digest = journal(seed, restarted)
        require(row["debug"] == marker and row["seed"] == seed and row["load"]["cycles"] == 1024
                and (row["reader_words"], row["reader_digest"]) == (count, digest), name + " diario")
        require(row["sent"] == row["received"] == count + (4 if name == "renew_reader" else -2*restarted) and
                row["cancelled"] == int(restarted and name != "renew_reader") and row["expired"] == int(name == "active_spin")
                and row["before"] == row["after"] == dict(usuario=7, dma=1, handles=4,
                    pendientes=0, esperas=1, propietario=1, buzon=0), name + " recursos")
        require(len(set(row["frames"])) == len(row["frames"]) == 1 + restarted
                and row["invalidations"] == 2*restarted and not row["rejected_dma"]
                and bool(row["retired_dma"]) == restarted, name + " DMA")
    require(cases["moved_fault"]["hardware"] == cases["relocated"]["hardware"] and
            all(cases["persistent"]["hardware"][k] != cases["moved_fault"]["hardware"][k]
                for k in (("amd","irq") if bridge else ("rid", "amd", "irq", "bar"))), "topologia")
    for name, marker in (("reset_dma", "KFQPZ"), ("reset_spin", "KFQZ"),
                         ("reset_live", "KFQZ"), ("active_twice", "KFQRFZ"), ("reader_twice","KLQRZ")):
        row = cases[name]
        require(row["debug"] == marker and not any(row[k] for k in ("handles","user_leaves","dma_leaves"))
                and row["invalidations"] == (3 if name in ("active_twice","reader_twice") else 1), name)
    require(cases["reset_spin"]["quarantine"] == dict(leaves=[2,3,4,6], dma_leaves=0,
            driver_grant="0x20007") and cases["reset_dma"]["cr2"] == "0x405000", "cuarentena")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bridge",action="store_true")
    bridge=parser.parse_args().bridge
    source_lines(ROOT)
    with tempfile.TemporaryDirectory(dir=ROOT/"build/host") as tmp:
        image, clients, labels = assemble(Path(tmp),bridge)
        contract, sites = analyze(image, clients, labels, dependencies(Path(tmp)))
    require(contract == json.loads((ROOT/"kernel/manifest.json").read_bytes())["input_bridge" if bridge else "input_pair"]
            and sites == (ROOT/contract["sites"]).read_bytes(), "ELF distinto del autorizado")
    report = json.loads((ROOT/("Reports/input-bridge.json" if bridge else "Reports/input.json")).read_bytes())
    require(report["elf_bytes"] == len(image)
            and report["state_page_used"] == labels["state_end"] - PAGE
            and report["state_page_free"] == 2*PAGE - labels["state_end"]
            and report["resume_map_bytes"] == labels["resume_end"] - labels["driver_limit"],
            "imagen o reserva de estado")
    review(report, contract, json.loads(sites)["controls"])
    print(f"QEMU entrada, {len(report['cases'])} casos, cuotas y diarios cotejados.")
    print("Congelado pendiente. Faltan topologia, drenaje y evidencia en metal del perfil integrado.")


if __name__ == "__main__":
    main()
