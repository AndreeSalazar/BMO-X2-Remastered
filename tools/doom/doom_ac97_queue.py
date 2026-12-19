"""Prueba de caja negra: el audio de tres disparos cruza la cola AC97."""
import re
import struct
import time
import wave

from tools.amd.audio_delegate import capture
from tools.platform.platform_contract import PAGE, require, sha256

PERIODS=96
BYTES=3840
RID="00:0a.0"


def observe_queue(case,ram,base,l,pointer,snapshot,send,key,words,hold_irq=False):
    bdl=base+l["ac97_bdl"]
    dte=ram(base+l["ac97_dte"],2*PAGE)
    pcm=pointer("ac97_dma")
    ro=1<<61
    expect=((bdl+PAGE)|ro|0x203,2,0,0)
    require(struct.unpack_from("<4Q",dte,0x50*32)==expect and
            all(i in (0x28,0x50) or not any(dte[i*32:i*32+32]) for i in range(256)),
            "DTE de audio o permiso adicional")
    want=[0,bdl|ro|1]+[(pcm+i*PAGE)|ro|1 for i in range(30)]
    require(struct.unpack("<512Q",ram(bdl+PAGE,PAGE))==tuple(want+[0]*(512-len(want))),
            "arena AC97 no acotada")
    require(tuple(struct.iter_unpack("<II",ram(bdl,256)))==
            tuple((0x2000+BYTES*i,0x80000780) for i in range(32)),
            "descriptores circulares incorrectos")

    def status():
        return struct.unpack("<11Q",ram(pointer("ac97_queue"),88))

    def wait(predicate,why):
        end=time.monotonic()+5
        while time.monotonic()<end:
            w=status()
            require(w[0]!=4,why+": rechazo de Ring 3 "+str(w))
            if predicate(w):
                return w
            time.sleep(.003)
        raise ValueError(why+": "+str(status()))

    def fire(number):
        send(key("ctrl",True))
        try:
            wait(lambda _:words()[0]>=number,"no disparo")
        finally:
            send(key("ctrl",False))
        time.sleep(.025)

    fire(1)
    wait(lambda w:w[0]==1,"no arranco la cola")
    before=snapshot()
    if hold_irq:
        # Esperar muchos cuadros sin publicar otro descriptor. QMP no
        # modifica memoria, registros, permisos ni el contenido del anillo.
        wait(lambda _:snapshot()["ready"]>=before["ready"]+32,"Doom se detuvo sin IRQ")
        w=status()
        require(w[:4]==(1,16,0,0) and w[8]==0 and w[5]==7 and
                struct.unpack("<I",ram(bdl+0x11c,4))[0]==0,"hubo reutilizacion sin acuse")
        return dict(scope="irq_masked_control",device_irq=False,irq_receipts=0,
                    published_periods=16,returned_periods=0,reused_slots_after_irq=0,
                    scanout_advanced=True,real_hardware=False,_addresses=[pcm,bdl])
    during=None
    send(key("s",True))
    try:
        def playing(w):
            nonlocal during
            during=snapshot()
            return (w[0]==1 and w[2]>=2 and during["events"][0]>before["events"][0]
                    and during["pose"][:2]!=before["pose"][:2] and during["ready"]>before["ready"])
        wait(playing,"Doom no avanzo con DMA; origen="+str(before))
    finally:
        send(key("s",False))
    wait(lambda w:w[2]>=18,"sin segundo hueco")
    fire(2)
    wait(lambda w:w[2]>=39,"sin tercer hueco")
    fire(3)
    w=wait(lambda w:w[0]==2,"no se dreno la cola")
    require(w[1:3]==(PERIODS,PERIODS) and w[3]>=24 and w[5]==7 and w[6]<w[7]
            and w[8]==PERIODS-32 and w[10]>0 and words()[0]==3,"recibos o reusos incompletos")
    require(ram(bdl+0x114,1)==b"\x02" and struct.unpack("<I",ram(bdl+0x11c,4))[0]==w[3],
            "fin IRQ no coincide con supervisor")
    audit=ram(pointer("ac97_audit"),PERIODS*BYTES)
    require(not any(audit[-2*BYTES:]) and any(audit),"la cola no contiene PCM valido")
    (case/"ac97-expected.bin").write_bytes(audit)
    return dict(scope="irq_drained_queue_qemu",device_irq=True,irq_receipts=w[3],played_periods=w[2],
                period_ms=20,reused_slots_after_irq=w[8],last_reuse_irq=w[10],
                software_source_waits=w[9],device_underruns=0,window_periods=16,shots=3,guest_frames=[w[6],w[7]],
                keyboard_and_scanout_during_dma=True,bme_off=True,real_hardware=False,
                _addresses=[pcm,bdl])


def verify_output(case,proof,pcm,bdl,hold_irq=False):
    trace=(case/"trace").read_text("ascii",errors="replace")
    cmd=[int(v,16) for v in re.findall(r"pci_cfg_write AC97 00:0a.0 @0x4 <- (0x\w+)",trace)]
    require(cmd==([1,5] if hold_irq else [1,5,0x400]),"orden de PCI inesperado")
    accesses=[(int(io,16),int(pa,16)) for rid,io,pa in re.findall(
        r"amdvi_translation_result devid: (\S+) gpa (0x\w+) hpa (0x\w+)",trace) if rid==RID]
    last_page=17 if hold_irq else 32
    require({va//PAGE for va,_ in accesses}==set(range(1,last_page)) and
            all(pa==(bdl if va//PAGE==1 else pcm+(va//PAGE-2)*PAGE) for va,pa in accesses),
            "traducciones DMA fuera del prestamo circular")
    if hold_irq:
        proof.update(dma_translations=len(accesses),requester=RID)
        return
    expected=(case/"ac97-expected.bin").read_bytes()
    raw,_=capture(case/"ac97.wav")
    def signal(p):
        frames=[i for i in range(0,len(p),4) if p[i:i+4]!=bytes(4)]
        require(frames,"WAV de salida silencioso")
        return p[frames[0]:frames[-1]+4]
    useful=signal(expected)
    require(signal(raw)==useful,"PCM distinto entre la cola y el dispositivo")
    with wave.open(str(case/"freedoom-ac97-cola.wav"),"wb") as w:
        w.setparams((2,2,48000,0,"NONE","not compressed"))
        w.writeframes(signal(raw))
    proof.update(pcm_signal_exact=True,pcm_signal_frames=len(useful)//4,
                 pcm_signal_sha256=sha256(useful),dma_translations=len(accesses),requester=RID)
