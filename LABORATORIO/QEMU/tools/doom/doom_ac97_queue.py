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


def observe_queue(case,ram,base,l,pointer,snapshot,send,key,words,hold_irq=False,voice_finished=None,revoke=False,mask_ack=False):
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
    ack=base+l["dma_receipt"] if revoke else None
    if revoke:
        cmd=base+l["commands"]
        aliases=struct.unpack("<3Q",ram(base+8*PAGE+501*8,24))
        require(tuple(x&~0x60 for x in aliases)==tuple((1<<63)|pa|3 for pa in (bdl,bdl+PAGE,cmd)),
                "paginas de control fuera del mapa privado")
        commands=ram(cmd+48,1024)
        expected=[]
        for first,end in ((1,560),(64,1072)):
            expected.extend((0x3000000200000000,i*PAGE) for i in range(first,first+31))
            store=not (mask_ack and first==1)
            expected.append((0x1000000000000000|ack|store,end))
        require(tuple(struct.iter_unpack("<QQ",commands))==tuple(expected),
                "lotes AMD-Vi no coinciden con las ventanas")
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
        raise ValueError(why+": "+str(status())+" estado AC97 "+ram(bdl+0x110,16).hex()
                         +" arranque "+repr((case/"debug.log").read_bytes()))

    def fire(number):
        send(key("ctrl",True))
        try:
            wait(lambda _:words()[0]>=number,"no disparo")
        finally:
            send(key("ctrl",False))
        time.sleep(.025)

    fire(1)
    if mask_ack:
        deadline=time.monotonic()+4
        while time.monotonic()<deadline and (case/"debug.log").read_bytes()==b"K":
            time.sleep(.005)
        require((case/"debug.log").read_bytes()==b"KDZ" and ram(ack,8)==struct.pack("<Q",48)
                and ram(bdl+PAGE,PAGE)==bytes(PAGE) and ram(bdl+0x115,1)==bytes(1),
                "el supervisor libero un permiso sin el acuse de retiro")
        r=struct.unpack("<8Q",ram(pointer("ac97_retry"),64))
        require(r[0]==1 and status()[:4]==(0,0,0,0),"el cliente avanzo sin recibir permiso nuevo")
        return dict(scope="iommu_missing_retire_ack",real_hardware=False,iommu_revoked=False,
                    pages_removed=True,last_ack=48,new_generation=False,client_reused=False,
                    _addresses=[pcm,bdl,ack])
    outage=None
    if voice_finished is not None:
        outage=in_game_retry(ram,pointer,pcm,bdl,status,snapshot,send,key,voice_finished)
        if revoke:
            require(ram(bdl+PAGE,PAGE)==bytes(PAGE) and ram(ack,8)==struct.pack("<Q",560),
                    "la reapertura no espera una tabla vacia y el primer acuse")
        fire(2)
    wait(lambda w:w[0]==1,"no arranco la cola")
    if revoke:
        second=[0]*64+[bdl|ro|1]+[(pcm+i*PAGE)|ro|1 for i in range(30)]
        require(struct.unpack("<512Q",ram(bdl+PAGE,PAGE))==tuple(second+[0]*(512-len(second))),
                "el viejo IOVA reaparecio al conceder el nuevo")
        require(tuple(struct.iter_unpack("<II",ram(bdl,256)))==
                tuple((0x41000+BYTES*i,0x80000780) for i in range(32)),
                "lista de la segunda generacion")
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
    if outage is None:
        wait(lambda w:w[2]>=18,"sin segundo hueco")
        fire(2)
        wait(lambda w:w[2]>=39,"sin tercer hueco")
        fire(3)
    w=wait(lambda w:w[0]==2,"no se dreno la cola")
    require(w[1:3]==(PERIODS,PERIODS) and w[3]>=24 and w[5]==7 and w[6]<w[7]
            and w[8]==PERIODS-32 and w[10]>0 and words()[0]==(2 if outage else 3),"recibos o reusos incompletos")
    require(ram(bdl+0x114,1)==b"\x02" and struct.unpack("<I",ram(bdl+0x11c,4))[0]==w[3],
            "fin IRQ no coincide con supervisor")
    audit=ram(pointer("ac97_audit"),PERIODS*BYTES)
    require(not any(audit[-2*BYTES:]) and any(audit),"la cola no contiene PCM valido")
    (case/"ac97-expected.bin").write_bytes(audit)
    result=dict(scope="irq_drained_queue_qemu",device_irq=True,irq_receipts=w[3],played_periods=w[2],
                period_ms=20,reused_slots_after_irq=w[8],last_reuse_irq=w[10],
                software_source_waits=w[9],device_underruns=0,window_periods=16,shots=2 if outage else 3,guest_frames=[w[6],w[7]],
                keyboard_and_scanout_during_dma=True,bme_off=True,real_hardware=False,
                _addresses=[pcm,bdl])
    if outage is not None:
        recovery=struct.unpack("<8Q",ram(pointer("ac97_retry"),64))
        require(recovery[6]>recovery[5] and recovery[6]==w[4],"se reprodujo un tramo anterior al reinicio")
        result.update(scope="recovered_queue_qemu",audio_outage=outage,first_new_block=recovery[6],
                      old_pcm_not_replayed=True,same_dma_arena=True,iommu_revoked=False)
    if revoke:
        require(ram(bdl+PAGE,PAGE)==bytes(PAGE) and ram(ack,8)==struct.pack("<Q",1072),
                "tabla no vacia o falta acuse final")
        result.update(scope="revoked_queue_qemu",iommu_revoked=True,old_iova=0x1000,new_iova=0x40000,
                      empty_in_gap_and_at_exit=True,completion_acks=[560,1072],
                      _addresses=[pcm,bdl,ack])
    return result


def in_game_retry(ram,pointer,pcm,bdl,status,snapshot,send,key,voice_finished):
    def retry():
        return struct.unpack("<8Q",ram(pointer("ac97_retry"),64))

    def once(predicate,why):
        limit=time.monotonic()+5
        while time.monotonic()<limit:
            w=retry()
            require(w[0]!=4,why+": "+str(w))
            if predicate(w):
                return w
            time.sleep(.003)
        raise ValueError(why+": "+str(retry()))

    once(lambda w:w[0]==1,"no se armo la generacion interrumpida")
    before=snapshot()
    send(key("s",True))
    try:
        w=once(lambda w:w[0]==2,"no se retiro DMA sin IRQ")
        done=once(lambda _:voice_finished() and snapshot()["ready"]>before["ready"]+5,
                  "Doom no avanzo durante el corte")
        during=snapshot()
    finally:
        send(key("s",False))
    require(during["events"][0]>before["events"][0] and during["pose"][:2]!=before["pose"][:2],
            "Doom no respondio al teclado durante el corte")
    civ=w[7]&31
    require(1<=civ<12 and not (w[7]>>16)&1 and (w[7]>>32)&1 and w[2]>0
            and w[4]-w[3]>=16_000_000 and w[5]>0 and w==done,"retiro no verificable antes de reusar")
    require(ram(bdl+0x114,2)==b"\0\1" and status()[:4]==(0,0,0,0),
            "se publico otro lote antes del nuevo disparo")
    queued=ram(pcm,16*BYTES)
    discarded=queued[12*BYTES:]
    require(len(queued)==16*BYTES and not any(queued[:12*BYTES]) and
            sum(v!=0 for v, in struct.iter_unpack("<h",discarded))==w[2],"PCM viejo no se puede auditar")
    return dict(old_ticket_rejected=True,first_irq_receipts=0,old_nonsilent_samples=w[2],
                discarded_pcm_sha256=sha256(discarded),
                civ_when_cancelled=civ,active_before_stop=True,halted_after_stop=True,
                deadline_10ns=w[4]-w[3],discard_before_block=w[5],usb_and_video_advanced=True)


def verify_output(case,proof,pcm,bdl,ack=None,hold_irq=False,recover=False,mask_ack=False):
    trace=(case/"trace").read_text("ascii",errors="replace")
    writes=list(re.finditer(r"pci_cfg_write AC97 00:0a.0 @0x4 <- (0x\w+)",trace))
    cmd=[int(m[1],16) for m in writes]
    if mask_ack:
        require(cmd[:3]==[1,0x405,0x400] and all(x==0x400 for x in cmd[3:]),
                "se volvio a habilitar PCI sin el acuse")
        require(len(re.findall(r"amdvi_pages_inval .*?domain 0x2\b",trace))==31 and
                not any(m.start()>writes[2].start() and m[1]==RID for m in re.finditer(
                    r"amdvi_translation_result devid: (\S+) gpa",trace)),
                "el control no invalido o permitio DMA posterior")
        proof.update(iommu_pages_invalidated=[31],bme_off=True,requester=RID)
        return
    wanted=[1,0x405,0x400,1,5,0x400] if recover else [1,5] if hold_irq else [1,5,0x400]
    require(cmd==wanted,"orden de PCI inesperado")
    paths=[(m.start(),int(m[2],16),int(m[3],16)) for m in re.finditer(
        r"amdvi_translation_result devid: (\S+) gpa (0x\w+) hpa (0x\w+)",trace) if m[1]==RID]
    if recover:
        early=[io for at,io,_ in paths if writes[1].end()<at<writes[2].start()]
        fresh=[io for at,io,_ in paths if writes[4].end()<at<writes[5].start()]
        require(early and fresh and len(early)+len(fresh)==len(paths) and
                all(io<0x2000+12*BYTES for io in early),"DMA durante el corte o voz anterior leida")
        proof["audio_outage"].update(bme_off_before_restart=True,dma_during_gap=0,
                                     old_reads_only_silence_and_descriptors=True)
    accesses=[(io,pa) for _,io,pa in paths]
    if ack is not None:
        waits=[m for m in re.finditer(r"amdvi_completion_wait .*?address (0x\w+) and store data (0x\w+)",
                                      trace) if int(m[1],16)==ack]
        require([int(m[2],16) for m in waits]==[48,560,1072] and
                writes[2].start()<waits[1].start()<writes[4].start() and writes[5].start()<waits[2].start(),
                "no se observo el orden BM apagado, invalidacion y acuse")
        domains=list(re.finditer(r"amdvi_pages_inval .*?domain 0x2\b",trace))
        require(len(domains)==62 and
                all(writes[2].start()<m.start()<waits[1].start() for m in domains[:31]) and
                all(writes[5].start()<m.start()<waits[2].start() for m in domains[31:]),
                "no se invalidaron las dos ventanas completas")
        old=[(io,pa) for at,io,pa in paths if at<writes[2].start()]
        new=[(io,pa) for at,io,pa in paths if at>writes[4].start()]
        def translates(rows,first):
            return all(0<=io//PAGE-first<31 and
                       pa==(bdl if io//PAGE==first else pcm+(io//PAGE-first-1)*PAGE) for io,pa in rows)
        require(old and translates(old,1) and translates(new,64) and
                {io//PAGE for io,_ in new}==set(range(64,95)),"se leyo una hoja ajena o del IOVA previo")
        proof["iommu_pages_invalidated"]=[31,31]
    else:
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
