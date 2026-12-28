"""Prueba de salida DMA del mezclador SMP; QMP solo observa."""
import re
import struct
import time

from tools.amd.audio_delegate import capture
from tools.amd.audio_pair_game import PCM_BYTES
from tools.amd import audio_pair_stream
from tools.core.qmp import registers
from tools.platform.platform_contract import H, PAGE, require, sha256


def verify_aliases(raw,clean,base,l):
    alias={128+i:base+l["pair_out"]+i*PAGE|3 for i in range(7)}
    alias.update({136:0xfed8001b,138:0xfed8201b})
    for i,pte in alias.items():
        at=l["pt"]+i*8
        require(struct.unpack_from("<Q",raw,at)[0]&~0x60==pte|(1<<63),
                "alias de control DMA no es RW/NX solo supervisor")
        struct.pack_into("<Q",clean,at,0)
    require(l["pair_out_end"]-l["pair_out"]==7*PAGE,"reserva inesperada de salida")


def observe_device(m,case,l,where,epoch=0):
    base=m.memory(H+l["root_pa"])-13*PAGE
    ctrl=base+l["pair_out"]+6*PAGE
    polled=[]
    deadline=time.monotonic()+4
    while time.monotonic()<deadline:
        m.command("pmemsave",val=ctrl,size=33,filename="ac97-device.bin")
        phase,ack,current=struct.unpack("<B15xQ8xB",(case/"ac97-device.bin").read_bytes())
        if phase==2 and current==epoch:
            m.command("pmemsave",val=base+where,size=8,filename="ac97-game-frame.bin")
            value=struct.unpack("<Q",(case/"ac97-game-frame.bin").read_bytes())[0]
            if not polled or polled[-1]!=value:
                polled.append(value)
        if phase==3+epoch:
            break
        require((case/"debug.log").read_bytes()==b"P","fallo del banco con salida AC97")
        time.sleep(.008)
    else:
        raise ValueError("el dispositivo no termino")
    require(ack==480+448*epoch and len(polled)>=2 and polled[-1]>polled[0],
            "no hubo acuse DMA o no se observo al productor activo")
    m.command("pmemsave",val=base+l["pair_out"]+2*PAGE,size=PAGE,filename="ac97-private-pt.bin")
    require((case/"ac97-private-pt.bin").read_bytes()==bytes(PAGE),"DMA quedo mapeado")
    return dict(device="qemu_intel_ac97",iommu=True,post_play_ack=ack,
                game_frames_during_dma=[polled[0],polled[-1]],
                safe_dma_release=True,dma_permissions_finally_empty=True,
                host_pcm_injection=False,real_hardware=False,
                _layout={"bdl":base+l["pair_out"]+4*PAGE,"pcm":base+l["game_pcm"],
                         "zero":base+l["pair_out"]+5*PAGE,"ack":ctrl+16})


def inspect_restart_device(m,case,l,plan,reference):
    base=m.memory(H+l["root_pa"])-13*PAGE
    data=plan["segments"][2]
    va=lambda key:l["game_data"]+plan["witnesses"][key]-data["va"]
    old_where=va("bmo_pair_game")
    retry_where=va("bmo_pair_restart")
    first,receipt=audio_pair_stream.capture(m,case,l,False,old_where,True)
    first_device=observe_device(m,case,l,old_where)
    try:
        second_device=observe_device(m,case,l,old_where,1)
    except ValueError:
        m.command("stop")
        for name,offset,size in (("game",old_where,48),("restart",retry_where,24),
                                 ("audio",l["stack_b"],40)):
            m.command("pmemsave",val=base+offset,size=size,filename="pair-fault.bin")
            print(name,tuple(n for n, in struct.iter_unpack("<Q",(case/"pair-fault.bin").read_bytes())),flush=True)
        for worker in (2,4):
            slot=H+l["slots"]+worker*PAGE
            print(worker,{i:hex(m.memory(slot+i)) for i in (64,112,128,136,152,160,216,240,248)},flush=True)
        raise

    def snapshot(name,offset,size):
        m.command("pmemsave",val=base+offset,size=size,filename=name)
        value=(case/name).read_bytes()
        require(len(value)==size,"testigo de reinicio truncado")
        return value
    order1=int.from_bytes(bytes.fromhex(receipt["while_mixing"]["voice_order"]),"little")
    order2,frame2,submitted=struct.unpack("<3Q",snapshot("ac97-restart-game.bin",retry_where,24))
    frames,_,_,frame1,state,error=struct.unpack("<6Q",snapshot("ac97-series-game.bin",old_where,48))
    second=snapshot("ac97-restart-pcm.bin",l["game_pcm"],PCM_BYTES)
    require(order1!=order2 and first==reference(order1.to_bytes(8,"little")) and
            second==reference(order2.to_bytes(8,"little")) and first!=second,
            "el mezclador nuevo no rendereo la nueva orden")
    require(submitted==1 and frame1<first_device["game_frames_during_dma"][0]
            <first_device["game_frames_during_dma"][1]<frame2
            <second_device["game_frames_during_dma"][0]<second_device["game_frames_during_dma"][1]<=frames
            and state==2 and not error,"el juego no conservo el avance entre servicios")
    require(all(f"CR3={base+root*PAGE:016x}" in registers(m,cpu)
                for cpu,root in ((2,13),(4,20))),"Doom y mezclador no conservan CR3 distintos")
    (case/"ac97-first-expected.bin").write_bytes(first)
    layout=first_device.pop("_layout")
    require(second_device.pop("_layout")==layout,"el servicio no uso la arena prevista")
    return dict(state="qemu",same_boot=True,game=True,display=False,scripted_input=True,audio_device=True,
                separate_cr3=True,engine_stalled=False,device_output=dict(restarted=True,
                first=first_device,second=second_device,_layout=layout,
                first_voice=sha256(first),second_voice=sha256(second),
                second_service_cleared_stack=True,stale_submit_rejected=True,
                submitted_on_frames=[frame1,frame2],last_game_frame=frames),
                timing="scripted_no_hpet")


def verify_output(case,row):
    proof=row["device_output"]
    data=proof.pop("_layout")
    if proof.get("restarted"):
        verify_restart_output(case,proof,data)
        return
    expected,_=capture(case/"freedoom-disparo-aislado.wav")
    played,_=capture(case/"pair-ac97.wav")
    at=played.find(expected)
    require(len(expected)==PCM_BYTES and at>=0 and at%4==0
            and not any(played[:at]+played[at+len(expected):]) and sha256(expected)==row["pcm_sha256"],
            "el AC97 no entrego la salida exacta del mezclador")
    trace=(case/"trace").read_text("ascii",errors="replace")
    pairs=[(int(io,16),int(pa,16)) for rid,io,pa in re.findall(
        r"amdvi_translation_result devid: (\S+) gpa (0x\w+) hpa (0x\w+)",trace) if rid=="00:1b.0"]
    def expected_page(page):
        if page==1: return data["bdl"]
        if page==27: return data["zero"]
        return data["pcm"]+(page-2)*PAGE
    require({io//PAGE for io,_ in pairs}==set(range(1,28)) and
            all(pa==expected_page(io//PAGE) for io,pa in pairs),"DMA fuera de la cola aislada")
    waits=[int(v,16) for addr,v in re.findall(
        r"amdvi_completion_wait .*?address (0x\w+) and store data (0x\w+)",trace) if int(addr,16)==data["ack"]]
    require(waits==[32,480] and len(re.findall(r"amdvi_pages_inval .*?domain 0x2\b",trace))==27,
            "falta el acuse AMD-Vi del dispositivo")
    proof.update(pcm_exact=True,pcm_frames=len(expected)//4,validated_dma_translations=len(pairs))

def verify_restart_output(case,proof,data):
    first=(case/"ac97-first-expected.bin").read_bytes()
    second=(case/"ac97-restart-pcm.bin").read_bytes()
    played,_=capture(case/"pair-ac97.wav")
    a=played.find(first)
    b=played.find(second,a+len(first))
    require(len(first)==len(second)==PCM_BYTES and first!=second and a>=0 and b>=0
            and a%4==b%4==0 and not any(played[:a]+played[a+len(first):b]+played[b+len(second):]),
            "el WAV no contiene exactamente la voz anterior y la nueva")
    trace=(case/"trace").read_text("ascii",errors="replace")
    waits=[(m.start(),int(m[2],16)) for m in re.finditer(
        r"amdvi_completion_wait .*?address (0x\w+) and store data (0x\w+)",trace)
        if int(m[1],16)==data["ack"]]
    require([v for _,v in waits]==[32,480,928] and
            len(re.findall(r"amdvi_pages_inval .*?domain 0x2\b",trace))==54,
            "faltan los dos acuses de revocacion")
    pairs=[(m.start(),int(m[2],16),int(m[3],16)) for m in re.finditer(
        r"amdvi_translation_result devid: (\S+) gpa (0x\w+) hpa (0x\w+)",trace) if m[1]=="00:1b.0"]
    for i,base_page in enumerate((1,64)):
        season=[(io//PAGE-base_page,pa) for pos,io,pa in pairs if waits[i][0]<pos<waits[i+1][0]]
        require({slot for slot,_ in season}==set(range(27)) and
                all(pa==(data["bdl"] if slot==0 else data["zero"] if slot==26
                         else data["pcm"]+(slot-1)*PAGE) for slot,pa in season),
                "el controlador uso hojas viejas o ajenas")
    require(all(waits[0][0]<pos<waits[-1][0] for pos,_,_ in pairs),"DMA fuera de los dos lotes")
    proof.update(pcm_exact=True,pcm_frames_each=PCM_BYTES//4,old_voice_not_replayed=True,
                 dma_revocation_acks=[480,928],validated_dma_translations=len(pairs))
