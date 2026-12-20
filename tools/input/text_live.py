"""Campo visible de escritura CPL3, solo Q35."""
import argparse
import ast
import json
import re
import struct
import tempfile
import time
from pathlib import Path

from tools.desktop.live_bench import build
from tools.input.input_bench import boot
from tools.input.input_contract import analyze, assemble, dependencies
from tools.input.typing_bench import EXPECTED, KEYS
from tools.platform.platform_contract import H, PAGE, ROOT, require, sha256


def make(folder):
    original=folder/"base"
    original.mkdir()
    _, base, old = build(original)
    witnesses=[]
    for name in ("first","repeat"):
        stage=folder/name
        stage.mkdir()
        image, clients, labels=assemble(stage,live=True,live_text=True)
        pin, sites=analyze(image,clients,labels,dependencies(stage),live_text=True)
        require(len(clients["reader"])<=PAGE and labels["reader_limit"]==old["reader_limit"],
                "lector fuera de contrato")
        # La unica diferencia de codigo privilegiado es el limite RX del lector.
        at=0x1e0e
        limit=PAGE+labels["reader_limit"]
        for elf in (base,image):
            require(elf[at-2:at+4]==b"\x48\x3d"+elf[limit:limit+4],"destino del limite")
        require(base[PAGE:at]+base[at+4:2*PAGE]==image[PAGE:at]+image[at+4:2*PAGE]
                and base[13*PAGE:14*PAGE]==image[13*PAGE:14*PAGE],"cambio del supervisor")
        driver=clients["driver"]
        require(driver==base[3*PAGE:4*PAGE]+base[5*PAGE:5*PAGE+len(driver)-PAGE],"driver distinto")
        witnesses.append((image,pin,sites,labels))
    require(witnesses[0]==witnesses[1],"dos enlaces distintos")
    return witnesses[0]


def pixels(case, m, expected):
    src=(ROOT/"ring3/desktop/qemu/text_glyph.rs").read_text("ascii")
    def table(name):
        start=src.index("=",src.index("const "+name+":"))+1
        return ast.literal_eval(src[start:src.index(";",start)].strip().removeprefix("&"))
    glyphs=dict(enumerate(table("ASCII"),32))
    glyphs.update(zip(table("EXT_CODES"),table("EXT"),strict=True))
    m.command("screendump",filename="field.ppm")
    ppm=(case/"field.ppm").read_bytes()
    header=b"P6\n800 600\n255\n"
    require(ppm.startswith(header) and len(ppm)==len(header)+800*600*3,"pantalla")
    rgb=ppm[len(header):]
    for i in range(36):
        cols=glyphs[ord(expected[i] if i<len(expected) else " ")]
        bits=int.from_bytes(bytes(cols),"little")
        for y in range(27):
            for x in range(15):
                row=y//3 if ord(expected[i] if i<len(expected) else " ")>=127 else y//3-2
                mask=0 if row<0 else 1<<(5*row+4-x//3)
                index=3*((195+y)*800+73+18*i+x)
                want=b"\xd8\xe3\xeb" if bits&mask else b"\x21\x17\x33"
                require(rgb[index:index+3]==want, f"pixel texto posicion {i}, {x},{y}")
    return sha256(rgb)


def check(m, case, labels):
    def regs():
        return m.command("human-monitor-command",**{"command-line":"info registers"})

    base=int(re.search(r"CR3=([0-9A-Fa-f]+)",regs())[1],16)-5*PAGE
    require(0<base and base+23*PAGE<=128*1024*1024 and base%PAGE==0,"base")
    count=3

    def stable():
        end=time.monotonic()+10
        while time.monotonic()<end:
            if f'RIP={H+labels["device_resume"]:016x}' in regs():
                m.command("pmemsave",val=base+20*PAGE,size=32,filename="state.bin")
                seen,_,word,field=struct.unpack("<4Q",(case/"state.bin").read_bytes())
                require(seen<=count,"entrada inesperada")
                if seen==count:
                    return word,field
            time.sleep(.01)
        raise ValueError(f"falta recibo USB {count}")

    def press(actions):
        nonlocal count
        field=0
        for key in actions:
            edges=(key[0]=="+",) if key[0] in "+-" else (True,False)
            for down in edges:
                m.command("input-send-event",events=[dict(type="key",data=dict(
                    key=dict(type="qcode",data=key.lstrip("+-")),down=down))])
                count+=1
                word,field=stable()
                require(word & ~0x1ff == 0x10000 and bool(word & 256)==down,"flanco USB")
        return field

    stable()
    require(press(("z",))==0,"texto sin foco")
    blank=pixels(case,m,"")
    expected=EXPECTED.rstrip("\n")
    length=len(expected)
    require(press(("f4",)+KEYS[:-1])==((1<<16)|(length<<8)|length),"destino de escritura")
    rendered=pixels(case,m,expected)
    require(rendered!=blank,"sin cambios de pantalla")
    m.command("screendump",filename="texto.png",format="png")
    require(press(("home","delete"))==((1<<16)|(length-1)),"edicion desde inicio")
    pixels(case,m,expected[1:])
    require(press(("esc","z"))==(length-1),"edicion sin foco")
    pixels(case,m,expected[1:])
    require(m.memory(H+labels["sent"])==m.memory(H+labels["received"])==count
            and m.memory(H+labels["last_fault"])==0,"balance del lector")
    return dict(text=expected,after_delete=expected[1:],pixel_checks=4,
                words=count-3,frame_rgb_sha256=rendered,png_sha256=sha256((case/"texto.png").read_bytes()))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--show",action="store_true",help="Abrir QEMU; F4 enfoca y Esc desenfoca")
    args=parser.parse_args()
    folder=Path(tempfile.mkdtemp(prefix="text-live-",dir=ROOT/"build/host"))
    print(folder,flush=True)
    image,pin,sites,labels=make(folder)
    if args.show:
        boot(folder/"live",image,None,interactive=True,interactive_title="BMO-X2_R / Texto USB (F4 foco, Esc salir)")
        return
    stats=boot(folder/"live",image,lambda m,c,_:check(m,c,labels))
    report=dict(state="qemu",same_boot=True,text_consumer="guest-cpl3",supervisor_only_rx_limit_changed=True,
                image_sha256=pin["image_sha256"],reader_bytes=pin["clients"]["reader"]["bytes"],
                stack_bytes=json.loads(sites)["user"]["stack_bytes"],**stats)
    (folder/"report.json").write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    print("GREEN Q35: texto y edicion visibles en CPL3;",stats["words"],"flancos USB.")


if __name__=="__main__":
    main()
