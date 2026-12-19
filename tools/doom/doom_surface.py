"""QEMU: entregar A, conservar A al rechazar B y entregar C (captura host de Doom)."""
import argparse
import hashlib
import json
import struct
import tempfile
from pathlib import Path

from tools.desktop.display_bench import observe
from tools.desktop.display_contract import assemble, analyze
from tools.doom.doom_color import reference
from tools.doom.doom_iwad import RAM, asset_machine, image, live_map, rust_client
from tools.input.input_bench import boot
from tools.doom.native_c import compile_guest
from tools.platform.platform_contract import ROOT, require, run

SOURCE = "ring3/desktop/surface/surface_abc.rs"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--c-callback",action="store_true",help="llamar DG_DrawFrame en C antes del proveedor Rust")
    args = p.parse_args()
    stage = Path(tempfile.mkdtemp(prefix="surface-abc-",dir=ROOT/"build/host")).relative_to(ROOT)
    print(stage,flush=True)
    # El mismo codigo que corre en CPL3 tambien prueba reusar el origen en host.
    run("rustc","--edition=2024","-Dwarnings","--test","ring3/desktop/surface/present_contract.rs",
        "-o",stage/"surface-test.exe")
    run(stage/"surface-test.exe")
    base,base_l,deps,raw = assemble(stage/"base")
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    pin,sites = analyze(base,base_l,deps,raw)
    require(pin==manifest["desktop_display"] and (ROOT/pin["sites"]).read_bytes()==sites.encode(),
            "el supervisor normal cambio")
    c,rgb_c,source = reference()
    a = bytes.fromhex("ac562000")* (640*400)
    rgb_a = bytes.fromhex("2056ac")*(800*600)
    wanted = [rgb_a,rgb_a,rgb_c]
    require(rgb_a!=rgb_c,"oraculos indistinguibles")
    link = stage/"link"
    link.mkdir()
    cfg,objects,exports = (),(),()
    if args.c_callback:
        cfg = ("--cfg","surface_c")
        objects = (compile_guest(link,"tools/doom/doom_port.c","-DBMO_DG_FIXTURE",
            "-DBMO_DG_BUFFER_ADDR=0x5f4c00","-DBMO_DG_STATE_ADDR=0x5f4c10",
            "-ffunction-sections","-fno-jump-tables"),)
        exports = ("DG_DrawFrame","bmo_doom_present","bmo_doom_dropped_frames")
    client,_ = rust_client(link,len(a)+len(c)+4,source=SOURCE,cfg=cfg,extra_objects=objects,exports=exports)
    results = {}
    for i,name in enumerate(("a","b_rejected","c")):
        seed = struct.pack("<I",i)+a+c
        blob,labels,layout = image(link,seed,base,base_l)
        w = hashlib.sha256(wanted[i]).hexdigest()
        def check(m,where,process):
            if i==0:
                live_map(m,where,labels,layout)
            row = observe(m,where,process,blob,labels,"S",ram=RAM)
            require(row["rgb_sha256"]==w and row["turns"]==1014 and row["cleared"],"RGB o retiro")
            return row
        row = boot((stage/name).resolve(),blob,check,configure_machine=asset_machine)
        results[name] = row
        print(name,row["rgb_sha256"],flush=True)
    data = dict(state="qemu",scanout_atomic=False,engine_in_guest=False,c_callback=args.c_callback,
                source_doom_host=source,normal_sha256=pin["sha256"],
                client_sha256=hashlib.sha256(client).hexdigest(),results=results)
    (stage/"report.json").write_text(json.dumps(data,indent=2)+"\n","ascii",newline="\n")
    print("GREEN QEMU: A y B rechazado son identicos; C completo; una captura final por arranque.")


if __name__=="__main__":
    main()
