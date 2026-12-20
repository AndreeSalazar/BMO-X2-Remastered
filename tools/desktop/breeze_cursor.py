"""BreezeX Dark libre como recurso local opcional del escritorio Q35."""
import argparse
import json
from pathlib import Path
import re
import struct
import tempfile
import time

from tools.desktop.breeze_assets import VERSION, cache, cursor_rows
from tools.desktop.live_bench import build
from tools.input.input_bench import boot
from tools.input.input_contract import analyze, assemble, dependencies
from tools.platform.platform_contract import H, PAGE, ROOT, require, sha256

WIDTH=800
HEIGHT=600
POINTS=((400,300),(490,213),(240,452),(0,0),(799,599))
COLORS={1:b"\x45\x45\x45",2:b"\xf4\xf4\xf4"}


def check_supervisor(base, old, variant, labels, driver):
    at=0x1e0e
    require(labels["reader_limit"]==old["reader_limit"],"mapa de entrada")
    immediate=PAGE+labels["reader_limit"]
    for image in (base,variant):
        require(image[at-2:at+4]==b"\x48\x3d"+image[immediate:immediate+4],"limite RX")
    require(base[PAGE:at]+base[at+4:2*PAGE]==variant[PAGE:at]+variant[at+4:2*PAGE]
            and base[13*PAGE:14*PAGE]==variant[13*PAGE:14*PAGE],"cambio Ring 0")
    require(driver==base[3*PAGE:4*PAGE]+base[5*PAGE:5*PAGE+len(driver)-PAGE],"driver distinto")


def capture(m,case,labels,points,export):
    def regs():
        return m.command("human-monitor-command",**{"command-line":"info registers"})

    base=int(re.search(r"CR3=([0-9A-Fa-f]+)",regs())[1],16)-5*PAGE
    require(0<base<128*1024*1024-23*PAGE and base%PAGE==0,"base del compositor")
    count=3

    def wait(x,y):
        until=time.monotonic()+8
        while time.monotonic()<until:
            if f'RIP={H+labels["device_resume"]:016x}' in regs():
                m.command("pmemsave",val=base+20*PAGE,size=32,filename="seat.bin")
                seen,_,_,seat=struct.unpack("<4Q",(case/"seat.bin").read_bytes())
                if seen==count and seat==(x|y<<16):
                    return
            time.sleep(.015)
        raise ValueError("el compositor no confirmo el puntero")

    def shot(name):
        m.command("screendump",filename=name+".ppm")
        raw=(case/(name+".ppm")).read_bytes()
        head=b"P6\n800 600\n255\n"
        require(raw.startswith(head) and len(raw)==len(head)+WIDTH*HEIGHT*3,"VGA")
        return raw[len(head):]

    x,y=400,300
    wait(x,y)
    frames=[]
    for n,(xx,yy) in enumerate(points):
        while (x,y)!=(xx,yy):
            dx,dy=(max(-100,min(100,d)) for d in (xx-x,yy-y))
            events=[dict(type="rel",data=dict(axis=axis,value=value))
                    for axis,value in (("x",dx),("y",dy)) if value]
            m.command("input-send-event",events=events)
            x,y=x+dx,y+dy
            count+=1
            wait(x,y)
        if export and n in (1,2):
            m.command("screendump",filename=f"breezex-{n}.png",format="png")
        frames.append(shot(f"view{n}"))
    require(m.memory(H+labels["sent"])==m.memory(H+labels["received"])==count
            and m.memory(H+labels["last_fault"])==0,"entrada viva")
    return frames


def expected(frame,rows,x,y):
    image=bytearray(frame)
    for dy,bits in enumerate(rows):
        for i in range(16):
            shade=(bits>>(i*2))&3
            xx,yy=x+i-4,y+dy
            if shade in COLORS and 0<=xx<WIDTH and 0<=yy<HEIGHT:
                p=3*(yy*WIDTH+xx)
                image[p:p+3]=COLORS[shade]
    return bytes(image)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--show",action="store_true")
    args=p.parse_args()
    assets=cache()
    rows=cursor_rows(assets/"BreezeX-Dark.tar.xz")
    folder=Path(tempfile.mkdtemp(prefix="breeze-",dir=ROOT/"build/host"))
    print(folder,flush=True)
    source=folder/"base"
    source.mkdir()
    _,base,old=build(source)
    outputs=[]
    for name in ("first","repeat"):
        stage=folder/name
        stage.mkdir()
        image,clients,labels=assemble(stage,live=True,breeze_cursor=rows)
        pin,sites=analyze(image,clients,labels,dependencies(stage))
        check_supervisor(base,old,image,labels,clients["driver"])
        outputs.append(image)
    require(outputs[0]==outputs[1],"ELF BreezeX no reproducible")
    if args.show:
        boot(folder/"live",image,None,interactive=True,interactive_title="BMO-X2_R / Desktop BreezeX Dark")
        return
    # Recuperar exactamente un fondo limpio de dos cuadros con flechas
    # antiguas en posiciones disjuntas. No inferir el color del paisaje.
    a,b=boot(folder/"standard",base,lambda m,c,_:capture(m,c,old,[(400,300),(20,20)],False))
    clean=bytearray(a)
    for y in range(300,316):
        lo,hi=3*(y*WIDTH+400),3*(y*WIDTH+416)
        clean[lo:hi]=b[lo:hi]
    images=boot(folder/"live",image,lambda m,c,_:capture(m,c,labels,POINTS,True))
    for pos,frame in zip(POINTS,images,strict=True):
        require(frame==expected(clean,rows,*pos),f"rastros, recorte o color en {pos}")
    report=dict(state="qemu",theme="BreezeX Dark",version=VERSION,source_separate=True,
                colors="two-tone 16px",hotspot=[4,1],reader_bytes=len(clients["reader"]),
                image_sha256=pin["image_sha256"],points=POINTS,frames=[sha256(f) for f in images])
    (folder/"report.json").write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    print("GREEN BreezeX Dark: cinco posiciones, recorte y restauracion pixel a pixel.")


if __name__=="__main__":
    main()
