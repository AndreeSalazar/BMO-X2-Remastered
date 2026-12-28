"""A/B/C en una sola sesion del escritorio live, por USB y scanline existentes."""
import json
import re
import struct
import subprocess
import tempfile
import time
from pathlib import Path

from tools.desktop.live_bench import build
from tools.input.input_bench import boot
from tools.input.input_contract import analyze, assemble, dependencies
from tools.platform.platform_contract import H, PAGE, ROOT, require, run, sha256

HEADER=b"P6\n800 600\n255\n"
FRAME=800*600*3


def check(m,case,labels,expected):
    def regs():
        return m.command("human-monitor-command",**{"command-line":"info registers"})

    base=int(re.search(r"CR3=([0-9a-fA-F]+)",regs())[1],16)-5*PAGE
    require(PAGE<=base<128*1024*1024-23*PAGE and base%PAGE==0,"direccion live")

    def visible(events,stamp,receipt,rows,name):
        end=time.monotonic()+8
        while time.monotonic()<end:
            state=regs()
            if "HLT=1" in state and f'RIP={H+labels["device_resume"]:016x}' in state:
                m.command("pmemsave",val=base+20*PAGE,size=64,filename="receipt.bin")
                words=struct.unpack("<8Q",(case/"receipt.bin").read_bytes())
                if words[0]==events:
                    break
            time.sleep(.01)
        else:
            raise ValueError("no llego el evento USB: "+name)
        require((words[2],words[4],words[5],words[6])==(stamp,600,receipt,rows),f"recibo {name}: {words}")
        require(m.memory(H+labels["sent"])==m.memory(H+labels["received"])==events
                and m.memory(H+labels["last_fault"])==0,"balance del lector")
        m.command("screendump",filename=name+".ppm")
        shot=(case/(name+".ppm")).read_bytes()
        require(shot.startswith(HEADER) and len(shot)==len(HEADER)+FRAME,"salida VGA")
        return dict(rgb=sha256(shot[len(HEADER):]),receipt=receipt,rows=rows,events=events)

    def key(qcode,down):
        m.command("input-send-event",events=[dict(type="key",data=dict(
            key=dict(type="qcode",data=qcode),down=down))])

    a=visible(3,1<<32,0,0,"a")
    key("f6",True)
    b=visible(4,1<<32,2,0,"b_rejected")
    key("f6",False)
    visible(5,1<<32,2,0,"b_released")
    key("f7",True)
    c=visible(6,(2<<32)|256,3,600,"c")
    require(a["rgb"]==b["rgb"]==expected[0] and c["rgb"]==expected[1]!=a["rgb"],
            "A/B/C no coincide con el escritorio")
    key("f7",False)
    require(visible(7,(2<<32)|256,3,600,"c_wait")["rgb"]==c["rgb"],"C no estable")
    require((case/"debug.log").read_text("ascii")=="K","reinicio o fallo")
    return dict(a=a,b=b,c=c)


def main():
    folder=Path(tempfile.mkdtemp(prefix="live-surface-",dir=ROOT/"build/host")).relative_to(ROOT)
    print(folder,flush=True)
    base_dir=folder/"baseline"
    base_dir.mkdir()
    _,base,base_l=build(base_dir)
    stage=folder/"variant"
    stage.mkdir()
    image,clients,labels=assemble(stage,live=True,live_surface=True)
    pin,_=analyze(image,clients,labels,dependencies(stage))
    require(pin["clients"]["driver"]["sha256"]==sha256(base[3*PAGE:4*PAGE]+
            base[5*PAGE:5*PAGE+len(clients["driver"])-PAGE]),"driver distinto")
    at=0x1e0e
    reader_limit=PAGE+labels["reader_limit"]
    require(labels["reader_limit"]==base_l["reader_limit"]
            and image[at-2:at+4]==bytes.fromhex("483d")+image[reader_limit:reader_limit+4]
            and base[at-2:at+4]==bytes.fromhex("483d")+base[reader_limit:reader_limit+4],
            "inmediato exacto del limite RX")
    require(image[PAGE:at]+image[at+4:2*PAGE]==base[PAGE:at]+base[at+4:2*PAGE]
            and image[13*PAGE:14*PAGE]==base[13*PAGE:14*PAGE],"deriva RX supervisor")
    exe=(folder/"ref.exe").resolve()
    run("rustc","--edition=2024","-Dwarnings","-Copt-level=s","tools/desktop/live_preview.rs","-o",exe)
    rgb=subprocess.check_output([exe,"0","256"])
    require(len(rgb)==2*FRAME,"oraculo de escritorio")
    expected=sha256(rgb[:FRAME]),sha256(rgb[FRAME:])
    result=boot((folder/"live").resolve(),image,lambda m,c,p:check(m,c,labels,expected))
    # No afirma atomicidad de la salida por filas ni ejecucion del motor.
    (folder/"report.json").write_text(json.dumps(dict(state="qemu",same_boot=True,
        scanout_atomic=False,engine_in_guest=False,supervisor_rx_equal_except_reader_limit=True,
        reader_bytes=len(clients["reader"]),results=result),indent=2)+"\n","ascii",newline="\n")
    print("GREEN QEMU live: A, B rechazado con cero filas, C confirmado con 600 filas, mismo arranque.")


if __name__=="__main__":
    main()
