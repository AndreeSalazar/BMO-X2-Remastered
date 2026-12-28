"""USB Q35 hasta el adaptador C de Doom, sin ejecutar el motor en este perfil."""
import argparse
import json
import re
import struct
import tempfile
import time
from pathlib import Path

from tools.desktop.live_bench import build
from tools.doom.doom_guest import run_guest
from tools.doom.doom_launch import launch
from tools.input.input_bench import boot
from tools.input.input_contract import analyze, assemble, dependencies
from tools.platform.platform_contract import H, PAGE, ROOT, require, sha256


def key(name,down):
    return [dict(type="key",data=dict(key=dict(type="qcode",data=name),down=down))]


def move(x,y):
    return [dict(type="rel",data=dict(axis=axis,value=value))
            for axis,value in (("x",x),("y",y)) if value]


def button(down):
    return [dict(type="btn",data=dict(button="left",down=down))]


def observe(m,case,l):
    def regs():
        return m.command("human-monitor-command",**{"command-line":"info registers"})

    base=int(re.search(r"CR3=([0-9a-fA-F]+)",regs())[1],16)-5*PAGE
    require(PAGE<=base<128*1024*1024-23*PAGE and base%PAGE==0,"direccion del lector")
    word_addr=base+20*PAGE
    rows=[]

    def receipt(n):
        end=time.monotonic()+6
        while time.monotonic()<end:
            state=regs()
            if "HLT=1" in state and f'RIP={H+l["device_resume"]:016x}' in state:
                m.command("pmemsave",val=word_addr,size=0x700,filename="receipt.bin")
                content=(case/"receipt.bin").read_bytes()
                count,_,word,route,keys,mouse=struct.unpack_from("<6Q",content)
                if count==n:
                    require(keys<=64,"recibo de teclado")
                    cooked=struct.unpack_from(f"<{keys}I",content,0x600)
                    return word,route,cooked,mouse
                require(count<n,f"eventos inesperados: {count} > {n}")
            time.sleep(.01)
        raise ValueError(f"sin recibo USB {n}; ultimo estado {state[:200]}")

    receipt(3)
    pressed=1<<56
    steps=(
        ("blur_initial",key("w",True),0x1011a,0,(),0),
        ("blur_up",key("w",False),0x1001a,0,(),0),
        ("focus",key("f4",True),0x1013d,1,(),0),
        ("focus_up",key("f4",False),0x1003d,1,(),0),
        ("walk",key("w",True),0x1011a,3,(0x1ad,),0),
        ("strafe",key("a",True),0x10104,3,(0x1a0,),0),
        ("turn",move(27,-4),0x3fc1b,3,(),pressed|0x4001b),
        ("fire",button(True),0x20100,3,(),pressed|(1<<32)),
        ("super_blur",key("meta_l",True),0x101e3,0,(0xa0,0xad),pressed),
        ("mouse_while_blurred",move(50,0),0x30032,0,(),0),
        ("key_up_while_blurred",key("w",False),0x1001a,0,(),0),
        ("strafe_up_while_blurred",key("a",False),0x10004,0,(),0),
        ("button_up_while_blurred",button(False),0x20000,0,(),0),
        ("super_up",key("meta_l",False),0x100e3,0,(),0),
        ("refocus",key("f4",True),0x1013d,1,(),0),
        ("refocus_up",key("f4",False),0x1003d,1,(),0),
        ("turn_again",move(-13,0),0x300f3,3,(),pressed|0xfff3),
        ("walk_again",key("w",True),0x1011a,3,(0x1ad,),0),
        ("walk_stop",key("w",False),0x1001a,3,(0xad,),0),
    )
    initial_irq=m.memory(H+l["irq_count"])
    for n,(name,events,*expected) in enumerate(steps,4):
        m.command("input-send-event",events=events)
        actual=receipt(n)
        require(list(actual)==expected,f"{name}: {actual!r} != {expected!r}")
        rows.append(dict(name=name,usb_word=actual[0],route=actual[1],keys=actual[2],mouse=actual[3]))
    total=3+len(steps)
    require(m.memory(H+l["sent"])==m.memory(H+l["received"])==total
            and m.memory(H+l["last_fault"])==0
            and m.memory(H+l["irq_count"])>initial_irq
            and (case/"debug.log").read_text("ascii")=="K","balance o IPC distinto")
    return rows


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--with-doom",action="store_true",help="Reproducir las marcas USB en otro arranque")
    args=parser.parse_args()
    folder=Path(tempfile.mkdtemp(prefix="doom-usb-",dir=ROOT/"build/host")).relative_to(ROOT)
    print(folder,flush=True)
    baseline=folder/"baseline"
    baseline.mkdir()
    _,base,bl=build(baseline)
    output=folder/"variant"
    output.mkdir()
    image,clients,l=assemble(output,live=True,live_doom_input=True)
    deps=dependencies(output)
    for path in ("tools/doom/doom_input.c","tools/doom/doom_input.h"):
        deps[path]=sha256((ROOT/path).read_bytes())
    contract,_=analyze(image,clients,l,deps)
    # La longitud RX del lector es el unico inmediato distinto de Ring 0.
    at=0x1e0e
    immediate=PAGE+l["reader_limit"]
    require(l["reader_limit"]==bl["reader_limit"]
            and image[at-2:at+4]==bytes.fromhex("483d")+image[immediate:immediate+4]
            and base[at-2:at+4]==bytes.fromhex("483d")+base[immediate:immediate+4]
            and image[PAGE:at]+image[at+4:2*PAGE]==base[PAGE:at]+base[at+4:2*PAGE]
            and image[13*PAGE:14*PAGE]==base[13*PAGE:14*PAGE],
            "cambio inesperado de RX supervisor")
    require(sha256(clients["driver"])==sha256(base[3*PAGE:4*PAGE]+
            base[5*PAGE:5*PAGE+len(clients["driver"])-PAGE]),"driver distinto")
    result=boot((folder/"live").resolve(),image,lambda m,c,p:observe(m,c,l))
    report=dict(state="qemu",input="USB HID xHCI por QMP",engine_in_guest=False,
        input_adapter_in_guest=True,supervisor_rx_equal_except_reader_limit=True,
        reader_bytes=len(clients["reader"]),image_sha256=sha256(image),dependencies=deps,events=result)
    receipt=folder/"report.json"
    receipt.write_text(json.dumps(report,indent=2)+"\n","ascii")
    print(f"GREEN QEMU USB: {len(result)} eventos, foco y liberaciones verificados en CPL3.",flush=True)
    if args.with_doom:
        stage=folder/"doom"
        stage.mkdir()
        launch(stage.resolve(),usb_report=receipt)
        proof=run_guest(stage/"doom.elf")
        engine=json.loads(proof.read_bytes())
        require(engine["usb_replay"]["receipt_sha256"]==sha256(receipt.read_bytes()),"prueba USB distinta")
        print("GREEN USB y motor: captura reproducida en otro arranque, no una partida en vivo.")


if __name__=="__main__":
    main()
