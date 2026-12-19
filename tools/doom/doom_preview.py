"""Presenta un cuadro real de Doom en una app BMO QEMU; no ejecuta el motor alli."""
import argparse
import json
import os
import struct
import tempfile
from pathlib import Path

from tools.core.resources import source_lines
from tools.desktop.apps_qemu import exercise
from tools.desktop.live_bench import build
from tools.desktop.refresh import unchanged_kernel
from tools.doom.doom_host import LAB
from tools.input.input_bench import boot, verify_trace
from tools.input.input_contract import analyze, assemble, dependencies
from tools.platform.platform_contract import PAGE, ROOT, require, sha256

SIDE = 24


def samples(data):
    header = b"P6\n640 400\n255\n"
    pixels = data[len(header):]
    require(data.startswith(header) and len(pixels)==640*400*3,"cuadro de referencia incorrecto")
    points = []
    for y in range(SIDE):
        for x in range(SIDE):
            px,py = (2*x+1)*640//(2*SIDE),(2*y+1)*400//(2*SIDE)
            idx = 3*(py*640+px)
            points.append(tuple(pixels[idx:idx+3]))
    return points


def box_axis(box):
    spreads = [max(p[i] for p in box)-min(p[i] for p in box) for i in range(3)]
    axis = max(range(3),key=lambda i:spreads[i])
    return spreads[axis],axis


def encode(points):
    boxes = [points]
    while len(boxes)<16:
        index = max(range(len(boxes)),key=lambda i:box_axis(boxes[i])[0] if len(boxes[i])>1 else -1)
        box = boxes.pop(index)
        split = len(box)//2
        require(split>0,"muestras insuficientes")
        _,axis = box_axis(box)
        ordered = sorted(box,key=lambda p:p[axis])
        boxes.extend((ordered[:split],ordered[split:]))
    palette = [tuple(sum(p[i] for p in box)//len(box) for i in range(3)) for box in boxes]
    ids = [min(range(len(palette)),key=lambda i:sum((a-b)**2 for a,b in zip(p,palette[i]))) for p in points]
    packed = bytes(ids[k]|ids[k+1]<<4 for k in range(0,len(ids),2))
    table = b"".join(bytes((b,g,r,0)) for r,g,b in palette)
    # Oraculo sin decodificar los nibbles: usa los indices calculados antes de empaquetar.
    colors = [palette[ids[(y*SIDE//32)*SIDE+x*SIDE//32]] for y in range(32) for x in range(32)]
    tile = b"".join(struct.pack("<I",r<<16|g<<8|b) for r,g,b in colors)
    crop = b"".join(b"".join(bytes(p)*5 for p in colors[j:j+32])*5 for j in range(0,len(colors),32))
    return table+packed,tile,crop


def fixture(folder,image,normal_labels,preview):
    baseline = json.loads((ROOT/"Reports/apps-baseline.json").read_bytes())
    unchanged_kernel(image,baseline)
    current = os.environ.get("BMO_DOOM_PREVIEW")
    pairs = []
    try:
        os.environ["BMO_DOOM_PREVIEW"] = Path(os.path.relpath(preview,ROOT/"ring3/desktop")).as_posix()
        for name in ("guest-first","guest-repeat"):
            stage = folder/name
            stage.mkdir()
            blob,clients,labels = assemble(stage,apps=True,apps_doom_preview=True)
            pin,_ = analyze(blob,clients,labels,dependencies(stage))
            require(pin["critical_bytes"]==PAGE and pin["bytes"]==8176 and pin["data_bytes"]==57344,
                    "presupuesto de Ring 0 distinto")
            require(labels["reader_limit"]==normal_labels["reader_limit"],"posicion del lector distinta")
            unchanged_kernel(blob,baseline)
            pairs.append((blob,labels))
    finally:
        if current is None:
            os.environ.pop("BMO_DOOM_PREVIEW",None)
        else:
            os.environ["BMO_DOOM_PREVIEW"] = current
    require(pairs[0]==pairs[1],"ELF QEMU distinto al repetir enlace")
    return pairs[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--show",action="store_true",help="abrir QEMU; F4 presenta la muestra")
    args = parser.parse_args()
    source_lines(ROOT)
    source = LAB/"ram-wad-output"
    report = json.loads((source/"report.json").read_bytes())
    frame = (source/"doom-frame.ppm").read_bytes()
    require(report.get("state")=="host" and report.get("wad_source")=="read_only_memory"
            and report.get("frame_sha256")==sha256(frame),"ejecutar primero doom_host --memory-wad")
    folder = Path(tempfile.mkdtemp(prefix="doom-preview-",dir=ROOT/"build/host"))
    print(folder,flush=True)
    data,tile,crop = encode(samples(frame))
    preview = folder/"preview.bin"
    preview.write_bytes(data)
    _,image,normal_labels = build(folder,apps=True)
    blob,l = fixture(folder,image,normal_labels,preview)
    if args.show:
        boot(folder/"live",blob,None,interactive=True)
        return
    def observe(m,case,proc):
        return exercise(m,case,proc,l,"doom_preview",(tile,crop))
    case = folder/"doom_preview"
    row = boot(case,blob,observe)
    verify_trace(case,case.name,row)
    require(row["debug"]=="K" and row["sent"]==row["received"]==row["events"]
            and not row["rejected_dma"] and not row["invalidations"] and row["idle_ticks"]>0,
            "invitado no recupero reposo")
    out = dict(state="qemu",engine="host",motor_in_guest=False,
               source_frame_sha256=sha256(frame),sample_sha256=sha256(data),
               base_image_sha256=sha256(image),preview_image_sha256=sha256(blob),result=row)
    (folder/"report.json").write_text(json.dumps(out,indent=2)+"\n","ascii",newline="\n")
    print("GREEN QEMU: cuadro Doom presentado, conservado y retirado en Ring 3.")
    print("El motor se ejecuto en Windows; el cliente invitado solo presenta su cuadro.")


if __name__=="__main__":
    main()
