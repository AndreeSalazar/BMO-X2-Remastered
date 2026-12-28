"""Planes locales de impacto de BMO. Sin marcas automaticas ni decisiones de cierre."""
from collections import Counter
import re

PLANS = {
    "bmo-22-integrated":['kernel/input/pci.inc', 'kernel/memory/domain.inc', 'kernel/entry/requests.inc', 'kernel/input/boot.ld', 'kernel/input/acpi.inc', 'kernel/input/irq.inc', 'kernel/input/lifetime.inc', 'kernel/input/remote.inc', 'tools/input/arena22.py', 'tools/input/arena22_check.inc', 'tools/input/arena22_runtime.py'],
    "bmo-02-cpu":["kernel/input/remote.inc","tools/input/cpu02.py","tools/input/group02.py"],
    "bmo-02-smt":["kernel/input/remote.inc","tools/input/smt02.py","tools/input/usb16.py"],
    "bmo-02-route":["kernel/input/branch15.inc","tools/input/route02.py","tools/metal/metal_status.py"],
    "bmo-02-probe18":["kernel/metal/irq.inc","tools/metal/gsi18.py","tools/metal/gsi_menu.py","tools/amd/metal17.py"],
    "bmo-02-probe17":["kernel/usb_b/observe.inc","tools/amd/route17.py","tools/amd/route_menu.py"],
    "bmo-03-dte":["tools/phase03.py"],
}
STATES = {"pendiente","aplicado","verificado","desactualizado","sin_huella"}


def validate(plan,key):
    if (plan["clave"]!=key or sorted(plan["origenes"])!=sorted(PLANS[key])
            or plan["profundidad"]!=2):
        raise ValueError("Origenes distintos para "+key)
    groups = plan["grupos"]
    if (plan["recortado"] or plan["quedan"] or plan["siguiente"] is not None
            or not groups or len(groups)!=plan["grupos_total"]
            or len({g["grupo"] for g in groups})!=len(groups)
            or sum(g["archivos"] for g in groups)!=plan["archivos_total"]
            or Counter(g["estado"] for g in groups)!=plan["estados"]):
        raise ValueError("Mapa incompleto para "+key)
    for group in groups:
        state = group["estado"]
        if state not in STATES or (state!="sin_huella" and
                not re.fullmatch("[0-9a-f]{64}",group["huella"] or "")):
            raise ValueError("Estado o huella de grupo invalido")
        if state in ("verificado","aplicado") and not (group["evidencia"] or "").strip():
            raise ValueError("Marca sin evidencia")
    return plan


def collect(query,create=False):
    result = {}
    catalog = query("grupos_listar",limite=100)
    keys = {item["clave"] for item in catalog["planes"]}
    if catalog["siguiente"] is not None or len(keys)!=catalog["total"]:
        raise ValueError("Catalogo de planes incompleto")
    for key,paths in PLANS.items():
        if key in keys:
            plan = query("grupos_estado",clave=key,limite=100)
        elif create:
            plan = query("grupos_crear",clave=key,rutas=paths,profundidad=2,limite=100)
        else:
            continue
        result[key] = validate(plan,key)
    return result


def show(plans):
    for key in PLANS:
        if key not in plans:
            print(key,"sin plan local")
            continue
        item = plans[key]
        print(key,item["archivos_total"],"archivos",item["estados"])
        for group in item["grupos"]:
            if group["estado"] in ("desactualizado","sin_huella"):
                print("Revisar",group["grupo"],group["estado"])
        if item["marcas_fuera_del_mapa"]:
            print("Revisar marcas fuera del mapa",item["marcas_fuera_del_mapa"])
