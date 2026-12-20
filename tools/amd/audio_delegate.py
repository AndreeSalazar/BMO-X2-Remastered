"""AC97 Q35: BMO entrega un lote DMA; el CPU calcula entre dos lecturas."""
import argparse
import json
import re
import struct
import tempfile
import wave
from pathlib import Path

import capstone

from tools.input.input_bench import boot
from tools.platform.platform_contract import H, LLVM, PAGE, ROOT, require, run, sha256

ASM="tools/amd/audio_delegate.asm"
LD="tools/amd/audio_delegate.ld"
WORK=32_000_000
FRAMES=24_960
PERIOD_BYTES=3840
PERIODS=30
EXPECTED="3b559db120415a17ae7f9c02ab7424c29cea30a0b250efceaeb5d57351af7259"
PH=struct.Struct("<II6Q")


def wav(path):
    if not path.is_file() or path.stat().st_size<44:
        return b""
    with wave.open(str(path),"rb") as f:
        require((f.getframerate(),f.getnchannels(),f.getsampwidth())==(48_000,2,2),"formato WAV")
        return f.readframes(f.getnframes())


def capture(path):
    if not path.is_file() or not path.stat().st_size:
        return b"",False
    data=path.read_bytes()
    # En esta compilacion de QEMU, quit puede dejar las dos longitudes
    # a cero. No modificar el original; validar todo el formato y el PCM.
    prefix=(b"RIFF"+bytes(4)+b"WAVEfmt "+struct.pack("<IHHIIHH",16,1,2,48000,192000,4,16)
            +b"data"+bytes(4))
    if data.startswith(prefix):
        payload=data[len(prefix):]
        require(len(payload)%4==0,"captura PCM truncada")
        with wave.open(str(path.with_name("capture-validated.wav")),"wb") as f:
            f.setparams((2,2,48000,0,"NONE","not compressed"))
            f.writeframes(payload)
        return payload,True
    return wav(path),False


def source(report):
    witness=json.loads(report.read_bytes())
    require(witness["pcm_matches_oracle"] and witness["pcm_block_ms"]==5 and witness["pcm_rate"]==48_000
            and witness["pcm_frames"]==FRAMES and witness["pcm_sha256"]==EXPECTED,"recibo de referencia distinto")
    path=(report.parent/witness["pcm_wav"]).resolve()
    require(path.is_relative_to(report.parent.resolve()),"ruta PCM fuera del banco")
    raw=wav(path)
    require(len(raw)==FRAMES*4 and sha256(raw)==EXPECTED,"PCM de referencia distinto")
    return raw



def recovered_source(report):
    """Importar la captura en otro arranque; no es un controlador residente."""
    receipt=report.read_bytes()
    doc=json.loads(receipt)
    w=doc["result"]["audio_recovery"]
    digest=w["recovered_pcm_sha256"]
    require(doc["state"]=="qemu" and doc["engine_cpl"]==3 and doc["real_usb_model"] is True
            and w["scope"]=="qemu_guest_to_host_pcm_capture" and w["same_boot"] is True
            and w["ac97_dma"] is False and w["physical_audio"] is False
            and w["capture_matches_guest_bytes"] is True and w["historic_loss_not_replayed"] is True
            and w["first_pcm_sha256"]==digest,"recibo de recuperacion incompatible")
    r=w["recovered"]
    n=r["last"]-r["first"]+1
    frames=w["recovered_frames"]
    require(0<n<=PERIOD_BYTES*PERIODS//960 and frames==240*n
            and r["captured"]==r["bridge_read"]==n
            and all(r[k]==0 for k in ("lost","unknown","pending_capture","waiting_bridge")),
            "captura recuperada incompleta")
    path=(report.parent/"run"/w["recovered_wav"]).resolve()
    require(path.is_relative_to((report.parent/"run").resolve()),"ruta PCM fuera del banco")
    raw=wav(path)
    require(len(raw)==4*frames and any(raw) and sha256(raw)==digest,"PCM recuperado distinto")
    return raw,dict(scope="separate_qemu_boots",live_playback=False,
                    game_elf_sha256=doc["elf_sha256"],game_receipt_sha256=sha256(receipt),
                    recovered_pcm_sha256=digest,voice=r["voice"])


def user_client(folder,reopen,handoff=False,peer=False):
    name="audio-peer" if peer else "audio-user"
    source="tools/amd/audio_delegate_peer.rs" if peer else "tools/amd/audio_delegate_user.rs"
    obj,raw=folder/(name+".o"),folder/(name+".bin")
    run("rustc",*(["--cfg","reuse_session"] if reopen else []),
        *(["--cfg","page_handoff"] if handoff and not peer else []),
        "--target=x86_64-unknown-none","--edition=2024","--crate-type=lib",
        "-Dwarnings","-Cpanic=abort","-Copt-level=z","-Cno-redzone=yes",
        "-Crelocation-model=static",f"--emit=obj={obj}",source)
    run(LLVM/"ld.lld.exe","-m","elf_x86_64","--defsym=base=0x400000",
        "-T","ring3/input/client.ld","--oformat=binary","--gc-sections",obj,"-o",raw)
    data=raw.read_bytes()
    require(16<len(data)<=PAGE and data[:6]==bytes.fromhex("4889c80f05c3") and
            data.count(bytes.fromhex("0f05"))==1,"cliente Rust fuera de puerta fija")
    return data


def build(folder, raw, send, irq=False, suppress=False, oneshot=False, reopen=False,
          metadata=None, cancel=False, iommu=False,handoff=False,hold=False):
    folder.mkdir()
    (folder/"pcm.bin").write_bytes(raw)
    client=user_client(folder,reopen,handoff) if metadata is not None else None
    peer=user_client(folder,False,peer=True) if handoff else None
    obj,elf=folder/"audio.o",folder/"entry.elf"
    run("nasm","-Werror","-Wall","-w-reloc-rel-dword","-f","elf64",
        *(["-DSEND=1"] if send else []),*(["-DDELEGATE_IRQ=1"] if irq else []),
        *(["-DSUPPRESS_IRQ=1"] if suppress else []),*(["-DONE_SHOT=1"] if oneshot else []),
        *(["-DREOPEN=1"] if reopen else []),
        *(["-DRING3_WAIT=1"] if client is not None else []),*(["-DWAIT_CANCEL=1"] if cancel else []),
        *(["-DAUDIO_IOMMU=1"] if iommu else []),
        *(["-DAUDIO_HANDOFF=1"] if handoff else []),*(["-DHANDOFF_HOLD=1"] if hold else []),
        "-I",folder.as_posix()+"/","-I","kernel/","-I","tools/amd/","-o",obj,ASM)
    layout="tools/amd/audio_delegate_handoff.ld" if handoff else "tools/amd/audio_delegate_wait.ld"
    run(LLVM/"ld.lld.exe","-T",LD if client is None else layout,
        "-z","max-page-size=4096","--build-id=none",obj,"-o",elf)
    symbols={name:int(addr,16) for line in run(LLVM/"llvm-nm.exe",elf).splitlines()
             if (p:=line.split()) and len(p)==3 for addr,_,name in [p]}
    image=elf.read_bytes()
    require(struct.unpack_from("<H",image,56)[0]==4,"segmentos de fixture")
    segments=[PH.unpack_from(image,64+PH.size*i) for i in range(4)]
    for h,flag in zip(segments,(5,6,4,6)):
        require(h[:2]==(1,flag) and h[3]==h[4] and h[3]%PAGE==0 and h[7]==PAGE,"permisos de ELF")
    code,bank=segments[0],segments[2]
    rom=image[bank[2]:bank[2]+bank[5]]
    pcm_size=PERIOD_BYTES*PERIODS
    require(rom.startswith(raw) and not any(rom[len(raw):pcm_size]),"PCM del ELF")
    if client is not None:
        at=symbols["audio_user_image"]-bank[3]
        require(at%PAGE==0 and at>=pcm_size and not any(rom[pcm_size:at]) and
                rom[at:at+len(client)]==client,"cliente no queda en una pagina de lectura")
        end=at+len(client)
        if handoff:
            other=symbols["handoff_peer_code"]-bank[3]
            require(other==at+PAGE and not any(rom[end:other]) and rom[other:]==peer,
                    "receptor fuera de su pagina RX")
            metadata.update(handoff=True,peer_sha256=sha256(peer))
        else:
            require(end==len(rom),"datos despues del cliente")
        metadata.update(symbols=symbols,client_bytes=len(client),client_sha256=sha256(client))
    else:
        require(len(rom)==pcm_size,"PCM con datos sobrantes")
    rx=image[code[2]:code[2]+code[5]]
    cpu=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_64)
    ops=list(cpu.disasm(rx,H))
    require(sum(i.size for i in ops)==len(rx) and len(rx)<=(4096 if iommu else (3072 if client is not None else (2048 if oneshot else (1536 if irq else 1024)))),"cobertura de RX")
    between=[i.mnemonic for i in ops if symbols["_start.work"]<=i.address<
             symbols["_start.work_end"]]
    require(between==["add","dec","jne"],"el bucle de trabajo toca el dispositivo")
    if irq:
        wait=[i.mnemonic for i in ops if symbols["irq_wait.loop"]<=i.address<symbols["irq_wait.resume"]]
        require(wait==["sti","hlt"],"WAIT de sonda debe dormir sin sondeo")
    return image,symbols["witness"],len(rx)


def config(args,_name,bridge,iommu=False):
    require(not bridge,"fixture sin puente")
    # Preservar solo firmware, disco sintetico VGA y debug del banco comun.
    stop=args.index("amd-iommu,dma-remap=on")-1
    amdvi=["-device","amd-iommu,dma-remap=on"] if iommu else []
    return args[:stop]+amdvi+["-device","AC97,addr=1b.0,audiodev=capture",
        "-audiodev","wav,id=capture,path=capture.wav,out.frequency=48000,out.channels=2,out.format=s16"]


def verify_wait_maps(m,case,metadata,iommu=False):
    s=metadata["symbols"]
    root_low=m.memory(s["wait_root"])
    base=(root_low&~0xfff)-(s["wait_u_pdpt"]-H)
    require(0x100000<=base<128*1024*1024 and base%PAGE==0,"base de tablas CPL3")
    start=base+s["wait_root"]-H
    m.command("pmemsave",val=start,size=7*PAGE,filename="wait-maps.bin")
    maps=(case/"wait-maps.bin").read_bytes()
    require(len(maps)==7*PAGE,"tablas CPL3 incompletas")
    nxt=lambda name:base+s[name]-H
    tables={
        "wait_root":{0:nxt("wait_u_pdpt")|7,511:nxt("wait_h_pdpt")|3},
        "wait_h_pdpt":{510:nxt("wait_h_pd")|3},
        "wait_h_pd":{0:nxt("wait_h_pt")|3},
        "wait_u_pdpt":{0:nxt("wait_u_pd")|7},
        "wait_u_pd":{2:nxt("wait_u_pt")|7},
        "wait_u_pt":{0:nxt("audio_user_image")|5,2:nxt("audio_user_stack")|7|(1<<63)},
    }
    # Solo se admiten las hojas virtuales declaradas del ELF. PCM sin U/S.
    high={}
    for index,va in enumerate(range(H,s["__audio_image_end"],PAGE)):
        flags=1
        if va>=s["__audio_control"]: flags|=1<<63
        if s["__audio_control"]<=va<s["__audio_bank"] or va>=s["__audio_state"]: flags|=2
        high[index]=base+va-H|flags
    if iommu:
        high.update({256:0x80000000fed8001b,258:0x80000000fed8201b})
    tables["wait_h_pt"]=high
    for table,wanted in tables.items():
        got=struct.unpack_from("<512Q",maps,s[table]-s["wait_root"])
        require(all((pte&~0x60 if i in wanted else pte)==wanted.get(i,0)
                    for i,pte in enumerate(got)),"permisos fuera de perfil: "+table)
    return base


def verify_iommu(m,case,metadata,base,witness):
    syms=metadata["symbols"]
    acks=m.memory(witness+104)
    pages=(PERIOD_BYTES*PERIODS+PAGE-1)//PAGE
    first_ack=32+(pages+2)*16
    final_ack=first_ack+(pages+2)*16
    require((acks&0xffffffff,acks>>32)==(first_ack,final_ack) and
            m.memory(syms["audio_dma_ack"])==final_ack,"invalidaciones IOMMU sin acuse")
    for name,size in (("audio_dma_pt",PAGE),("audio_dma_dte",2*PAGE)):
        m.command("pmemsave",val=base+syms[name]-H,size=size,filename=name+".bin")
    require(not any((case/"audio_dma_pt.bin").read_bytes()),"hojas DMA aun presentes")
    dte=(case/"audio_dma_dte.bin").read_bytes()
    entry=(1<<61)|(base+syms["audio_dma_pt"]-H)|0x203
    table=bytearray(2*PAGE)
    struct.pack_into("<4Q",table,0xd8*32,entry,1,0,0)
    require(dte==table,"permisos DMA distintos del RID AC97 de solo lectura")
    trace=(case/"trace").read_text()
    fault_matches=list(re.finditer(r"amdvi_page_fault .*?address (0x[0-9a-f]+)",trace))
    fault_offsets=[int(q[1],16) for q in fault_matches]
    handoff=bool(metadata.get("handoff"))
    require(fault_offsets==([] if handoff else [0x1000,0x1004]),"traza DMA de lista retirada no esperada")
    waits=list(re.finditer(r"amdvi_completion_wait .*?address (0x\w+) and store data (0x\w+)",trace))
    ack_address=base+syms["audio_dma_ack"]-H
    require([(int(q[1],16),int(q[2],16)) for q in waits]==
            [(ack_address,n) for n in (32,first_ack,final_ack)] and
            (handoff or waits[1].end()<fault_matches[0].start()<waits[2].start()),
            "orden del acuse y rechazo IOMMU")
    translations=[(match.start(),match[1],int(match[2],16),int(match[3],16)) for match in re.finditer(
        r"amdvi_translation_result devid: (\S+) gpa (0x\w+) hpa (0x\w+)",trace)]
    admitted=[(pos,rid,io,hpa) for pos,rid,io,hpa in translations if hpa]
    require(admitted and all(rid=="00:1b.0" for _,rid,_,_ in admitted),"traduccion de otro RID")
    old,new=0x1000,0x40000
    bdl=base+syms["bdl"]-H
    pcm=base+syms["pcm"]-H
    split=waits[1].end() if handoff else fault_matches[0].start()
    require([io for _,rid,io,hpa in translations if not hpa and rid=="00:1b.0"]==fault_offsets,
            "los accesos negados no deben traducirse")
    for pos,_,io,hpa in admitted:
        low=old if pos<split else new
        require(low<=io<low+(pages+1)*PAGE,"IOVA fuera del prestamo")
        offset=(io-low)&~(PAGE-1) # La traza informa la base fisica de la hoja.
        want=bdl+offset if offset<PAGE else pcm+offset-PAGE
        require(hpa==want,"traduccion FISICA incorrecta")
    require(any(io==old and hpa==bdl for _,_,io,hpa in admitted) and
            any(io==new and hpa==bdl for _,_,io,hpa in admitted),"no se probo la misma lista fisica")
    require(len(re.findall(r"amdvi_pages_inval .*?domain 0x1\b",trace))==2*(pages+1),
            "invalidaciones de hojas distintas")
    return dict(iommu_requester="00:1b.0",iommu_read_only=True,old_iova=old,new_iova=new,
                old_iova_denied=None if handoff else True,validated_dma_translations=len(admitted),
                first_revocation_ack=first_ack,final_revocation_ack=final_ack,
                first_dma_fault_offsets=fault_offsets,io_tables_clear=True)


def observe(m,case,witness,send,irq=False,expect_device=False,oneshot=False,reopen=False,
            metadata=None,cancel=False,iommu=False):
    require((case/"debug.log").read_bytes()==b"A","fixture AC97 no completo")
    before_after=m.memory(witness)
    checksum=m.memory(witness+8)
    status_position=m.memory(witness+16)
    done=m.memory(witness+24)
    before,after=before_after&0xffffffff,before_after>>32
    status,final=status_position&0xffff,status_position>>32
    require((done&0xffffffff)==1 and checksum==WORK*(WORK+1)//2,"lote CPU distinto")
    if cancel:
        require(before<after<=final<PERIOD_BYTES*PERIODS//2 and status&1,"no se cancelo DMA activa")
    elif send:
        require(before<after<=final==PERIOD_BYTES*PERIODS//2 and status&5==5 and not status&16,
                f"el dispositivo no avanzo durante computo: {before}/{after}/{final}, SR={status:#x}")
    else:
        require(before==after==final and status&1,"avance con RUN apagado")
    row=dict(position_before_words=before,position_after_work_words=after,position_final_words=final,
             cpu_iterations=WORK,cpu_sum=checksum,device_status=status)
    if irq:
        details=m.memory(witness+32)
        device_irqs=done>>32
        ticks=details&0xffffffff
        line=(details>>32)&0xff
        why=(details>>40)&0xff
        clock_ok=ticks==(0 if expect_device or cancel else 1) if oneshot else (
            0<=ticks<100 if expect_device else ticks==100)
        require(line in (10,11) and (why,device_irqs)==((3,0) if cancel else (1,1) if expect_device else (2,0))
                and clock_ok,"fin por IRQ, plazo o cancelacion distinto")
        row.update(device_irqs=device_irqs,clock_irqs=ticks,pci_irq_line=line,
                   completion="cancelled" if cancel else "device_irq" if expect_device else "clock_deadline")
        if oneshot:
            flags=m.memory(witness+40)&0xff
            require(flags==0 if expect_device or cancel else flags&0xa0==0xa0,
                    "registro C no confirma alarma")
            row["rtc_status_c"]=flags
    if metadata is not None:
        calls=m.memory(witness+72)
        payload=m.memory(witness+80)
        waits,cancels,closed,stale,receipt=struct.unpack("<BBBBI",struct.pack("<Q",calls))
        code=struct.unpack("<q",struct.pack("<Q",payload))[0]
        require((waits,cancels,closed,stale,receipt,code)==
                ((0,1,1,1,3,-6) if cancel else (1,0,1,1,1,0) if expect_device else (1,0,1,1,2,-4)),
                "recibo de Ring 3 incorrecto")
        base=verify_wait_maps(m,case,metadata,iommu)
        row.update(ring3_reply=code,ring3_event=receipt,ring3_wait_calls=waits,
                   ring3_cancel_calls=cancels,stale_handle_rejected=True,
                   ring3_dma_memory=bool(metadata.get("handoff")),ring3_user_pages=2,
                   ring3_client_sha256=metadata["client_sha256"])
        if metadata.get("handoff"):
            row.update(ring3_user_pages_at_entry=3,ring3_user_pages_after_retirement=2,
                       ring3_loan_cpu_readonly=True,ring3_dma_descriptors_mapped=False)

    if reopen:
        first=m.memory(witness+48)
        next_lot=m.memory(witness+56)
        bdl=m.memory(witness+64)
        first_bdl,second_bdl=bdl&0xffffffff,bdl>>32
        if iommu:
            require((first_bdl,second_bdl)==(0x1000,0x40000),"generaciones IOVA distintas")
            row.update(verify_iommu(m,case,metadata,base,witness))
        else:
            require(0x100000<=first_bdl<128*1024*1024 and first_bdl==second_bdl and
                    first_bdl%16==0,"lista fisica no reutilizada")

        status,civ,retained,halted,command=struct.unpack("<HBBHH",struct.pack("<Q",first))
        stale,accepted,_,_,epoch,eligible,_,_=struct.pack("<Q",next_lot)
        require(status&1==0 and 1<=civ<PERIODS-1 and halted&1 and not command&4
                and (retained,stale,accepted,epoch,eligible)==(1,1,1,2,1),
                "reapertura antes de detener DMA o generacion invalida")
        row.update(first_completion="clock_deadline",first_device_active=True,first_completed_civ=civ,
                   retained_at_deadline=True,dma_halted_before_reuse=True,
                   pci_bus_master_disabled_before_reuse=True,
                   old_ticket_rejected=True,final_generation=epoch,same_bdl=True)
    if metadata is not None and reopen:
        first=m.memory(witness+88)
        code=struct.unpack("<q",struct.pack("<Q",m.memory(witness+96)))[0]
        require(first==0x0000000201010001 and code==-4,"no volvio del primer WAIT al mismo cliente")
        row.update(ring3_first_reply=code,ring3_first_event=2,ring3_resumed_same_session=True,
                   ring3_old_generation_denied=True)
    return row


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    inputs=parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--report",type=Path,help="Recibo audio_pair con PCM verificado")
    inputs.add_argument("--recovered-report",type=Path,help="Recibo local doom_usb_live; reproduce en otro QEMU")
    clock=parser.add_mutually_exclusive_group()
    clock.add_argument("--irq",action="store_true",help="Esperar fin AC97 por IRQ con plazo PIT periodico")
    clock.add_argument("--oneshot",action="store_true",help="Esperar fin AC97 por IRQ con alarma RTC unica")
    clock.add_argument("--reopen",action="store_true",help="Vencer con DMA activa y probar una reapertura")
    clock.add_argument("--ring3",action="store_true",help="CPL3 recibe fin, plazo o cancelacion")
    clock.add_argument("--ring3-reopen",action="store_true",help="Reanudar el mismo cliente Rust con otra generacion")
    clock.add_argument("--iommu",action="store_true",help="Reapertura CPL3 con revocacion AMD-Vi")
    clock.add_argument("--handoff",action="store_true",help="Ceder pagina revocada entre dos servicios CPL3")
    parser.add_argument("--handoff-no-ack",action="store_true",help="Control sin ultimo acuse DMA")
    opts=parser.parse_args()
    if opts.handoff_no_ack and not opts.handoff:
        parser.error("--handoff-no-ack requiere --handoff")
    iommu=opts.iommu or opts.handoff
    raw,origin=recovered_source(opts.recovered_report) if opts.recovered_report else (source(opts.report),None)
    folder=Path(tempfile.mkdtemp(prefix="audio-delegate-",dir=ROOT/"build/host")).relative_to(ROOT)
    print(folder,flush=True)
    cases={}
    runs=[("run",True),("held",False)]
    reopen=opts.reopen or opts.ring3_reopen or iommu
    ring3=opts.ring3 or opts.ring3_reopen or iommu
    oneshot=opts.oneshot or reopen or ring3
    special=opts.irq or oneshot
    if reopen:
        runs=[("reopened",True)]
    elif special:
        runs.insert(1,("masked",True))
    if opts.ring3:
        runs.append(("cancelled",True))
    for label,send in runs:
        meta={} if ring3 else None
        cancel=label=="cancelled"
        image,witness,size=build(folder/(label+"-build"),raw,send,special,label=="masked",
                                  oneshot,reopen,meta,cancel,iommu,opts.handoff,opts.handoff_no_ack)
        case=(folder/label).resolve()
        def inspect_case(m,c,p):
            proof={}
            if opts.handoff:
                from tools.amd.audio_handoff import verify_handoff
                proof["handoff"]=verify_handoff(m,c,meta,raw,opts.handoff_no_ack)
            if not opts.handoff_no_ack:
                proof.update(observe(m,c,witness,send,special,label in ("run","reopened"),
                                     oneshot,reopen,meta,cancel,iommu))
            return proof
        row=boot(case,image,inspect_case,configure_machine=lambda a,n,b:config(a,n,b,iommu))
        captured,header_rebuilt=capture(case/"capture.wav")
        if send and not cancel:
            at=captured.find(raw)
            require(at>=0 and at%4==0 and not any(captured[:at]+captured[at+len(raw):]),
                    "WAV distinto de la referencia o energia extra")
            row.update(pcm_offset_frames=at//4,pcm_exact=True,pcm_sha256=sha256(captured[at:at+len(raw)]))
        else:
            require(not any(captured),"audio sin arrancar el dispositivo")
            row.update(pcm_exact=False)
        cases[label]=dict(row,wav_frames=len(captured)//4,header_rebuilt=header_rebuilt,elf_sha256=sha256(image),rx_bytes=size)
        print(label,cases[label],flush=True)
    report=dict(state="qemu",device="AC97",board="Q35 TCG",real_hardware=False,
                production_driver=False,ring3_wait=ring3,window_audio_bridge=False,
                pcm_reference_frames=len(raw)//4,reference_mixer_block_ms=5,dma_period_ms=20,
                descriptors=PERIODS,cases=cases)
    if special:
        report.update(completion_mode="ac97_intx_or_rtc_alarm" if oneshot else "ac97_intx_or_pit_deadline",
                      guest_wait="cpl3_wait_sti_hlt" if ring3 else "sti_hlt", no_poll_in_wait=True)
    if reopen:
        report.update(reopen=True, same_boot=True, iommu_revocation=iommu and not opts.handoff_no_ack)
    if origin is not None:
        report["recovered_source"]=origin
    (folder/"report.json").write_text(json.dumps(report,indent=2)+"\n","ascii")
    print("GREEN: DMA QEMU avanzo durante un lote CPU sin E/S intermedia")


if __name__=="__main__":
    main()
