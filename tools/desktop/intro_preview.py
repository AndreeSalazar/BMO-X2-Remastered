"""Reproducir el mismo Rust sin E/S del invitado y generar un APNG de referencia."""
import struct
import subprocess
import zlib

from tools.platform.platform_contract import ROOT, run, require, sha256

ANIMATION = ROOT/"Reports/desktop-intro.png"
SIZE = 800*600*3


def chunk(tag,data):
    return struct.pack(">I",len(data))+tag+data+struct.pack(">I",zlib.crc32(tag+data))


def preview(folder,save):
    flags = ["rustc","--edition=2024","-Dwarnings","-Copt-level=s","-Coverflow-checks=yes"]
    lib = folder/"libdesktop.rlib"
    run(*flags,"--crate-name","desktop","--crate-type=rlib","--cfg","intro",
        "ring3/desktop/lib.rs","-o",lib)
    run(*flags,"--extern","desktop="+str(lib),"tools/desktop/intro_preview.rs","-o",folder/"preview.exe")
    # La pausa final solo pertenece al APNG del anfitrion.
    png = bytearray(b"\x89PNG\r\n\x1a\n")
    png += chunk(b"IHDR",struct.pack(">2I5B",800,600,8,2,0,0,0))
    png += chunk(b"acTL",struct.pack(">II",64,0))
    result = []
    with subprocess.Popen([folder/"preview.exe"],cwd=ROOT,stdout=subprocess.PIPE) as p:
        for i in range(64):
            rgb = p.stdout.read(SIZE)
            require(len(rgb)==SIZE,"secuencia incompleta")
            result.append(sha256(rgb))
            if save:
                delay = 50 if i<63 else 1800
                png += chunk(b"fcTL",struct.pack(">5I2H2B",max(i*2-1,0),800,600,0,0,delay,1000,0,0))
                lines = b"".join(b"\0"+rgb[j:j+2400] for j in range(0,SIZE,2400))
                data = zlib.compress(lines,6)
                png += chunk(b"IDAT",data) if i==0 else chunk(b"fdAT",struct.pack(">I",i*2)+data)
        require(not p.stdout.read() and p.wait()==0 and len(set(result))==64,"cuadros")
    if save:
        png += chunk(b"IEND",b"")
        (folder/"preview.bin").write_bytes(png)
    return result
