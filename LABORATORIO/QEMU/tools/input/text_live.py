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


def make_fonts(folder,fetch):
    from tools.desktop.refresh import unchanged_kernel
    from tools.input.text_fonts import prepare

    atlas,masks,title=prepare(folder,fetch)
    baseline=json.loads((ROOT/"Reports/apps-baseline.json").read_bytes())
    candidates=[]
    for name in ("first","repeat"):
        stage=folder/name
        stage.mkdir()
        image,clients,labels=assemble(stage,apps=True,text_atlas=atlas)
        pin,sites=analyze(image,clients,labels,dependencies(stage))
        unchanged_kernel(image,baseline)
        require(PAGE<len(clients["reader"])<=7168,"lector fuera del perfil de aplicaciones")
        candidates.append((image,pin,sites,labels))
    a,b=candidates
    require(a[0]==b[0] and a[3]==b[3],"dos enlaces de fuentes distintos")
    return *a,(masks,title)


def pixels(case, m, expected, selected=None, fonts=None):
    src=(ROOT/"ring3/desktop/qemu/text_glyph.rs").read_text("ascii")
    def table(name):
        start=src.index("=",src.index("const "+name+":"))+1
        return ast.literal_eval(src[start:src.index(";",start)].strip().removeprefix("&"))
    glyphs=dict(enumerate(table("ASCII"),32))
    accents=dict(zip(table("EXT_CODES"),zip(table("EXT_BASE"),table("EXT_MARK"),strict=True),strict=True))
    m.command("screendump",filename="field.ppm")
    ppm=(case/"field.ppm").read_bytes()
    header=b"P6\n800 600\n255\n"
    require(ppm.startswith(header) and len(ppm)==len(header)+800*600*3,"pantalla")
    rgb=ppm[len(header):]
    if fonts:
        from tools.input.text_fonts import WIDTH,HEIGHT,LINE,STEP
        masks,_=fonts
        for i in range(36):
            code=ord(expected[i] if i<len(expected) else " ")
            for a,on in enumerate(masks[code]):
                y,x=divmod(a,WIDTH)
                index=3*((LINE+y)*800+73+STEP*i+x)
                require(rgb[index:index+3]==bytes.fromhex("d8e3eb" if on else "211733"),
                        f"glifo JetBrains en celda {i}, {x},{y}")
    else:
        for i in range(36):
            code=ord(expected[i] if i<len(expected) else " ")
            key,mark=accents.get(code,(code,0))
            bits=glyphs[key]
            for y in range(28):
                row=y//4
                ink=(((mark>>(3*row))&7) if row<2 else (
                    (bits>>(3*(6-row if mark==64 else row-2)))&7)) << 2
                for x in range(15):
                    mask=ink & (16>>(x//3))
                    index=3*((195+y)*800+73+18*i+x)
                    want=b"\xd8\xe3\xeb" if mask else b"\x21\x17\x33"
                    require(rgb[index:index+3]==want, f"pixel texto posicion {i}, {x},{y}")
    if selected is not None:
        a,b=selected
        start=226*800*3
        row=rgb[start:start+2400]
        if fonts:
            from tools.input.text_fonts import STEP as step
        else:
            step=18
        x1,x2=(70+step*a)*3,(70+step*b)*3
        require(row[x1:x2]==b"\x52\xf2\xed"*(step*(b-a)),"subrayado de seleccion")
    return sha256(rgb)


def chrome(case, m, focused, fonts=None):
    m.command("screendump",filename="frame.ppm")
    rgb=(case/"frame.ppm").read_bytes().removeprefix(b"P6\n800 600\n255\n")

    def pixel(x,y):
        start=3*(y*800+x)
        return rgb[start:start+3]

    border=bytes.fromhex("52f2ed" if focused else "695c7e")
    for x,y in ((63,151),(400,151),(736,186),(63,227),(400,244)):
        require(pixel(x,y)==border,f"borde del marco {x},{y}")
    require(pixel(400,168)==bytes.fromhex("191529") and pixel(400,240)==bytes.fromhex("211733"),
            "barra y contenido deben ser distintos")
    if fonts:
        from tools.input.text_fonts import TITLE_W,TITLE_X,TITLE_Y
        palette=tuple(bytes.fromhex(v) for v in ("191529","595a6a","989eaa","d8e3eb"))
        for i,shade in enumerate(fonts[1]):
            y,x=divmod(i,TITLE_W)
            require(pixel(TITLE_X+x,TITLE_Y+y)==palette[shade],"titulo IBM Plex Sans")
    else:
        require(pixel(81,161)==bytes.fromhex("d8e3eb"),"rotulo Texto")
    require(pixel(716,168)==border,"indicador de foco")
    require(pixel(62,168)==bytes.fromhex("110e20"),"marco fuera de su rectangulo")


def check(m, case, labels, fonts=None):
    def rendered_pixels(expected, selected=None):
        return pixels(case,m,expected,selected,fonts)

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
    chrome(case,m,False,fonts)
    blank=rendered_pixels("")
    expected=EXPECTED.rstrip("\n")
    length=len(expected)
    def state(n, at, focus=True, anchor=None):
        return n | (at<<8) | (int(focus)<<16) | ((at if anchor is None else anchor)<<24)

    require(press(("f4",)+KEYS[:-1])==state(length,length),"destino de escritura")
    rendered=rendered_pixels(expected)
    chrome(case,m,True,fonts)
    require(rendered!=blank,"sin cambios de pantalla")
    m.command("screendump",filename="texto.png",format="png")
    require(press(("home","delete"))==state(length-1,0),"edicion desde inicio")
    rendered_pixels(expected[1:])
    require(press(("esc","z"))==state(length-1,0,False),"edicion sin foco")
    rendered_pixels(expected[1:])
    chrome(case,m,False,fonts)
    require(press(("f4","end","+shift","left","-shift"))==state(length-1,length-2,True,length-1),
            "seleccion por desplazamiento")
    rendered_pixels(expected[1:],(length-2,length-1))
    require(press(("x",))==state(length-1,length-1),"reemplazo de seleccion")
    rendered_pixels(expected[1:-1]+"x")
    n=length-1
    def hold(key, initial, anchor, advanced, release):
        require(press(("+shift","+"+key))==state(n,initial,True,anchor),"seleccion inicial")
        until=time.monotonic()+3
        while time.monotonic()<until:
            current=(stable()[1]>>8)&255
            if advanced(current):
                break
            time.sleep(.02)
        else:
            raise ValueError("no se extendio la seleccion al mantener "+key)
        stopped=press((release,))
        at=(stopped>>8)&255
        require(advanced(at) and stopped==state(n,at,True,anchor),"ancla o direccion de seleccion")
        time.sleep(.6)
        require(stable()[1]==stopped,"seleccion siguio al soltar "+release)
        rendered_pixels(expected[1:-1]+"x",(min(at,anchor),max(at,anchor)))
        if key=="left":
            m.command("screendump",filename="seleccion.png",format="png")
        press(("-shift" if release=="-"+key else "-"+key,))

    hold("left",n-1,n,lambda at: at<=n-3,"-left")
    require(press(("home",))==state(n,0),"reinicio al comienzo")
    hold("right",1,0,lambda at: at>=3,"-shift")
    require(press(("+ctrl","a","-ctrl"))==state(length-1,length-1,True,0),"Ctrl+A")
    rendered_pixels(expected[1:-1]+"x",(0,length-1))
    require(press(("backspace",))==state(0,0),"borrar seleccion entera")
    rendered_pixels("")
    press(("a","b","c","+backspace"))
    end=time.monotonic()+3
    while stable()[1]&255 and time.monotonic()<end:
        time.sleep(.02)
    require(press(("-backspace",))==state(0,0),"mantener no vacio el campo")
    rendered_pixels("")

    sample="abcdefghijklmnopqr"
    require(press(tuple(sample))==state(len(sample),len(sample)),"relleno")
    require(press(("+backspace",))==state(len(sample)-1,len(sample)-1),"borrado inicial")
    end=time.monotonic()+3
    while stable()[1] & 255 > len(sample)-3 and time.monotonic()<end:
        time.sleep(.025)
    release=press(("-backspace",))
    size=release&255
    require(0<size<=len(sample)-3,"faltan repeticiones de Retroceso")
    time.sleep(.5)
    require(stable()[1]==release,"Retroceso siguio despues de soltar")
    rendered_pixels(sample[:size])
    press(("+backspace","esc"))
    stopped=stable()[1]
    time.sleep(.6)
    require(stable()[1]==stopped and not (stopped&(1<<16)),"Retroceso siguio sin foco")
    press(("-backspace", "f4", "+backspace"))
    m.command("device_del",id="kbd")
    count+=1
    word,unplugged=stable()
    require(word==0x1002a,"sin liberacion del teclado al desconectar")
    time.sleep(.6)
    require(stable()[1]==unplugged,"Retroceso siguio con teclado desconectado")
    require(m.memory(H+labels["sent"])==m.memory(H+labels["received"])==count
            and m.memory(H+labels["last_fault"])==0,"balance del lector")
    return dict(text=expected,after_delete=expected[1:],pixel_checks=12,window_focus_pixel_checks=3, select_all=True, selection_replace=True,
                held_shift_left=True,held_shift_right=True,held_selection_stops_on_release=True,
                selection_png_sha256=sha256((case/"seleccion.png").read_bytes()),
                repeat=True, repeat_clears_field=True, repeat_stops_on_release_blur_and_unplug=True, words=count-3,frame_rgb_sha256=rendered,png_sha256=sha256((case/"texto.png").read_bytes()))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--show",action="store_true",help="Abrir QEMU; F4 enfoca y Esc desenfoca")
    parser.add_argument("--fonts",action="store_true",help="Atlas tipografico local en el perfil Q35 de apps")
    parser.add_argument("--fetch-fonts",action="store_true",help="Descargar fuentes oficiales y licencias verificadas")
    args=parser.parse_args()
    if args.fetch_fonts and not args.fonts:
        parser.error("--fetch-fonts requiere --fonts")
    folder=Path(tempfile.mkdtemp(prefix="text-live-",dir=ROOT/"build/host"))
    print(folder,flush=True)
    fonts=None
    if args.fonts:
        image,pin,sites,labels,fonts=make_fonts(folder,args.fetch_fonts)
    else:
        image,pin,sites,labels=make(folder)
    if args.show:
        title="BMO-X2_R / Texto tipografico" if fonts else "BMO-X2_R / Texto USB"
        boot(folder/"live",image,None,interactive=True,interactive_title=title+" (F4 foco, Esc desenfoca)")
        return
    stats=boot(folder/"live",image,lambda m,c,_:check(m,c,labels,fonts))
    report=dict(state="qemu",same_boot=True,text_consumer="guest-cpl3",supervisor_only_rx_limit_changed=True,
                image_sha256=pin["image_sha256"],reader_bytes=pin["clients"]["reader"]["bytes"],
                stack_bytes=json.loads(sites)["user"]["stack_bytes"],**stats)
    if fonts:
        report.update(profile="apps-q35", local_fonts=True, font_atlas_sha256=sha256((folder/"font-atlas.bin").read_bytes()))
    (folder/"report.json").write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    print("GREEN Q35: texto, seleccion sostenida y Retroceso sostenido en CPL3;",stats["words"],"flancos USB.")


if __name__=="__main__":
    main()
