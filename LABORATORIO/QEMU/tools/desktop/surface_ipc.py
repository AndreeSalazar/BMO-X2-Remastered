"""Prestamo y recibo de cuadro entre app y compositor, en un Q35 persistente."""
import json
import re
import struct
import tempfile
import time
from pathlib import Path

from tools.desktop.live_bench import build
from tools.desktop.refresh import unchanged_kernel
from tools.input.input_bench import boot
from tools.input.input_contract import analyze, assemble, dependencies
from tools.platform.platform_contract import H, PAGE, ROOT, require, sha256

HEADER=b"P6\n800 600\n255\n"


def check(m,case,l):
    def regs():
        return m.command("human-monitor-command",**{"command-line":"info registers"})

    base=int(re.search(r"CR3=([0-9a-fA-F]+)",regs())[1],16)-5*PAGE
    require(0<base<=128*1024*1024-42*PAGE and base%PAGE==0,"reserva apps")

    def page(n):
        m.command("pmemsave",val=base+n*PAGE,size=PAGE,filename="view.bin")
        return (case/"view.bin").read_bytes()

    count=3
    def stable():
        until=time.monotonic()+8
        while time.monotonic()<until:
            s=regs()
            if "HLT=1" in s and f'RIP={H+l["device_resume"]:016x}' in s:
                info=struct.unpack_from("<8Q",page(20))
                if info[0]==count:
                    require(m.memory(H+l["active_service"])==m.memory(H+l["service_due"])==0
                            and m.memory(H+l["sent"])==m.memory(H+l["received"])==count,
                            "turno no devuelto")
                    return info
            time.sleep(.01)
        raise ValueError(f"evento {count}: "+(case/"debug.log").read_text("ascii"))

    def key(qcode):
        nonlocal count
        for down in True,False:
            m.command("input-send-event",events=[dict(type="key",data=dict(
                key=dict(type="qcode",data=qcode),down=down))])
            count+=1
            row=stable()
        return row

    def picture(name,color):
        m.command("screendump",filename=name+".ppm")
        shot=(case/(name+".ppm")).read_bytes()
        require(shot.startswith(HEADER) and len(shot)==len(HEADER)+800*600*3,"VGA")
        rgb=shot[len(HEADER):]
        cropped=b"".join(rgb[2400*y+960:2400*y+1440] for y in range(184,344))
        oracle=bytearray(bytes.fromhex(color)*(160*160))
        # El cursor del escritorio se compone encima de la app.
        for dy in range(16):
            x=80+(0 if dy<11 else dy//2-1)
            width=dy+1 if dy<11 else 5
            for i in range(width):
                at=((116+dy)*160+x+i)*3
                oracle[at:at+3]=bytes.fromhex("5ef6dc" if i in (0,width-1) else "0b0c20")
        require(cropped==oracle,"color de superficie "+name)
        return sha256(rgb)

    def absent_from_driver():
        leaf=base+24*PAGE
        return all(pte & 0x000ffffffffff000 != leaf for pte, in struct.iter_unpack("<Q",page(11)))

    def released():
        require(page(23)[:8]==bytes(8),"app conserva el prestamo pendiente")
        loan=page(24)
        require(loan[:256]==struct.pack("<I",0xde00ab)*64 and loan[256:]==bytes(PAGE-256),
                "origen no reutilizado")
        view=m.memory(H+l["service_view"])
        require(view==((base+24*PAGE)|0x8000000000000005) and absent_from_driver(),
                f"prestamo del gestor R/NX, ausente en la PT del driver: {view:#x}")

    stable()
    a=key("f4")
    require(a[5:8]==(0x10010,0,1),"A no consumido")
    released()
    shown_a=picture("a","2056ac")
    b=key("f5")
    require(b[2]==a[2] and b[5:8]==(a[5],0,2),"B cambio la presentacion")
    released()
    shown_b=picture("b_rejected","2056ac")
    require(shown_b==shown_a,"B cambio pixeles")
    c=key("f7")
    require(c[2]>>32==(a[2]>>32)+1 and c[5:8]==(a[5],0,3),"C no consumido")
    released()
    shown_c=picture("c","30b875")
    require(shown_c!=shown_a,"A y C iguales")
    close=key("f6")
    require(close[5:8]==(0,a[5],0) and page(23)==page(24)==bytes(PAGE),"retiro sin limpiar")
    require(absent_from_driver() and m.memory(H+l["service_view"])==0,"prestamo aun mapeado")
    new=key("f4")
    require(new[5:8]==(0x20010,a[5],1) and picture("reopened","2056ac")==shown_a,"generacion")
    released()
    require((case/"debug.log").read_text("ascii")=="K","fallo del invitado")
    return dict(a=shown_a,b=shown_b,c=shown_c,consumed=[1,3],generations=[a[5],new[5]])


def main():
    folder=Path(tempfile.mkdtemp(prefix="surface-ipc-",dir=ROOT/"build/host")).relative_to(ROOT)
    print(folder,flush=True)
    base_dir=folder/"baseline"
    base_dir.mkdir()
    _,base,old=build(base_dir,apps=True)
    stage=folder/"variant"
    stage.mkdir()
    image,clients,l=assemble(stage,apps=True,apps_surface_ipc=True)
    pin,_=analyze(image,clients,l,dependencies(stage))
    baseline=json.loads((ROOT/"Reports/apps-baseline.json").read_bytes())
    unchanged_kernel(base,baseline)
    unchanged_kernel(image,baseline)
    require(l["reader_limit"]==old["reader_limit"] and pin["bytes"]==8176,"presupuesto RX")
    row=boot((folder/"live").resolve(),image,lambda m,c,p:check(m,c,l))
    (folder/"report.json").write_text(json.dumps(dict(state="qemu",same_boot=True,
        engine_in_guest=False,loan_bytes=PAGE,frame_bytes=256,results=row),indent=2)+"\n","ascii",newline="\n")
    print("GREEN QEMU: dos contextos; A/B/C, origen reutilizado y generacion anterior rechazada.")


if __name__=="__main__":
    main()
