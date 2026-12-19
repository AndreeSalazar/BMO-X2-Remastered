"""Cabina visible en Q35 sin ampliar la puerta ni escribir al arranque."""
import argparse
import json
import re
import struct
import tempfile
import time
from pathlib import Path

from tools.desktop.live_bench import build
from tools.input.input_bench import boot
from tools.input.input_contract import analyze, assemble, dependencies
from tools.platform.platform_contract import H, PAGE, ROOT, require, sha256

HEADER=b"P6\n800 600\n255\n"


def check(m,c,labels):
    def regs():
        return m.command("human-monitor-command",**{"command-line":"info registers"})
    def key(code,down):
        m.command("input-send-event",events=[dict(type="key",data=dict(
            down=down,key=dict(type="qcode",data=code)))])
    base=int(re.search(r"CR3=([0-9a-fA-F]+)",regs())[1],16)-5*PAGE
    require(base%PAGE==0 and 0<base<=128*1024*1024-23*PAGE,"base de escritorio")

    def waiting(events,stamp,value,rows=600):
        end=time.monotonic()+8
        while time.monotonic()<end:
            state=regs()
            if "HLT=1" in state and f'RIP={H+labels["device_resume"]:016x}' in state:
                m.command("pmemsave",val=base+20*PAGE,size=48,filename="cabina-reply.bin")
                seen,_,what,_,note,copied=struct.unpack("<6Q",(c/"cabina-reply.bin").read_bytes())
                if seen==events:
                    require((what,note,copied)==(stamp,value,rows),f"testigo de Cabina: {what:x}/{note:x}")
                    return
            time.sleep(.01)
        raise ValueError(f"no volvio a WAIT con {events} mensajes")

    def shot(name):
        m.command("screendump",filename=name+".ppm")
        raw=(c/(name+".ppm")).read_bytes()
        require(raw.startswith(HEADER) and len(raw)==len(HEADER)+800*600*3,"VGA Cabina")
        rgb=raw[len(HEADER):]
        pixel=lambda x,y:rgb[(y*800+x)*3:(y*800+x)*3+3]
        m.command("screendump",filename=name+".png",format="png")
        return pixel,sha256(rgb)

    waiting(3,1<<32,4<<16|1)
    home,home_hash=shot("inicio")
    key("f2",True)
    waiting(4,2<<32|256,3<<16|2)
    cabin,cabin_hash=shot("cabina")
    require(cabin(166,151)==bytes.fromhex("5ef6dc") and
            cabin(186,222)==bytes.fromhex("1a2740") and
            cabin(399,222)==bytes.fromhex("1a2740") and home(166,151)!=cabin(166,151),
            "no se dibujaron los elementos de Cabina")
    key("f2",False)
    waiting(5,2<<32|256,3<<16|2)
    m.command("input-send-event",events=[dict(type="rel",data=dict(axis="x",value=12))])
    waiting(6,3<<32|256,1<<16|3,40)
    _,move_hash=shot("cabina-puntero")
    require(move_hash!=cabin_hash,"la vista no actualizo el movimiento")
    key("esc",True)
    waiting(7,4<<32,3<<16|4)
    closed,closed_hash=shot("cerrada")
    require(closed(166,151)==home(166,151) and closed_hash!=move_hash,"Cabina no cerro")
    key("esc",False)
    waiting(8,4<<32,3<<16|4)
    require((c/"debug.log").read_text("ascii")=="K","falla en la VM")
    return dict(input_messages=8,repaints=4,observed_changes=4,pointer_rows=40,idle_wait=True,
                rgb=dict(home=home_hash,cabin=cabin_hash,pointer=move_hash,closed=closed_hash))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--show",action="store_true",help="Abrir la vista previa interactiva en QEMU")
    args=p.parse_args()
    folder=Path(tempfile.mkdtemp(prefix="cabina-",dir=ROOT/"build/host")).relative_to(ROOT)
    baseline=folder/"baseline"
    baseline.mkdir()
    orig,base,original=build(baseline)
    stage=folder/"variant"
    stage.mkdir()
    image,clients,labels=assemble(stage,live=True,live_cabina=True)
    pin,_=analyze(image,clients,labels,dependencies(stage))
    require(pin["clients"]["driver"]==orig["clients"]["driver"],"driver cambiado")
    at=0x1e0e
    bound=PAGE+labels["reader_limit"]
    require(labels["reader_limit"]==original["reader_limit"] and
            image[at-2:at+4]==bytes.fromhex("483d")+image[bound:bound+4] and
            base[at-2:at+4]==bytes.fromhex("483d")+base[bound:bound+4] and
            image[PAGE:at]+image[at+4:2*PAGE]==base[PAGE:at]+base[at+4:2*PAGE] and
            image[13*PAGE:14*PAGE]==base[13*PAGE:14*PAGE],"deriva RX supervisor")
    print(folder,flush=True)
    if args.show:
        boot((folder/"live").resolve(),image,None,interactive=True,
             interactive_title="BMO-X2_R / Cabina")
        return
    result=boot((folder/"run").resolve(),image,lambda m,c,p:check(m,c,labels))
    row=dict(state="qemu",ring3=True,kernel_feed=False,baseline_sha256=sha256(base),
             variant_sha256=sha256(image),reader_bytes=len(clients["reader"]),**result)
    (folder/"report.json").write_text(json.dumps(row,indent=2)+"\n","ascii")
    print("GREEN Cabina Rust Q35",row)


if __name__=="__main__":
    main()
