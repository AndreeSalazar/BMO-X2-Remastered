"""Coste registrado de los perfiles de entrada usados para planear 0.2."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGE = 4096
# Paginas DTE y pagina virtual de inicio de .aux en cada imagen.
LAYOUT = {"unified": (4, 29), "parked": (4, 29), "usb12": (1, 22), "usb13": (36, 57),
          "usb15": (1, 22), "usb16": (1, 22)}


def check_profile(name, pin, report):
    dte, start = LAYOUT[name]
    lab = name in ("usb15","usb16")
    usb = lab or name in ("usb12", "usb13")
    case = "usb_b" if usb else "persistent"
    image = pin["image_sha256"]
    observed = report["files"]["entry.elf"] if lab else report["cases"][case]["image_sha256"]
    if (report["state"] != "qemu" or report.get("profile", None if usb else name) != name
            or report.get("metal", False) is not False or report.get("frozen", False) is not False
            or report.get("image_sha256", image) != image
            or observed != image
            or (not lab and name!="unified" and "image_sha256" not in report)):
        raise ValueError(f"{name}: informe de otro perfil o ELF")

    # .text y .aux son cargas distintas. Los huecos entre ellas no son RX.
    code, critical, data = pin["bytes"], pin["critical_bytes"], pin["data_bytes"]
    if any(type(n) is not int for n in (code, critical, data)):
        raise ValueError(f"{name}: medida en bytes enteros requerida")
    aux = code - critical
    recorded = (report["code_bytes" if usb else "kernel_bytes"],
                report["critical_bytes"], report["data_bytes"])
    if (recorded != (code, critical, data) or data != (13 + dte) * PAGE
            or not 0 < critical <= PAGE or not 0 < aux <= PAGE):
        raise ValueError(f"{name}: medida o cuota incompatible")

    modules = pin["modules"]
    base = start * PAGE
    if modules["_start"]["offset"] != 0 or modules["clock_open"]["offset"] != base:
        raise ValueError(f"{name}: inicio de carga incorrecto")
    ends = [0, base]
    for key, module in sorted(modules.items(), key=lambda item: item[1]["offset"]):
        pos, size = module["offset"], module["bytes"]
        segment = int(pos >= base)
        if (type(pos) is not int or type(size) is not int or pos != ends[segment]
                or not 0 < size <= (512 if key == "_start" else 2048)):
            raise ValueError(f"{name}: desplazamiento o cuota de {key}")
        ends[segment] += size
    if ends != [critical, base + aux]:
        raise ValueError(f"{name}: los modulos no cubren ambas cargas")
    return dict(code=code, critical_free=PAGE-critical, aux_free=PAGE-aux,
                code_free=2*PAGE-code, data=data, dte_pages=dte)


def budgets(root=ROOT):
    manifest = json.loads((root/"kernel/manifest.json").read_bytes())
    limits = ("max_code_bytes", "max_critical_code_bytes", "max_data_bytes")
    if tuple(manifest[k] for k in limits) != (2*PAGE, PAGE, 14*PAGE):
        raise ValueError("Cambio de cuota general sin revisar el plan")
    return {name: check_profile(name, manifest[name],
                                json.loads((root/"Reports"/f"{name}.json").read_bytes()))
            for name in LAYOUT}


def show():
    print("Q35 registrado en bytes. Libre RX = libre critico + libre auxiliar")
    print("Perfil     RX usado  Libre RX  Critico libre  Aux libre  Datos RW  Pag. DTE")
    for name, row in budgets().items():
        print(f"{name:10} {row['code']:8} {row['code_free']:9} {row['critical_free']:14}"
              f" {row['aux_free']:10} {row['data']:9} {row['dte_pages']:9}")
