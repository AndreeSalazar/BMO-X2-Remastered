"""AC97 Q35: BMO entrega un lote DMA; el CPU calcula entre dos lecturas."""
import argparse
import json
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


def build(folder, raw, send, irq=False, suppress=False, oneshot=False, reopen=False):
    folder.mkdir()
    (folder/"pcm.bin").write_bytes(raw)
    obj,elf=folder/"audio.o",folder/"entry.elf"
    run("nasm","-Werror","-Wall","-w-reloc-rel-dword","-f","elf64",
        *(["-DSEND=1"] if send else []),*(["-DDELEGATE_IRQ=1"] if irq else []),
        *(["-DSUPPRESS_IRQ=1"] if suppress else []),*(["-DONE_SHOT=1"] if oneshot else []),
        *(["-DREOPEN=1"] if reopen else []),
        "-I",folder.as_posix()+"/","-I","kernel/","-I","tools/amd/","-o",obj,ASM)
    run(LLVM/"ld.lld.exe","-T",LD,"-z","max-page-size=4096","--build-id=none",obj,"-o",elf)
    symbols={name:int(addr,16) for line in run(LLVM/"llvm-nm.exe",elf).splitlines()
             if (p:=line.split()) and len(p)==3 for addr,_,name in [p]}
    image=elf.read_bytes()
    require(struct.unpack_from("<H",image,56)[0]==4,"segmentos de fixture")
    segments=[PH.unpack_from(image,64+PH.size*i) for i in range(4)]
    for h,flag in zip(segments,(5,6,4,6)):
        require(h[:2]==(1,flag) and h[3]==h[4] and h[3]%PAGE==0 and h[7]==PAGE,"permisos de ELF")
    code,bank=segments[0],segments[2]
    rom=image[bank[2]:bank[2]+bank[5]]
    require(len(rom)==PERIOD_BYTES*PERIODS and rom.startswith(raw) and not any(rom[len(raw):]),"PCM del ELF")
    rx=image[code[2]:code[2]+code[5]]
    cpu=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_64)
    ops=list(cpu.disasm(rx,H))
    require(sum(i.size for i in ops)==len(rx) and len(rx)<=(2048 if oneshot else (1536 if irq else 1024)),"cobertura de RX")
    between=[i.mnemonic for i in ops if symbols["_start.work"]<=i.address<
             symbols["_start.work_end"]]
    require(between==["add","dec","jne"],"el bucle de trabajo toca el dispositivo")
    if irq:
        wait=[i.mnemonic for i in ops if symbols["irq_wait.loop"]<=i.address<symbols["irq_wait.resume"]]
        require(wait==["sti","hlt"],"WAIT de sonda debe dormir sin sondeo")
    return image,symbols["witness"],len(rx)


def config(args,_name,bridge):
    require(not bridge,"fixture sin puente")
    # Preservar solo firmware, disco sintetico VGA y debug del banco comun.
    stop=args.index("amd-iommu,dma-remap=on")-1
    return args[:stop]+["-device","AC97,addr=1b.0,audiodev=capture",
        "-audiodev","wav,id=capture,path=capture.wav,out.frequency=48000,out.channels=2,out.format=s16"]


def observe(m,case,witness,send,irq=False,expect_device=False,oneshot=False,reopen=False):
    require((case/"debug.log").read_bytes()==b"A","fixture AC97 no completo")
    before_after=m.memory(witness)
    checksum=m.memory(witness+8)
    status_position=m.memory(witness+16)
    done=m.memory(witness+24)
    before,after=before_after&0xffffffff,before_after>>32
    status,final=status_position&0xffff,status_position>>32
    require((done&0xffffffff)==1 and checksum==WORK*(WORK+1)//2,"lote CPU distinto")
    if send:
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
        clock_ok=ticks==(0 if expect_device else 1) if oneshot else (
            0<=ticks<100 if expect_device else ticks==100)
        require(line in (10,11) and (why,device_irqs)==((1,1) if expect_device else (2,0))
                and clock_ok,"fin por IRQ o plazo distinto")
        row.update(device_irqs=device_irqs,clock_irqs=ticks,pci_irq_line=line,
                   completion="device_irq" if expect_device else "clock_deadline")
        if oneshot:
            flags=m.memory(witness+40)&0xff
            require(flags==0 if expect_device else flags&0xa0==0xa0,"registro C no confirma alarma")
            row["rtc_status_c"]=flags
    if reopen:
        first=m.memory(witness+48)
        next_lot=m.memory(witness+56)
        bdl=m.memory(witness+64)
        first_bdl,second_bdl=bdl&0xffffffff,bdl>>32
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
    return row


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report",type=Path,required=True,help="Recibo audio_pair con PCM verificado")
    clock=parser.add_mutually_exclusive_group()
    clock.add_argument("--irq",action="store_true",help="Esperar fin AC97 por IRQ con plazo PIT periodico")
    clock.add_argument("--oneshot",action="store_true",help="Esperar fin AC97 por IRQ con alarma RTC unica")
    clock.add_argument("--reopen",action="store_true",help="Vencer con DMA activa y probar una reapertura")
    opts=parser.parse_args()
    raw=source(opts.report)
    folder=Path(tempfile.mkdtemp(prefix="audio-delegate-",dir=ROOT/"build/host")).relative_to(ROOT)
    print(folder,flush=True)
    cases={}
    runs=[("run",True),("held",False)]
    oneshot=opts.oneshot or opts.reopen
    special=opts.irq or oneshot
    if opts.reopen:
        runs=[("reopened",True)]
    elif special:
        runs.insert(1,("masked",True))
    for label,send in runs:
        image,witness,size=build(folder/(label+"-build"),raw,send,special,label=="masked",oneshot,opts.reopen)
        case=(folder/label).resolve()
        row=boot(case,image,lambda m,c,p:observe(m,c,witness,send,special,label in ("run","reopened"),oneshot,opts.reopen),
                 configure_machine=config)
        captured,header_rebuilt=capture(case/"capture.wav")
        if send:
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
                production_driver=False,ring3_wait=False,window_audio_bridge=False,
                pcm_reference_frames=FRAMES,reference_mixer_block_ms=5,dma_period_ms=20,
                descriptors=PERIODS,cases=cases)
    if special:
        report.update(completion_mode="ac97_intx_or_rtc_alarm" if oneshot else "ac97_intx_or_pit_deadline",
                      guest_wait="sti_hlt", no_poll_in_wait=True)
    if opts.reopen:
        report.update(reopen=True, same_boot=True, iommu_revocation=False)
    (folder/"report.json").write_text(json.dumps(report,indent=2)+"\n","ascii")
    print("GREEN: DMA QEMU avanzo durante un lote CPU sin E/S intermedia")


if __name__=="__main__":
    main()
