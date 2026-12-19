"""Q35: Doom en CPL3 recibe teclado/raton USB durante el mismo arranque."""
import argparse
import json
import re
import struct
import tempfile
import time
from pathlib import Path

from tools.doom.doom_guest import png
from tools.doom.doom_launch import launch
from tools.doom.doom_usb_input import key, move
from tools.doom.doom_usb_layout import RAM, TAGS, image
from tools.input.input_bench import boot
from tools.platform.platform_contract import H, PAGE, ROOT, require, sha256


def machine(args,name,bridge):
    args[args.index("-m")+1]="256M"
    return args


def verify_maps(ram,base,l,entries):
    pdpt,=struct.unpack("<Q",ram(base+9*PAGE,8))
    require(pdpt&~0x20==(base+10*PAGE+7),"PD del driver no exclusiva en espera USB")
    pt=ram(base+l["doom_pts"],49*PAGE)
    expected={}
    branches={2:base+11*PAGE+7}
    for (va,pages,flags),tag in zip(entries,TAGS):
        index=va//PAGE
        for i in range(pages):
            slot=index+i
            expected[slot]=(base+l[tag]+PAGE*i)|flags
            branch=slot//512
            branches[branch]=(base+l["doom_pts"]+branch*PAGE)|7
    for pos,(pte,) in enumerate(struct.iter_unpack("<Q",pt)):
        require(pte&~0x60==expected.get(pos,0),f"PTE Doom {pos:#x}: {pte:#x}")
    for pos,(pde,) in enumerate(struct.iter_unpack("<Q",ram(base+l["doom_pd"],PAGE))):
        require(pde&~0x20==branches.get(pos,0),f"PDE Doom {pos:#x}: {pde:#x}")
    driver=struct.unpack("<512Q",ram(base+9*PAGE,PAGE))
    require(not any(driver[1:]),"PDPT ajena al driver")
    driver_pd=struct.unpack("<512Q",ram(base+10*PAGE,PAGE))
    require(all(v==0 for i,v in enumerate(driver_pd) if i!=2),"PD del driver contiene otras ramas")
    return len(expected)


def observe(m,case,l,entries,plan):
    def regs():
        return m.command("human-monitor-command",**{"command-line":"info registers"})
    state=regs()
    base=int(re.search(r"CR3=([0-9a-fA-F]+)",state)[1],16)-5*PAGE
    require(PAGE<=base<RAM-l["doom_end"],"base fisica")
    def ram(pa,n):
        require(0<pa<pa+n<=RAM,"rango de captura")
        m.command("pmemsave",val=pa,size=n,filename="sample.bin")
        return (case/"sample.bin").read_bytes()
    marks=plan["witnesses"]
    seg=plan["segments"][2]
    def pointer(name):
        return base+l["doom_data"]+marks["bmo_doom_"+name]-seg["va"]
    probe=("boot_phase","frames_after_create","frame_ready","input_pose","input_events","exit_probe")
    locations={name:pointer(name) for name in probe}
    # Algunos enlaces separan el framebuffer del estado. Solo capturar testigos.
    spans=sorted((p,name) for name,p in locations.items())
    def snapshot():
        parts={}
        for p,name in spans:
            n=28 if name=="input_pose" else 8 if name=="input_events" else 4
            parts[name]=ram(p,n)
        pose=struct.unpack("<ii5I",parts["input_pose"])
        return dict(phase=int.from_bytes(parts["boot_phase"],"little"),
            frames=int.from_bytes(parts["frames_after_create"],"little"),
            ready=int.from_bytes(parts["frame_ready"],"little"),
            exit=int.from_bytes(parts["exit_probe"],"little"),
            pose=list(pose[:3]),focus=pose[3],last_word=pose[4],waits=pose[5],
            events=list(struct.unpack("<2I",parts["input_events"])))
    def wait(name,condition,seconds=20):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            state=regs()
            marks=(case/"debug.log").read_text("ascii")
            require(marks=="K",name+": "+marks+" "+state[:300])
            if "HLT=1" in state and f'RIP={H+l["device_resume"]:016x}' in state:
                snap=snapshot()
                if condition(snap):
                    return snap
            time.sleep(.012)
        raise ValueError(name+": sin avance "+str(snapshot())+" "+state[:300])

    def send(events):
        m.command("input-send-event",events=events)
    def frame(name,snap):
        data=ram(pointer("frame_probe"),640*400*4)
        color=bytearray(640*400*3)
        color[0::3],color[1::3],color[2::3]=data[2::4],data[1::4],data[0::4]
        require(len(set(struct.iter_unpack("<I",data)))>16,"captura sin MAP01")
        (case/(name+".png")).write_bytes(png(color))
        return dict(ready=snap["ready"],rgb_sha256=sha256(color))

    initial=wait("MAP01 inicial",lambda s:s["phase"]==3 and s["ready"]>=64,35)
    mapped=verify_maps(ram,base,l,entries)
    before=frame("map01-inicio",initial)
    send(key("f4",True))
    focus=wait("foco",lambda s:s["focus"]==1)
    send(key("f4",False))
    wait("f4 arriba",lambda s:s["last_word"]==0x1003d)
    send(key("w",True))
    walking=wait("avance",lambda s:s["events"][0]==1 and s["pose"][:2]!=initial["pose"][:2])
    wait("avance sostenido",lambda s:s["frames"]>=walking["frames"]+8)
    send(key("meta_l",True))
    blur=wait("liberacion",lambda s:s["focus"]==0 and s["events"]==[2,0])
    stopped=wait("inercia",lambda s:s["frames"]>=blur["frames"]+47)
    send(move(43,0))
    silent=wait("raton sin foco",lambda s:s["last_word"]==0x3002b and s["frames"]>=stopped["frames"]+3)
    require(silent["pose"]==stopped["pose"] and silent["events"]==[2,0],"recibio datos sin foco")
    send(key("w",False))
    wait("w arriba",lambda s:s["last_word"]==0x1001a)
    send(key("meta_l",False))
    wait("super arriba",lambda s:s["last_word"]==0x100e3)
    send(key("f4",True))
    wait("recupero foco",lambda s:s["focus"]==1)
    send(key("f4",False))
    wait("f4 arriba de nuevo",lambda s:s["last_word"]==0x1003d)
    send(move(-19,0))
    turned=wait("giro",lambda s:s["events"]==[2,1] and s["pose"][2]!=silent["pose"][2])
    require(turned["pose"][:2]==stopped["pose"][:2],"giro horizontal traslado al jugador")
    end=wait("cuadro final",lambda s:s["ready"]>=turned["frames"]+3)
    after=frame("map01-giro",end)
    require(before["rgb_sha256"]!=after["rgb_sha256"],"cuadros sin diferencia")
    total=m.memory(H+l["sent"])
    require(total==m.memory(H+l["received"]) and total>=13
            and m.memory(H+l["last_fault"])==0,"balance USB")
    return dict(initial=initial,focus=focus,walking=walking,blur=blur,stopped=stopped,
        silent=silent,turned=turned,frames=[before,after],sent=total,received=total,pte_count=mapped)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--elf",type=Path,help="Usar un ELF usb-live de este mismo banco")
    args=p.parse_args()
    folder=Path(tempfile.mkdtemp(prefix="doom-usb-live-",dir=ROOT/"build/host")).relative_to(ROOT)
    print(folder,flush=True)
    app=args.elf
    if app is None:
        out=folder/"app"
        out.mkdir()
        launch(out.resolve(),usb_live=True)
        app=out/"doom.elf"
    plan=json.loads(app.with_name("loader.json").read_bytes())
    require(plan["keys"]=="usb","se requiere un ELF usb-live")
    blob,l,entries,rx=image(folder/"kernel",app,plan)
    print("RX",rx,flush=True)
    result=boot((folder/"run").resolve(),blob,lambda m,c,p:observe(m,c,l,entries,plan),
                configure_machine=machine)
    report=dict(state="qemu",same_boot=True,real_usb_model=True,engine_cpl=3,scanout=False,
        simulated_clock=True,rx_critical=rx[0],rx_aux=rx[1],elf_sha256=sha256(blob),result=result)
    (folder/"report.json").write_text(json.dumps(report,indent=2)+"\n","ascii")
    print("GREEN Q35: Doom en CPL3 avanza, para y gira con USB vivo en el mismo arranque.")


if __name__=="__main__":
    main()
