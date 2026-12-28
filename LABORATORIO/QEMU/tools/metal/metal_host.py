"""Contrastar el ELF local con ACPI y DSDT de la placa antes de probarlo."""
import json
import struct
import tempfile
from pathlib import Path

from tools.platform.inspect_acpi import collect
from tools.metal.metal_contract import assemble, analyze
from tools.platform.platform_contract import ROOT, PAGE, sha256, require
from tools.amd.ryzen_prt import extract, read_dsdt


def check_local(image, labels):
    inventory = json.loads((ROOT/"Reports/ryzen-host.json").read_bytes())
    fw = inventory["firmware"]
    tables = collect()
    dsdt = read_dsdt()
    require(extract(dsdt)==fw["prt"] and len(dsdt)==27833,"DSDT distinta")
    off = PAGE+labels["zen_tables"]
    for key in ("IVRS","APIC","MCFG"):
        body = tables[key][36:]
        require(sha256(tables[key])==fw["tables"][key] and
                image[off:off+2+len(body)]==struct.pack("<H",len(body))+body, "cuerpo de "+key)
        off += len(body)+2
    require(off==PAGE+labels["panel"],"limite de tablas")
    for index,name in enumerate(("prt_a","prt_b")):
        port,adr,package,alias = struct.unpack_from("<III4s",image,PAGE+labels[name])
        require(dsdt[port+14:port+18]==struct.pack("<I",adr) and dsdt[port+48:port+52]==alias
                and dsdt[package+1:package+5]==alias,"metodo _PRT")
        pos = PAGE+labels["candidates"]+4*index
        require(image[pos:pos+4]==bytes(fw["prt"]["apic"][index]),"candidatos")
    require(tables==collect() and dsdt==read_dsdt(),"firmware inestable")


if __name__=="__main__":
    with tempfile.TemporaryDirectory(dir=ROOT/"build/host") as folder:
        image,labels,deps = assemble(Path(folder)/"build")
        pin,_ = analyze(image,labels,deps)
        require(pin==json.loads((ROOT/"kernel/manifest.json").read_bytes())["metal_probe"],"ELF")
        check_local(image,labels)
        print("GREEN host IVRS MADT MCFG y dos paquetes DSDT. Sin leer MMIO.")
