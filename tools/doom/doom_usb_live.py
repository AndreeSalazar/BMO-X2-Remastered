"""Q35: Doom en CPL3 recibe teclado/raton USB durante el mismo arranque."""
import argparse
import json
import re
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from tools.core.resources import process_seconds
from tools.doom.doom_audio_proof import BYTES, FRAMES, verify as verify_audio
from tools.doom.doom_audio_stream import Stream, format_route, listen, probe_route
from tools.doom.doom_guest import png
from tools.doom.doom_launch import launch
from tools.doom.doom_usb_input import key, move
from tools.doom.doom_usb_layout import NX, RAM, TAGS, image
from tools.input.input_bench import boot
from tools.platform.platform_contract import H, PAGE, ROOT, require, sha256


def machine(args,name,bridge):
    args[args.index("-m")+1]="256M"
    return args


def verify_maps(ram,base,l,entries,video=False):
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
    if video:
        host=struct.unpack("<512Q",ram(base+8*PAGE,PAGE))
        vga=host[32]&~(NX|0xfff)
        require(vga>=RAM and vga+469*PAGE<=0xfec00000,"frontera RAM/VGA")
        for page in range(469):
            require(host[32+page]&~0x60==((vga+page*PAGE)|NX|0x1b),"VGA fuera del supervisor")
    return len(expected)


def observe(m,case,l,entries,plan,proc=None,stall_negative=False,route_test=False,recovery_test=False,hold_ac97_irq=False,revoke_ac97=False,mask_ac97_ack=False):
    def regs():
        return m.command("human-monitor-command",**{"command-line":"info registers"})
    state=regs()
    base=int(re.search(r"CR3=([0-9a-fA-F]+)",state)[1],16)-5*PAGE
    require(PAGE<=base<RAM-l["doom_end"],"base fisica: "+str((case/"debug.log").read_bytes()))
    def ram(pa,n):
        require(0<pa<pa+n<=RAM,"rango de captura")
        m.command("pmemsave",val=pa,size=n,filename="sample.bin")
        return (case/"sample.bin").read_bytes()
    marks=plan["witnesses"]
    segment=plan["segments"][2]
    hud=plan.get("mango_hud")=="hpet10ns"
    clock=plan.get("game_clock")=="hpet10ns"
    autofocus=plan.get("autofocus",False)
    dirty_rows=plan.get("dirty_rows",False)
    compositor=plan.get("compositor",False)
    audio=plan.get("audio")=="pcm-probe"
    live_events=plan.get("audio_events_version") in (1,2,3)
    def audio_events():
        addr=base+l["doom_data"]+marks["bmo_audio_events"]-segment["va"]
        return tuple(struct.iter_unpack("<5Q",ram(addr,80)))
    if audio:
        block_ms=plan["audio_block_ms"]
        blocks=FRAMES//(48*block_ms)
    def pointer(name):
        return base+l["doom_data"]+marks["bmo_doom_"+name]-segment["va"]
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
            if marks!="K":
                raise ValueError(name+": "+marks+" "+str(snapshot())+" "+state[:500])
            if "HLT=1" in state and f'RIP={H+l["device_resume"]:016x}' in state:
                snap=snapshot()
                if condition(snap):
                    return snap
            time.sleep(.012)
        raise ValueError(name+": sin avance "+str(snapshot())+" "+state[:300])

    def send(events):
        m.command("input-send-event",events=events)
    def layout_state():
        addr=base+l["doom_data"]+marks["bmo_compositor_witness"]-segment["va"]
        fields=("front","generation","panel","hidden","command","rows","stale_rejected",
                "game_receipts","command_frame","previous_front","next_front","command_submitted_game")
        return dict(zip(fields,struct.unpack("<12Q",ram(addr,96))))

    def pixels(layout=None):
        if layout and layout["hidden"]:
            require(layout["front"]==2,"el compositor retuvo la superficie revocada")
            return bytes(640*400*3)
        slot=layout["front"] if layout else 0
        require(slot in (0,1),"ranura presentada")
        data=ram(pointer("frame_probe")+slot*640*400*4,640*400*4)
        color=bytearray(640*400*3)
        color[0::3],color[1::3],color[2::3]=data[2::4],data[1::4],data[0::4]
        require(len(set(struct.iter_unpack("<I",data)))>16,"captura sin MAP01")
        return color

    def hud_probe(receipt):
        addr=base+l["doom_data"]+marks["bmo_mango_witness"]-segment["va"]
        ticks,prior,duration,count,total,fps,p95,p99,seq,rejected=struct.unpack("<10Q",ram(addr,80))
        require(seq==receipt and not rejected and ticks>prior>0 and 20<=count<=120
                and 0<(ticks-prior)//100==duration<=total and fps>0 and p95>0
                and (not p99 or p99>=p95),"recibo/metricas MangoHud defectuosos")
        return dict(ticks=ticks,previous_ticks=prior,frame_us=duration,samples=count,
                    window_us=total,fps10=fps,p95_us=p95,p99_us=p99)

    def game_clock():
        addr=base+l["doom_data"]+marks["bmo_doom_clock_witness"]-segment["va"]
        early,late,stamp,tic,usb,sleeps,no_frames,_=struct.unpack("<8Q",ram(addr,64))
        require(early and late-early>=4000000 and no_frames==0 and sleeps>0,
                "el reloj no avanzo antes de dibujar")
        return dict(stamp=stamp,tic=tic,usb=usb,renderless_ticks=late-early)

    def sample_rate(burst=False):
        cpu_start=process_seconds(proc) if proc is not None else None
        start=game_clock()
        current=start
        deadline=time.monotonic()+8
        pulses=0
        while current["stamp"]-start["stamp"]<100000000 and time.monotonic()<deadline:
            if burst:
                send(move(3 if pulses%2==0 else -3,0))
                pulses+=1
            time.sleep(.012)
            current=game_clock()
        elapsed=current["stamp"]-start["stamp"]
        require(elapsed>=100000000,"no progreso el reloj de juego")
        tics=current["tic"]-start["tic"]
        received=current["usb"]-start["usb"]
        hz=tics*100000000/elapsed
        require(30<=hz<=40 and (received>=20 if burst else received==0),
                f"ritmo inesperado {hz:.2f} tics/s, USB {received}/{pulses}")
        cpu_end=process_seconds(proc) if proc is not None else None
        return dict(elapsed_hpet_ticks=elapsed,game_tics=tics,game_tics_per_second=round(hz,2),
                    usb_received=received,usb_injected=pulses,
                    qemu_process_cpu_s=round(cpu_end-cpu_start,4) if cpu_start is not None else None)

    def scanout_probe(receipt):
        if "bmo_scanout_witness" not in marks:
            return None
        addr=base+l["doom_data"]+marks["bmo_scanout_witness"]-segment["va"]
        frames,rows,last,complete=struct.unpack("<4Q",ram(addr,32))
        require(frames==receipt and 1<=last<=600 and 1<=complete<=frames
                and frames<=rows<=frames*600,"contador de filas incoherente")
        if dirty_rows:
            require(rows<frames*600,"no se omitieron filas identicas")
        else:
            require(rows==frames*600 and last==600 and complete==frames,"referencia incompleta")
        return dict(frames=frames,rows=rows,last=last,full_frames=complete,
                    rows_per_frame=round(rows/frames,2),skipped=frames*600-rows)

    def frame(name,snap,focused=None):
        if not plan.get("scanout"):
            color=pixels()
            (case/(name+".png")).write_bytes(png(color))
            return dict(ready=snap["ready"],rgb_sha256=sha256(color))
        for attempt in range(6):
            m.command("stop")
            try:
                receipt=int.from_bytes(ram(pointer("frame_ready"),4),"little")
                if receipt<snap["ready"]:
                    continue
                layout=layout_state() if compositor else None
                color=pixels(layout)
                m.command("screendump",filename=name+".ppm")
                shot=(case/(name+".ppm")).read_bytes()
                header=b"P6\n800 600\n255\n"
                require(shot.startswith(header) and len(shot)==len(header)+1440000,"VGA 800x600")
                rgb=shot[len(header):]
                expected=scale(color)
                if layout:
                    expected=panel_pixels(expected,layout["panel"])
                stats=None
                checked=480000
                badge=None
                if autofocus:
                    rows=[556*2400+i*2400 for i in range(24)]
                    badge_color=rgb[rows[0]:rows[0]+3]
                    colors={bytes.fromhex("19543a"):"on",bytes.fromhex("782b28"):"off"}
                    require(badge_color in colors,"falta el testigo de foco")
                    badge=colors[badge_color]
                    if focused is not None:
                        require(badge==("on" if focused else "off"),"testigo de foco incorrecto")
                    edited=bytearray(rgb)
                    for offset in rows:
                        require(rgb[offset:offset+3]==badge_color,"borde del testigo de foco")
                        edited[offset:offset+354]=expected[offset:offset+354]
                    visible=bytes(edited)
                    checked-=118*24
                else:
                    visible=rgb
                if live_events:
                    edited=bytearray(visible)
                    for y in range(550,594):
                        start=(800*y+128)*3
                        end=(800*y+576)*3
                        require(rgb[start:start+3]==bytes.fromhex("65edf2" if y==550 else "1a112a"),
                                "borde de Cabina Audio ausente")
                        edited[start:end]=expected[start:end]
                    visible=bytes(edited)
                    checked-=448*44
                if hud:
                    panel=[]
                    for y in range(42):
                        start=y*2400
                        cut=start+576*3
                        panel.append(rgb[start:cut])
                        require(rgb[cut:start+2400]==expected[cut:start+2400],"HUD sale de su recorte")
                    require(visible[42*2400:]==expected[42*2400:],"HUD cambia pixeles del juego")
                    panel=b"".join(panel)
                    colors=set(panel[i:i+3] for i in range(0,len(panel),3))
                    require({bytes.fromhex("10181f"),bytes.fromhex("f0f3f5")}<=colors
                            and len(colors)>=3,"panel MangoHud invisible o sin FPS")
                    stats=hud_probe(receipt)
                    checked-=576*42
                else:
                    require(visible==expected,"VGA no coincide con el cuadro completo del motor")
                (case/(name+"-vga.png")).write_bytes(png(rgb,800,600))
                return dict(ready=receipt,rgb_sha256=sha256(rgb),pixels_verified=checked,hud=stats,badge=badge,scanout=scanout_probe(receipt),compositor=layout)
            finally:
                m.command("cont")
                time.sleep(.035)
        raise ValueError("sin recibo VGA estable")

    initial=wait("MAP01 inicial",lambda s:s["phase"]==3 and s["ready"]>=64,35)
    tries=time.monotonic()+8
    while time.monotonic()<tries:
        state=regs()
        idle=f'RIP={H+l["device_resume"]:016x}'
        if "HLT=1" in state and idle in state:
            m.command("stop")
            try:
                state=regs()
                if "HLT=1" in state and idle in state:
                    mapped=verify_maps(ram,base,l,entries,plan.get("scanout",False))
                    break
            finally:
                m.command("cont")
        time.sleep(.003)
    else:
        raise ValueError("sin ventana estable para verificar la PD del driver")
    before=frame("map01-inicio",initial,True if autofocus else None)
    keys_at_start=0
    focus_proof=None
    if autofocus:
        require(initial["focus"]==1,"falta el foco inicial interactivo")
        # La primera tecla de juego es W. No se manda F4 ni un clic al invitado.
        observed_start=time.perf_counter_ns()
        send(key("w",True))
        moved=wait("W inicial",lambda s:s["events"][0]==1 and s["pose"][:2]!=initial["pose"][:2])
        observed_ms=round((time.perf_counter_ns()-observed_start)/1e6,2)
        send(key("f5",True))
        off=wait("F5 suelta W",lambda s:s["focus"]==0 and s["events"]==[2,0]
                 and s["ready"]>moved["ready"])
        released=frame("foco-suelto",off,False)
        send(key("w",False))
        wait("W arriba sin foco",lambda s:s["last_word"]==0x1001a)
        send(key("f5",False))
        wait("F5 arriba",lambda s:s["last_word"]==0x1003e)
        initial=wait("reposo inicial",lambda s:s["frames"]>=off["frames"]+64)
        keys_at_start=2
        focus_proof=dict(first_key="W",no_f4=True,active=before["badge"],released=released["badge"],
                         qmp_to_observed_movement_ms=observed_ms)
    clock_proof=None
    if clock and not (plan.get("ac97_single_clip") or plan.get("ac97_queue")):
        quiet=sample_rate()
        burst=sample_rate(burst=True)
        require(abs(quiet["game_tics_per_second"]-burst["game_tics_per_second"])<=4,
                "USB cambio el ritmo de simulacion")
        clock_proof=dict(renderless_ticks=game_clock()["renderless_ticks"],quiet=quiet,burst=burst)
        print("QEMU reloj/USB",clock_proof,flush=True)
        time.sleep(.15) # Terminar de drenar el ultimo informe en la sesion sin foco.
    send(key("f4",True))
    focus=wait("foco",lambda s:s["focus"]==1)
    send(key("f4",False))
    wait("f4 arriba",lambda s:s["last_word"]==0x1003d)
    send(key("w",True))
    walking=wait("avance",lambda s:s["events"][0]==keys_at_start+1 and s["pose"][:2]!=initial["pose"][:2])
    wait("avance sostenido",lambda s:s["frames"]>=walking["frames"]+8)
    send(key("meta_l",True))
    blur=wait("liberacion",lambda s:s["focus"]==0 and s["events"]==[keys_at_start+2,0])
    stopped=wait("inercia",lambda s:s["frames"]>=blur["frames"]+47)
    if clock:
        # Cuadros y tics ya no son equivalentes: exigir reposo observado.
        for attempt in range(6):
            calm=wait("reposo",lambda s:s["frames"]>=stopped["frames"]+8)
            if calm["pose"]==stopped["pose"]:
                stopped=calm
                break
            stopped=calm
        else:
            raise ValueError("el jugador no quedo en reposo: "+str(stopped))
    send(move(43,0))
    silent=wait("raton sin foco",lambda s:s["last_word"]==0x3002b and s["frames"]>=stopped["frames"]+3)
    require(silent["pose"]==stopped["pose"] and silent["events"]==[keys_at_start+2,0],
            f"recibio datos sin foco: {silent} frente a {stopped}")
    send(key("w",False))
    wait("w arriba",lambda s:s["last_word"]==0x1001a)
    send(key("meta_l",False))
    wait("super arriba",lambda s:s["last_word"]==0x100e3)
    send(key("f4",True))
    wait("recupero foco",lambda s:s["focus"]==1)
    send(key("f4",False))
    wait("f4 arriba de nuevo",lambda s:s["last_word"]==0x1003d)
    send(move(-19,0))
    turned=wait("giro",lambda s:s["events"]==[keys_at_start+2,1] and s["pose"][2]!=silent["pose"][2])
    require(turned["pose"][:2]==stopped["pose"][:2],"giro horizontal traslado al jugador")
    end=wait("cuadro final",lambda s:s["ready"]>=turned["frames"]+3)
    after=frame("map01-giro",end)
    require(before["rgb_sha256"]!=after["rgb_sha256"],"cuadros sin diferencia")
    if hud:
        require(after["hud"]["ticks"]>before["hud"]["ticks"] and after["hud"]["p99_us"]>0,
                "reloj sin avance o P99 todavia no disponible")
    audio_proof=None
    if audio:
        def audio_fields():
            where=base+l["doom_data"]+marks["bmo_audio_witness"]-segment["va"]
            return struct.unpack("<18Q",ram(where,144))
        control=base+l["doom_data"]+marks["bmo_audio_track_controls"]-segment["va"]
        states=[]
        for name,expected in (("f9",1),("f10",3),("f9",2),("f10",0)):
            send(key(name,True))
            wait(name,lambda state:struct.unpack("<I",ram(control,4))[0]==expected)
            send(key(name,False))
            states.append(expected)
        require(not audio_fields()[0],"disparo antes de la entrada USB")
        if live_events:
            require(audio_events()==((0,)*5,)*2,"Cabina invento una voz antes de la entrada")
        if plan.get("ac97_queue"):
            from tools.doom.doom_ac97_queue import observe_queue
            m.command("human-monitor-command",**{"command-line":"trace-event pci_cfg_write on"})
            retry=plan.get("ac97_recover",False)
            def voice_finished():
                return any(v[0]==1 and v[2]==4 for v in audio_events())
            output=observe_queue(case,ram,base,l,pointer,snapshot,send,key,audio_fields,hold_ac97_irq,
                                 voice_finished if retry else None,revoke=revoke_ac97,mask_ack=mask_ac97_ack)
            require((case/"debug.log").read_bytes()==(b"KDZ" if mask_ac97_ack else b"K")
                    and not m.memory(H+l["last_fault"]),
                    "el invitado fallo durante la cola AC97")
            return dict(ac97_queue=output,initial=initial)
        if plan.get("ac97_single_clip"):
            from tools.doom.doom_ac97_live import evidence
            def status():
                return struct.unpack("<5Q",ram(pointer("ac97"),40))
            data=base+l["doom_data"]
            source=data+marks["bmo_audio_capture"]-segment["va"]
            m.command("human-monitor-command",**{"command-line":"trace-event pci_cfg_write on"})
            output=evidence(case,ram,base,l,data,source,status,snapshot,send,key,audio_fields)
            require((case/"debug.log").read_bytes()==b"K" and not m.memory(H+l["last_fault"]),
                    "invitado fallo con salida AC97")
            output["_addresses"]=[source,base+l["ac97_bdl"]]
            return dict(ac97=output,initial=initial,clock=clock_proof)
        if recovery_test:
            from tools.doom.doom_audio_recovery import run_recovery
            require(live_events and clock and hud,"recuperacion requiere audio, reloj y HUD")
            def game_sample():
                pose=struct.unpack("<ii5I",ram(pointer("input_pose"),28))
                keys=struct.unpack("<2I",ram(pointer("input_events"),8))[0]
                return dict(pose=list(pose[:3]),keys=keys,frames=count_frames())
            def count_frames():
                return int.from_bytes(ram(pointer("frames_after_create"),4),"little")
            def health():
                addr=base+l["doom_data"]+marks["bmo_mango_witness"]-segment["va"]
                ticks,prior,duration,count,total,fps,p95,p99,seq,rejected=struct.unpack("<10Q",ram(addr,80))
                require(ticks>prior>0 and 20<=count<=120 and p99>=p95>0 and not rejected,
                        "ventana HPET invalida")
                return dict(hpet_stamp=ticks,window_frames=count,p99_us=p99,frame_receipt=seq)
            bridge=Stream(m,case,base,l,plan)
            recovery=run_recovery(bridge,case,send,key,game_sample,health,count_frames)
            require((case/"debug.log").read_text("ascii")=="K" and m.memory(H+l["last_fault"])==0,
                    "el invitado fallo durante la recuperacion")
            return dict(audio_recovery=recovery,initial=initial,clock=clock_proof)
        if route_test:
            require(live_events,"el ensayo requiere Cabina Audio")
            bridge=Stream(m,case,base,l,plan)
            result=probe_route(bridge,lambda:send(key("ctrl",True)),lambda:send(key("ctrl",False)),
                               lambda:int.from_bytes(ram(pointer("frames_after_create"),4),"little"))
            for phase in ("normal","waiting","lost"):
                print(format_route(result[phase]),flush=True)
            print("Cabina Ruta | rafaga:",result["burst"],flush=True)
            require((case/"debug.log").read_text("ascii")=="K" and m.memory(H+l["last_fault"])==0,
                    "fallo del invitado durante Ruta Audio")
            return dict(audio_route=result)
        send(key("ctrl",True))
        if stall_negative:
            marker=base+l["doom_data"]+marks["bmo_audio_pause_witness"]-segment["va"]
            def armed():
                return struct.unpack("<Q",ram(marker,8))[0]==1
            limit=time.monotonic()+3
            while not armed():
                require(time.monotonic()<limit,"control: el disparo nunca entro al atasco")
                time.sleep(.005)
            regs_a=regs()
            require("RIP=0000000000800010" in regs_a and "CPL=3" in regs_a,
                    "control: el motor no esta en el JMP fijo")
            frame_a=ram(pointer("frames_after_create"),4)
            ticks_a=m.memory(H+l["ticks"])
            count_a=audio_fields()[2]
            limit=time.monotonic()+2
            while m.memory(H+l["ticks"])-ticks_a<12:
                require(time.monotonic()<limit,"control: no avanzan las interrupciones")
                time.sleep(.004)
            ticks_observed=m.memory(H+l["ticks"])-ticks_a
            require(armed() and audio_fields()[1:3]==(0,count_a)
                    and ram(pointer("frames_after_create"),4)==frame_a,
                    "control negativo: el audio o el video avanzaron sin desvio")
            return dict(clock_interrupts=ticks_observed,pcm_blocks=0,video_advanced=False,
                        cpu_loop=True,dispatch=False)
        wait("disparo Doom",lambda state:audio_fields()[0]>=1)
        send(key("ctrl",False))
        meter_addr=base+l["doom_data"]+marks["bmo_audio_meter"]-segment["va"]
        meter_seen=0
        def capture_ready(_):
            nonlocal meter_seen
            packed,_,_=struct.unpack("<3Q",ram(meter_addr,24))
            meter_seen=max(meter_seen,packed&0xffffffff)
            return audio_fields()[1]==blocks
        wait("PCM del disparo",capture_ready)
        require(meter_seen>0,"el medidor de pistola no detecto el disparo")
        pause_proof=None
        if plan.get("audio_pause") or plan.get("audio_stall"):
            pause_addr=base+l["doom_data"]+marks["bmo_audio_pause_witness"]-segment["va"]
            def pause_words():
                return struct.unpack("<10Q",ram(pause_addr,80))
            wait("fin de pausa de audio",lambda state:pause_words()[0]==2)
            _,start,end,tic_a,tic_b,frame_a,frame_b,before_pcm,after_pcm,excluded=pause_words()
            require(50_000_000<=end-start==excluded and tic_a==tic_b and frame_a==frame_b
                    and before_pcm==0 and after_pcm==blocks,
                    "la pausa no congelo el juego o no proceso todo el audio")
            wait("video reanudado",lambda state:state["frames"]>frame_b)
            pause_proof=dict(game_ms=(end-start)/100000,tic=tic_a,video_frame=frame_a,
                             blocks_during_pause=after_pcm-before_pcm,resumed=True,separate_address_space=False)
            if plan.get("audio_stall"):
                spa=base+l["doom_data"]+marks["bmo_audio_stall_stacks"]-segment["va"]
                old_stack,new_stack=struct.unpack("<2Q",ram(spa,16))
                lo=plan["segments"][3]["va"]
                require(lo+0x4000==new_stack<old_stack<plan["stack_top"],
                        "pilas del motor y trabajador no separadas")
                pause_proof.update(cpu_loop=True,clock_preempted=True,private_stack=True)
        words=audio_fields()
        address=base+l["doom_data"]+marks["bmo_audio_capture"]-segment["va"]
        raw=ram(address,BYTES)
        audio_proof=verify_audio(raw,words,case,block_ms,plan.get("audio_gain",100),plan.get("audio_limit",False))
        order_addr=base+l["doom_data"]+marks["bmo_audio_first_order"]-segment["va"]
        order=ram(order_addr,8)
        asset,generation,voice,vol,pan,flags=struct.unpack("<2H4B",order)
        require((asset,generation,voice,flags)==(words[6],1,words[7]-1,0x10)
                and vol<=127 and pan<=254 and
                (vol*(254-pan)*256//(127*254),vol*pan*256//(127*254))==words[8:10],
                "orden de voz distinta a la que recibio el mezclador")
        audio_proof["voice_order"]=order.hex()
        audio_proof["track_controls"]=states
        audio_proof["observed_pistol_peak"]=meter_seen
        if pause_proof:
            audio_proof["game_pause"]=pause_proof
        # Tambien cotejar el primer paquete que se puede enviar a Windows.
        stream=Stream(m,case,base,l,plan)
        audio_proof["stream_blocks"]=stream.verify_capture(raw[:stream.chunk*stream.block_bytes])
        audio_proof["bridge_chunk_ms"]=stream.chunk*block_ms
        if live_events and not (plan.get("audio_pause") or plan.get("audio_stall")):
            first=wait("fin de voz 1",lambda s:audio_events()[0][2]==4)
            one,empty=audio_events()
            require(one[0:2]==(1,int.from_bytes(order,"little")) and empty==(0,)*5
                    and 0<one[3]<one[4] and audio_fields()[0]==1,
                    "primer recibo no corresponde al disparo")
            wait("listo para disparar otra vez",lambda s:s["frames"]>=first["frames"]+20)
            send(key("ctrl",True))
            wait("segundo disparo por USB",lambda s:audio_fields()[0]>=2)
            send(key("ctrl",False))
            done=wait("fin de voz 2",lambda s:audio_events()[1][2]==4)
            found,two=audio_events()
            require(found==one and two[:3]==(2,one[1],4) and one[4]<two[3]<two[4]
                    and audio_fields()[0]==2,"voces confundidas, duplicadas o no completadas")
            ready=wait("cuadro tras mezclar la segunda voz",lambda s:s["ready"]>=done["frames"]+3)
            shot=frame("cabina-audio-dos-voces",ready)
            rgb=(case/"cabina-audio-dos-voces.ppm").read_bytes().split(b"\n",3)[3]
            for y in (567,580):
                start=(y*800+304)*3
                require(rgb[start:start+6]==bytes.fromhex("d5cde4")*2,
                        "la fila no muestra el estado de la voz terminada")
            # La escucha no cambia el estado del motor. Despues de las dos voces,
            # la misma VM sigue aceptando movimiento y presentando cuadros.
            send(move(20,0))
            advanced=wait("giro despues del audio",lambda s:s["pose"][2]!=ready["pose"][2]
                          and s["ready"]>ready["ready"])
            require(audio_events()==(one,two) and audio_fields()[0]==2,"recibo duplicado tras el giro")
            audio_proof["cabina_live"]=dict(events=[dict(id=e[0],order=f"{e[1]:016x}",
                state="completed",first_pcm_block=e[3],last_pcm_block=e[4]) for e in (one,two)],
                screen=shot["rgb_sha256"],game_kept_running=advanced["ready"]>ready["ready"],
                scope="same_guest_mixer_not_isolated")
    if plan.get("scanout"):
        send(key("f5",True))
        wait("F5 devuelve foco",lambda s:s["focus"]==0 and s["last_word"]==0x1013e)
        send(key("f5",False))
        wait("f5 arriba",lambda s:s["last_word"]==0x1003e)
    compositor_proof=None
    if compositor:
        def action(key_name,code):
            send(key(key_name,True))
            snap=wait(key_name,lambda s:s["last_word"]==0x10100+code
                      and layout_state()["command"]==code and layout_state()["command_frame"]<=s["ready"])
            proof=layout_state()
            send(key(key_name,False))
            wait(key_name+" arriba",lambda s:s["last_word"]==0x10000+code)
            return proof,snap
        moved_panel,snap=action("f6",0x3f)
        require(moved_panel["panel"]==1 and moved_panel["previous_front"]==moved_panel["next_front"]
                and moved_panel["command_submitted_game"]==0
                and (moved_panel["rows"]<160 if dirty_rows else moved_panel["rows"]==600),
                "mover el panel no fue una composicion independiente")
        moved_shot=frame("panel-movido",snap,False if autofocus else None)
        hidden,snap=action("f7",0x40)
        require(hidden["hidden"]==1 and hidden["panel"]==1 and hidden["generation"]==2
                and hidden["stale_rejected"]==1 and hidden["game_receipts"]>=moved_panel["game_receipts"],
                "no se retiro limpiamente la superficie de Doom")
        hidden_shot=frame("panel-sin-doom",snap)
        require(hidden_shot["compositor"]["hidden"]==1,"la superficie retirada sigue visible")
        reopened,snap=action("f8",0x41)
        require(reopened["hidden"]==0 and reopened["panel"]==1 and reopened["generation"]==2
                and reopened["command_submitted_game"]==1
                and reopened["game_receipts"]>hidden["game_receipts"],"no reabrio una superficie nueva")
        final_shot=frame("panel-y-doom",snap,True if autofocus else None)
        compositor_proof=dict(move=moved_panel,hidden=hidden,reopened=reopened,
                              game_buffer_bytes=2*640*400*4,
                              screenshots=[moved_shot,hidden_shot,final_shot])
    total=m.memory(H+l["sent"])
    require(total==m.memory(H+l["received"]) and total>=13
            and m.memory(H+l["last_fault"])==0,"balance USB")
    return dict(initial=initial,focus=focus,walking=walking,blur=blur,stopped=stopped,
        silent=silent,turned=turned,frames=[before,after],sent=total,received=total,pte_count=mapped,clock=clock_proof,autofocus=focus_proof,compositor=compositor_proof,audio=audio_proof)


def panel_pixels(rgb,position):
    require(position in (0,1),"posicion del segundo panel")
    frame=bytearray(rgb)
    x0=(664,586)[position]
    colors={name:bytes.fromhex(value) for name,value in (
        ("bg","23323a"),("rim","93d7bf"),("title","305a62"),("bar","68bd86"),("base","d0b15d"))}
    for row in range(46):
        off=((128+row)*800+x0)*3
        for x in range(112):
            kind="rim" if row in (0,1,44,45) or x in (0,1,110,111) else (
                "title" if row<13 else "bar" if 19<=row<24 and 8<=x<92 else
                "base" if 31<=row<35 and 8<=x<70 else "bg")
            frame[off+3*x:off+3*x+3]=colors[kind]
    return bytes(frame)


def scale(rgb):
    """Oraculo de la salida: 800x500 centrados en un lienzo negro 800x600."""
    def row(y):
        off=(y*400//500)*640*3
        return b"".join(rgb[off+x:off+x+3] for x in columns)
    border=bytes(50*800*3)
    columns=[(x*640//800)*3 for x in range(800)]
    return border+b"".join(row(y) for y in range(500))+border


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--elf",type=Path,help="Usar un ELF usb-live de este mismo banco")
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--video",action="store_true",help="Verificar la salida VGA via QMP")
    mode.add_argument("--show",action="store_true",help="Jugar en la ventana QEMU (F4 enfoca, F5 suelta)")
    p.add_argument("--hud",action="store_true",help="Telemetria MangoHud por recibos HPET")
    p.add_argument("--clock",action="store_true",help="Reloj monotonico HPET y prueba de ritmo USB")
    p.add_argument("--autofocus",action="store_true",help="Verificar el foco inicial de la ventana de juego")
    p.add_argument("--full-rows",action="store_true",help="Referencia: volver a enviar 600 filas por cuadro")
    p.add_argument("--compositor",action="store_true",help="Dos superficies y recibos de doble bufer")
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--audio",dest="audio",action="store_const",const=5,default=0,
                      help="Capturar PCM con reloj Rust y bloques de 5 ms; requiere --clock")
    mode.add_argument("--audio-1ms",dest="audio",action="store_const",const=1,
                      help="Capturar PCM con reloj Rust y bloques de 1 ms; requiere --clock")
    pause=p.add_mutually_exclusive_group()
    pause.add_argument("--stall-audio-test",action="store_true",
                       help="Atasco sin cesion: el temporizador entra al mezclador en otra pila")
    pause.add_argument("--pause-audio-test",action="store_true",
                   help="Pausar el motor 500 ms tras el primer disparo; requiere --audio --clock")
    p.add_argument("--replay-isolated",action="store_true",help="Repetir la orden real en otra VM con audio aislado")
    p.add_argument("--meter",action="store_true",help="Medidores por pista y recortes en la consola; requiere --listen")
    p.add_argument("--limit",action="store_true",help="Limitar picos stereo; requiere audio")
    p.add_argument("--block-ms",type=int,choices=range(1,6),
                   help="Bloque PCM fijo del invitado; requiere --listen o --audio")
    p.add_argument("--gain",type=int,default=100,help="Ganancia maestra 0..500%%; requiere audio")
    p.add_argument("--listen",action="store_true",help="Enviar PCM de QEMU a Windows; requiere --show --clock")
    route_mode=p.add_mutually_exclusive_group()
    route_mode.add_argument("--audio-route",action="store_true",help="Mostrar Ruta Audio en esta consola con --listen")
    route_mode.add_argument("--audio-route-test",action="store_true",
                            help="Probar devolucion, espera y descarte con --audio --clock en Windows")
    route_mode.add_argument("--ac97-test",action="store_true",help="Un clip del juego por DMA AC97 en Q35")
    route_mode.add_argument("--audio-recovery-test",action="store_true",
                            help="Probar perdida y nueva captura PCM con Doom activo")
    route_mode.add_argument("--ac97-queue-test",action="store_true",help="Cola circular AC97 liberada por IRQ")
    route_mode.add_argument("--ac97-recover-test",action="store_true",help="Recuperar la cola AC97 tras perder IRQ")
    p.add_argument("--ac97-revoke-dma",action="store_true",help="Retirar hojas y esperar AMD-Vi antes de reabrir")
    p.add_argument("--ac97-no-retire-ack",action="store_true",help="Control DMA: no escribir el acuse de retiro")
    p.add_argument("--ac97-hold-irq",action="store_true",help="Control: DMA listo, sin devolucion IRQ")
    args=p.parse_args()
    if args.ac97_no_retire_ack and not args.ac97_revoke_dma:
        p.error("--ac97-no-retire-ack requiere --ac97-revoke-dma")
    if args.ac97_revoke_dma and not args.ac97_recover_test:
        p.error("--ac97-revoke-dma requiere --ac97-recover-test")
    if args.ac97_hold_irq and not args.ac97_queue_test:
        p.error("--ac97-hold-irq requiere --ac97-queue-test")
    queue=args.ac97_queue_test or args.ac97_recover_test
    ac97=args.ac97_test or queue
    if ac97 and (args.audio!=5 or args.block_ms not in (None,5) or not args.clock or args.show or args.hud
            or args.replay_isolated or args.pause_audio_test or args.stall_audio_test or args.gain!=100 or args.limit):
        p.error("AC97 requiere --audio --clock a 100%, sin HUD ni otros ensayos")
    if args.audio_recovery_test and (not args.audio or not args.clock or not args.hud or args.show
            or args.replay_isolated or args.pause_audio_test or args.stall_audio_test or args.gain==0):
        p.error("--audio-recovery-test requiere --audio --clock --hud sin otros ensayos")
    if args.audio_route and not args.listen:
        p.error("--audio-route requiere --listen")
    if args.audio_route_test and (not args.audio or args.show or args.replay_isolated or
                                   args.pause_audio_test or args.stall_audio_test):
        p.error("--audio-route-test requiere --audio --clock sin otros ensayos de audio")
    if not 0<=args.gain<=500 or (args.gain!=100 and not (args.listen or args.audio)):
        p.error("--gain admite 0 a 500 en modos de audio")
    if args.listen:
        if not (args.show and args.clock and not args.audio):
            p.error("--listen exige --show --clock sin perfil de captura")
        args.audio=args.block_ms or 5
    elif args.audio and (args.show or not args.clock):
        p.error("--audio y --audio-1ms son bancos sin ventana; requieren --clock")
    if args.block_ms is not None and not args.listen:
        if not args.audio or (args.audio==1 and args.block_ms!=1):
            p.error("--block-ms requiere --listen o --audio; --audio-1ms queda fijo")
        args.audio=args.block_ms
    if args.replay_isolated and (not args.audio or args.show or args.gain!=100 or args.limit):
        p.error("--replay-isolated exige --audio --clock a 100% y sin limitador")
    if args.meter and not args.listen:
        p.error("--meter requiere --listen")
    if args.limit and not args.audio:
        p.error("--limit requiere --listen o --audio")
    if (args.pause_audio_test or args.stall_audio_test) and (not args.audio or args.show or args.autofocus):
        p.error("las pruebas de pausa/atasco requieren --audio, sin --show ni --autofocus")
    if args.stall_audio_test and args.hud:
        p.error("--stall-audio-test usa el perfil sin --hud")
    autofocus=args.autofocus or args.show
    video=args.video or args.show or args.hud or args.clock or autofocus or args.compositor
    require(video or not args.full_rows,"--full-rows requiere salida de video")
    folder=Path(tempfile.mkdtemp(prefix="doom-usb-live-",dir=ROOT/"build/host")).relative_to(ROOT)
    print(folder,flush=True)
    app=args.elf
    if app is None:
        out=folder/"app"
        out.mkdir()
        launch(out.resolve(),usb_live=True,video=video,hud=args.hud,clock=args.clock,
               autofocus=autofocus,full_rows=args.full_rows,compositor=args.compositor,audio=args.audio,audio_gain=args.gain,
               audio_pause=args.pause_audio_test,audio_limit=args.limit,audio_stall=args.stall_audio_test,ac97=args.ac97_test,
               ac97_queue=queue,ac97_recover=args.ac97_recover_test)
        app=out/"doom.elf"
    plan=json.loads(app.with_name("loader.json").read_bytes())
    require(plan["keys"]=="usb" and bool(plan.get("scanout"))==video
            and bool(plan.get("mango_hud"))==args.hud and bool(plan.get("game_clock"))==args.clock,
            "ELF de otro modo")
    require(plan.get("audio_block_ms",0)==args.audio and plan.get("audio_gain",100)==args.gain,
            "ELF de otro modo de audio o ganancia")
    require(bool(plan.get("audio_pause"))==args.pause_audio_test and
            bool(plan.get("audio_stall"))==args.stall_audio_test,"ELF de otro modo de pausa o atasco")
    require(bool(plan.get("audio_limit"))==args.limit,"ELF de otro modo de limitador")
    require(not args.audio or plan.get("audio_stream_version")==4,
            "ELF de audio anterior al flujo 1..5 ms; reconstruir sin --elf")
    require(not (args.audio_route or args.audio_route_test or args.audio_recovery_test) or plan.get("audio_events_version") in (2,3),
            "ELF sin recibos de Cabina Audio: reconstruir sin --elf")
    require(bool(plan.get("ac97_single_clip"))==args.ac97_test and
            bool(plan.get("ac97_queue"))==queue and
            bool(plan.get("ac97_recover"))==args.ac97_recover_test,"ELF de otro proveedor AC97")
    require(bool(plan.get("compositor"))==args.compositor,"ELF de otro compositor")
    require(bool(plan.get("autofocus"))==autofocus,"ELF de otro modo de foco")
    require(bool(plan.get("dirty_rows"))==(video and not args.full_rows),"ELF de otro modo de filas")
    blob,l,entries,rx=image(folder/"kernel",app,plan,video=video,hud=args.hud,clock=args.clock,
                            hold_irq=args.ac97_hold_irq,revoke=args.ac97_revoke_dma,mask_ack=args.ac97_no_retire_ack)
    print("RX",rx,flush=True)
    if args.show:
        print("Entrada activa al inicio. F5 o Super liberan; F4 reactiva. Cierra QEMU para salir.",flush=True)
        if plan.get("audio_events_version") in (1,2,3):
            print("Cabina Audio: las dos ultimas voces de pistola aparecen debajo del juego.",flush=True)
        if args.listen:
            print(f"Audio: bloque fijo de {args.audio} ms, ganancia {args.gain}%. F9 pistola, F10 otros.",flush=True)
            if args.limit:
                print("Limitador stereo activo.",flush=True)
            elif args.gain>100:
                print("Ganancia superior a 100%: algunos picos pueden saturar.",flush=True)
        if args.compositor:
            print("F6 mueve el panel; F7 retira Doom; F8 vuelve a mostrarlo.",flush=True)
        listener=(lambda m,c,p:listen(m,c,p,l,plan,RAM,meter=args.meter,show_route=args.audio_route)) if args.listen else None
        boot((folder/"live").resolve(),blob,listener,configure_machine=machine,
             interactive=True,interactive_title="BMO-X2_R / Freedoom Q35")
        return
    def active_machine(a,n,b):
        machine(a,n,b)
        if ac97:
            slot="0a.0" if queue else "1b.0"
            i=a.index("amd-iommu,dma-remap=on")+1
            a[i:i]=["-device",f"AC97,addr={slot},audiodev=capture",
                "-audiodev","wav,id=capture,path=ac97.wav,out.frequency=48000,out.channels=2,out.format=s16"]
        return a
    result=boot((folder/"run").resolve(),blob,lambda m,c,p:observe(m,c,l,entries,plan,p,route_test=args.audio_route_test,
                                                recovery_test=args.audio_recovery_test,hold_ac97_irq=args.ac97_hold_irq,
                                                revoke_ac97=args.ac97_revoke_dma,mask_ac97_ack=args.ac97_no_retire_ack),
                configure_machine=active_machine)
    report=dict(state="qemu",same_boot=True,real_usb_model=True,engine_cpl=3,scanout=video,
        dirty_rows=plan.get("dirty_rows",False),simulated_clock=not args.clock,game_clock=plan.get("game_clock"),mango_hud=plan.get("mango_hud"),rx_critical=rx[0],rx_aux=rx[1],elf_sha256=sha256(blob),result=result)
    if args.stall_audio_test:
        negative,nl,ne,_=image(folder/"kernel-negative",app,plan,video=video,hud=args.hud,
                               clock=args.clock,stall_redirect=False)
        report["stall_negative"]=boot((folder/"run-negative").resolve(),negative,
            lambda m,c,p:observe(m,c,nl,ne,plan,p,stall_negative=True),configure_machine=machine)
        print("GREEN control sin desvio:",report["stall_negative"],flush=True)
    if args.ac97_test:
        from tools.doom.doom_ac97_live import check_output
        proof=result["ac97"]
        check_output(folder/"run",proof,*proof.pop("_addresses"))
    if queue:
        from tools.doom.doom_ac97_queue import verify_output
        proof=result["ac97_queue"]
        verify_output(folder/"run",proof,*proof.pop("_addresses"),hold_irq=args.ac97_hold_irq,
                      recover=args.ac97_recover_test,mask_ack=args.ac97_no_retire_ack)
    report_path=folder/"report.json"
    report_path.write_text(json.dumps(report,indent=2)+"\n","ascii")
    if args.replay_isolated:
        subprocess.run([sys.executable,"-B","-m","tools","audio_pair","--isolated-voice",
                        "--from-doom",report_path],cwd=ROOT,check=True)
    print("GREEN Q35: Doom en CPL3 avanza, para y gira con USB vivo en el mismo arranque.")
    if args.audio_recovery_test:
        print("GREEN Q35: voz descartada no reaparece; Doom responde y el siguiente PCM coincide.")
        return
    if queue:
        if args.ac97_no_retire_ack:
            print("GREEN AMD-Vi: sin acuse, ninguna ventana nueva ni reutilizacion.")
        elif args.ac97_revoke_dma:
            print("GREEN AMD-Vi: ambas generaciones retiradas; sonido nuevo en la misma partida.")
        elif args.ac97_recover_test:
            print("GREEN AC97: la partida conserva audio nuevo tras perder IRQ; no repite PCM viejo.")
        elif args.ac97_hold_irq:
            print("GREEN AC97: sin IRQ no se devolvio ni se reutilizo ningun periodo.")
        else:
            print("GREEN AC97: cola circular de Freedoom con devoluciones por IRQ.")
        return
    if args.ac97_test:
        print("GREEN AC97: el clip en vivo pasa por DMA bajo AMD-Vi y Doom sigue activo.")
        return
    if args.audio_route_test:
        print("GREEN Cabina Ruta: Windows devolvio la primera voz; la segunda quedo pendiente y luego se descarto.")
        return
    if video:
        print("GREEN filas VGA:",result["frames"][-1]["scanout"])
    if args.audio:
        print("GREEN audio: disparo PCM de Doom en Ring 3.",result["audio"])
    if args.compositor:
        print("GREEN compositor: mover el segundo panel uso",result["compositor"]["move"]["rows"],"filas sin reenviar Doom.")
    if autofocus:
        print("GREEN INPUT ON/OFF: W inicial funciona sin F4.",result["autofocus"])
    if args.clock:
        print("GREEN reloj: Doom mantiene el ritmo con y sin USB.",result["clock"])
    if args.hud:
        print("GREEN MangoHud: HPET medido, pixeles del juego intactos.",result["frames"][-1]["hud"])
    elif video:
        print("GREEN VGA: 480000 pixeles cotejados en cada cuadro; sin flip atomico.")


if __name__=="__main__":
    main()
