"""Isolated BMO Q35: TCP lab in CPL3 + inventory of unconnected VirtIO NIC.
The memory Ethernet exchange never reaches the NIC; this is not a driver.
"""
import argparse
import json
import tempfile
import struct
from pathlib import Path

from tools.network import red_guest as bench
from tools.platform.platform_contract import ROOT, LLVM, PAGE, require, run, sha256

APP="ring3/network/transport/guest/probe.rs"
TRANSPORT="ring3/network/transport/Cargo.toml"
REPORT=ROOT/"Reports/red-tcp-guest.json"


def compile_app(folder):
    folder.mkdir()
    target=ROOT/"ring3/network/transport/target/x86_64-unknown-none/release"
    run("cargo","build","--manifest-path",TRANSPORT,"--target","x86_64-unknown-none","--lib","--release","--locked","--offline")
    dep=target/"libbmo_red_transport.rlib"
    archive=folder/"guest.a"
    run("rustc","--edition=2024","--target","x86_64-unknown-none","-Copt-level=z","-Cpanic=abort",
        "-Ccodegen-units=1","-Crelocation-model=static","-Dwarnings","--crate-name","red_tcp_guest",
        "--crate-type","staticlib","--extern",f"bmo_red_transport={dep}","-L",f"dependency={target/'deps'}",
        "-o",archive,APP)
    stub=folder/"entry.o"
    run("nasm","-f","elf64","-Wall","-Werror","-w-reloc-rel-dword","-o",stub,bench.APP+"entry.asm")
    app=folder/"guest.elf"
    run(LLVM/"ld.lld.exe","-T",bench.APP+"app.ld","-z","max-page-size=4096","--build-id=none",
        "--gc-sections","-o",app,stub,archive)
    raw=app.read_bytes()
    require(raw[:7]==b"\x7fELF\x02\x01\x01" and struct.unpack_from("<HHIQQ",raw,16)==(2,62,1,bench.VIRTUAL[0],64)
            and struct.unpack_from("<HHH",raw,52)==(64,56,3),"ELF app")
    segs=[]
    for i,flags in enumerate((5,4,6)):
        kind,f,off,va,pa,files,mem,align=bench.PH.unpack_from(raw,64+i*bench.PH.size)
        require((kind,f,va,pa,align)==(1,flags,bench.VIRTUAL[i],bench.VIRTUAL[i],PAGE) and off%PAGE==0 and
                0<files<=mem and va+bench.pages(mem)*PAGE<=bench.VIRTUAL[i+1]-PAGE and off+files<=len(raw),"segmento")
        segs.append((raw[off:off+files],mem))
    l=bench.symbols(app)
    require(l["red_entry"]==bench.VIRTUAL[0] and bench.VIRTUAL[0]<=l["red_done"]<bench.VIRTUAL[0]+len(segs[0][0])
            and bench.VIRTUAL[2]<=l["red_witness"]<=bench.VIRTUAL[2]+len(segs[2][0])-8,"simbolos")
    require(segs[0][0][l["red_done"]-bench.VIRTUAL[0]:l["red_done"]-bench.VIRTUAL[0]+2]==b"\x0f\x0b","UD2")
    require(segs[2][0][l["red_witness"]-bench.VIRTUAL[2]:l["red_witness"]-bench.VIRTUAL[2]+8]==bytes(8),"testigo inicial")
    return segs,l


def machine(args,name,bridge):
    result=bench.machine(args,name,bridge)
    require(result[-2:]==["-nic","none"],"perfil anterior")
    # A hub with exactly one port; no socket backend, user NAT, bridge, TAP
    # or route. The NIC exists but has no connection to host/LAN/Internet.
    result=result[:-2]+["-netdev","hubport,id=red,hubid=0","-device",
                          "virtio-net-pci,disable-legacy=on,netdev=red,id=rednic,addr=06.0,mac=52:54:00:12:34:56"]
    return result


def inventory(m):
    devices=[d for b in m.command("query-pci") for d in b["devices"]]
    matches=[d for d in devices if d.get("qdev_id")=="rednic"]
    require(len(matches)==1,"NIC virtual ausente")
    d=matches[0]
    require(d["bus"]==0 and d["slot"]==6 and d["function"]==0 and d["id"]["vendor"]==0x1af4
            and d["id"]["device"]==0x1041,"identidad VirtIO moderna")
    memory=[dict(bar=r["bar"],size=r["size"],type=r["type"]) for r in d["regions"] if r["type"]=="memory"]
    require(memory and all(r["size"]>0 for r in memory),"BAR MMIO ausente")
    return dict(vendor=d["id"]["vendor"],device=d["id"]["device"],slot=d["slot"],function=d["function"],memory_bars=memory,
                hub_only=True,driver_started=False)


def pack(fragments,arp,tcp,dropped,response):
    return 0xa500000000000000|(int(dropped)<<48)|(fragments<<32)|(arp<<24)|(tcp<<16)|response


def run_case(m,case,l,entries,ul,want):
    row=bench.observe(m,case,l,entries,ul,want)
    row["nic_inventory"]=inventory(m)
    return row


def hashes():
    files=[Path(APP),Path(TRANSPORT),Path("ring3/network/transport/Cargo.lock"),Path("tools/network/red_tcp_guest.py")]
    files.extend(sorted(Path("ring3/network/transport/src").glob("*.rs")))
    files.extend(Path(k) for k in bench.source_hashes())
    return {p.as_posix():sha256((ROOT/p).read_bytes().replace(b"\r\n",b"\n")) for p in files}


def review():
    d=json.loads(REPORT.read_bytes())
    require(d["state"]=="qemu" and d["metal"] is False and d["nic_traffic"] is False and
            d["network_external"] is False and d["source_hashes"]==hashes(),"fuentes o estado")
    require(d["cases"]["red-tcp-run"]==d["cases"]["red-tcp-repeat"],"repeticion")
    for k,w in (("red-tcp-run",pack(6,2,12,False,104)),("red-tcp-repeat",pack(6,2,12,False,104)),
                ("red-tcp-loss",pack(5,2,8,True,104)),("red-tcp-deny",pack(6,2,12,False,0))):
        row=d["cases"][k]
        require(row["witness"]==w and row["debug"]=="KUT" and row["cpl3_cs"]==0x23 and
                row["nic_inventory"]["device"]==0x1041 and row["nic_inventory"]["driver_started"] is False,"testigo "+k)
    print("RED TCP QEMU: 4 casos verificados; NIC inventariada, sin driver ni trafico NIC.")


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--review",action="store_true")
    if p.parse_args().review:return review()
    where=Path(tempfile.mkdtemp(prefix="red-tcp-cpl3-",dir=ROOT/"build/host"))
    print(where,flush=True)
    segs,ul=compile_app(where/"app")
    repeat,rl=compile_app(where/"app-repeat")
    require(segs==repeat and all(ul[k]==rl[k] for k in ("red_entry","red_done","red_witness")),"app no reproducible")
    rows={};images={}
    for name,mode,want in (("red-tcp-run",1,pack(6,2,12,False,104)),("red-tcp-repeat",1,pack(6,2,12,False,104)),
                           ("red-tcp-loss",2,pack(5,2,8,True,104)),("red-tcp-deny",3,pack(6,2,12,False,0))):
        raw,l,entries,code=bench.envelope(where/(name+"-image"),segs,mode)
        images[name]=sha256(raw)
        rows[name]=bench.boot(where/name,raw,lambda m,c,p:run_case(m,c,l,entries,ul,want),configure_machine=machine)
        print(name,rows[name],flush=True)
    require(images["red-tcp-run"]==images["red-tcp-repeat"] and rows["red-tcp-run"]==rows["red-tcp-repeat"],"repeticion")
    result=dict(state="qemu",metal=False,network_external=False,nic_traffic=False,supervisor_rx_bytes=code,
                ring0_integrated_bytes_added=0,guest_page_table_pages=48,stack_bytes=bench.STACK,
                user_segments=[dict(bytes=len(v),memory=n,sha256=sha256(v)) for v,n in segs],
                images=images,cases=rows,source_hashes=hashes(),scope="Ethernet TCP stack in CPL3 memory; real QEMU VirtIO inventory only")
    if REPORT.exists():
        previous=json.loads(REPORT.read_bytes())
        require(all(previous[k]==result[k] for k in ("images","cases","user_segments")),"resultado anterior distinto")
    REPORT.write_text(json.dumps(result,indent=2)+"\n","ascii")
    review()


if __name__=="__main__":
    main()
