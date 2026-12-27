"""REDZ onion deny-only model on actual QEMU CPL3, no NIC or CORE additions."""
import argparse
import json
import struct
import tempfile
from pathlib import Path

from tools.network import red_guest as b
from tools.platform.platform_contract import ROOT, LLVM, PAGE, require, run, sha256

L=Path("REDZ/layers")
REPORT=ROOT/"Reports/redz-layers-guest.json"
CASES=(("red-onion-positive",1,0x13f),("red-onion-repeat",1,0x13f),
       ("red-onion-denial",2,0x200),("red-onion-private",3,0x300),
       ("red-onion-replay",4,0x400),("red-onion-quota",5,0x600),("red-onion-revoke",6,0x700))

def app(folder):
    folder.mkdir()
    target=ROOT/L/"target/x86_64-unknown-none/release"
    run("cargo","build","--manifest-path",L/"Cargo.toml","--target","x86_64-unknown-none","--release","--locked","--offline")
    found=list((target/"deps").glob("libbmo_redz-*.rlib"));require(len(found)==1,"REDZ dependency")
    archive=folder/"guest.a"
    run("rustc","--edition=2024","--target","x86_64-unknown-none","-Copt-level=z","-Cpanic=abort",
        "-Ccodegen-units=1","-Crelocation-model=static","-Dwarnings","--crate-name","red_onion_guest",
        "--crate-type","staticlib","--extern",f"bmo_redz_layers={target/'libbmo_redz_layers.rlib'}",
        "--extern",f"bmo_redz={found[0]}","-L",f"dependency={target/'deps'}","-o",archive,L/"guest/probe.rs")
    stub=folder/"entry.o";elf=folder/"guest.elf"
    run("nasm","-f","elf64","-Wall","-Werror","-w-reloc-rel-dword","-o",stub,b.APP+"entry.asm")
    run(LLVM/"ld.lld.exe","-T",b.APP+"app.ld","-z","max-page-size=4096","--build-id=none","--gc-sections","-o",elf,stub,archive)
    raw=elf.read_bytes()
    require(raw[:7]==b"\x7fELF\x02\x01\x01" and struct.unpack_from("<HHIQQ",raw,16)==(2,62,1,b.VIRTUAL[0],64)
            and struct.unpack_from("<HHH",raw,52)==(64,56,3),"ELF")
    segs=[]
    for i,flags in enumerate((5,4,6)):
        kind,f,off,va,pa,files,mem,align=b.PH.unpack_from(raw,64+i*b.PH.size)
        require((kind,f,va,pa,align)==(1,flags,b.VIRTUAL[i],b.VIRTUAL[i],PAGE) and off%PAGE==0 and
                0<files<=mem and va+b.pages(mem)*PAGE<=b.VIRTUAL[i+1]-PAGE and off+files<=len(raw),"segment")
        segs.append((raw[off:off+files],mem))
    l=b.symbols(elf)
    require(l["red_entry"]==b.VIRTUAL[0] and b.VIRTUAL[0]<=l["red_done"]<b.VIRTUAL[0]+len(segs[0][0])
            and b.VIRTUAL[2]<=l["red_witness"]<=b.VIRTUAL[2]+len(segs[2][0])-8,"symbols")
    require(segs[0][0][l["red_done"]-b.VIRTUAL[0]:l["red_done"]-b.VIRTUAL[0]+2]==b"\x0f\x0b","UD2")
    return segs,l

def hashes():
    files=[L/"Cargo.toml",L/"Cargo.lock",L/"guest/probe.rs",L/"tests/contracts.rs",Path("tools/network/red_onion_guest.py")]
    files+=sorted(p.relative_to(ROOT) for p in (ROOT/L/"src").glob("*.rs"))
    result=b.source_hashes()
    result.update({p.as_posix():sha256((ROOT/p).read_bytes().replace(b"\r\n",b"\n")) for p in files})
    return result

def review(d):
    require(d["state"]=="qemu" and not d["metal"] and not d["network"] and
        d["source_hashes"]==hashes() and d["ring0_integrated_bytes_added"]==0,"scope/source")
    for name,_,expected in CASES:
        r=d["cases"][name]
        require(r["witness"]==expected and r["cpl3_cs"]==0x23 and r["debug"]=="KUT" and
                r["pte_count"]==sum(r["pages_by_role"]),name)
    require(d["cases"]["red-onion-positive"]==d["cases"]["red-onion-repeat"] and
            d["images"]["red-onion-positive"]==d["images"]["red-onion-repeat"],"repeat")
    print("REDZ onion: 7 CPL3 QEMU boots, all six layers veto independently, no NIC.")

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--review",action="store_true")
    if p.parse_args().review:return review(json.loads(REPORT.read_bytes()))
    require(not REPORT.exists(),"evidence exists")
    where=Path(tempfile.mkdtemp(prefix="red-onion-",dir=ROOT/"build/host"))
    segs,ul=app(where/"app")
    repeat,rl=app(where/"app-repeat")
    require(segs==repeat and all(ul[k]==rl[k] for k in ("red_entry","red_done","red_witness")),"reproducible guest")
    cases={};images={}
    for name,mode,witness in CASES:
        raw,l,entries,code=b.envelope(where/(name+"-image"),segs,mode)
        images[name]=sha256(raw)
        cases[name]=b.boot(where/name,raw,lambda m,c,p:b.observe(m,c,l,entries,ul,witness),configure_machine=b.machine)
        print(name,hex(cases[name]["witness"]),flush=True)
    result=dict(state="qemu",metal=False,network=False,ring0_integrated_bytes_added=0,supervisor_rx_bytes=code,
        user_segments=[dict(bytes=len(data),memory=mem) for data,mem in segs],cases=cases,images=images,source_hashes=hashes())
    review(result);REPORT.write_text(json.dumps(result,indent=2)+"\n","ascii")

if __name__=="__main__":main()
