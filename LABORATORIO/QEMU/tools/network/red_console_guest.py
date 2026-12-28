"""BMO text field -> REDZ exact-site command protocol in QEMU CPL3."""
import argparse
import json
import struct
import tempfile
from pathlib import Path

from tools.network import red_guest as b, red_routes_live as routes
from tools.platform.platform_contract import ROOT,LLVM,PAGE,require,run,sha256
C=Path("REDZ/console")
REPORT=ROOT/"Reports/redz-console-guest.json"
CASES=(("red-console-view",1,0x13f),("red-console-repeat",1,0x13f),("red-console-fake",2,0x200),
       ("red-console-local",3,0x300),("red-console-tls",4,0x500),("red-console-false-cert",5,0x400))

def app(folder):
    folder.mkdir()
    target=ROOT/C/"target/x86_64-unknown-none/release"
    run("cargo","build","--manifest-path",C/"Cargo.toml","--target","x86_64-unknown-none","--release","--lib","--locked","--offline")
    ext=[]
    for name in ("bmo_redz","bmo_redz_layers","bmo_redz_routes"):
        lib=list((target/"deps").glob("lib"+name+"-*.rlib"));require(len(lib)==1,"unique dependency "+name)
        ext.extend(("--extern",f"{name}={lib[0]}"))
    archive=folder/"guest.a"
    run("rustc","--edition=2024","--target","x86_64-unknown-none","-Copt-level=z","-Cpanic=abort",
        "-Ccodegen-units=1","-Crelocation-model=static","-Dwarnings","--crate-name","red_console_guest",
        "--crate-type","staticlib","--extern",f"bmo_redz_console={target/'libbmo_redz_console.rlib'}",
        *ext,"-L",f"dependency={target/'deps'}","-o",archive,C/"guest/probe.rs")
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
    out=b.source_hashes()
    out.update(routes.hashes())
    files=[C/"Cargo.toml",C/"Cargo.lock",C/"src/lib.rs",C/"src/commands.rs",C/"src/main.rs",C/"tests/contracts.rs",C/"guest/probe.rs",
        Path("ring3/input/text/src/field.rs"),Path("ring3/input/text/src/keyboard.rs"),Path("tools/network/red_console_guest.py")]
    out.update({p.as_posix():sha256((ROOT/p).read_bytes().replace(b"\r\n",b"\n")) for p in files})
    return out

def review(d):
    require(d["state"]=="qemu" and not d["metal"] and not d["network"] and
        d["source_hashes"]==hashes() and d["ring0_integrated_bytes_added"]==0,"scope")
    for name,_,w in CASES:
        row=d["cases"][name]
        require(row["witness"]==w and row["cpl3_cs"]==0x23 and row["debug"]=="KUT",name)
    require(d["cases"]["red-console-view"]==d["cases"]["red-console-repeat"] and
        d["images"]["red-console-view"]==d["images"]["red-console-repeat"],"repeat")
    print("REDZ exact-site console: 6 QEMU CPL3, typed field, fake site/TLS and direct relay denied.")

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--review",action="store_true")
    if p.parse_args().review:return review(json.loads(REPORT.read_bytes()))
    require(not REPORT.exists(),"evidence exists")
    where=Path(tempfile.mkdtemp(prefix="red-console-",dir=ROOT/"build/host"))
    segs,ul=app(where/"app");repeat,rl=app(where/"app-repeat")
    require(segs==repeat and all(ul[k]==rl[k] for k in ("red_entry","red_done","red_witness")),"reproducible")
    cases={};images={}
    for name,mode,w in CASES:
        raw,l,entries,code=b.envelope(where/(name+"-image"),segs,mode)
        images[name]=sha256(raw)
        cases[name]=b.boot(where/name,raw,lambda m,c,p:b.observe(m,c,l,entries,ul,w),configure_machine=b.machine)
        print(name,hex(cases[name]["witness"]),flush=True)
    d=dict(state="qemu",metal=False,network=False,ring0_integrated_bytes_added=0,supervisor_rx_bytes=code,
        cases=cases,images=images,source_hashes=hashes())
    review(d);REPORT.write_text(json.dumps(d,indent=2)+"\n","ascii")

if __name__=="__main__":main()
