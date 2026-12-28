"""Comparar la salida completa con el perfil anterior y probar el doble buffer Rust."""
import json
import struct
from tools.platform.platform_contract import ROOT, PAGE, run, require, sha256


def swap_test(folder):
    flags = ["--edition=2024","-Dwarnings","-Coverflow-checks=yes","-Copt-level=s"]
    lib = ["rustc",*flags,"--crate-type=rlib","ring3/desktop/surface/swap.rs"]
    run(*lib,"--target=x86_64-unknown-none","-o",folder/"target.rlib")
    run(*lib,"-o",folder/"libswap.rlib")
    run("rustc",*flags,"--test","tools/desktop/swap_test.rs","--extern","swap="+str(folder/"libswap.rlib"),
        "-o",folder/"swap-test.exe")
    run(folder/"swap-test.exe")
    return dict(state="host",buffers_bytes=2*800*600*4,guest_bytes=0,
                sources={p:sha256((ROOT/p).read_bytes().replace(b"\r\n",b"\n"))
                         for p in ("ring3/desktop/surface/swap.rs","ring3/desktop/surface/damage.rs","tools/desktop/swap_test.rs")})


def unchanged_kernel(image,baseline):
    # Reponer solo el inmediato CMP RAX, reader_end y cotejar ambas RX.
    code = bytearray(image[PAGE:2*PAGE])
    offset = 3440
    limit, = struct.unpack_from("<I",image,13*PAGE+3072)
    require(code[offset-2:offset]==bytes.fromhex("483d") and
            struct.unpack_from("<I",code,offset)[0]==limit,"limite del lector")
    struct.pack_into("<I",code,offset,baseline["reader_end"])
    require(sha256(code+image[32*PAGE:32*PAGE+4080])==baseline["kernel_rx_sha256"],
            "deriva del codigo supervisor")


def compare(row,image):
    baseline = json.loads((ROOT/"Reports/apps-baseline.json").read_bytes())
    unchanged_kernel(image,baseline)
    reference = baseline["frames"]
    frames = row["frames_rgb"]
    require(len(reference)==66 and len(frames)==row["presentations"]==62,"cuadros completos")
    # Los cuatro clics sobre una barra de la misma altura conservan el cuadro.
    actual = {event:(lines,digest) for event,lines,digest in frames}
    require(list(actual)==[e for e,_,_ in reference if e not in (15,33,51,69)],"ritmo")
    require(row["skipped_rgb"]==[[e,h] for e,_,h in reference if e not in actual],"RGB sin cambios")
    last = None
    for event,_,digest in reference:
        if event in actual:
            lines,last = actual[event]
            require(0<lines<=600,"filas por entrega")
        require(digest==last,f"cuadro RGB distinto en evento {event}")
    before = sum(f[1] for f in reference)
    after = sum(f[1] for f in frames)
    require(before==34344 and after==16560 and [actual[n][0] for n in (3,4,6,8,10,81,84)]==
            [600,220,20,16,515,222,546],"presupuesto de filas")
    return dict(reference=baseline["commit"],states=len(reference),skipped=len(reference)-len(frames),
                before_rows=before,after_rows=after,before_bytes=before*3200,after_bytes=after*3200)
