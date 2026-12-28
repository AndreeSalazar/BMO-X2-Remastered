"""Prove QEMU Ring 3 network client cannot read supervisor/absent pages."""
import argparse
import json
import re
import struct
import tempfile
import time
from pathlib import Path

from tools.network import red_guest as b, red_virtio_live as lab
from tools.platform.platform_contract import ROOT, LLVM, PAGE, require, run, sha256

G=lab.G;V=lab.V;H=lab.H
REPORT=ROOT/"Reports/red-privacy-guest.json"

def app(folder):
    folder.mkdir()
    target=ROOT/V/"target/x86_64-unknown-none/release"
    run("cargo","build","--manifest-path",V/"Cargo.toml","--target","x86_64-unknown-none","--release","--locked","--offline")
    archive=folder/"guest.a"
    run("rustc","--edition=2024","--target","x86_64-unknown-none","-Copt-level=z","-Cpanic=abort",
       "-Ccodegen-units=1","-Crelocation-model=static","-Dwarnings","--crate-name","red_privacy",
       "--crate-type","staticlib","--extern",f"bmo_red_virtio={target/'libbmo_red_virtio.rlib'}","-o",archive,G/"privacy_live.rs")
    stub=folder/"entry.o";elf=folder/"guest.elf"
    run("nasm","-f","elf64","-Wall","-Werror","-w-reloc-rel-dword","-o",stub,b.APP+"entry.asm")
    run(LLVM/"ld.lld.exe","-T",b.APP+"app.ld","-z","max-page-size=4096","--build-id=none","--gc-sections","-o",elf,stub,archive)
    raw=elf.read_bytes()
    require(raw[:7]==b"\x7fELF\x02\x01\x01" and struct.unpack_from("<HHIQQ",raw,16)==(2,62,1,b.VIRTUAL[0],64)
        and struct.unpack_from("<HHH",raw,52)==(64,56,3),"ELF")
    segs=[]
    for i,flags in enumerate((5,4,6)):
        kind,f,off,va,pa,files,mem,align=b.PH.unpack_from(raw,64+i*b.PH.size)
        require((kind,f,va,pa,align)==(1,flags,b.VIRTUAL[i],b.VIRTUAL[i],PAGE) and
            off%PAGE==0 and 0<files<=mem and va+b.pages(mem)*PAGE<=b.VIRTUAL[i+1]-PAGE and off+files<=len(raw),"segment")
        segs.append((raw[off:off+files],mem))
    return segs,b.symbols(elf)

def inspect(m,case,proc,l,entries,ul,mode):
    until=time.monotonic()+15
    while time.monotonic()<until:
        regs=m.command("human-monitor-command",**{"command-line":"info registers"})
        if "HLT=1" in regs and "CPL=0" in regs:break
        time.sleep(.02)
    else:raise ValueError("no halt")
    debug=(case/"debug.log").read_text()
    base=int(re.search(r"CR3=([0-9a-fA-F]+)",regs)[1],16)-5*PAGE
    rsp=int(re.search(r"RSP=([0-9a-fA-F]+)",regs)[1],16)
    addr=m.memory(H+l["seen_cr2"]);rip=m.memory(H+l["seen_rip"])
    err=m.memory(rsp);cs=m.memory(rsp+16)
    require(debug=="KGURP" and m.memory(H+l["nic_phase"])==4 and addr==(H if mode==4 else 0x700000)
        and err==(5 if mode==4 else 4) and cs==0x23 and b.VIRTUAL[0]<=rip<b.VIRTUAL[1],"expected CPL3 page fault")
    require(not m.memory(H+l["final_command"])&4 and m.memory(H+l["last_ack"])==288,"DMA revoke")
    def grab(pa,n,name):
        require(0<pa<pa+n<=b.RAM,"range")
        m.command("pmemsave",val=pa,size=n,filename=name)
        data=(case/name).read_bytes();require(len(data)==n,"read");return data
    require(not any(grab(base+l["nic_dte"],2*PAGE,"dte.bin")) and not any(grab(base+l["nic_pt"],PAGE,"iopt.bin")),"DMA residual")
    tbl=grab(base+l["guest_pts"],48*PAGE,"user-tables.bin")
    wanted={}
    for (va,n,flag),tag in zip(entries[:-1],b.PAYLOAD):
        for p in range(n):wanted[va//PAGE+p]=(base+l[tag]+p*PAGE)|flag
    require(all(pte&~0x60==wanted.get(i,0) for i,(pte,) in enumerate(struct.iter_unpack("<Q",tbl))),"CPU maps")
    require(not lab.pcap(case/"ethernet.pcap"),"unexpected frame")
    return dict(fault_address=addr,error=err,cpl3_cs=cs,rip=rip,debug=debug,frames=0,dma_cleared=True,
        user_mmio_retired=True,bytes_read=0,user_files_accessed=False)

def hashes():
    result=lab.source_hashes()
    for p in (G/"privacy_live.rs",Path("tools/network/red_privacy_guest.py")):
        result[p.as_posix()]=sha256((ROOT/p).read_bytes().replace(b"\r\n",b"\n"))
    return result

def review(d):
    require(d["source_hashes"]==hashes() and d["state"]=="qemu" and not d["metal"],"scope/sources")
    for key,addr,err in (("supervisor",H,5),("absent",0x700000,4)):
        r=d["cases"][key]
        require(r["fault_address"]==addr and r["error"]==err and r["cpl3_cs"]==0x23 and
            r["debug"]=="KGURP" and r["bytes_read"]==0 and r["frames"]==0 and r["dma_cleared"],key)
    print("RED privacy: both illegal CPL3 reads faulted; zero frames and retired DMA.")

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--review",action="store_true")
    if p.parse_args().review:return review(json.loads(REPORT.read_bytes()))
    require(not REPORT.exists(),"evidence exists")
    where=Path(tempfile.mkdtemp(prefix="red-privacy-",dir=ROOT/"build/host"))
    segs,ul=app(where/"app");cases={}
    for name,mode in (("supervisor",4),("absent",5)):
        raw,l,entries,code,_=lab.envelope(where/(name+"-image"),segs,mode)
        row=b.boot(where/("red-virtio-live-"+name),raw,lambda m,c,p:inspect(m,c,p,l,entries,ul,mode),configure_machine=lab.machine)
        cases[name]=row;print(name,row,flush=True)
    result=dict(state="qemu",metal=False,network_external=False,ring0_integrated_bytes_added=0,source_hashes=hashes(),cases=cases)
    review(result);REPORT.write_text(json.dumps(result,indent=2)+"\n","ascii")

if __name__=="__main__":main()
