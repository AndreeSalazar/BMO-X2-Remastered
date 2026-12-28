"""Grafo de importaciones locales y dependencias externas del banco."""
import argparse
import ast
import graphlib
import hashlib
import importlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT/"Reports/toolchain.json"
# Entradas del anfitrion que no son imports Python.
EXTERNAL = {
    "tools.network.red_brave_host":["ring3/network/transport/examples/host_brave.rs",
                                     "ring3/network/transport/src/service.rs",
                                     "Reports/red-brave-host.png","Reports/red-brave-host.json"],
    "tools.network.red_tcp_guest":["ring3/network/transport/guest/probe.rs",
                                    "ring3/network/transport/src/lab.rs","ring3/network/transport/src/link.rs",
                                    "ring3/network/transport/src/service.rs","ring3/network/transport/Cargo.toml",
                                    "ring3/network/transport/Cargo.lock","REDZ/src/lib.rs"],
    "tools.network.red_guest":["ring3/network/http/guest/probe.rs","ring3/network/http/guest/entry.asm",
                               "ring3/network/http/guest/app.ld","ring3/network/http/src/lib.rs",
                               "REDZ/src/lib.rs","kernel/doom_guest/boot.asm","kernel/doom_guest/boot.ld",
                               "kernel/doom_guest/contract.json"],
    "tools.review_ring0":["SQGrafo/progress.py","SQGrafo/plan.py","Reports/advances.json"],
    "tools.desktop.window_style":["ring3/desktop/style/chrome.rs","ring3/desktop/style/graphite.rs","ring3/desktop/style/geometry.rs",
                                  "ring3/desktop/style/palette.rs","ring3/desktop/render/horizon.rs",
                                  "ring3/desktop/render/compositor.rs","ring3/desktop/qemu/live.rs",
                                  "ring3/desktop/workspace/instances.rs","ring3/desktop/workspace/spaces.rs",
                                  "ring3/desktop/surface/damage.rs"],
    "tools.input.text_live":["ring3/desktop/style/palette.rs","ring3/desktop/qemu/live_text.rs","ring3/desktop/qemu/text_glyph.rs",
                             "ring3/input/text/src/keyboard.rs","ring3/input/text/src/layout.rs",
                             "ring3/input/text/src/field.rs","ring3/input/call.rs","ring3/input/client.ld"],
    "tools.input.text_fonts":["ring3/desktop/qemu/text_fonts.rs","ring3/desktop/qemu/text_glyph.rs"],
    "tools.input.typing_bench":["ring3/Cargo.toml","ring3/Cargo.lock","ring3/input/text/Cargo.toml",
                               "ring3/input/text/src/lib.rs","ring3/input/text/src/layout.rs","ring3/input/text/src/keyboard.rs",
                               "ring3/input/text/examples/replay.rs"],
    "tools.amd.audio_delegate":["tools/amd/audio_delegate.asm","tools/amd/audio_delegate.ld",
                                "tools/amd/audio_delegate_irq.inc","tools/amd/audio_delegate_rtc.inc",
                                "tools/amd/audio_delegate_reopen.inc","tools/amd/audio_delegate_wait_gate.inc",
                                "tools/amd/audio_delegate_wait_map.inc","tools/amd/audio_delegate_user.rs",
                                "tools/amd/audio_delegate_wait.ld","tools/amd/audio_delegate_iommu.inc",
                                "ring3/input/client.ld","ring3/input/call.rs",
                                "kernel/entry/limine.inc"],
    "tools.amd.frame_bands_smp":["ring3/services/frame_bands_smp.rs","ring3/services/band_share.rs",
                                  "ring3/desktop/doom/frame_bands.rs",
                                  "ring3/input/client.ld","kernel/cpu/amd/ryzen_5_5600x/pair/boot.ld",
                                  "kernel/cpu/amd/ryzen_5_5600x/pair/memory.inc","kernel/cpu/amd/ryzen_5_5600x/pair/gate.inc",
                                  "kernel/cpu/amd/ryzen_5_5600x/pair/entry.inc","kernel/cpu/amd/ryzen_5_5600x/pair/context.inc",
                                  "kernel/cpu/amd/ryzen_5_5600x/local/map.inc"],
    "tools.doom.frame_bands":["tools/doom/frame_bands_host.rs","ring3/desktop/doom/frame_bands.rs"],
    "tools.platform.cabina_hw":["Reports/live.json"],
    "tools.desktop.cabina_bench":['ring3/desktop/apps/cabina/live_cabina.rs','ring3/desktop/apps/cabina/cabina.rs',
                                 'ring3/desktop/apps/cabina/live_cabina_hw.rs','ring3/desktop/apps/cabina/cabina_theme.rs','ring3/desktop/apps/cabina/cabina_journal.rs',
                                 "ring3/desktop/workspace/spaces.rs","ring3/desktop/render/typeface.rs"],
    "tools.desktop.refresh":["Reports/apps-baseline.json","tools/desktop/swap_test.rs",
        "ring3/desktop/surface/damage.rs","ring3/desktop/surface/swap.rs"],
    "tools.desktop.apps_bench":["kernel/manifest.json","Reports/apps-pixel.png","Reports/apps-bars.png",
                                "kernel/boot/arranque_principal.conf",
                                "ring3/desktop/qemu/workspace_session.rs",
                                "ring3/desktop/qemu/text_glyph.rs","ring3/input/text/src/keyboard.rs",
                                "ring3/input/text/src/layout.rs","ring3/input/text/src/field.rs"],
    "tools.desktop.apps_qemu":["kernel/boot/limine.conf"],
    "tools.desktop.live_bench":["tools/desktop/live_preview.rs","kernel/manifest.json",
        "Reports/live-home.png","Reports/live-cabin.png","Reports/live-system.png","Reports/live-pointer.png"],
    "tools.desktop.surface_pair_check":["ring3/desktop/surface/surface_pair.h","ring3/desktop/surface/surface_pair.c",
                                        "tools/desktop/surface_pair_probe.c"],
    "tools.desktop.surface_rows":["ring3/desktop/qemu/live_surface_ipc.rs","ring3/desktop/surface/surface_rows.rs",
                                   "ring3/desktop/surface/present_contract.rs","Reports/apps-baseline.json"],
    "tools.desktop.surface_ipc":["ring3/desktop/qemu/live_surface_ipc.rs","ring3/desktop/surface/surface_ipc.rs","ring3/desktop/surface/present_contract.rs",
                                  "Reports/apps-baseline.json"],
    "tools.desktop.live_surface":["ring3/desktop/qemu/live_surface.rs","ring3/desktop/surface/present_contract.rs",
                                  "tools/desktop/live_preview.rs"],
    "tools.desktop.live_qemu":["kernel/boot/limine.conf"],
    "tools.services.frame_lease":["ring3/services/frame_manager.rs","ring3/services/frame_worker.rs",
                                 "kernel/services/boot.asm","kernel/services/boot.ld","kernel/services/map.inc",
                                 "kernel/services/switch.inc","kernel/services/gate.inc","kernel/services/recover.inc"],
    "tools.services.abi_lock":["tools/services/abi_v01.rs","ring3/drivers/contract.rs"],
    "tools.desktop.workspace_bench":["tools/desktop/workspaces.rs","ring3/desktop/lib.rs",
        "ring3/desktop/navigation.rs","Reports/desktop-host.json","kernel/manifest.json"],
    "tools.services.driver_contract":["ring3/drivers/contract.rs","ring3/drivers/xhci/contract.json",
        "ring3/input/driver.rs","tools/host/Cargo.toml","tools/host/Cargo.lock",
        "tools/host/src/main.rs","tools/host/src/driver.rs","kernel/manifest.json"],
    "tools.desktop.intro_preview":["tools/desktop/intro_preview.rs","ring3/desktop/render/intro.rs",
                                   "ring3/desktop/lib.rs","Reports/desktop-intro.png"],
    "tools.desktop.display_bench":["Reports/desktop-host.json","Reports/desktop-qemu.png"],
    "tools.desktop.surface_bench":["Reports/desktop-0.png","ring3/desktop/surface/surface.rs","ring3/desktop/surface/tile.rs"],
    "tools.desktop.tile_bench":["Reports/desktop-0.png","ring3/desktop/surface/tile.rs","ring3/desktop/surface/transfer.rs"],
    "tools.desktop.desktop_preview":["tools/desktop/regions.rs","ring3/desktop/render/region.rs",
                                      "tools/desktop/preview.rs","ring3/desktop/render/frame.rs","ring3/desktop/surface/tile.rs","ring3/desktop/lib.rs",
                                      "ring3/desktop/render/skyline.rs","ring3/desktop/render/typeface.rs"],
    "tools.amd.master_timing":["kernel/boot/ryzen_timing.conf", "kernel/entry/limine.inc", "kernel/metal/display.inc", "kernel/metal/font.inc", "kernel/cpu/amd/ryzen_5_5600x/bootstrap/boot.asm", "kernel/cpu/amd/ryzen_5_5600x/bootstrap/boot.ld", "kernel/cpu/amd/ryzen_5_5600x/identity/profile.inc", "kernel/cpu/amd/ryzen_5_5600x/topology/topology.inc", "kernel/cpu/amd/ryzen_5_5600x/smp/master.inc", "kernel/cpu/amd/ryzen_5_5600x/smp/worker.inc", "kernel/cpu/amd/ryzen_5_5600x/diagnostics/timing.inc", "kernel/cpu/amd/ryzen_5_5600x/diagnostics/timing_data.inc", "kernel/cpu/amd/ryzen_5_5600x/diagnostics/timing_wait.inc"],
    "tools.amd.master_preflight":["Reports/amd-master-timing.json","Reports/amd-master-rest.json"],
    "tools.amd.master_compare":["Reports/amd-master-timing.json","Reports/amd-master-rest.json",
                                "kernel/boot/ryzen_timing_menu.conf"],
    "tools.amd.master_menu":["kernel/boot/ryzen_timing_menu.conf"],
    "tools.amd.amd_bench":["tools/amd/amd_threads.ps1"],
    "tools.amd.audio_delegate":["tools/amd/audio_delegate.asm","tools/amd/audio_delegate_handoff.inc",
                                "tools/amd/audio_delegate_handoff.ld","tools/amd/audio_delegate_peer.rs",
                                "tools/amd/audio_delegate_user.rs","tools/amd/audio_delegate_wait_map.inc",
                                "tools/amd/audio_delegate_wait_gate.inc","tools/amd/audio_delegate_iommu.inc"],
    "tools.amd.audio_pair_game":["kernel/cpu/amd/ryzen_5_5600x/pair/context.inc",
                                "kernel/cpu/amd/ryzen_5_5600x/pair/audio_output.inc",
                                "kernel/cpu/amd/ryzen_5_5600x/pair/audio_output_restart.inc",
                                "kernel/cpu/amd/ryzen_5_5600x/pair/barrier.inc",
                                "kernel/cpu/amd/ryzen_5_5600x/pair/memory.inc",
                                "kernel/cpu/amd/ryzen_5_5600x/local/map.inc"],
    "tools.amd.audio_pair":["ring3/services/audio_pair.rs","ring3/audio/src/mixer.rs","ring3/audio/src/order.rs",
                           "ring3/input/client.ld","kernel/cpu/amd/ryzen_5_5600x/pair/entry.inc",
                           "kernel/cpu/amd/ryzen_5_5600x/pair/context.inc",
                           "kernel/cpu/amd/ryzen_5_5600x/pair/memory.inc",
                           "kernel/cpu/amd/ryzen_5_5600x/pair/gate.inc",
                           "kernel/cpu/amd/ryzen_5_5600x/pair/boot.ld",
                           "kernel/cpu/amd/ryzen_5_5600x/local/map.inc"],
    "tools.doom.doom_preview":["Reports/apps-baseline.json"],
    "tools.doom.native_c":["tools/doom/wad_span.c","tools/doom/wad_span.h"],
    "tools.doom.doom_heap":["ring3/desktop/doom/doom_heap_entry.asm","ring3/desktop/qemu/display.ld",
                           "tools/doom/heap.h","tools/doom/heap.c",
                           "tools/doom/heap_runtime.c","tools/doom/heap_probe.c",
                           "tools/doom/libc.h","tools/doom/libc_memory.c",
                           "tools/doom/libc_text.c","tools/doom/libc_probe.c",
                           "tools/doom/diag.h","tools/doom/diag.c","tools/doom/diag_format.c",
                           "tools/doom/diag_probe.c","tools/doom/wad_stdio.h",
                           "tools/doom/doom_port.c","tools/doom/doom_port.h","tools/doom/doom_port_probe.c"],
    "tools.doom.mangohud_check":["third_party/mangohud/UPSTREAM.json","third_party/mangohud/LICENSE",
                                "third_party/mangohud/fps_metrics.h","ring3/telemetry/mango_contract.h",
                                "ring3/telemetry/mango_contract.c","ring3/telemetry/mango_overlay.c",
                                "tools/doom/mangohud_probe.c"],
    "tools.doom.audio_contract_check":["ring3/audio/pcm.c","ring3/audio/pcm.h","ring3/Cargo.toml",
                                      "ring3/Cargo.lock","ring3/audio/Cargo.toml","ring3/audio/src/lib.rs",
                                      "ring3/audio/src/clock.rs","ring3/audio/src/doom_ffi.rs",
                                      "ring3/audio/src/mixer.rs","ring3/audio/src/order.rs",
                                      "tools/doom/audio_contract_probe.c"],
    "tools.doom.doom_audio_stream":["tools/doom/doom_audio.c","ring3/audio/pcm.h"],
    "tools.doom.doom_audio_proof":["tools/doom/doom_audio.c","ring3/audio/pcm.c","ring3/audio/pcm.h"],
    "tools.doom.doom_usb_layout":["kernel/doom_usb/manifest.json","kernel/doom_usb/doom_usb_map.inc","kernel/doom_usb/doom_usb_payload.inc",
                                 "kernel/doom_usb/doom_hud_receipt.inc","kernel/doom_usb/doom_ac97.inc",
                                 "kernel/doom_usb/doom_ac97_revoke.inc","kernel/input/clock.inc",
                                 "kernel/input/irq.inc","kernel/input/state.inc","kernel/memory/domain.inc",
                                 "kernel/input/boot.asm","kernel/input/boot.ld","kernel/input/gate.inc",
                                 "kernel/input/pci.inc","kernel/input/schedule.inc",
                                 "kernel/input/transfer.inc","kernel/input/rebuild.inc","kernel/input/lifetime.inc",
                                 "kernel/live/video.inc","kernel/live/scanline.inc"],
    "tools.doom.doom_usb_input":["ring3/desktop/doom/live_doom_input.rs",
                                "tools/doom/doom_input.c","tools/doom/doom_input.h"],
    "tools.doom.doom_guest":["kernel/doom_guest/boot.asm","kernel/doom_guest/boot.ld",
                             "kernel/doom_guest/contract.json",
                             "kernel/entry/limine.inc","kernel/entry/requests.inc",
                             "kernel/memory/paging_root.inc","kernel/memory/boot_stack.inc",
                             "kernel/cpu/early_tables.inc","kernel/manifest.json"],
    "tools.doom.doom_input_check":["tools/doom/doom_input.h","tools/doom/doom_input.c",
                                   "tools/doom/doom_input_probe.c"],
    "tools.doom.doom_launch":["tools/doom/doom_boot.c","tools/doom/doom_boot_fixture.c","tools/doom/doom_live_runtime.c",
                              "tools/doom/doom_pair_runtime.c","tools/doom/doom_ac97_queue.h",
                              "tools/doom/doom_start.asm","tools/doom/doom_launch.ld",
                              "tools/doom/diag.h","tools/doom/heap.h","tools/doom/wad_bridge.h",
                              "tools/doom/doom_port.h","tools/doom/doom_input.c","tools/doom/doom_input.h",
                              "ring3/telemetry/mango_contract.h","ring3/telemetry/mango_contract.c",
                              "ring3/telemetry/mango_overlay.c","ring3/telemetry/cabina_doom_audio.h","ring3/desktop/surface/surface_pair.h",
                              "ring3/desktop/surface/surface_pair.c"],
    "tools.doom.doom_runtime":["tools/doom/boot_number.c","tools/doom/boot_storage.c",
                               "tools/doom/runtime_probe.c","tools/doom/wad_stdio.h"],
    "tools.doom.doom_elf":["tools/doom/wad_bridge.c","tools/doom/wad_bridge.h",
                          "tools/doom/wad_span.c","tools/doom/wad_span.h",
                          "tools/doom/heap.h","tools/doom/heap.c","tools/doom/heap_runtime.c",
                          "tools/doom/libc.h","tools/doom/libc_memory.c","tools/doom/libc_text.c",
                          "tools/doom/wad_stdio.c","tools/doom/wad_stdio.h",
                          "tools/doom/diag.h","tools/doom/diag.c","tools/doom/diag_format.c",
                          "tools/doom/doom_port.c","tools/doom/doom_port.h",
                          "tools/doom/boot_number.c","tools/doom/boot_storage.c","tools/doom/doom_pose.c",
                          "tools/doom/doom_audio.c","ring3/audio/pcm.c","ring3/audio/pcm.h",
                          "ring3/Cargo.toml","ring3/Cargo.lock","ring3/audio/Cargo.toml",
                          "ring3/audio/src/lib.rs","ring3/audio/src/clock.rs","ring3/audio/src/doom_ffi.rs",
                          "ring3/audio/src/mixer.rs","ring3/audio/src/order.rs","ring3/audio/mixer_ffi.h"],
    "tools.doom.doom_iwad":["kernel/display/read_asset.inc","kernel/display/display.ld",
                           "kernel/manifest.json","ring3/desktop/doom/doom_iwad.rs",
                           "tools/doom/wad_stdio.c","tools/doom/wad_stdio.h",
                           "tools/doom/wad_stdio_probe.c"],
    "tools.doom.doom_surface":["ring3/desktop/surface/surface_abc.rs","ring3/desktop/surface/surface_abc_c.rs",
                               "ring3/desktop/surface/present_contract.rs","tools/doom/doom_port.c","tools/doom/doom_port.h"],
    "tools.doom.doom_color":["ring3/desktop/doom/doom_color.rs",
                             "ring3/desktop/doom/frame_bands.rs","ring3/desktop/qemu/display.ld"],
    "tools.doom.doom_abi":["tools/doom/wad_bridge.c","tools/doom/wad_bridge.h",
                          "tools/doom/wad_span.c","tools/doom/wad_span.h"],
    "tools.doom.doom_host":["tools/doom/host_smoke.c","tools/doom/wad_span.c","tools/doom/wad_span.h",
                            "tools/doom/wad_bridge.c","tools/doom/wad_bridge.h",
                            "tools/doom/wad_host.c","tools/doom/wad_host.h"],
    "tools.amd.master_scaling_plan":["Reports/amd-mp.json"],
    "tools.amd.test_master_scaling_plan":["Reports/amd-master.json"],
    "tools.amd.pair_bench":["tools/amd/pair_order.asm"],
    "tools.amd.ryzen_inventory":["tools/amd/ryzen_topology.ps1"],
    "tools.platform.inspect_acpi":["tools/platform/madt_host.rs","ring3/probes/madt.rs"],
    "tools.platform.pci_review":["tools/platform/usb_topology.ps1"],
    "tools.verify":["kernel/manifest.json","tools/line_exceptions.json"],
    "tools.core.core_guard":["kernel/manifest.json","Reports/input.json","Reports/usb13.json",
                             "Reports/core-guard.json"],
    "tools.core.core_retire":["kernel/manifest.json","Reports/core-retire.json"],
    "tools.input.usb15":["kernel/manifest.json","Reports/usb15.json"],
    "tools.input.usb16":["kernel/manifest.json","Reports/usb16.json"],
    "tools.input.group02":["kernel/manifest.json","Reports/group02.json"],
    "tools.input.cpu02":["kernel/manifest.json","Reports/cpu02.json"],
    "tools.input.smt02":["kernel/manifest.json","Reports/smt02.json","Reports/usb16.json",
                         "Reports/amd-mp.json","kernel/input/remote.inc"],
    "tools.input.route02":["kernel/manifest.json","Reports/route02.json"],
    "tools.amd.active20":["kernel/usb_b/active20/monitor.inc","kernel/usb_b/active20/boot.ld","kernel/usb_b/active20/sites.json","ring3/drivers/pci-group/metal_probe.rs","ring3/drivers/pci-group/src/lib.rs","ring3/drivers/pci-group/tests/metal_probe.rs","Reports/active20.json","Reports/active20.png"],
    "tools.amd.active20_menu":["Reports/active20-menu.json","Reports/arena19-menu.json","Reports/active20.json"],
    "tools.amd.group_claim02":["Reports/group-claim02.json","Reports/metal-86baba7.json","Reports/ryzen-host.json","ring3/drivers/pci-group/Cargo.toml","ring3/drivers/pci-group/src/lib.rs","ring3/drivers/pci-group/examples/metal_observation.rs","ring3/drivers/pci-group/examples/lab_observation.rs"],
    "tools.input.combo02":["Reports/combo02.json","Reports/smt02.json","Reports/usb16.json","kernel/manifest.json"],
    "tools.metal.arena19":["kernel/metal/arena19.asm","kernel/metal/arena19.ld","kernel/metal/arena19-sites.json","Reports/arena19.json","kernel/manifest.json"],
    "tools.metal.metal19":["Reports/metal-c47a325.json","Reports/metal-c47a325.jpg","Reports/arena19-install.json","Reports/arena19-menu.json","kernel/manifest.json"],
    "tools.metal.arena19_menu":["Reports/arena19-menu.json","Reports/arena19.png","Reports/gsi18-menu.json"],
    "tools.platform.dte_arena03":["Reports/dte-arena03.json","Reports/phase03.json","Reports/pci-host.json"],
    "tools.amd.metal17":["kernel/manifest.json","Reports/metal-86baba7.json","Reports/metal-86baba7.png",
                         "Reports/ryzen-host.json"],
    "tools.metal.gsi18":["kernel/manifest.json","kernel/metal/gsi18-sites.json","kernel/metal/irq.inc",
                         "kernel/metal/font.inc","Reports/gsi18.json","Reports/gsi18.png"],
    "tools.metal.gsi_menu":["Reports/gsi18-menu.json","Reports/gsi18.json"],
    "tools.amd.route17":["kernel/manifest.json","kernel/boot/ryzen_route.conf","kernel/usb_b/route17.ld",
                         "kernel/usb_b/route17-sites.json","Reports/ryzen-route.json","Reports/ryzen-route.png"],
    "tools.amd.route_menu":["Reports/ryzen-route-menu.json","Reports/ryzen-route.json"],
    "tools.amd.test_route17":["Reports/ryzen-route-menu.json","Reports/ryzen-route.json",
                              "Reports/gsi18-menu.json","Reports/gsi18.json"],
    "tools.metal.metal_status":["kernel/manifest.json","Reports/phase02.json","Reports/closure.json",
                                "Reports/topology-gate.json","Reports/retirement.json"],
    "tools.phase03":["kernel/manifest.json","kernel/input/usb13-sites.json","Reports/phase03.json",
                     "Reports/closure.json","Reports/acpi-host.json","Reports/pci-host.json",
                     "Reports/ryzen-host.json","Reports/usb13.json","Reports/usb16.json"],
    "tools.phase02":["kernel/manifest.json","Reports/closure.json","Reports/phase02.json",
                     "tools/amd/ryzen_topology.ps1","Reports/route02.json","Reports/ryzen-host.json",
                     "Reports/amd-mp.json","Reports/topology-gate.json","Reports/smt02.json",
                     "Reports/acpi-host.json","Reports/pci-host.json","Reports/usb16.json",
                     "Reports/metal-839d0ab.json","Reports/metal-839d0ab.png",
                     "Reports/metal-0e8dd33.json","Reports/metal-0e8dd33.png"],
    "tools.checkpoint":["tools/boot/wake.py","ring3/Cargo.toml","ring3/Cargo.lock",
                        "ring3/drivers/usb-hid-boot/Cargo.toml"],
}


def sources():
    for path in sorted((ROOT/"tools").rglob("*.py")):
        if "target" not in path.parts and not path.name.startswith("__"):
            yield ".".join(path.relative_to(ROOT).with_suffix("").parts),path


def commands():
    index = {}
    for mod,path in sources():
        if "__main__" in path.read_text("ascii"):
            if path.stem in index:
                raise ValueError("nombre duplicado "+path.stem)
            index[path.stem] = mod
    return index


def profiles():
    from tools.amd.ryzen_inventory import fixture

    def checked(path, digest=None):
        file = (ROOT/path).resolve()
        if not file.is_relative_to(ROOT) or not file.is_file():
            raise ValueError("ruta ausente o externa "+path)
        data = file.read_bytes()
        if path=="Reports/ryzen-host.json":
            data = data.replace(b"\r\n",b"\n")
        if digest and hashlib.sha256(data).hexdigest()!=digest:
            raise ValueError("huella distinta "+path)
        return data

    manifest = json.loads(checked("kernel/manifest.json"))
    result = {}
    for name,pin in manifest.items():
        if name in ("live","apps","amd_local_idle"):
            pin = json.loads(checked(pin["contract"],pin["sha256"]))
        if name=="workspaces":
            extension = json.loads(checked(pin["contract"],pin["sha256"]))
            if extension["base_sha256"]!=manifest["unified"]["image_sha256"]:
                raise ValueError("base de navegacion distinta")
            for path,digest in extension["dependencies"].items():
                checked(path,digest)
            checked(extension["evidence"])
            result[name] = dict(sources=sorted(extension["dependencies"]),sites=pin["contract"],
                                elf_sha256=extension["image_sha256"],reports=[extension["evidence"]])
            continue
        if not isinstance(pin,dict) or ("sites" not in pin and name!="platform"):
            continue
        sites = {}
        if "sites" in pin:
            sites = json.loads(checked(pin["sites"],pin["sites_sha256"]))
        deps = pin.get("dependencies",sites.get("dependencies"))
        if name=="desktop_tile":
            if pin["base"]!="amd_resident":
                raise ValueError("base ajena al escritorio")
            base = manifest[pin["base"]]
            deps = dict(base["dependencies"])
            del deps[base["clients"]["master"]["source"]]
            deps.update(pin["sources"])
            pin = dict(pin,modules={**base["modules"],**pin["clients"]})
        for path,digest in deps.items():
            if (name,path)==("ryzen_probe","snapshot.bin"):
                blob = fixture(json.loads(checked("Reports/ryzen-host.json")))
                if hashlib.sha256(blob).hexdigest()!=digest:
                    raise ValueError("inventario Ryzen distinto")
            else:
                checked(path,digest)
        reports = {pin["evidence"]} if name=="platform" else {m["evidence"] for m in pin["modules"].values()}
        for report in reports:
            checked(report)
        result[name] = dict(sources=sorted(deps),sites=pin.get("sites","kernel/manifest.json"),
                            elf_sha256=pin.get("image_sha256",pin.get("sha256")),reports=sorted(reports))
    return result


def review_steps(catalog):
    tree = ast.parse((ROOT/"tools/review_ring0.py").read_text("ascii"))
    steps = []
    for node in ast.walk(tree):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id=="run":
            args = [ast.literal_eval(a) for a in node.args]
            if args[0] not in catalog:
                raise ValueError("revision sin herramienta "+args[0])
            steps.append((node.lineno,args))
    return [args for _,args in sorted(steps)]


def graph():
    files = dict(sources())
    deps = {}
    for name,path in files.items():
        deps[name] = set()
        for node in ast.walk(ast.parse(path.read_text("ascii"))):
            if isinstance(node,ast.ImportFrom):
                if node.level:
                    raise ValueError("usar ruta completa en "+name)
                target = node.module
                if target=="tools" or target in {p.rsplit(".",1)[0] for p in files}:
                    names = [target+"."+item.name for item in node.names]
                else:
                    names = [target]
            elif isinstance(node,ast.Import):
                names = [item.name for item in node.names]
            else:
                continue
            for dep in names:
                if dep.startswith("tools."):
                    if dep not in files:
                        raise ValueError(f"{name} depende de {dep}, ausente")
                    deps[name].add(dep)
                elif dep in {p.stem for p in files.values()}:
                    raise ValueError("import sin paquete "+dep)
    edges = {k:sorted(v) for k,v in deps.items()}
    order = list(graphlib.TopologicalSorter(edges).static_order())
    for name in order:
        importlib.import_module(name)
    for mod,paths in EXTERNAL.items():
        if mod not in files or not all((ROOT/path).is_file() for path in paths):
            raise ValueError("dependencia externa de "+mod)
    catalog = commands()
    return dict(commands=catalog,imports=edges,external=EXTERNAL,load_order=order,
                profiles=profiles(),review=review_steps(catalog))


def check():
    result = graph()
    if result!=json.loads(TARGET.read_bytes()):
        raise ValueError("cambio de dependencias. Revisar antes de registrar")
    print("GREEN herramientas",len(result["imports"]),"modulos sin ciclos")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record",action="store_true")
    if parser.parse_args().record:
        TARGET.write_text(json.dumps(graph(),indent=2)+"\n","ascii",newline="\n")
    check()


if __name__=="__main__":
    main()
