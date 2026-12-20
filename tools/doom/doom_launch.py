"""Enlace ELF64 de Doom y plan de carga; no ejecuta el motor."""
import argparse
import json
import struct
import tempfile
from pathlib import Path

from tools.doom.doom_abi import symbols
from tools.doom.doom_elf import ARCHIVE, ELF, build
from tools.doom.doom_host import IWAD
from tools.doom.native_c import compile_guest
from tools.platform.platform_contract import LLVM, PAGE, ROOT, require, run, sha256

PH=struct.Struct("<II6Q")
WAD=0x04000000
WAD_BYTES=28787748
HEAP=16*1024*1024
STACK=128*1024
RING3=0x00400000


def upper(n):
    return (n+PAGE-1)&-PAGE


def inspect(raw,ring3=RING3):
    require(len(raw)>=64+4*PH.size and raw.startswith(ELF),"cabecera ELF64 LE")
    etype,machine,version,entry,table,_,flags,eh,ph_size,ph_num=struct.unpack_from("<HHIQQQIHHH",raw,16)
    require((etype,machine,version,flags,eh,ph_size,ph_num)==(2,62,1,0,64,PH.size,4)
            and table==64,"solo ET_EXEC x86-64 con cuatro PT_LOAD")
    slots=[]
    prev=ring3
    last_file=64+ph_num*ph_size
    for i,wanted in enumerate((5,4,6,6)):
        kind,f,off,va,pa,size,mem,align=PH.unpack_from(raw,table+i*ph_size)
        stop=va+upper(mem)
        require((kind,f,align)==(1,wanted,PAGE) and pa==va and va%PAGE==off%PAGE==0,
                "tipo o permiso de segmento")
        require(prev<=va<stop<WAD and 0<=size<=mem and off+size<=len(raw),"rango de segmento")
        if size:
            require(last_file<=off,"rango de archivo solapado")
            last_file=off+size
        slots.append(dict(flags={5:"RX",4:"R/NX",6:"RW/NX"}[f],va=va,offset=off,
                          file_bytes=size,mem_bytes=mem,pages=upper(mem)//PAGE,zero_bytes=upper(mem)-size))
        prev=stop
    text,ro,data,stack=slots
    require(text["va"]==ring3 and ring3<=entry<ring3+text["file_bytes"],"RIP fuera del codigo")
    require(ro["file_bytes"] and data["file_bytes"] and data["zero_bytes"]>=HEAP,
            "ausencia de constantes o heap")
    require(stack["file_bytes"]==0 and stack["mem_bytes"]==STACK
            and stack["va"]==data["va"]+upper(data["mem_bytes"])+PAGE,"pila o guarda")
    return dict(entry=entry,segments=slots,stack_top=stack["va"]+STACK,
                stack_guard=stack["va"]-PAGE,iwad=dict(va=WAD,bytes=WAD_BYTES,flags="R/NX",sha256=IWAD))


def rejects(raw,ring3=RING3):
    def change(at,fmt,value):
        modified=bytearray(raw)
        struct.pack_into(fmt,modified,at,value)
        return modified
    tests={
        "writable_exec":change(64+4,"<I",7),
        "dynamic":change(64,"<I",2),
        "entry_inside_wad":change(24,"<Q",WAD),
        "invalid_file_range":change(64+32,"<Q",len(raw)+PAGE),
    }
    overlap=change(64+PH.size+16,"<Q",ring3)
    struct.pack_into("<Q",overlap,64+PH.size+24,ring3)
    tests["overlap"]=overlap
    data_va,=struct.unpack_from("<Q",raw,64+2*PH.size+16)
    data_mem,=struct.unpack_from("<Q",raw,64+2*PH.size+40)
    bad=change(64+3*PH.size+16,"<Q",data_va+upper(data_mem))
    struct.pack_into("<Q",bad,64+3*PH.size+24,data_va+upper(data_mem))
    tests["stack_without_guard"]=bad
    for name,blob in tests.items():
        try:
            inspect(blob,ring3)
        except ValueError:
            continue
        raise ValueError("control aceptado: "+name)
    return sorted(tests)


def usb_replay(report):
    # Datos de prueba, nunca autoridad. Seleccionar solo las tres marcas de
    # entrada que entiende este banco; no se ensamblan cadenas del reporte.
    rows={row["name"]:row for row in report["events"]}
    require(report["state"]=="qemu" and report["input_adapter_in_guest"] is True,
            "se esperaba evidencia del adaptador Q35")
    walk,blur,turn=(rows[name] for name in ("walk","mouse_while_blurred","turn_again"))
    require(walk["usb_word"]==0x1011a and walk["route"]==3 and walk["keys"]==[0x1ad],
            "W USB no llego al adaptador")
    for row,route in ((blur,0),(turn,3)):
        require(type(row["usb_word"]) is int and row["usb_word"]>>16==3
                and row["usb_word"]&255 and row["route"]==route,"movimiento USB")
    require(blur["mouse"]==0 and turn["usb_word"]&0xff00==0
            and turn["mouse"]>>56==1,"foco USB o prueba de giro no horizontal")
    return dict(WALK=walk["usb_word"],BLURRED=blur["usb_word"],TURN=turn["usb_word"])


def launch(folder,headers=ARCHIVE,usb_report=None,usb_live=False,video=False,hud=False,clock=False,autofocus=False,full_rows=False,compositor=False,audio=0,audio_gain=100,audio_pause=False,audio_limit=False,audio_stall=False,paired=False,ac97=False,ac97_queue=False,ac97_recover=False,pair_flow=False,pair_restart=False):
    print(folder,flush=True)
    require(not audio or (usb_live and clock) or paired,"el audio necesita reloj HPET del invitado")
    require(not paired or (audio==5 and not (usb_live or video or clock or hud)),
            "SMP: solo productor sin pantalla ni USB")
    require(not ac97_recover or ac97_queue,"la reapertura requiere la cola AC97")
    require(not (ac97 and ac97_queue),"variantes AC97 excluyentes")
    require(not (ac97 or ac97_queue) or (usb_live and clock and audio==5 and not (audio_pause or audio_stall)),
            "AC97 requiere un banco USB con audio de 5 ms")
    require(not pair_flow or paired,"flujo requiere productor aislado")
    build(folder,headers,audio,audio_gain,audio_limit,paired,ac97,pair_flow)
    core=folder/"doomcore.o"
    boot_flags=["-DBMO_DOOM_TICKS=4096","-DBMO_DOOM_LIVE"] if usb_live else []
    if clock:
        boot_flags.append("-DBMO_DOOM_CLOCK")
    if audio:
        boot_flags.append("-DBMO_DOOM_AUDIO")
    if autofocus or pair_flow:
        boot_flags.append("-DBMO_DOOM_INTERACTIVE")
    boot=compile_guest(folder,"tools/doom/doom_boot.c","-ffunction-sections","-fdata-sections",*boot_flags)
    require((not video or usb_live) and (not (hud or clock or autofocus or compositor) or video) and (not usb_report or not usb_live),
            "proveedores incompatibles")
    fixture_flags=["-DBMO_DOOM_VIDEO"] if video else []
    if full_rows:
        fixture_flags.append("-DBMO_DOOM_FULL_ROWS")
    if audio:
        fixture_flags.append("-DBMO_DOOM_AUDIO")
    if ac97:
        fixture_flags.append("-DBMO_DOOM_AC97")
    if ac97_queue:
        fixture_flags.append("-DBMO_DOOM_AC97_QUEUE")
    if ac97_recover:
        fixture_flags.append("-DBMO_DOOM_AC97_RECOVER")
    if audio_pause or audio_stall:
        require(audio and not autofocus and not (audio_pause and audio_stall),
                "pausa o atasco solo en el banco de audio sin ventana")
        fixture_flags.append("-DBMO_DOOM_AUDIO_PAUSE")
    if audio_stall:
        require(not hud,"la sonda de atasco necesita el perfil sin HUD")
        fixture_flags.append("-DBMO_DOOM_AUDIO_STALL")
    if clock:
        fixture_flags.append("-DBMO_DOOM_CLOCK")
    if autofocus:
        fixture_flags.append("-DBMO_DOOM_AUTOFOCUS")
    hud_objects=[]
    if compositor:
        fixture_flags.append("-DBMO_DOOM_COMPOSITOR")
        hud_objects.append(compile_guest(folder,"ring3/desktop/surface/surface_pair.c",
                                         "-ffunction-sections","-fdata-sections"))
    if hud:
        fixture_flags.append("-DBMO_DOOM_HUD")
        hud_objects.append(compile_guest(folder,"ring3/telemetry/mango_contract.c",
                                         "-ffunction-sections","-fdata-sections"))
    if hud or (audio and video):
        overlay_flags=("-DBMO_CABINA_AUDIO_OVERLAY",) if audio and video else ()
        hud_objects.append(compile_guest(folder,"ring3/telemetry/mango_overlay.c",
                                         "-ffunction-sections","-fdata-sections",*overlay_flags))
    if usb_report is not None:
        replay=usb_replay(json.loads(usb_report.read_bytes()))
        fixture_flags=[f"-DBMO_REPLAY_{name}={value}" for name,value in replay.items()]
    if pair_flow:
        fixture_flags.append("-DBMO_PAIRED_DOOM_FLOW")
    if pair_restart:
        fixture_flags.append("-DBMO_PAIRED_AUDIO_RESTART")
    provider=("tools/doom/doom_pair_runtime.c" if paired else
              "tools/doom/doom_live_runtime.c" if usb_live else "tools/doom/doom_boot_fixture.c")
    fixture=compile_guest(folder,provider,"-ffunction-sections","-fdata-sections",*fixture_flags)
    input_adapter=compile_guest(folder,"tools/doom/doom_input.c","-ffunction-sections","-fdata-sections")
    entry=folder/"entry.o"
    run("nasm","-f","elf64","-Wall","-w-reloc-rel-dword","-Werror",*((["-DBMO_DOOM_AUDIO_STALL=1"]) if audio_stall else []),"tools/doom/doom_start.asm","-o",entry)
    app=folder/"doom.elf"
    ring3=0x00800000 if usb_live or paired else RING3
    command=(LLVM/"ld.lld.exe","-m","elf_x86_64","-static","--no-undefined","--gc-sections",
             "-z","max-page-size=4096","--build-id=none","-T","tools/doom/doom_launch.ld",
             f"--defsym=doom_base={ring3}",entry,boot,fixture,input_adapter,*hud_objects,core)
    second=folder/"repeat.elf"
    run(*command,"-o",app)
    run(*command,"-o",second)
    require(not symbols([app]),"sin proveedor de enlace")
    raw=app.read_bytes()
    require(raw==second.read_bytes(),"enlace no reproducible")
    spec=inspect(raw,ring3)
    rejected=rejects(raw,ring3)
    for area in spec["segments"]:
        addr,off,n=area["va"],area["offset"],area["file_bytes"]
        if n:
            name=f"load-{addr:08x}.bin"
            payload=raw[off:off+n]
            (folder/name).write_bytes(payload)
            area["payload"]=name
            area["payload_sha256"]=sha256(payload)
    nm=run(LLVM/"llvm-nm.exe","--defined-only","--format=posix",app)
    syms={parts[0]:int(parts[2],16) for ln in nm.splitlines() if len(parts:=ln.split())>=3}
    require(syms["__doom_heap_end"]-syms["__doom_heap_start"]==HEAP and
            syms["__doom_stack_top"]==spec["stack_top"] and syms["_start"]==spec["entry"] and
            "doomgeneric_Create" in syms,"simbolos de arranque")
    if paired:
        info=dict(**spec,sha256=sha256(raw),witnesses={"bmo_pair_game":syms["bmo_pair_game"],
                  "bmo_doom_boot_phase":syms["bmo_doom_boot_phase"]})
        if pair_restart:
            info["witnesses"]["bmo_pair_restart"]=syms["bmo_pair_restart"]
        (folder/"loader.json").write_text(json.dumps(info,indent=2)+"\n","ascii",newline="\n")
        return
    evidence={name:syms[name] for name in ("bmo_doom_boot_phase","bmo_doom_frame_ready",
              "bmo_doom_frame_probe","bmo_doom_exit_probe","bmo_doom_frames_after_create",
              "bmo_doom_input_events","bmo_doom_input_pose")}
    info=dict(state="host",format="ELF64 ET_EXEC x86-64",fixture=True,executed_in_bmo=False,
              autofocus=autofocus,compositor=compositor,dirty_rows=video and not full_rows,
              simulated_clock=not clock,keys="usb" if usb_live else "replay",scanout=video,stack_bytes=STACK,heap_bytes=HEAP,needs_sse2=True,
              **spec,negative_controls=rejected,witnesses=evidence,sha256=sha256(raw))
    if video:
        evidence["bmo_scanout_witness"]=syms["bmo_scanout_witness"]
    if audio:
        evidence["bmo_audio_witness"]=syms["bmo_audio_witness"]
        evidence["bmo_audio_capture"]=syms["bmo_audio_capture"]
        evidence["bmo_audio_track_controls"]=syms["bmo_audio_track_controls"]
        evidence["bmo_audio_meter"]=syms["bmo_audio_meter"]
        info["audio"]="pcm-probe"
        info["audio_block_ms"]=audio
        info["audio_stream_version"]=4
        info["audio_events_version"]=3
        evidence["bmo_audio_events"]=syms["bmo_audio_events"]
        evidence["bmo_audio_first_order"]=syms["bmo_audio_first_order"]
        info["audio_limit"]=audio_limit
        info["audio_gain"]=audio_gain
        info["audio_pause"]=audio_pause
        info["audio_stall"]=audio_stall
        if ac97:
            evidence["bmo_doom_ac97"]=syms["bmo_doom_ac97"]
            info["ac97_single_clip"]=True
        if ac97_queue:
            info["ac97_queue"]=True
            if ac97_recover:
                info["ac97_recover"]=True
                evidence["bmo_doom_ac97_retry"]=syms["bmo_doom_ac97_retry"]
            for name in ("ac97_queue","ac97_dma","ac97_audit"):
                evidence["bmo_doom_"+name]=syms["bmo_doom_"+name]
        if audio_pause or audio_stall:
            evidence["bmo_audio_pause_witness"]=syms["bmo_audio_pause_witness"]
        if audio_stall:
            require(syms["bmo_doom_stall_enter"]==ring3+0x10
                    and syms["bmo_doom_stall_dispatch"]==ring3+0x30
                    and raw[spec["segments"][0]["offset"]+0x10:spec["segments"][0]["offset"]+0x12]
                    ==b"\xeb\xfe","entradas fijas de atasco y retorno")
            evidence["bmo_audio_stall_stacks"]=syms["bmo_audio_stall_stacks"]
        for key in ("stream","stream_head","stream_trigger"):
            name="bmo_audio_"+key
            evidence[name]=syms[name]
    if compositor:
        evidence["bmo_compositor_witness"]=syms["bmo_compositor_witness"]
    if clock:
        evidence["bmo_doom_clock_witness"]=syms["bmo_doom_clock_witness"]
        info["game_clock"]="hpet10ns"
    if hud:
        evidence["bmo_mango_witness"]=syms["bmo_mango_witness"]
        info["mango_hud"]="hpet10ns"
    if usb_report is not None:
        info["usb_replay"]=dict(receipt_sha256=sha256(usb_report.read_bytes()),words=replay)
    (folder/"loader.json").write_text(json.dumps(info,indent=2)+"\n","ascii",newline="\n")
    print("GREEN ELF ejecutable: RX, R/NX, RW/NX; pila con guarda; 16 MiB heap; 6 rechazos.")
    print("No ejecutado; reloj, teclado, video y salida son proveedores de banco.")
    return info


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--headers",type=Path,default=ARCHIVE)
    p.add_argument("--usb-report",type=Path,help="Reproducir evidencia del banco USB Q35")
    args=p.parse_args()
    folder=Path(tempfile.mkdtemp(prefix="doom-launch-",dir=ROOT/"build/host"))
    launch(folder,args.headers,args.usb_report)


if __name__=="__main__":
    main()
