"""Arranque aislado de doce CPU. Nunca promueve el perfil unificado."""
import argparse
import json
import re
import struct
import tempfile
from pathlib import Path

from tools.amd.amd_contract import assemble, analyze, SITES
from tools.input.input_bench import boot
from tools.core.resources import process_seconds, source_lines
from tools.platform.platform_contract import ROOT, H, PAGE, LLVM, run, require, sha256

REPORT = ROOT/"Reports/amd-mp.json"
HOST = "tools/amd/amd_threads.ps1"


def physical():
    from tools.platform.inspect_acpi import collect
    table = collect()["APIC"]
    require(sha256(table)==json.loads((ROOT/"Reports/acpi-host.json").read_bytes())["tables"]["APIC"]["sha256"],
            "MADT fisica distinta")
    ids = []
    pos = 44
    while pos<len(table):
        kind,size = table[pos:pos+2]
        require(2<=size<=len(table)-pos and kind!=9,"MADT fuera del perfil")
        if kind==0:
            require(size==8,"LAPIC")
            if table[pos+4]&1:
                ids.append(table[pos+3])
        pos += size
    def read():
        return json.loads(run("pwsh.exe","-NoProfile","-NonInteractive","-File",HOST))
    rows = read()
    require(rows==read(),"CPUID inestable")
    return dict(state="host",madt_order=ids,rows=rows)


def host_check(host):
    rows = host["rows"]
    require(host["state"]=="host" and len(rows)==12 and sorted(host["madt_order"])==list(range(12))
            and sorted(r["apic"] for r in rows)==list(range(12)),"topologia fisica")
    for index,r in enumerate(rows):
        require(r["index"]==index and r["vendor"]=="6874754169746e65444d4163"
                and r["signature"]==0xa20f12 and r["extended"]==r["apic"]
                and r["ebx"]==0x100+r["apic"]//2 and r["ecx"]==0,"CPUID Ryzen")


def configure(args,name,bridge):
    require(not bridge,"solo CPU")
    cpu = "qemu64,vendor=AuthenticAMD,family=25,model=33,stepping=2,level=13,xlevel=0x8000001e"
    if name=="model":
        cpu = cpu.replace("model=33","model=32")
    if name=="vendor":
        cpu = cpu.replace("AuthenticAMD","GenuineIntel")
    if name=="no_topology":
        cpu = cpu.replace("level=13","level=10")
    args[args.index("qemu64")] = cpu
    args[args.index("-smp")+1] = {"single":"1","no_smt":"12,sockets=1,cores=12,threads=1",
        "two_sockets":"12,sockets=2,cores=3,threads=2"}.get(name,"12,sockets=1,cores=6,threads=2")
    # Limitar la maquina a consola y disco de prueba de OVMF.
    return args[:args.index("amd-iommu,dma-remap=on")-1]


def variants(image,l):
    def patch(key,delta,before,after):
        start = PAGE+l[key]+delta
        require(len(before)==len(after) and image[start:start+len(before)]==before,"control "+key)
        return image[:start]+after+image[start+len(before):]
    return dict(normal=(image,"S"),repeat=(image,"S"),single=(image,"N"),
                two_sockets=(image,"N"),vendor=(image,"C"),model=(image,"C"),no_smt=(image,"C"),
                no_topology=(image,"C"),
                duplicate=(patch("_start.unique",-8,bytes.fromhex("8b4704"),bytes.fromhex("31c090")),"N"),
                missing=(patch("release.send",0,bytes.fromhex("48894710"),bytes.fromhex("0f1f4000")),"T"),
                wrong_sum=(patch("partition.sum",0,b"\x01\xc2",b"\x29\xc2"),"E"))


def inspect(m,c,proc,l,status):
    m.command("stop")
    debug = (c/"debug.log").read_text("ascii")
    require(debug==status,"resultado "+c.name+" "+repr(debug))
    cpus = m.command("query-cpus-fast")
    head = m.memory(H+l["leader"])
    require(head>>32==ord(status) and not head&0xffffffff,"marca BSP")
    row = dict(debug=debug,count=len(cpus),cpu_seconds=process_seconds(proc))
    row["slots"] = []
    for i in range(12):
        base = H+l["slots"]+PAGE*i
        first = m.memory(base)
        if not first&0xffffffff:
            continue
        item = struct.unpack("<6IQ",struct.pack("<4Q",first,*(m.memory(base+n) for n in (8,16,24))))
        require(item[0]==1 and item[6]==base+PAGE,"pila de trabajo")
        row["slots"].append([i,*item[1:6]])
    if status in ("S","E"):
        require(len({t["thread-id"] for t in cpus})==12,"hilos QEMU")
        for cpu in cpus:
            props = cpu["props"]
            i = cpu["cpu-index"]
            require(props["socket-id"]==0 and (props["core-id"],props["thread-id"])==divmod(i,2),
                    "geometria de QMP")
            regs = m.command("human-monitor-command",**{"command-line":"info registers","cpu-index":i})
            def reg(key):
                return int(re.search(key+"=([0-9a-fA-F]+)",regs)[1],16)
            require("CPL=0" in regs and "HLT=1" in regs and reg("RIP")==H+l["park"]+1
                    and reg("RSP")==H+l["slots"]+(i+1)*PAGE and not reg("RFL")&0x600,"CPU "+str(i))
        row["parked"] = 12
    return row


def check(name,row,elf,status):
    require(row["debug"]==status and row["count"]==(1 if name=="single" else 12)
            and row["sha256"]==sha256(elf),"caso "+name)
    active = 12 if status in ("S","E") else int(status=="T")
    expected = []
    for i in range(active):
        total = sum(range(i,49152,12))
        expected.append([i,0xa20f12,i,256+i//2,0xb0000,(-total if status=="E" else total)&0xffffffff])
    require(row["slots"]==expected and row.get("parked",0)==(12 if active==12 else 0),"trabajo "+name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--record",action="store_true")
    mode.add_argument("--review",action="store_true")
    args = parser.parse_args()
    source_lines(ROOT)
    folder = Path(tempfile.mkdtemp(prefix="amd-mp-",dir=ROOT/"build/host"))
    print(folder,flush=True)
    image,l,h = assemble(folder/"first")
    require((image,l,h)==assemble(folder/"again"),"ELF no reproducible")
    pin,sites = analyze(image,l,h)
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    require(pin==manifest["amd_mp"] and sites.encode()==(ROOT/SITES).read_bytes(),"contrato MP")
    require(sha256((ROOT/"build/limine/limine-binary/BOOTX64.EFI").read_bytes())==
            manifest["bootloader"]["efi_sha256"],"cargador")
    cases = variants(image,l)
    require(all(m["negative"] in cases for m in pin["modules"].values()),"control omitido")
    for offset in (68,124,2*PAGE+72,PAGE+l["ap_entry"],PAGE+l["release.send"]+3,PAGE+l["park"]-1):
        change = bytearray(image)
        change[offset] ^= 1
        try:
            other,_ = analyze(bytes(change),l,h)
        except ValueError:
            continue
        require(other!=pin,"mutacion MP")
    head = dict(state="qemu",profile="amd_mp",sha256=pin["sha256"],bytes=pin["bytes"],
                elf_bytes=len(image),data_bytes=pin["data_bytes"],host_tool=sha256((ROOT/HOST).read_bytes()),
                cpu_w=None,cpu_c=None,permissions=[],frozen=False,mutations=6)
    if args.review:
        report = json.loads(REPORT.read_bytes())
        require(all(report[k]==v for k,v in head.items()) and set(report["cases"])==set(cases),"informe")
    else:
        report = dict(**head,host=physical(),nasm=run("nasm","-v"),cases={},
                      qemu=run(LLVM.parent.parent/"qemu/qemu-system-x86_64.exe","--version").splitlines()[0])
    host_check(report["host"])
    require(report["nasm"].startswith("NASM version 3.02 "),"NASM")
    for name,(elf,status) in cases.items():
        if not args.review:
            def sample(m,c,p):
                return inspect(m,c,p,l,status)
            row = boot(folder/name,elf,sample,configure_machine=configure)
            report["cases"][name] = dict(**row,sha256=sha256(elf))
            print(name,row["debug"],len(row["slots"]),flush=True)
        check(name,report["cases"][name],elf,status)
    if not args.review:
        target = REPORT if args.record else folder/"report.json"
        target.write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    print("GREEN QEMU MP",len(cases),"casos, 12 procesadores virtuales. Metal pendiente.")


if __name__=="__main__":
    main()
