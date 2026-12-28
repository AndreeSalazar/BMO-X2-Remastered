"""Semaforo de ensayo 0.2. Lee el medio sin modificar el arranque."""
import argparse
import json
from pathlib import Path

from tools.amd.master_compare import LOADER, menu_reference, references
from tools.phase02 import assess
from tools.platform.platform_contract import ROOT, require, sha256


def media(root):
    root = root.resolve(strict=True)
    active = root/"EFI/BMO-X2"
    def digest(p):
        require(p.resolve().is_relative_to(root),"ruta fuera del medio")
        return sha256(p.read_bytes()) if p.is_file() else None
    files = {name:digest(active/name) for name in ("BOOTX64.EFI","limine.conf","entry.elf")}
    menu = menu_reference(references())
    if all(digest(active/"BOOTX64.EFI" if path==LOADER else active/path if path=="limine.conf"
                  else root/path)==wanted for path,wanted in menu.items()):
        return "Menu PAUSE / REPOSO. El menu no selecciona entry.elf."
    from tools.amd.retire_media import check_media
    if (active/"active20.elf").exists():
        from tools.amd.active20_menu import check_media as check_active20
        try:
            check_active20(root)
        except (ValueError,OSError):
            return "Menu 20 incompleto o distinto. No arrancar la sonda."
        return "Opcion 12 manual SONDA 20. Rust CPL3, doce bajas, sin DMA."
    if (active/"arena19.elf").exists() or (active/"arena19.bin").exists():
        from tools.metal.arena19_menu import check_installed
        try:
            check_installed(root)
        except (ValueError,OSError):
            return "Menu 19 incompleto o distinto. No arrancar la sonda."
        return "Opcion 11 manual SONDA 19. Reserva externa de 2 MiB, sin DMA."
    if (active/"gsi18.elf").exists():
        try:
            check_media(root,branch=True,owner=True,revoke=True,active=True,segment=True,route=True,gsi=True)
        except (ValueError,OSError):
            return "Menu 18 incompleto o distinto. No arrancar la sonda."
        return "Opcion 10 manual SONDA 18. GSI 39 candidato, sin entrega de IRQ ni DMA."
    if (active/"route17.elf").exists():
        try:
            check_media(root,branch=True,owner=True,revoke=True,active=True,segment=True,route=True)
        except (ValueError,OSError):
            return "Menu 17 incompleto o distinto. No arrancar la sonda."
        return "Opcion 9 manual SONDA 17. Diagnostico INTx con 12 CPU, sin entrega de USB B."
    if (active/"segment14.elf").exists():
        try:
            check_media(root,branch=True,owner=True,revoke=True,active=True,segment=True)
        except (ValueError,OSError):
            return "Menu 14 incompleto o distinto. No arrancar la sonda."
        return "Opcion 8 manual SONDA 14. Lectura AMD-Vi y USB B sin concesiones."
    if (active/"active10.elf").is_file():
        try:
            check_media(root,branch=True,owner=True,revoke=True,active=True)
        except (ValueError,OSError):
            return "Menu 10 incompleto o distinto. No arrancar la sonda."
        return "Opcion 7 manual USB B 10. Dos tareas CPL3 sin concesion DMA."
    if (active/"revoke09.elf").is_file():
        try:
            check_media(root,branch=True,owner=True,revoke=True)
        except (ValueError,OSError):
            return "Menu 09 incompleto o distinto. No arrancar la sonda."
        return "Opcion 6 manual USB B 09. Retirada ECAM de CPU sin concesion DMA."
    if (active/"owner08.elf").is_file():
        try:
            check_media(root,branch=True,owner=True)
        except (ValueError,OSError):
            return "Menu 08 incompleto o distinto. No arrancar la sonda."
        return "Opcion 5 manual USB B 08. Lectura de permisos y pendientes sin concesion."
    if (active/"branch07.elf").is_file():
        try:
            check_media(root,branch=True)
        except (ValueError,OSError):
            return "Menu 07 incompleto o distinto. No arrancar la sonda."
        return "Opcion 4 manual USB B 07. Inventario y retirada sin permisos."
    if (active/"retire06.elf").is_file():
        try:
            check_media(root)
        except (ValueError,OSError):
            return "Menu 06 incompleto o distinto. No arrancar la sonda."
        return "PAUSE / REPOSO / RETIRADA 06. Opcion 3 manual, solo ensayo de CPU."
    recovery = json.loads((ROOT/"Reports/ryzen-recovery.json").read_bytes())
    if files==recovery["files"]:
        return "Sonda 05. Verificar topologia con rust_probe --recovery --preflight --media."
    return "Contenido desconocido o incompleto. Conservar el medio."


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--media",type=Path,help="Raiz de volumen, solo lectura")
    parser.add_argument("--live-host",action="store_true",help="Comparar CPU, ACPI y PCI actuales sin instalar")
    args = parser.parse_args()
    if args.media:
        print("EFI/BMO-X2",media(args.media))
    data = json.loads((ROOT/"Reports/closure.json").read_bytes())
    print("Cierre registrado",data["profile"],data["state"],data["image_sha256"])
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    local = json.loads((ROOT/"Reports/retirement.json").read_bytes())
    gate = json.loads((ROOT/"Reports/topology-gate.json").read_bytes())
    require(data["image_sha256"]==manifest["unified"]["image_sha256"],"cierre desactualizado")
    phase = assess(live_host=args.live_host)
    require(phase==json.loads((ROOT/"Reports/phase02.json").read_bytes()),"revisar el diagnostico de la 0.2")
    if args.live_host:
        print("HOST MADT, CPUID, PCI y rutas ACPI coinciden con el inventario.")
    sources = phase["sources"]
    smt = sources["smt_lab"]
    print("Q35 usb16. Parejas SMT",len(smt["pairs"]),"AP con acuse normal",len(smt["normal"]),
          "abortos",len(smt["aborted"]),"sin permisos en placa.")
    metal17 = sources["route17_metal"]
    print("Metal 17. Doce bajas privadas, pin",metal17["xhci_pin"],"GSI candidato",metal17["gsi_candidate"],
          "IOAPIC",metal17["ioapic"],"indice",metal17["index"],"sin entrega comprobada.")
    print("GP13 INTC, APIC",metal17["apic_package"],"PIC",metal17["pic_package"],metal17["pic_link"],
          "modelo seleccionado sin verificar.")
    print("Ryzen GP13, candidatos INTx",sources["host_route_candidates"]["pin_abcd"],
          "confirmado",sources["confirmed_intx"])
    print("Q35 usb16, linea directa",sources["route_lab"]["direct_line"],
          "linea de B",sources["route_lab"]["branch_line"],"sin autoridad en placa.")
    for profile,proof in local["profiles"].items():
        require(proof["base_sha256"]==gate["profiles"][profile]["image_sha256"]
                ==manifest[profile]["image_sha256"],"perfiles de prueba distintos")
        print(profile,"CPU ejecutoras registradas",proof["executors"],"en reposo",len(proof["parked"]))
    usb = gate["reference"]["usb_b"]
    from tools.amd.topology_gate import check_active, check_branch, check_owner, check_revoke, read
    check_branch(read("metal-65b8eb4"),manifest,usb)
    print("Metal 07. Doce acuses, USB B denegado, BME heredado en",usb["inherited"])
    check_revoke(read("metal-182a99e"),manifest)
    check_active(read("metal-839d0ab"),manifest)
    print("Metal 09. Doce bajas ECAM de supervisor en 2B:00.3. BME 108. Sin servicio activo.")
    print("Metal 10. Dos tareas CPL3 de diagnostico y doce bajas ECAM. BME 108. Sin driver USB.")
    flags = check_owner(read("metal-f80698e"),manifest)
    print("Metal 08. Mascaras hex", {k:f"{v:03X}" for k,v in flags.items()})
    print("Sin pendientes observados. Drenaje y control exclusivo pendientes.")
    print("USB B, miembros sin ACS verificado",usb["acs_incomplete"])
    from tools.input.usb11 import physical_limits
    limits = physical_limits(manifest)
    require(read("usb11")["physical"]==limits,"perfil USB 11 desactualizado")
    print("11 solo Q35. RID",hex(limits["rid"]),"fuera de",limits["covered_rids"],"entradas.",
          "Modelo minimo del grupo",min(limits["group_dte_bytes"].values())//1024,"KiB. No instalar.")
    from tools.input.usb12 import physical
    probe = read("usb12")
    require(probe["physical"]==physical(manifest) and probe["metal"] is False and
            probe["image_sha256"]==manifest["usb12"]["image_sha256"],"perfil 12")
    print("12 solo Q35. Once AP y BSP en la primera retirada. Sin entrega fisica.")
    from tools.input.usb13 import reservation
    reserve = read("usb13")
    require(reserve["reservation"]==reservation(manifest) and reserve["metal"] is False and
            reserve["permissions_metal"]==[] and reserve["profile"]=="usb13" and
            reserve["image_sha256"]==manifest["usb13"]["image_sha256"],"perfil 13")
    print("13 solo Q35. 196 KiB de datos, 144 KiB para DTE. Segmentacion fisica sin validar.")
    if not local["remote_ack_verified"]:
        print("Falta acuse remoto con el driver en el candidato fisico.")
    if not usb["isolated"]:
        print("Falta demostrar aislamiento o concesion exclusiva del grupo.")
    for name in data["blockers"]:
        print("Pendiente",name)
    # No hay verificador de instalacion para una sonda integrada 0.2.
    # Ni un JSON editado ni el exito en QEMU pueden autorizar escritura.
    print("ROJO para instalar la 0.2 integrada. La sonda de lectura no acredita control de USB B.")
    print("Conservar la EFI actual. No instalar usb11, usb12, usb13, usb15, usb16, unified, parked ni quarantine.")
    raise SystemExit(2)


if __name__=="__main__":
    main()
