"""Evidencia del clip AC97 en el mismo Q35. QMP solo mide."""
import re
import struct
import time

from tools.amd.audio_delegate import capture
from tools.doom.doom_audio_proof import BYTES, FRAMES, verify
from tools.platform.platform_contract import PAGE, require, sha256

RID="00:1b.0"
READ=1<<61
PAGES=22
PERIODS=23


def evidence(case,ram,base,layout,data,source,status,snapshot,send,key,words):
    bdl=base+layout["ac97_bdl"]
    root=bdl+PAGE
    dtes=ram(base+layout["ac97_dte"],2*PAGE)
    dte=struct.unpack_from("<4Q",dtes,32*0xd8)
    require(dte==(root|READ|0x203,2,0,0),"DTE AC97 no exclusiva")
    require(all(i in (0x28,0xd8) or not any(dtes[32*i:32*i+32])
                for i in range(256)),"RID adicional con traduccion")
    wanted=[0,bdl|READ|1]+[(source+i*PAGE)|READ|1 for i in range(PAGES)]
    require(struct.unpack("<512Q",ram(root,PAGE))==tuple(wanted+[0]*(512-len(wanted))),
            "tabla AC97 fuera de las hojas de solo lectura")
    require(tuple(struct.iter_unpack("<II",ram(bdl,PERIODS*8)))==
            tuple((0x2000+3840*i,1920) for i in range(PERIODS)),"lista AC97 incorrecta")
    require(source%PAGE==0 and data<=source,"PCM fuera de su reserva")
    require(ram(bdl+0x114,1)==b"\0","el bus ya se habia armado")

    def spin(label,get):
        end=time.monotonic()+4
        while time.monotonic()<end:
            result=get()
            if result:
                return result
            time.sleep(.004)
        raise ValueError(label+": "+str(status())+" AC97="+ram(bdl+0x110,8).hex())

    send(key("ctrl",True))
    try:
        spin("no se disparo",lambda:words()[0])
    finally:
        send(key("ctrl",False))
    spin("AC97 no arranco",lambda:status()[0]==1)
    initial=snapshot()
    send(key("w",True))
    try:
        def moved():
            q=snapshot()
            if (status()[0]==1 and q["pose"][:2]!=initial["pose"][:2]
                    and q["events"][0]>initial["events"][0] and q["ready"]>initial["ready"]):
                return q
            return None
        during=spin("sin entrada y presentacion durante DMA",moved)
    finally:
        send(key("w",False))
    done=spin("AC97 no confirmo el fin",lambda:status() if status()[0]>=2 else None)
    phase,start,end,bad,reuse=done
    require(phase==2 and start<end and bad==reuse==1 and ram(bdl+0x114,1)==b"\x02",
            "fin o control de permiso AC97")
    raw=ram(source,BYTES)
    require(not any(ram(source+BYTES,PAGES*PAGE-BYTES)),"relleno no dedicado")
    verify(raw,words(),case,5)
    return dict(scope="single_clip_qemu",frames=FRAMES,pcm_sha256=sha256(raw),
                guest_frames=[start,end],ready_during_playback=during["ready"],
                usb_keys=[initial["events"][0],during["events"][0]],
                changed_pose=True,one_shot_reuse_denied=True,bad_request_denied=True,bme_off=True,
                device_status_completion=True,device_irq=False,continuous_driver=False,real_hardware=False)


def check_output(case,proof,source,bdl):
    raw,_=capture(case/"ac97.wav")
    reference=capture(case/"freedoom-disparo-ring3.wav")[0]
    pos=raw.find(reference)
    require(len(reference)==BYTES and sha256(reference)==proof["pcm_sha256"] and
            pos>=0 and pos%4==0 and not any(raw[:pos]+raw[pos+BYTES:]),"AC97 no reprodujo el clip exacto")
    trace=(case/"trace").read_text("ascii",errors="replace")
    cmd=[int(v,16) for v in re.findall(r"pci_cfg_write AC97 00:1b.0 @0x4 <- (0x\w+)",trace)]
    require(cmd==[1,5,0x400],"orden PCI IO, bus master y cierre inesperado")
    translated=[(int(io,16),int(pa,16)) for rid,io,pa in re.findall(
        r"amdvi_translation_result devid: (\S+) gpa (0x\w+) hpa (0x\w+)",trace) if rid==RID]
    require(translated and {io//PAGE for io,_ in translated}==set(range(1,PAGES+2)) and
            all(pa==(bdl if io//PAGE==1 else source+(io//PAGE-2)*PAGE)
                for io,pa in translated),"el AC97 no uso exclusivamente su prestamo")
    proof.update(pcm_exact=True,dma_translations=len(translated),dma_read_only=True,requester=RID)
