"""Validar el compositor sin pantalla fisica. La escritura se limita al banco."""
import argparse
import json
import struct
import subprocess
import tempfile
import zlib
from pathlib import Path

from tools.platform.platform_contract import ROOT, LLVM, require, run, sha256

SIZE = 800*600*3
REPORT = ROOT/"Reports/desktop-host.json"


def png(rgb):
    def chunk(tag,data):
        return struct.pack(">I",len(data))+tag+data+struct.pack(">I",zlib.crc32(tag+data))
    head = struct.pack(">IIBBBBB",800,600,8,2,0,0,0)
    lines = b"".join(b"\0"+rgb[i:i+2400] for i in range(0,SIZE,2400))
    return (b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",head)+chunk(b"IDAT",zlib.compress(lines,9))+
            chunk(b"IEND",b""))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record",action="store_true")
    args = parser.parse_args()
    out = Path(tempfile.mkdtemp(dir=ROOT/"build/host",prefix="desktop-"))
    flags = ["--edition=2024","-Dwarnings","-Copt-level=s","-Coverflow-checks=yes"]
    lib = ["rustc",*flags,"--crate-type=rlib","--crate-name","desktop","ring3/desktop/lib.rs"]
    run(*lib,"--target=x86_64-unknown-none","--emit=obj","-o",out/"desktop.o")
    sizes = run(LLVM/"llvm-size.exe",out/"desktop.o").splitlines()[-1].split()
    run(*lib,"-o",out/"libdesktop.rlib")
    run("rustc",*flags,"--extern","desktop="+str(out/"libdesktop.rlib"),
        "tools/desktop/preview.rs","-o",out/"preview.exe")
    raw = subprocess.check_output([out/"preview.exe"],cwd=out)
    frames = [raw[i:i+SIZE] for i in range(0,len(raw),SIZE)]
    require(len(raw)==5*SIZE and frames[0]==frames[4] and len(set(frames))==4,"desplazamiento")
    info = dict(state="host",rust=run("rustc","-V"),dimensions=[800,600],format="XRGB8888",
                visible_bytes=800*600*4,pending_bytes=800*600*4,discarded=5,published=5,
                block_bytes=4096,blocks_per_frame=475,block_pixels_checked=5*800*600,
                tile_words_checked=256*2*5,fixture_stride_pixels=807,object_text_data_bss=list(map(int,sizes[:3])),
                rgb_sha256=[sha256(frame) for frame in frames],permissions=[],cpu_w=None,cpu_c=None)
    for page,i in enumerate((0,2,3)):
        path = ROOT/"Reports"/f"desktop-{page}.png"
        data = png(frames[i])
        if args.record:
            path.write_bytes(data)
        require(path.read_bytes()==data,path.name)
    if args.record:
        REPORT.write_bytes((json.dumps(info,indent=2)+"\n").encode())
    require(json.loads(REPORT.read_bytes())==info,"informe de escritorio")
    print("GREEN host Rust, 5 cuadros, 3 espacios, sin acceso fisico")


if __name__=="__main__":
    main()
