"""Inventario de solo lectura y alcance de evidencia para Cabina."""
import argparse
from collections import Counter
import json
import re
import subprocess
import struct
from pathlib import Path
import sys

from tools.desktop.cabina_ram import PHYS_MASK, record as record_ram
from tools.platform.platform_contract import ROOT, require

TOPICS=("resumen","cpu","ram","pci","usb","desconocidos")
CIM=r"""
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
$cpu=@(Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores,NumberOfLogicalProcessors)
$ram=@(Get-CimInstance Win32_PhysicalMemory | Select-Object Capacity,ConfiguredClockSpeed)
$os=Get-CimInstance Win32_OperatingSystem | Select-Object TotalVisibleMemorySize,FreePhysicalMemory
$pnp=@(Get-CimInstance Win32_PnPEntity -Filter "Present=TRUE AND (PNPDeviceID LIKE 'PCI%' OR PNPDeviceID LIKE 'USB%')" |
  ForEach-Object {
    $id=$_.PNPDeviceID
    if($id -match '^(PCI|USB)\\(?:VEN_|VID_)([0-9A-F]{4})&(?:DEV_|PID_)([0-9A-F]{4})') {
      [pscustomobject]@{Bus=$Matches[1];Id="$($Matches[2]):$($Matches[3])";Class=$_.PNPClass}
    } else {
      [pscustomobject]@{Bus=$id.Split('\')[0];Id=$null;Class=$_.PNPClass}
    }
  })
@{cpu=$cpu;ram=$ram;os=$os;pnp=$pnp} | ConvertTo-Json -Depth 4 -Compress
"""


def positive(v):
    return int(v or 0)


def host_report(raw):
    cpu=[dict(model=str(x.get("Name") or "DESCONOCIDO").strip(),
              cores=positive(x.get("NumberOfCores")),
              threads=positive(x.get("NumberOfLogicalProcessors"))) for x in raw["cpu"]]
    modules=[dict(capacity_bytes=positive(x.get("Capacity")),
                  reported_clock=positive(x.get("ConfiguredClockSpeed"))) for x in raw["ram"]]
    visible=positive(raw["os"].get("TotalVisibleMemorySize"))*1024
    free=positive(raw["os"].get("FreePhysicalMemory"))*1024
    installed=sum(x["capacity_bytes"] for x in modules if x["capacity_bytes"])
    complete=bool(modules) and all(x["capacity_bytes"]>0 for x in modules)
    unknown=[]
    ram_state="coherente" if complete and 0<=free<=visible<=installed and visible>0 else "sin_contraste"
    if ram_state!="coherente":
        unknown.append("No se pudo conciliar RAM de modulos con RAM visible y libre en Windows.")
    if not cpu or any(not 0<x["cores"]<=x["threads"] for x in cpu):
        unknown.append("Topologia CPU no conciliada.")
    if not raw["pnp"]:
        unknown.append("PnP no devolvio nodos PCI/USB presentes.")
    groups=Counter()
    for x in raw["pnp"]:
        bus=x.get("Bus")
        require(bus in ("PCI","USB"),"bus fuera del inventario")
        model=x.get("Id") or "DESCONOCIDO"
        require(model=="DESCONOCIDO" or re.fullmatch(r"[0-9A-F]{4}:[0-9A-F]{4}",model,re.I),"ID fuera del inventario")
        cls=x.get("Class") or "SIN CLASE"
        groups[(bus,model.upper(),str(cls))]+=1
    for bus in ("PCI","USB"):
        count=sum(n for (b,m,_),n in groups.items() if b==bus and m=="DESCONOCIDO")
        if count:
            unknown.append(f"{bus}: {count} nodos sin ID de fabricante/producto reconocido.")
    return dict(source="windows",scope="Windows CIM/PnP de esta maquina; no es prueba nativa BMO.",
        cpu=dict(packages=cpu,cores=sum(x["cores"] for x in cpu),threads=sum(x["threads"] for x in cpu)),
        ram=dict(modules=modules,installed_bytes=installed if complete else None,
                 visible_bytes=visible or None,free_bytes=free if visible else None,
                 state=ram_state,memory_test=False),
        **{bus.lower():[dict(id=m,kind=k,nodes=n) for (b,m,k),n in sorted(groups.items()) if b==bus]
           for bus in ("PCI","USB")},
        desconocidos=unknown+["Estado nativo BMO de RAM, GPU/VRAM, almacenamiento, red y audio."
                              ,"DMA, IRQ fisica, estabilidad, rendimiento y sensores no se probaron."])


def sample_windows():
    require(sys.platform=="win32","La fuente windows requiere Windows.")
    data=subprocess.check_output(["powershell.exe","-NoProfile","-NonInteractive","-Command",CIM],
                                 timeout=30)
    return host_report(json.loads(data.decode("utf-8-sig")))


def sample_qemu():
    path=ROOT/"Reports/live.json"
    row=json.loads(path.read_bytes())
    run=row["cases"]["live"]
    hw=run["hardware"]
    require(row["state"]=="qemu" and row["image_sha256"]==run["image_sha256"] and
            re.fullmatch(r"[0-9a-f]{64}",row["image_sha256"]),"informe Q35 sin identidad")
    require(run["sent"]==run["received"]==run["events"] and run["irq_count"]>0 and
            run["last_fault"]==0,"el caso no acredita la entrega USB")
    return dict(source="qemu",scope="Referencia registrada, no una corrida nueva de la PC.",
        report="Reports/live.json",elf_sha256=row["image_sha256"],machine=row["machine"],
        cpu=dict(profile=row["machine"],topology_test=False),
        ram=dict(guest_reservation_bytes=row["reserved_bytes"],framebuffer_bytes=row["display_bytes"],
                 memory_test=False),
        pci=dict(xhci_bdf=hw["bdf"],requester_id=hw["rid"],inventory_complete=False),
        usb=dict(events_delivered=run["events"],irq_count=run["irq_count"],state="probado QEMU"),
        desconocidos=["RAM fisica, topologia completa, GPU, dispositivos no enumerados.",
                      "La RAM reservada del ELF no es RAM instalada ni consumo del proceso QEMU."])


def reviewed_run(path):
    row=json.loads(path.read_bytes())
    require(row.get("state")=="qemu" and row.get("hardware") is True and
            row.get("physical_devices_verified") is False,"se requiere informe QEMU de Cabina Hardware")
    image=(path.parent/"variant/entry.elf").read_bytes()
    table=(path.parent/"run/ram-video-pt.bin").read_bytes()
    require(len(table)>=8,"tabla incompleta")
    base=struct.unpack_from("<Q",table)[0]&PHYS_MASK
    ram=record_ram(image,table,base,row["vm_ram_bytes"])
    require(ram==row["ram"] and ram["elf_sha256"]==row["variant_sha256"],
            "artefactos RAM no coinciden con el informe")
    return dict(source="qemu",scope="Reserva ELF y apertura VGA de un arranque Q35, no metal.",ram=ram)


def human(row,topic):
    print("CABINA / HARDWARE / "+row["source"].upper())
    print(row["scope"])
    if topic=="resumen":
        keys=TOPICS[1:]
        if row["source"]=="windows":
            print(f"{row['cpu']['cores']} nucleos / {row['cpu']['threads']} hilos; "
                  f"{sum(x['nodes'] for x in row['pci'])} nodos PCI; "
                  f"{sum(x['nodes'] for x in row['usb'])} nodos USB PnP.")
        else:
            print(row["machine"])
        print("Preguntas: "+", ".join(keys)+". Use --json para el detalle estructurado.")
        return
    if topic=="desconocidos":
        for line in row[topic]:
            print("- "+line)
    elif isinstance(row[topic],list):
        for x in row[topic]:
            print(f"{x['id']} / {x['kind']} / {x['nodes']} nodo(s) PnP")
    elif topic=="ram":
        labels=dict(installed_bytes="RAM instalada",visible_bytes="RAM visible en Windows",
                    free_bytes="RAM libre segun Windows",guest_reservation_bytes="Reserva del ELF invitado",
                    framebuffer_bytes="Framebuffer (referencia)",
                    image_reserved_bytes="RAM reservada por BMO",image_rx_bytes="RX supervisor",
                    image_ro_bytes="Segmentos de solo lectura",image_rw_bytes="Segmentos de datos RW",
                    vga_window_bytes="Apertura VGA fuera de la RAM BMO",
                    framebuffer_pixels_bytes="Bytes visibles del framebuffer",
                    vm_configured_ram_bytes="RAM asignada a QEMU",firmware_ram_bytes="RAM del firmware",
                    metal_ram_bytes="RAM medida en metal")
        for key,title in labels.items():
            if key in row["ram"]:
                value=row["ram"][key]
                report="DESCONOCIDO" if value is None else (f"{value/1024:.0f} KiB" if value<2**20 else f"{value/2**20:.2f} MiB")
                print(f"{title}: {report}")
        if "state" in row["ram"]:
            print("Inventario:",row["ram"]["state"])
        print("Prueba fisica de memoria: no ejecutada.")
    else:
        print(json.dumps(row[topic],indent=2,ensure_ascii=True))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("topic",nargs="?",choices=TOPICS,default="resumen")
    p.add_argument("--source",choices=("windows","qemu"),default="qemu")
    p.add_argument("--json",action="store_true")
    p.add_argument("--run",type=Path,help="Cotejar el reporte RAM y sus artefactos del mismo banco")
    args=p.parse_args()
    if args.run and (args.topic!="ram" or args.source!="qemu"):
        p.error("--run requiere ram con fuente qemu")
    try:
        row=reviewed_run(args.run) if args.run else sample_windows() if args.source=="windows" else sample_qemu()
        if args.json:
            print(json.dumps(row if args.topic=="resumen" else
                             dict(source=row["source"],scope=row["scope"],result=row[args.topic]),indent=2))
        else:
            human(row,args.topic)
    except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError) as e:
        raise SystemExit(f"CABINA: {e}") from e


if __name__=="__main__":
    main()
