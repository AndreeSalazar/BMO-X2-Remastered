"""Read-only VirtIO Q35 PCI inventory; CPL3 shadow queue/feature model, no NIC driver."""
import argparse
import json
import re
import struct
import tempfile
import time
from pathlib import Path

from tools.network import red_guest as bench, red_tcp_guest as tcp
from tools.platform.platform_contract import ROOT, LLVM, PAGE, require, run, sha256

V=Path("ring3/network/virtio")
FIXTURE=ROOT/V/"fixtures/q35.bin"
REPORT=ROOT/"Reports/red-virtio-guest.json"
CASES=(("red-virtio-ok",1,0x13f),("red-virtio-loop",2,0x200),
       ("red-virtio-no-domain",3,0x300),("red-virtio-length",4,0x400),
       ("red-virtio-repeat",1,0x13f))

def snapshot(m):
    d=tcp.inventory(m)
    mtree=m.command("human-monitor-command",**{"command-line":"info mtree"})
    bases=set(re.findall(r"([0-9a-f]+)-[0-9a-f]+[^\n]+pcie-mmcfg-mmio",mtree))
    require(len(bases)==1,"ECAM")
    address=int(next(iter(bases)),16)+(d["slot"]<<15)
    raw=m.command("human-monitor-command",**{"command-line":f"xp /256bx {address:#x}"})
    data=bytes(int(x,16) for x in re.findall(r"\b0x([0-9a-fA-F]{2})\b",raw))
    require(len(data)==256 and data[:4]==bytes.fromhex("f41a4110"),"config PCI")
    d.update(ecam=address,config_sha256=sha256(data),config_hex=data.hex(),
             pci_command=int.from_bytes(data[4:6],"little"),
             added_config_writes=0,driver_started=False)
    return data,d

def capture(where):
    # Rebuild the previously verified TCP guest, not a physical disk.
    segs,ul=tcp.compile_app(where/"tcp-app")
    raw,l,entries,_=bench.envelope(where/"tcp-image",segs,1)
    prev=json.loads((ROOT/"Reports/red-tcp-guest.json").read_bytes())
    require(sha256(raw)==prev["images"]["red-tcp-run"],"imagen TCP no coincide")
    def observe(m,case,proc):
        row=bench.observe(m,case,l,entries,ul,tcp.pack(6,2,12,False,104))
        data,d=snapshot(m)
        return data,d,row
    return bench.boot(where/"red-virtio-capture",raw,observe,configure_machine=tcp.machine)

def compile_app(folder):
    folder.mkdir()
    target=ROOT/V/"target/x86_64-unknown-none/release"
    run("cargo","build","--manifest-path",V/"Cargo.toml","--target","x86_64-unknown-none","--release","--locked","--offline")
    lib=target/"libbmo_red_virtio.rlib"; archive=folder/"guest.a"
    run("rustc","--edition=2024","--target","x86_64-unknown-none","-Copt-level=z","-Cpanic=abort",
        "-Ccodegen-units=1","-Crelocation-model=static","-Dwarnings","--crate-name","red_virtio_guest",
        "--crate-type","staticlib","--extern",f"bmo_red_virtio={lib}","-o",archive,V/"guest/probe.rs")
    stub=folder/"entry.o"; app=folder/"guest.elf"
    run("nasm","-f","elf64","-Wall","-Werror","-w-reloc-rel-dword","-o",stub,bench.APP+"entry.asm")
    run(LLVM/"ld.lld.exe","-T",bench.APP+"app.ld","-z","max-page-size=4096","--build-id=none",
        "--gc-sections","-o",app,stub,archive)
    raw=app.read_bytes()
    require(raw[:7]==b"\x7fELF\x02\x01\x01" and struct.unpack_from("<HHIQQ",raw,16)==(2,62,1,bench.VIRTUAL[0],64)
            and struct.unpack_from("<HHH",raw,52)==(64,56,3),"ELF app")
    segs=[]
    for i,flags in enumerate((5,4,6)):
        kind,f,off,va,pa,files,mem,align=bench.PH.unpack_from(raw,64+i*bench.PH.size)
        require((kind,f,va,pa,align)==(1,flags,bench.VIRTUAL[i],bench.VIRTUAL[i],PAGE) and off%PAGE==0
                and 0<files<=mem and va+bench.pages(mem)*PAGE<=bench.VIRTUAL[i+1]-PAGE and off+files<=len(raw),"segmento")
        segs.append((raw[off:off+files],mem))
    l=bench.symbols(app)
    require(l["red_entry"]==bench.VIRTUAL[0] and bench.VIRTUAL[0]<=l["red_done"]<bench.VIRTUAL[0]+len(segs[0][0])
            and bench.VIRTUAL[2]<=l["red_witness"]<=bench.VIRTUAL[2]+len(segs[2][0])-8,"simbolos")
    require(segs[0][0][l["red_done"]-bench.VIRTUAL[0]:l["red_done"]-bench.VIRTUAL[0]+2]==b"\x0f\x0b","UD2")
    require(segs[2][0][l["red_witness"]-bench.VIRTUAL[2]:l["red_witness"]-bench.VIRTUAL[2]+8]==bytes(8),"testigo inicial")
    return segs,l

def hashes():
    files=[V/"Cargo.toml",V/"Cargo.lock",V/"guest/probe.rs",V/"tests/contract.rs",Path(__file__).relative_to(ROOT)]
    files+=sorted((ROOT/V/"src").glob("*.rs"))
    files=[ROOT/p if not p.is_absolute() else p for p in files]
    return {p.relative_to(ROOT).as_posix():sha256(p.read_bytes().replace(b"\r\n",b"\n")) for p in files}

def review():
    d=json.loads(REPORT.read_bytes())
    require(d["state"]=="qemu" and not d["metal"] and not d["nic_traffic"] and
            not d["dma_granted"] and d["source_hashes"]==hashes(),"estado o fuentes")
    require(d["fixture_sha256"]==sha256(FIXTURE.read_bytes()),"fixture")
    for name,_,w in CASES:
        row=d["cases"][name]
        require(row["witness"]==w and row["cpl3_cs"]==0x23 and row["debug"]=="KUT" and
                row["nic"]["config_sha256"]==d["fixture_sha256"] and not row["nic"]["driver_started"],name)
    require(d["cases"]["red-virtio-ok"]==d["cases"]["red-virtio-repeat"] and
            d["images"]["red-virtio-ok"]==d["images"]["red-virtio-repeat"],"repeticion")
    print("RED VIRTIO: 5 CPL3, config PCI real observada, modelo sin DMA.")

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--review",action="store_true")
    if p.parse_args().review:return review()
    where=Path(tempfile.mkdtemp(prefix="red-virtio-",dir=ROOT/"build/host"))
    data,inventory,previous=capture(where)
    if FIXTURE.exists():require(data==FIXTURE.read_bytes(),"snapshot diferente")
    else:FIXTURE.write_bytes(data)
    segs,ul=compile_app(where/"app")
    repeated,rl=compile_app(where/"app-repeat")
    require(segs==repeated and all(ul[k]==rl[k] for k in ("red_entry","red_done","red_witness")),"reproducibilidad")
    rows={};images={}
    for name,mode,want in CASES:
        raw,l,entries,code=bench.envelope(where/(name+"-image"),segs,mode)
        images[name]=sha256(raw)
        def inspect(m,case,proc):
            row=bench.observe(m,case,l,entries,ul,want)
            snapshot_data,nic=snapshot(m)
            require(snapshot_data==data,"config NIC cambio")
            row["nic"]=nic
            return row
        rows[name]=bench.boot(where/name,raw,inspect,configure_machine=tcp.machine)
        print(name,hex(rows[name]["witness"]),flush=True)
    result=dict(state="qemu",metal=False,nic_traffic=False,dma_granted=False,network_external=False,
        ring0_integrated_bytes_added=0,supervisor_rx_bytes=code,fixture_sha256=sha256(data),
        inventory=inventory,previous_tcp_witness=previous["witness"],cases=rows,images=images,source_hashes=hashes())
    if REPORT.exists(): require(json.loads(REPORT.read_bytes())==result,"recibo anterior diferente")
    REPORT.write_text(json.dumps(result,indent=2)+"\n","ascii")
    review()

if __name__=="__main__":
    main()
