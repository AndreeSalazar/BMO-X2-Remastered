"""Cabina visible en Q35 sin ampliar la puerta ni escribir al arranque."""
import argparse
import json
import re
import struct
import tempfile
import time
import wave
from pathlib import Path

from tools.amd.cabina_audio import panel_receipt
from tools.desktop.cabina_delegate import panel_receipt as delegate_receipt
from tools.desktop.live_bench import build
from tools.desktop.cabina_ram import record as record_ram
from tools.input.input_bench import boot
from tools.input.input_contract import analyze, assemble, dependencies
from tools.platform.platform_contract import H, PAGE, ROOT, require, sha256

HEADER=b"P6\n800 600\n255\n"


def check(m,c,labels,theme):
    colors={"neon":("65edf2","261936","344065","1a112a"),
            "menta":("5ef6dc","1a2740","5ef6dc","0b1020"),
            "grafito":("c4b6e8","24242b","c4b6e8","16161a")}
    accent,card,edge,panel=map(bytes.fromhex,colors[theme])
    warning=bytes.fromhex("e9b86e")
    def regs():
        return m.command("human-monitor-command",**{"command-line":"info registers"})
    def key(code,down):
        m.command("input-send-event",events=[dict(type="key",data=dict(
            down=down,key=dict(type="qcode",data=code)))])
    base=int(re.search(r"CR3=([0-9a-fA-F]+)",regs())[1],16)-5*PAGE
    require(base%PAGE==0 and 0<base<=128*1024*1024-23*PAGE,"base de escritorio")

    def waiting(events,stamp,value,rows=600,mode=0,history=None):
        end=time.monotonic()+8
        while time.monotonic()<end:
            state=regs()
            if "HLT=1" in state and f'RIP={H+labels["device_resume"]:016x}' in state:
                m.command("pmemsave",val=base+20*PAGE,size=64,filename="cabina-reply.bin")
                seen,gate,what,_,note,copied,actual_mode,recent=struct.unpack("<8Q",(c/"cabina-reply.bin").read_bytes())
                if seen==events:
                    require(gate==2**64-2,"INVOKE no devolvio -2")
                    require((what,note,copied,actual_mode)==(stamp,value,rows,mode),f"testigo de Cabina: {what:x}/{note:x}, filas={copied}, modo={actual_mode:x}")
                    require(history is None or recent==int.from_bytes(bytes(history),"little"),"historial o descarte distinto")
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

    waiting(3,1<<32,4<<16|1,history=[4,0,0,0])
    denied=m.memory(H+labels["denied"])
    require(denied>0,"el supervisor no conto el rechazo")
    home,home_hash=shot("inicio")
    key("f2",True)
    waiting(4,2<<32|256,3<<16|2)
    cabin,cabin_hash=shot("cabina")
    require(cabin(166,151)==accent and cabin(166,153)==edge and cabin(167,154)==panel and
            cabin(186,222)==card and
            cabin(399,222)==card and home(166,151)!=cabin(166,151),
            "no se dibujaron los elementos de Cabina")
    key("f2",False)
    waiting(5,2<<32|256,3<<16|2)
    m.command("input-send-event",events=[dict(type="rel",data=dict(axis="x",value=12))])
    waiting(6,3<<32|256,1<<16|3,40)
    _,move_hash=shot("cabina-puntero")
    require(move_hash!=cabin_hash,"la vista no actualizo el movimiento")
    events_flag=1<<16
    filter_flag=1<<17
    key("f7",True)
    waiting(7,4<<32|256,1<<16|3,mode=events_flag,history=[1,3,4,0])
    events,events_hash=shot("cabina-eventos")
    require(events(260,212)==accent and
            events(186,212)!=accent and events_hash!=move_hash,"no cambio de vista")
    # Primera letra de INVOKE en la fila original y tras filtrar el puntero.
    require(all(events(x,286)==warning for x in range(252,257)),
            "el rechazo no aparecio en la vista")
    key("f7",False)
    waiting(8,4<<32|256,1<<16|3,mode=events_flag)
    key("f8",True)
    waiting(9,5<<32|256,1<<16|3,mode=events_flag|filter_flag,history=[1,3,4,0])
    filtered,filtered_hash=shot("cabina-filtro")
    require(all(filtered(x,266)==warning for x in range(252,257)) and
            filtered(252,286)!=warning,"el filtro oculto el retorno")
    require(filtered_hash!=events_hash,"no cambio el filtro")
    key("f8",False)
    waiting(10,5<<32|256,1<<16|3,mode=events_flag|filter_flag)
    # Una rafaga de 16 movimientos adicionales mantiene el recibo INVOKE -2.
    # Cada movimiento sigue publicando la posicion, aun con su fila oculta.
    for i in range(1,17):
        delta=12 if i%2 else -12
        m.command("input-send-event",events=[dict(type="rel",data=dict(axis="x",value=delta))])
        waiting(10+i,(5+i)<<32|256,1<<16|3,96,mode=events_flag|filter_flag,history=[1,3,4,0])
    key("f8",True)
    waiting(27,22<<32|256,1<<16|3,mode=events_flag,history=[1,3,4,0])
    unfiltered,burst_hash=shot("cabina-rafaga")
    require(burst_hash==events_hash and
            all(unfiltered(x,286)==warning for x in range(252,257)),
            "los movimientos cambiaron la lista o desplazaron INVOKE -2")
    key("f8",False)
    waiting(28,22<<32|256,1<<16|3,mode=events_flag)
    key("esc",True)
    waiting(29,23<<32,3<<16|4,mode=events_flag,history=[3,1,3,4])
    closed,closed_hash=shot("cerrada")
    require(closed(166,151)==home(166,151) and closed_hash!=move_hash,"Cabina no cerro")
    key("esc",False)
    waiting(30,23<<32,3<<16|4,mode=events_flag)
    # Un evento real de panel mas si desplaza el mas antiguo: la
    # proteccion del puntero no oculta el desborde de la ventana.
    key("f2",True)
    waiting(31,24<<32|256,3<<16|5,mode=events_flag|1,history=[3,3,1,3])
    _,lost_hash=shot("cabina-ventana")
    require(lost_hash!=burst_hash,"no se actualizo la ventana")
    key("f2",False)
    waiting(32,24<<32|256,3<<16|5,mode=events_flag|1)
    require((c/"debug.log").read_text("ascii")=="K","falla en la VM")
    require(m.memory(H+labels["denied"])==denied and m.memory(H+labels["last_fault"])==0,
            "el visor reintento la prueba o hubo un fallo")
    return dict(input_messages=32,repaints=24,observed_changes=5,history_capacity=4,
                overwritten=1,pointer_moves=17,pointer_entries=1,receipt_survived_burst=True,
                filter_preserves_history=True,idle_wait=True,supervisor_reply=-2,
                supervisor_denied=denied,
                rgb=dict(home=home_hash,cabin=cabin_hash,pointer=move_hash,events=events_hash,
                         filtered=filtered_hash,burst=burst_hash,window=lost_hash,closed=closed_hash))

def check_hardware(m,c,l,theme,image,tabs=False,audio=None,delegate=None):
    memory=m.command("query-memory-size-summary")["base-memory"]
    cpus=len(m.command("query-cpus-fast"))
    require((memory,cpus)==(128*1024**2,1),"el rotulo no coincide con la VM")
    def regs():
        return m.command("human-monitor-command",**{"command-line":"info registers"})
    base=int(re.search(r"CR3=([0-9a-fA-F]+)",regs())[1],16)-5*PAGE
    require(base%PAGE==0 and 0<base<=128*1024*1024-23*PAGE,"base Cabina Hardware")
    rgb={}
    def wait(events,stamp,log=None):
        end=time.monotonic()+8
        while time.monotonic()<end:
            st=regs()
            if "HLT=1" in st and f'RIP={H+l["device_resume"]:016x}' in st:
                m.command("pmemsave",val=base+20*PAGE,size=32,filename="hardware-receipt.bin")
                seen,_,mark,history=struct.unpack("<4Q",(c/"hardware-receipt.bin").read_bytes())
                if seen==events:
                    require(mark==stamp,f"vista {mark:x} != {stamp:x}")
                    require(log is None or history==log,f"ventana {history:#x} != {log}")
                    return
            time.sleep(.01)
        raise ValueError(f"no llego la entrada {events}")
    def shot(name,page=None):
        m.command("screendump",filename=name+".ppm")
        raw=(c/(name+".ppm")).read_bytes()
        require(raw.startswith(HEADER) and len(raw)==len(HEADER)+800*600*3,"captura VGA")
        if page is not None:
            off=len(HEADER)+3*(32+(128+page*51)*800)
            accent=bytes.fromhex({"neon":"65edf2","grafito":"c4b6e8","menta":"5ef6dc"}[theme])
            require(raw[off:off+3]==accent,"seleccion distinta: "+name)
        if name.startswith("eventos"):
            warn=bytes.fromhex("e9b86e")
            off=len(HEADER)+3*(48+177*800)
            require(raw[off:off+12]==warn*4,"no se dibujo el recibo INVOKE")
        if audio is not None or delegate is not None:
            accent=bytes.fromhex({"neon":"65edf2","grafito":"c4b6e8","menta":"5ef6dc"}[theme])
            off=len(HEADER)+3*(48+372*800)
            require((raw[off:off+12]==accent*4)==name.startswith("eventos"),
                    "recibo importado fuera de Eventos o no dibujado")
            if name.startswith("eventos"):
                ink,dim=map(bytes.fromhex,{"neon":("d5cde4","ae9ebf"),
                    "grafito":("d3d0d8","adaab4"),"menta":("e9f1ff","9aaecb")}[theme])
                rows=((386,accent),(419,ink),(445,ink),(480,dim)) if delegate is None else (
                    (386,accent),(413,ink),(436,ink),(459,ink),(488,dim))
                for y,color in rows:
                    start=len(HEADER)+3*(48+y*800)
                    require(sum(raw[i:i+3]==color for i in range(start,start+600*3,3))>=8,
                            "falta texto de audio importado")
        rgb[name]=sha256(raw[len(HEADER):])
        m.command("screendump",filename=name+".png",format="png")
    def press(code,seen,stamp,log=None):
        for pos,down in enumerate((True,False)):
            m.command("input-send-event",events=[dict(type="key",data=dict(
                down=down,key=dict(type="qcode",data=code)))])
            wait(seen+pos,stamp,log)
    wait(3,1<<32|1)
    require(l["paging_pt"]==8*PAGE,"tabla de video distinta del perfil")
    m.command("pmemsave",val=base+l["paging_pt"],size=PAGE,filename="ram-video-pt.bin")
    ram=record_ram(image,(c/"ram-video-pt.bin").read_bytes(),base,memory)
    if tabs:
        return_code=struct.unpack_from("<Q",(c/"hardware-receipt.bin").read_bytes(),8)[0]
        require(return_code==2**64-2 and m.memory(H+l["denied"])>0,"falta recibo de INVOKE")
        steps=[("f2","resumen",0,1,None,3),
               ("f7","ram",1,1,1,14),("f8","pci",1,2,2,58),
               ("f7","eventos",2,2,None,234)]
        for frame,(key,name,tab,page,selected,log) in enumerate(steps,2):
            press(key,2*frame,frame<<32|tab<<16|256|page,log)
            shot(name,selected)
        event_stamp=2<<16|256|2
        for i in range(17):
            m.command("input-send-event",events=[dict(type="rel",data=dict(
                axis="x",value=12 if i%2==0 else -12))])
            wait(12+i,6<<32|event_stamp,169|256)
        shot("eventos-rafaga")
        press("f8",29,7<<32|event_stamp,169|256|512)
        shot("eventos-sin-puntero")
        require(rgb["eventos-rafaga"]!=rgb["eventos-sin-puntero"] and
                rgb["eventos-rafaga"]!=rgb["eventos"],"historial o filtro sin efecto")
        press("f7",31,8<<32|256|2,166|256|512)
        shot("resumen-vuelta")
        press("esc",33,9<<32|2,166|256|512)
        require(rgb["resumen"]==rgb["resumen-vuelta"],"no regreso al mismo resumen")
        require(m.memory(H+l["sent"])==m.memory(H+l["received"])==34 and
                m.memory(H+l["last_fault"])==0 and (c/"debug.log").read_text("ascii")=="K",
                "la vista integrada no termino en WAIT")
        return dict(vm_ram_bytes=memory,vm_vcpus=cpus,source="qemu_configuration",
                    keyboard_proof="34 guest messages matched",same_boot=True,
                    supervisor_reply=-2,pointer_moves=17,pointer_entries=1,
                    notice_visible_after_eviction=True,filter_preserves_history=True,
                    physical_devices_verified=False,idle_wait=True,ram=ram,rgb=rgb)
    order=[("f2","ram",1),("f8","cpu",0),("f8","desconocido",5),
           ("f8","gpu",4),("f8","usb",3),("f8","pci",2)]
    for i,(key,name,page) in enumerate(order,2):
        press(key,2*i,i<<32|256|page)
        shot(name,page)
    press("esc",16,8<<32|2)
    require(len(set(rgb.values()))==6,"paginas de hardware repetidas")
    require(m.memory(H+l["sent"])==m.memory(H+l["received"])==17 and
            m.memory(H+l["last_fault"])==0 and (c/"debug.log").read_text("ascii")=="K",
            "entrada USB o reposo de Hardware")
    return dict(vm_ram_bytes=memory,vm_vcpus=cpus,source="qemu_configuration",
                keyboard_proof="17 guest messages matched",memory_test=False,
                physical_devices_verified=False,idle_wait=True,ram=ram,rgb=rgb)


def hardware_machine(args,name,bridge):
    require(args[args.index("-m")+1]=="128M" and args[args.index("-smp")+1]=="1" and
            args[args.index("-machine")+1]=="q35,accel=tcg","perfil distinto al rotulo Hardware")
    require(not bridge,"Cabina Hardware espera el perfil directo")
    return args


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--show",action="store_true",help="Abrir la vista previa interactiva en QEMU")
    view=p.add_mutually_exclusive_group()
    view.add_argument("--hardware",action="store_true",help="Abrir el perfil de detalle Hardware")
    view.add_argument("--tabs",action="store_true",help="Probar Resumen, Hardware y Eventos en una VM")
    p.add_argument("--theme",choices=("neon","grafito","menta"),default="neon")
    receipt=p.add_mutually_exclusive_group()
    receipt.add_argument("--audio-report",type=Path,help="Mostrar en Eventos evidencia de un banco de audio anterior")
    receipt.add_argument("--delegate-report",type=Path,help="Mostrar en Eventos la secuencia AC97 importada")
    args=p.parse_args()
    if (args.audio_report is not None or args.delegate_report is not None) and not args.tabs:
        p.error("el recibo importado requiere --tabs")
    try:
        audio=panel_receipt(args.audio_report) if args.audio_report is not None else None
        delegate=delegate_receipt(args.delegate_report) if args.delegate_report is not None else None
    except (OSError,ValueError,TypeError,KeyError,EOFError,struct.error,wave.Error) as error:
        p.error(str(error))
    hardware=args.hardware or args.tabs
    folder=Path(tempfile.mkdtemp(prefix="cabina-",dir=ROOT/"build/host")).relative_to(ROOT)
    baseline=folder/"baseline"
    baseline.mkdir()
    orig,base,original=build(baseline)
    stage=folder/"variant"
    stage.mkdir()
    image,clients,labels=assemble(stage,live=True,live_cabina=True,cabina_theme=args.theme,
                                  cabina_hardware=hardware,cabina_tabs=args.tabs,
                                  cabina_audio=None if audio is None else audio["lines"],
                                  cabina_delegate=None if delegate is None else delegate["lines"])
    receipt_data=audio or delegate
    if receipt_data is not None:
        require(all(line.encode("ascii") in clients["reader"] for line in receipt_data["lines"]),
                "el cliente no contiene el recibo verificado")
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
    params={"configure_machine":hardware_machine} if hardware else {}
    if args.show:
        boot((folder/"live").resolve(),image,None,interactive=True,
             interactive_title="BMO-X2_R / Cabina "+args.theme,**params)
        return
    observe=(lambda m,c,p:check_hardware(m,c,labels,args.theme,image,args.tabs,audio,delegate)) if hardware else (
            lambda m,c,p:check(m,c,labels,args.theme))
    result=boot((folder/"run").resolve(),image,observe,**params)
    row=dict(state="qemu",theme=args.theme,hardware=hardware,tabs=args.tabs,ring3=True,kernel_feed=False,
             receipt_source=None if args.hardware else "invoke_return",baseline_sha256=sha256(base),
             variant_sha256=sha256(image),reader_bytes=len(clients["reader"]),imported_audio=audio,imported_delegate=delegate,**result)
    (folder/"report.json").write_text(json.dumps(row,indent=2)+"\n","ascii")
    print("GREEN Cabina Rust Q35",row)


if __name__=="__main__":
    main()
