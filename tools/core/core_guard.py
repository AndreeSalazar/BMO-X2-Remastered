"""Comprobar la proteccion del CORE de usb13 en Q35. Sin acceso al medio."""
import argparse
import json
import re
import struct
import tempfile
import time
from typing import NamedTuple
from copy import deepcopy
from pathlib import Path

from tools.amd.parked_bench import machine, topology
from tools.core import core_lock
from tools.core.qmp import registers
from tools.input import usb12, usb13
from tools.input.input_bench import boot
from tools.platform.platform_contract import H, PAGE, ROOT, LLVM, require, run, sha256

REPORT = ROOT/"Reports/core-guard.json"
CASES = ("usb_b", "reader_dma", "lost_one", "stale_ack")
NX = 1 << 63


# Modelos independientes de las direcciones resueltas por NASM.
class Layout(NamedTuple):
    pages: int
    aux_bytes: int
    bar: int
    critical_bytes: int = 4094

    @property
    def io(self):
        return 16+self.pages

    @property
    def aux(self):
        return 21+self.pages


USB13 = Layout(36,4077,0xc000000000)
USB15 = Layout(1,4032,0xc020000000)


def expected_tables(base, retired, layout=USB13):
    def frame(n, flags):
        return (base+n*PAGE) | flags

    high = {0:frame(0,1), layout.aux:frame(layout.aux,1)}
    for slot, n in ((1,1), (3,3), (5,2), (7,4), (11,11), (14,layout.io)):
        high[slot] = frame(n, NX|3)
    for slot, addr in ((12,0xfed80000), (13,0xfed82000), (15,0xfee00000), (16,0xfed00000)):
        high[slot] = NX | addr | 0x1b
    user, io = {}, {}
    if not retired:
        user = {2:frame(13,NX|7), 3:frame(12,5), 4:frame(14,5), 5:frame(layout.io+1,NX|7)}
        for i in range(3):
            user[6+i] = NX | (layout.bar+i*PAGE) | 0x1f
        io[1] = frame(layout.io+1,0x6000000000000001)
    return {5:{0:frame(9,7), 511:frame(6,3)}, 6:{510:frame(7,3)}, 7:{0:frame(8,3)},
            8:high, 9:{0:frame(10,7)}, 10:{2:frame(11,7)}, 11:user, layout.io:io}


def verify_sample(sample, image, retired, layout=USB13):
    cpus = sample["control"]
    require(sample["ids"] == list(range(12)) and len(cpus) == 12, "identidades APIC")
    base = cpus[0]["CR3"] - 5*PAGE
    require(0 < base <= 2**32-(layout.aux+1)*PAGE and base % PAGE == 0, "base de la imagen")
    for cpu in cpus:
        require(cpu["CR0"] & 0x80010001 == 0x80010001, "CR0 PG/WP/PE")
        require(cpu["CR3"] == base+5*PAGE and cpu["CR4"] & 0x210a0 == 0x20, "raiz o CR4")
        require(cpu["EFER"] & 0xd00 == 0xd00, "EFER sin NXE o modo largo")
    pos = (layout.aux-9)*PAGE
    require(sample["critical"] == sha256(image[PAGE:PAGE+layout.critical_bytes])
            and sample["auxiliary"] == sha256(image[pos:pos+layout.aux_bytes]), "RX en RAM")
    model = expected_tables(base, retired, layout)
    require(set(sample["tables"]) == set(map(str,model)), "tablas incompletas")
    for index, entries in model.items():
        actual = sample["tables"][str(index)]
        require(set(actual) == set(map(str,entries)), f"alias o ausencia en tabla {index}")
        for slot, value in entries.items():
            # Ignorar solo Accessed en niveles altos y A/D de las hojas CPU.
            mask = 0 if index == layout.io else 0x60 if index in (8,11) else 0x20
            require(int(actual[str(slot)],16) & ~mask == value, f"tabla {index} entrada {slot}")
    require(sample["dte_pages"] == layout.pages and sample["dte_sha256"] == sha256(pool(base, layout)), "reserva DTE")


def pool(base, layout=USB13):
    data = bytearray(struct.pack("<4Q",1,0,0,0)*(128*layout.pages))
    struct.pack_into("<QQ",data,40*32,0x6000000000000203+base+layout.io*PAGE,1)
    return data


def snapshot(m, case, prefix="", layout=USB13):
    # Con todas las CPU paradas, conservar solo registros de control y
    # entradas no nulas. Los marcos se leen por direccion fisica con QMP.
    ids = topology(m)
    control = []
    for cpu in ids:
        regs = registers(m, cpu)
        control.append({k: int(re.search(r"\b"+k+r"=([0-9a-fA-F]+)", regs)[1], 16)
                        for k in ("CR0", "CR3", "CR4", "EFER")})
    base = control[0]["CR3"] - 5*PAGE
    require(0 < base <= 2**32-(layout.aux+1)*PAGE and base % PAGE == 0, "base de la imagen")

    def read(index, size=PAGE):
        name = prefix+f"core-{index}.bin"
        path = case/name
        m.command("pmemsave", val=base+index*PAGE, size=size, filename=name)
        data = path.read_bytes()
        require(len(data) == size, "lectura corta de QMP")
        return data

    tables = {}
    for index in (*range(5, 12), layout.io):
        words = struct.unpack("<512Q", read(index))
        tables[str(index)] = {str(i): hex(v) for i,v in enumerate(words) if v}
    dte = read(16, layout.pages*PAGE)
    if layout == USB13:
        usb13.check_pool(dte, base)
    return dict(ids=ids, control=control, tables=tables, dte_pages=layout.pages, dte_sha256=sha256(dte),
                critical=sha256(read(0, layout.critical_bytes)), auxiliary=sha256(read(layout.aux, layout.aux_bytes)))


def active(folder, image, labels):
    def capture(m, case, proc):
        end = time.monotonic()+10
        while time.monotonic() < end:
            m.command("stop")
            regs = registers(m, 0)
            if "HLT=1" in regs and f'RIP={H+labels["device_resume"]:016x}' in regs:
                break
            m.command("cont")
            time.sleep(.01)
        else:
            raise ValueError("BSP fuera de WAIT")
        require(m.memory(H+labels["remote_ready"], "w") == 4095 and
                m.memory(H+labels["remote_done"], "w") == 0, "barrera adelantada")
        require(sha256((case/"esp/entry.elf").read_bytes()) == sha256(image), "ELF en ESP virtual")
        return snapshot(m, case)
    return boot(folder/"active", image, capture, configure_machine=machine)


def execute(folder, image, labels, tests, header, saved):
    samples = {"active": active(folder, image, labels)}
    verify_sample(samples["active"], image, False)
    for key in CASES:
        blob = tests[key]
        require(sha256(blob) == saved[key]["image_sha256"], "control distinto "+key)
        def collect(m, case):
            samples[key] = snapshot(m, case)
        usb12.execute(folder, key, blob, labels, after_stop=collect if key == "reader_dma" else None)
        usb13.audit(folder/key, key, blob, labels, saved[key], header["files"])
    return samples


def negatives(manifest, image, samples):
    rejected = []
    def reject(name, check, *args):
        try:
            check(*args)
        except ValueError:
            rejected.append(name)
            return
        raise ValueError("CORE acepto "+name)

    for name in core_lock.IMAGES:
        altered = deepcopy(manifest)
        pin = (next(m for m in altered["modules"] if m["id"] == "entry")
               if name == "entry" else altered[name])
        pin["image_sha256"] = "0"*64
        reject("manifest_"+name, core_lock.check_manifest, altered)
    for label, pos in (("flags",68), ("entry",PAGE), ("state",2*PAGE),
                       ("driver",3*PAGE), ("reader",45*PAGE), ("aux",48*PAGE)):
        bad = bytearray(image)
        bad[pos] ^= 1
        reject("elf_"+label, core_lock.check_image, "usb13", bad)
    reject("wrong_profile", core_lock.check_image, "usb12", image)
    for key, bit in (("CR0",16), ("CR3",12), ("CR4",17), ("EFER",11)):
        bad = deepcopy(samples["active"])
        bad["control"][11][key] ^= 1 << bit
        reject("ap_"+key, verify_sample, bad, image, False)
    for label, table, slot, bit in (("write_core",8,0,1), ("write_aux",8,57,1),
                                     ("exec_stack",8,3,63), ("user_core",8,0,2),
                                     ("huge_page",7,0,7), ("dma_target",52,1,12)):
        bad = deepcopy(samples["active"])
        pt = bad["tables"][str(table)]
        pt[str(slot)] = hex(int(pt[str(slot)],16) ^ (1 << bit))
        reject(label, verify_sample, bad, image, False)
    for key in ("critical", "auxiliary", "dte_sha256"):
        bad = dict(samples["active"], **{key:"0"*64})
        reject("ram_"+key, verify_sample, bad, image, False)
    for index in ("8", "11", "52"):
        bad = deepcopy(samples["reader_dma"])
        bad["tables"][index]["42"] = bad["tables"]["8"]["0"]
        reject("alias_"+index, verify_sample, bad, image, True)
    return rejected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--review", action="store_true")
    mode.add_argument("--record", action="store_true")
    args = parser.parse_args()
    host = ROOT/"build/host"
    host.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="core-guard-", dir=host))
    print(folder, flush=True)
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    core_lock.check_manifest(manifest)
    header, labels, tests = usb13.build(folder, manifest)
    image = (folder/"first/entry.elf").read_bytes()
    core_lock.check_image("usb13", image)
    saved = json.loads(usb13.REPORT.read_bytes())["cases"]
    original = json.loads((ROOT/"Reports/input.json").read_bytes())["cases"]
    for key in CASES:
        require(usb12.expected(key,tests[key],original) == saved[key], "referencia "+key)
    # La baja cambia solo el lector de Ring 3. Las dos RX son las del ELF base.
    pos = 45*PAGE+16
    require(tests["usb_b"] == image and tests["reader_dma"][:pos] == image[:pos]
            and tests["reader_dma"][pos+8:] == image[pos+8:], "control fuera del lector")
    if args.review:
        previous = json.loads(REPORT.read_bytes())
        samples = previous["samples"]
    else:
        samples = execute(folder, image, labels, tests, header, saved)
    require(set(samples) == {"active","reader_dma"}, "fases de proteccion")
    for key, sample in samples.items():
        verify_sample(sample, image, key == "reader_dma")
    rejected = negatives(manifest, image, samples)
    result = dict(state="qemu", profile="usb13", metal=False, frozen=False,
                  image_sha256=sha256(image), files=header["files"], samples=samples,
                  cases={k:saved[k] for k in CASES}, rejected=rejected,
                  qemu=run(LLVM.parent.parent/"qemu/qemu-system-x86_64.exe","--version").splitlines()[0])
    if args.review:
        require(result == previous, "informe del CORE distinto")
    else:
        target = REPORT if args.record else folder/"report.json"
        target.write_text(json.dumps(result,indent=2)+"\n","ascii",newline="\n")
    print("CORE usb13 Q35", "revision" if args.review else "ejecucion",
          "12 CPU, dos muestras, controles rechazados", len(rejected), "METAL bloqueado")


if __name__ == "__main__":
    main()
