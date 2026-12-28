"""Numeracion de avances de BMO. Solo lectura, sin ensamblar ni promover."""
import argparse
import hashlib
import json
import re
import subprocess
from functools import lru_cache
from pathlib import Path

if __package__:
    from .plan import STAGES
else:
    from plan import STAGES

ROOT = Path(__file__).resolve().parents[1]
INDEX = "Reports/advances.json"
# El corte 0.1.0 es la referencia inicial. Los otros contadores son independientes.
LANES = {
    "0.1": ("qemu", ("unified",), ("closure","unified")),
    "0.2": ("qemu", ("unified","usb16"), ("phase02","group02","usb16")),
    "0.3": ("host", ("unified","usb16","usb13"), ("phase03","usb16","usb13","pci-host","ryzen-host")),
}
CONTRACTS = ("Doc/ABI.md","Doc/INVOKE.md","ring3/drivers/xhci/contract.json")


def require(ok,message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data.replace(b"\r\n",b"\n")).hexdigest()


def git(root,*args):
    return subprocess.check_output(["git",*args],cwd=root)


def git_blob(root,commit,path):
    # Los recibos anteriores a la migracion conservan sus rutas historicas.
    prefix = git(root,"rev-parse","--show-prefix").decode("utf8").strip()
    if prefix:
        try:
            return subprocess.check_output(["git","show",commit+":"+prefix+path],cwd=root,stderr=subprocess.DEVNULL)
        except subprocess.CalledProcessError:
            pass
    return git(root,"show",commit+":"+path)


def read_file(root,path):
    target = (root/path).resolve()
    require(target.is_relative_to(root.resolve()) and target.is_file(),"Ruta no disponible "+path)
    return target.read_bytes()


def snapshot(lane,read,archived_version=None):
    state,profiles,names = LANES[lane]
    # El primer corte se registro antes de existir el banco por CPU.
    # Solo en la consulta historica de ese corte puede faltar el informe.
    if lane=="0.2" and archived_version!="0.2.1":
        names += ("cpu02",)
    if lane=="0.2" and archived_version not in ("0.2.1","0.2.2"):
        names += ("route02",)
    probe = lane=="0.2" and archived_version not in ("0.2.1","0.2.2","0.2.3")
    if probe:
        names += ("ryzen-route","ryzen-route-menu")
    gsi = probe and archived_version!="0.2.4"
    if gsi:
        names += ("metal-86baba7","gsi18","gsi18-menu")
    if gsi and archived_version!="0.2.5":
        names += ("smt02",)
    if lane=="0.2" and archived_version not in ("0.2.1","0.2.2","0.2.3","0.2.4","0.2.5","0.2.6"):
        names += ("combo02",)
    if lane=="0.2" and archived_version not in ("0.2.1","0.2.2","0.2.3","0.2.4","0.2.5","0.2.6","0.2.7"):
        names += ("group-claim02",)
    if lane=="0.3" and archived_version!="0.3.1":
        names += ("dte-arena03",)
    arena19 = lane=="0.3" and archived_version not in ("0.3.1","0.3.2")
    if arena19:
        names += ("arena19","arena19-menu")
    metal19 = arena19 and archived_version!="0.3.3"
    if metal19:
        names += ("arena19-install","metal-c47a325")
    active20 = lane=="0.2" and archived_version not in ("0.2.1","0.2.2","0.2.3","0.2.4","0.2.5","0.2.6","0.2.7","0.2.8")
    if active20:
        names += ("active20","active20-menu")
    manifest = json.loads(read("kernel/manifest.json"))
    release = json.loads(read("Reports/closure.json"))
    driver = json.loads(read(CONTRACTS[2]))
    candidate = manifest["unified"]["image_sha256"]
    require(release["profile"]=="unified" and release["version"]=="0.1" and
            release["state"]=="qemu" and release["frozen"] is False and
            candidate==release["image_sha256"],"Cambio del candidato de partida")
    hashes = {path:digest(read(path)) for path in CONTRACTS}
    require(all(release["contracts"][path[4:]]==hashes[path] for path in CONTRACTS[:2])
            and driver["version"]==release["driver_contract"]["version"]
            and driver["driver_sha256"]==release["driver_contract"]["driver_sha256"],
            "Cambio de ABI o driver")
    images = {}
    for name in profiles:
        pin = manifest[name]
        sites = read(pin["sites"])
        require(digest(sites)==pin["sites_sha256"] and
                pin["clients"]["driver"]["sha256"]==driver["driver_sha256"],"Contrato de "+name)
        for path,expected in json.loads(sites)["dependencies"].items():
            require(digest(read(path))==expected,"Fuente modificada en "+name+" "+path)
        images[name] = dict(elf=pin["image_sha256"],sites=pin["sites_sha256"],
                            reader=pin["clients"]["reader"]["sha256"])
    diagnostics = ["ryzen_route"] if probe else []
    if gsi:
        diagnostics.append("gsi18")
    if arena19:
        diagnostics.append("arena19")
    if active20:
        diagnostics.append("active20")
    for name in diagnostics:
        pin = manifest[name]
        require(digest(read(pin["sites"]))==pin["sites_sha256"],"Contrato de "+name)
        for path,expected in pin["dependencies"].items():
            require(digest(read(path))==expected,"Fuente modificada en "+name+" "+path)
        images[name] = dict(elf=pin["sha256"],sites=pin["sites_sha256"])
    reports = {}
    for name in names:
        data = read("Reports/"+name+".json")
        row = json.loads(data)
        if name=="metal-86baba7":
            require(row["state"]=="metal" and row["profile"]=="ryzen_route"
                    and row["files_checked_after_boot"]["EFI/BMO-X2/route17.elf"]==images["ryzen_route"]["elf"]
                    and row["photo"]=="metal-86baba7.png" and row["permissions"]==[]
                    and row["delivery_verified"] is False and row["frozen"] is False
                    and hashlib.sha256(read("Reports/"+row["photo"])).hexdigest()==row["photo_sha256"],
                    "Evidencia de sonda 17")
        if name in ("gsi18","gsi18-menu"):
            key = "entry.elf" if name=="gsi18" else "EFI/BMO-X2/gsi18.elf"
            require(row["files"][key]==images["gsi18"]["elf"] and row["state"]=="qemu"
                    and row["physical_boot_verified"] is False and row["delivery_verified"] is False
                    and row["permissions"]==[],"Identidad o alcance de sonda 18")
        if name in ("ryzen-route","ryzen-route-menu"):
            key = "entry.elf" if name=="ryzen-route" else "EFI/BMO-X2/route17.elf"
            require(row["files"][key]==images["ryzen_route"]["elf"] and row["state"]=="qemu"
                    and row["physical_boot_verified"] is False and row["permissions"]==[],
                    "Identidad o alcance de sonda 17")
        if name in ("phase02","phase03"):
            require(row["candidate"]==candidate and row["version"]==release["version"]
                    and row["target"]==lane and row["state"]=="host" and row["permissions"]==[]
                    and tuple(row["blockers"])==STAGES[lane] and set(row["blockers"])<=set(release["blockers"]),
                    "Informe de otra etapa "+name)
        if name=="phase03":
            require(row["programmed"] is False and row["drain_verified"] is False,"Cambio de alcance fisico")
        if name in ("usb16","group02","cpu02","route02","smt02","combo02"):
            require(row["files"]["entry.elf"]==images["usb16"]["elf"] and row["profile"]=="usb16"
                    and row["state"]=="qemu" and row["permissions_metal"]==[],"Otro ELF en "+name)
            if name!="usb16":
                require(row["target"]==lane,"Etapa distinta en "+name)
            if name in ("route02","smt02","combo02"):
                require(row["exclusive"] is False and row["confirmed_intx_metal"] is None,
                        "La ruta Q35 no acredita propiedad ni entrega en placa")
            if name=="smt02":
                require(row["reader_sha256"]==images["usb16"]["reader"] and
                        row["pairs"]==[[n,n+1] for n in range(0,12,2)],"Lector o parejas SMT distintos")
        if name in ("combo02","dte-arena03"):
            expected_tools=("tools/input/combo02.py","tools/input/usb16.py","tools/input/smt02.py") if name=="combo02" else (
                "tools/platform/dte_arena03.py","tools/platform/dte_plan.py","tools/phase03.py")
            require(set(row["tools"])==set(expected_tools) and all(digest(read(path))==h for path,h in row["tools"].items()),
                    "Fuente de auditoria modificada "+name)
        if name=="combo02":
            require(row["reader_sha256"]==images["usb16"]["reader"] and len(row["cases"])==4
                    and all(x["debug"]=="K!" and x["permissions"]==[] for x in row["summary"].values())
                    and len(row["rejected"])==32,"Alcance combinado")
        if name=="dte-arena03":
            require(row["target"]==lane and row["state"]=="host" and row["candidate"]==candidate
                    and tuple(row["blockers"])==STAGES[lane] and row["permissions"]==[]
                    and row["programmed"] is False and row["drain_verified"] is False
                    and row["physical_reservation"] is False and row["full_table_bytes"]==2097152
                    and row["ring0_code_added"]==row["ring0_data_added"]==0,"Arena no fisica")
        if name=="active20":
            require(row["state"]=="qemu" and row["profile"]=="active20" and row["core"]==candidate
                    and row["pin"]==manifest["active20"] and row["pin"]["sha256"]==images["active20"]["elf"]
                    and row["permissions"]==[] and row["physical_boot_verified"] is False
                    and row["usb_driver_active"] is False and row["isolated"] is False
                    and row["exclusive"] is False and row["programmed"] is False
                    and len(row["cases"])==9 and row["cases"]["normal"]["rust_cpu"]==[1,2]
                    and row["cases"]["normal"]["retirement"]["reloaded"]==list(range(12))
                    and all(r["pci_writes_after_entry"]==0 for r in row["cases"].values()),
                    "Sonda20 fuera de alcance")
        if name=="active20-menu":
            require(row["state"]=="qemu" and row["core"]==candidate and row["permissions"]==[]
                    and row["physical_boot_verified"] is False
                    and row["files"]["EFI/BMO-X2/active20.elf"]==images["active20"]["elf"]
                    and row["menu"]["keys"]==["down"]*11+["ret"]
                    and row["menu"]["board"]["debug"]=="8","Menu20 fuera de alcance")
        if name=="group-claim02":
            require(row["state"]=="qemu" and row["target"]=="0.2" and row["profile"]=="usb16"
                    and row["files"]["entry.elf"]==images["usb16"]["elf"]
                    and row["reader_sha256"]==images["usb16"]["reader"]
                    and row["permissions_metal"]==[] and row["exclusive"] is False
                    and row["ring0_added_bytes"]==0 and set(row["cases"])=={"retire","core_4"}
                    and all(v["result"]["status"]=="denied" and v["result"]["hardware_authority"] is False
                            and v["permissions"]==[] for v in row["results"].values())
                    and row["physical"]["result"]["protected"]==4
                    and row["physical"]["result"]["no_flr"]==24
                    and row["physical"]["result"]["physical_authority"] is False
                    and row["physical"]["permissions"]==[] and row["physical"]["exclusive"] is False
                    and all(digest(read(path))==h for path,h in row["sources"].items()),
                    "Reserva de grupo fuera de alcance")
        if name=="arena19":
            require(row["state"]=="qemu" and row["core"]==candidate and row["pin"]==manifest["arena19"]
                    and row["pin"]["sha256"]==images["arena19"]["elf"] and row["permissions"]==[]
                    and row["programmed"] is False and row["drain_verified"] is False
                    and row["physical_boot_verified"] is False
                    and row["pin"]["external_module_bytes"]==2097152
                    and row["pin"]["external_module_is_elf"] is False
                    and len(row["cases"])==9
                    and row["cases"]["normal"]["fields"]["arena_pages"]==512
                    and row["cases"]["normal"]["fields"]["arena_entries"]==65536
                    and all(x["fields"]["grants"]==0 for x in row["cases"].values())
                    and all(digest(read(path))==h for path,h in row["tools"].items()),"Arena19 fuera de alcance")
        if name=="arena19-menu":
            require(row["state"]=="qemu" and row["core"]==candidate and row["permissions"]==[]
                    and row["physical_boot_verified"] is False
                    and row["files"]["EFI/BMO-X2/arena19.elf"]==images["arena19"]["elf"]
                    and row["menu"]["fields"]["grants"]==0
                    and row["menu"]["fields"]["arena_entries"]==65536,"Menu19 fuera de alcance")
        if name=="arena19-install":
            require(row["state"]=="installed_not_booted" and row["physical_boot_verified"] is False
                    and row["permissions"]==[] and row["programmed"] is False
                    and row["files"]["EFI/BMO-X2/arena19.elf"]==images["arena19"]["elf"],"Instalacion 19")
        if name=="metal-c47a325":
            install=json.loads(read("Reports/arena19-install.json"))
            require(row["state"]=="metal" and row["profile"]=="arena19" and row["core"]==candidate
                    and row["files_checked_after_boot"]==install["files"]
                    and row["files_checked_after_boot"]["EFI/BMO-X2/arena19.elf"]==images["arena19"]["elf"]
                    and row["photo"]=="metal-c47a325.jpg" and row["permissions"]==[]
                    and row["reserved_bytes"]==2097152 and row["programmed"] is False
                    and row["drain_verified"] is False and row["integrated"] is False and row["frozen"] is False
                    and row["isolated"] is False and row["observed"]["fase_perfil"]==["00000009","00000001"]
                    and row["observed"]["base_lo_hi"]==["B18BD000","00000000"]
                    and row["observed"]["pag_maptipo"]==["00000200","00000006"]
                    and row["observed"]["dte_grants"]==["00010000","00000000"]
                    and hashlib.sha256(read("Reports/"+row["photo"])).hexdigest()==row["photo_sha256"],
                    "Metal19 fuera de alcance")
        if name=="usb13":
            require(row["image_sha256"]==images[name]["elf"] and row["state"]=="qemu"
                    and row["permissions_metal"]==[],"Otra reserva")
        reports[name] = digest(data)
    return dict(state=state,images=images,driver_abi=driver["version"],contracts=hashes,reports=reports)


def validate(index):
    require(type(index["schema"]) is int and index["schema"]==1
            and index["project"]=="BMO-X2_R","Indice de otro proyecto")
    latest = {}
    for number,entry in enumerate(index["history"],1):
        lane = entry["lane"]
        require(lane in LANES and type(entry["advance"]) is int and entry["advance"]==number
                and re.fullmatch("[a-f0-9]{40}",entry["commit"]),"Avance o commit invalido")
        prior = latest.get(lane)
        ordinal = int(prior["version"].split(".")[-1])+1 if prior else int(lane!="0.1")
        require(entry["version"]==f"{lane}.{ordinal}" and entry["data"]["state"]==LANES[lane][0],
                "Numero o alcance incorrecto "+lane)
        require(not prior or prior["data"]!=entry["data"],"Avance sin cambio "+lane)
        latest[lane] = entry
    require(set(latest)==set(LANES) and index["history"][0]["version"]=="0.1.0","Faltan referencias")
    return latest


def check(root=ROOT,lane=None,history=False):
    index = json.loads(read_file(root,INDEX))
    latest = validate(index)
    selected = [lane] if lane else list(LANES)
    if history:
        @lru_cache(maxsize=None)
        def archived(commit,path):
            return git_blob(root,commit,path)
        for entry in index["history"]:
            if entry["lane"] in selected:
                data = snapshot(entry["lane"],lambda path:archived(entry["commit"],path),entry["version"])
                require(data==entry["data"],
                        "Revision historica distinta "+entry["version"])
    result = {}
    cache = {}
    def read(path):
        if path not in cache:
            cache[path] = read_file(root,path)
        return cache[path]
    for key in selected:
        entry = latest[key]
        require(snapshot(key,read)==entry["data"],"Revisar avance "+entry["version"])
        result[key] = {k:entry[k] for k in ("advance","version","commit")}
        result[key]["state"] = entry["data"]["state"]
    return result


def draft(lane,root=ROOT):
    # El commit ya debe contener las referencias. Nunca escribir el indice aqui.
    index = json.loads(read_file(root,INDEX))
    last = validate(index)[lane]
    commit = git(root,"rev-parse","HEAD").decode("ascii").strip()
    data = snapshot(lane,lambda path:read_file(root,path))
    require(data!=last["data"],"No hay evidencia nueva en "+lane)
    require(data==snapshot(lane,lambda p:git_blob(root,commit,p)),"Evidencia sin commit")
    ordinal = int(last["version"].split(".")[-1])+1
    return dict(advance=len(index["history"])+1,lane=lane,version=f"{lane}.{ordinal}",commit=commit,data=data)


def show(records):
    for entry in records.values():
        print(f'BMO #{entry["advance"]:03d}',entry["version"],entry["state"],entry["commit"][:10])


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--stage",choices=LANES)
    mode.add_argument("--draft",choices=LANES)
    parser.add_argument("--history",action="store_true")
    args = parser.parse_args()
    try:
        if args.draft:
            if args.history:
                parser.error("--history no se combina con --draft")
            print(json.dumps(draft(args.draft),indent=2))
        else:
            show(check(lane=args.stage,history=args.history))
    except (ValueError,KeyError,TypeError,OSError,subprocess.CalledProcessError) as exc:
        parser.exit(1,f"Revisar registro de avances. {exc}\n")
