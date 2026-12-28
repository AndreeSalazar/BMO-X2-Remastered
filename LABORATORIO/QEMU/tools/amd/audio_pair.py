"""Audio Ring 3 en dos contextos SMP, solo QEMU."""
import argparse
import json
import os
import shutil
import struct
import tempfile
import time
import wave
from pathlib import Path

import capstone as cs

from tools.amd.pair_bench import machine, pages
from tools.amd import audio_pair_game as game
from tools.amd import audio_pair_stream
from tools.amd.pair_contract import DIR, PAIR, CLIENT, analyze, assemble
from tools.core.qmp import registers
from tools.input.input_bench import boot
from tools.doom.doom_iwad import IWAD, WAD
from tools.platform.platform_contract import H, LLVM, PAGE, ROOT, require, run, sha256

SOURCE="ring3/services/audio_pair.rs"
PH=struct.Struct("<II6Q")
USER=0x400000


def build(folder,voice=None,request=None,restart=False,live_game=False,flow=False,output=False,device_restart=False):
    base,labels,deps,normal=assemble(folder/"baseline")
    analyze(base,labels,deps,normal)
    work=folder/"probe"
    work.mkdir()
    src=ROOT/(PAIR+"entry.inc")
    original=src.read_text("ascii")
    old="%define USER_DEPTH 80"
    require(original.count(old)==1,"presupuesto de pila base")
    overlay=work/(PAIR.removeprefix("kernel/")+"entry.inc")
    overlay.parent.mkdir(parents=True)
    overlay.write_text(original.replace(old,"%define USER_DEPTH 3072"),"ascii",newline="\n")
    scripts=PAIR+"boot.ld"
    extra_objects=[]
    if voice is not None:
        overlay_source(work,PAIR+"context.inc",
            ("add rax, 50000000",f"add rax, {500000000 if device_restart else 250000000}"))
        overlay_source(work,DIR+"local/map.inc",
            ("128*1024*1024-28*PAGE","128*1024*1024-33*PAGE"))
        overlay_source(work,PAIR+"memory.inc",("    loop .space", """    loop .space
    lea rax, [rbx+30*PAGE+5]
    bts rax, 63
    mov [low_b+2*PAGE+32], rax
    add rax, PAGE
    mov [low_b+2*PAGE+40], rax
    add rax, PAGE
    mov [low_b+2*PAGE+48], rax"""))
        if restart:
            append_overlay(work,PAIR+"memory.inc",("    jmp release_second", """    mov rax, [rsi+32]
    or rax, [rsi+40]
    or rax, [rsi+48]
    jnz unexpected
    mov rax, [root_pa]
    add rax, 17*PAGE+5
    bts rax, 63
    mov [rsi+32], rax
    add rax, PAGE
    mov [rsi+40], rax
    add rax, PAGE
    mov [rsi+48], rax
    jmp release_second"""))
        overlay_source(work,PAIR+"gate.inc",("    mov [rdi+16], rax\n%ifdef AMD_SURFACE", """    mov [rdi+16], rax
    mov [rdi+32], rax
    mov [rdi+40], rax
    mov [rdi+48], rax
%ifdef AMD_SURFACE"""))
        script=(ROOT/scripts).read_text("ascii").replace("    policy PT_LOAD FLAGS(5);",
                 "    policy PT_LOAD FLAGS(5);\n    voice PT_LOAD FLAGS(4);")
        anchor="    /DISCARD/"
        require(script.count(anchor)==1,"enlace de banco")
        script=script.replace(anchor,
            "    . = _start + 30*4096;\n    .voice : { *(.voice) } :voice\n"+anchor)
        scripts=work/"audio.ld"
        scripts.write_text(script,"ascii",newline="\n")
        (work/"bank.bin").write_bytes(voice.ljust(3*PAGE,b"\0"))
        bank_source=work/"bank.asm"
        bank_source.write_text('section .voice progbits alloc noexec nowrite align=4096\n'
                               'incbin "bank.bin"\n',"ascii",newline="\n")
        bank_o=work/"bank.o"
        run("nasm","-f","elf64","-I",work.as_posix()+"/","-o",bank_o,bank_source)
        extra_objects.append(bank_o)
    plan=None
    if device_restart:
        overlay_source(work,PAIR+"barrier.inc",("await_pair:\n    mov edi, 1024",
                                               "await_pair:\n    mov edi, 8192"))
    if live_game:
        game_obj,plan=game.payload(work,flow,output,device_restart)
        extra_objects.append(game_obj)
        scripts=game.configure(work,scripts,plan,lambda name,*pairs:append_overlay(work,name,*pairs),output)
    o=work/"audio.o"
    previous=os.environ.get("BMO_PAIR_ORDER")
    try:
        if request is not None:
            artifact=work/"voice-order.bin"
            artifact.write_bytes(request)
            os.environ["BMO_PAIR_ORDER"]=str(artifact.resolve())
        run("rustc","--edition=2024","--target=x86_64-unknown-none","--crate-type=lib",
            "-Copt-level=2","-Cpanic=abort","-Cno-redzone=yes","-Crelocation-model=static",
            "-Cjump-tables=no","-Dwarnings",*(["--cfg","voice_bank"] if voice is not None else []),
            *(["--cfg","restart_voice"] if restart else []),
            *(["--cfg","live_doom"] if live_game else []),
            *(["--cfg","dma_output"] if output else []),
            *(["--cfg","dma_restart"] if device_restart else []),
            f"--emit=obj={o}",SOURCE)
    finally:
        if previous is None:
            os.environ.pop("BMO_PAIR_ORDER",None)
        else:
            os.environ["BMO_PAIR_ORDER"]=previous
    elf=work/"client.elf"
    run(LLVM/"ld.lld.exe","-m","elf_x86_64","--defsym=base=0x400000","-T",CLIENT,
        "--gc-sections","--no-undefined",o,"-o",elf)
    raw=work/"pair.bin"
    run(LLVM/"llvm-objcopy.exe","-O","binary",elf,raw)
    client=raw.read_bytes()
    require(client[:16]==normal[:16] and len(client)<=PAGE,"marco del cliente audio")
    # El servicio conserva la unica puerta. El rodata no se disensambla.
    cpu=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    text_size=next(int(p[1]) for ln in run(LLVM/"llvm-size.exe","-A",elf).splitlines()
                   if (p:=ln.split()) and p[0]==".text")
    instructions=list(cpu.disasm(client[16:16+text_size],USER+16))
    forbidden={"hlt","cli","sti","in","out","rdmsr","wrmsr","syscall","sysenter","int",
               "iret","iretq","lgdt","lidt","cpuid"}
    require(sum(x.size for x in instructions)==text_size and
            not forbidden&{i.mnemonic for i in instructions},"RX del cliente audio")
    asm=work/"kernel.o"
    run("nasm","-Wall","-Werror","-w-reloc-rel-dword","-DAMD_MASTER=1","-DAMD_LOCAL=1","-DAMD_PAIR=1",
        *(["-DPAIR_AC97_RESTART=1"] if device_restart else []),
        "-I",work.as_posix()+"/","-I","kernel/","-f","elf64","-MD",work/"kernel.d",DIR+"bootstrap/boot.asm","-o",asm)
    require(overlay.as_posix() in (work/"kernel.d").read_text("ascii"),"no se uso el marco QEMU")
    kernel=work/"entry.elf"
    elf_symbols=work/"symbols.elf"
    args=(LLVM/"ld.lld.exe","-T",scripts,"-z","max-page-size=4096",
          "--build-id=none",asm,*extra_objects)
    run(*args,"-o",elf_symbols)
    run(*args,"--strip-all","-o",kernel)
    positions={}
    for line in run(LLVM/"llvm-nm.exe","-n",elf_symbols).splitlines():
        addr,kind,name=line.split()
        if kind.lower()!="a":
            positions[name]=int(addr,16)-H
    image=kernel.read_bytes()
    before=[PH.unpack_from(base,64+i*PH.size) for i in range(5)]
    after=[PH.unpack_from(image,64+i*PH.size) for i in range(5)]
    require(all(a[:2]==b[:2] and a[3:5]==b[3:5] and a[-1]==b[-1] for a,b in zip(before,after))
            and before[1][5:]==after[1][5:] and before[3][5:]==after[3][5:]
            and after[2][5:7]==(len(client),len(client)) and after[2][1]==4,
            "perfil QEMU altero el mapa de Ring 0")
    if voice is not None:
        require(struct.unpack_from("<H",image,56)[0]==(9 if live_game else 6),"segmento de banco ausente")
        flag=PH.unpack_from(image,64+5*PH.size)
        require(flag[:2]==(1,4) and flag[3:]==(H+30*PAGE,H+30*PAGE,3*PAGE,3*PAGE,PAGE)
                and image[flag[2]:flag[2]+3*PAGE]==voice.ljust(3*PAGE,b"\0"),
                "el banco no es un segmento fisico de solo lectura")
    if live_game:
        require(struct.unpack_from("<H",image,56)[0]==9,"el productor carece de segmentos privados")
        extra=[PH.unpack_from(image,64+i*PH.size) for i in range(6,9)]
        require([p[1] for p in extra]==[6,4,6] and
                all(p[0]==1 and p[3]==p[4] and p[3]%PAGE==0 and
                    p[5]<=p[6] and p[7]==PAGE for p in extra) and
                all(a[3]+a[6]<=b[3] for a,b in zip(extra,extra[1:])),
                "segmentos extra no tienen permisos o limites del perfil")
    for idx,end in ((0,"code_end"),(4,"policy_end")):
        off,va,span=after[idx][2],after[idx][3],after[idx][5]
        old_off,old_va,old_span=before[idx][2],before[idx][3],before[idx][5]
        old=list(cpu.disasm(base[old_off:old_off+old_span],old_va))
        new=list(cpu.disasm(image[off:off+span],va))
        require(sum(i.size for i in new)==span and span<=PAGE and
                (voice is not None or [i.mnemonic for i in old]==[i.mnemonic for i in new]) and
                positions[end]==va-H+span,"politica del supervisor distinta: "+end)
    require(all(positions[name]==labels[name] for name in ("slots","root_pa","stack_a","stack_b")),
            "testigos desplazados")
    return image,positions,client,plan


def overlay_source(work,name,change):
    raw=(ROOT/name).read_text("ascii")
    old,new=change
    require(raw.count(old)==1,"fuente de aislamiento distinta: "+name)
    path=work/name.removeprefix("kernel/")
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(raw.replace(old,new),"ascii",newline="\n")


def append_overlay(work,name,*changes):
    path=work/name.removeprefix("kernel/")
    raw=(path if path.is_file() else ROOT/name).read_text("ascii")
    for old,new in changes:
        require(raw.count(old)==1,"fuente de QEMU distinta: "+name)
        raw=raw.replace(old,new)
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(raw,"ascii",newline="\n")


def observe(m,c,p,l):
    limit=time.monotonic()+5
    read=lambda pos:m.memory(H+pos)
    while read(l["stack_b"])!=8:
        if time.monotonic()>=limit:
            for cpu_id in (2,4):
                offset=l["slots"]+cpu_id*PAGE
                print(cpu_id,registers(m,cpu_id)[:510])
                print({i:hex(read(offset+i)) for i in (64,112,120,128,136,144,152,160,168,200,232)})
            raise ValueError("no avanzo el consumidor: "+(c/"debug.log").read_text("ascii"))
        time.sleep(.002)
    m.command("stop")
    root=read(l["root_pa"])
    base=root-13*PAGE
    require(base%PAGE==0 and PAGE<=base<=128*1024*1024-28*PAGE,"raices SMP")
    m.command("pmemsave",val=base,size=28*PAGE,filename="audio-pair.bin")
    raw=(c/"audio-pair.bin").read_bytes()
    pages(raw,base,True)
    fields=lambda cpu,n,k="I":struct.unpack_from("<"+k,raw,l["slots"]+PAGE*cpu+n)[0]
    require(fields(2,152)==3 and fields(4,152)==12 and fields(4,204)>=500_000,
            "llamadas o espera del consumidor")
    require(read(l["stack_a"])==0x50524f44,"productor no suspendio sus envios")
    proof=[]
    for i in range(8):
        peaks,frame=struct.unpack_from("<QQ",raw,l["stack_b"]+16+i*16)
        expected=32512 if i<3 else 0
        require(peaks==(32512<<32)|expected and frame==(32512<<16)|expected,
                "pistas no independientes en bloque "+str(i))
        proof.append([peaks&0xffffffff,peaks>>32])
    cpl=[]
    for idx in (2,4):
        live="CPL=3" in registers(m,idx)
        saved=fields(idx,240,"Q")
        require(fields(idx,184,"B")==1 and (live or USER<=saved<USER+PAGE),
                "sin contexto CPL3 activo")
        cpl.append("live" if live else "saved")
    return dict(state="qemu",game=False,producer_lapic=2,consumer_lapic=4,producer_calls=3,
                waits=8,frame_count=1920,track_peaks=proof,contexts=cpl,mixer="rust",device=False)


def pistol():
    wad=WAD.read_bytes()
    require(sha256(wad)==IWAD,"IWAD Freedoom fuera de la referencia")
    count,table=struct.unpack_from("<II",wad,4)
    idx,off,size=next((i,off,n) for i in range(count)
                      for off,n,name in [struct.unpack_from("<II8s",wad,table+i*16)]
                      if name==b"DSPISTOL")
    data=wad[off:off+size]
    require(len(data)==11034 and struct.unpack_from("<HHI",data)==(3,22050,11026),"DMX de pistola")
    return idx,data


def voice_order(index,path):
    if path is None:
        return struct.pack("<2H4B",index,1,0,127,127,0x10)
    report=json.loads(path.read_bytes())
    audio=report["result"]["audio"]
    require(report["state"]=="qemu" and report["engine_cpl"]==3 and
            report["same_boot"] is True and audio["sound"]=="DSPISTOL" and
            audio["master_gain"]==100 and not audio["limiter"] and audio["frames"]==20160,
            "se requiere reporte de Doom Q35 a ganancia 100, sin limitador")
    raw=bytes.fromhex(audio["voice_order"])
    asset,generation,channel,vol,pan,encoding=struct.unpack("<2H4B",raw)
    require(asset==index and generation==1 and channel<16 and vol<=127 and pan<=254
            and encoding==0x10,"orden externa fuera de contrato")
    return raw


def reference_pcm(bank,request,frames=game.PCM_FRAMES):
    _,_,_,volume,pan,_=struct.unpack("<2H4B",request)
    gains=(volume*(254-pan)*256//(127*254),volume*pan*256//(127*254))
    data=bank[24:-16]
    samples=bytearray(frames*4)
    pos=0
    for i in range(frames):
        sample,frac=divmod(i*22050,48000)
        if sample<len(data):
            a,b=data[sample],data[min(sample+1,len(data)-1)]
            num=(b-a)*frac*2
            pcm=(a-128)*256+(abs(num)//375)*(-1 if num<0 else 1)
        else:
            pcm=0
        for gain in gains:
            scaled=(abs(pcm)*gain//256)*(-1 if pcm<0 else 1)
            struct.pack_into("<h",samples,pos,scaled)
            pos+=2
    return bytes(samples)


def pcm_digest(pcm):
    value=0xcbf29ce484222325
    for (sample,) in struct.iter_unpack("<H",pcm):
        value=((value^sample)*0x100000001b3)&((1<<64)-1)
    return value


def mix_digest(bank,request,frames=game.PCM_FRAMES):
    return pcm_digest(reference_pcm(bank,request,frames))


def captured_digest(path):
    info=json.loads(path.read_bytes())["result"]["audio"]
    with wave.open(str(path.parent/"run/freedoom-disparo-ring3.wav"),"rb") as source:
        require((source.getframerate(),source.getnchannels(),source.getsampwidth(),source.getnframes())==
                (48000,2,2,20160),"formato oraculo PCM de la partida")
        pcm=source.readframes(20160)
    require(sha256(pcm)==info["pcm_sha256"],"WAV de partida distinto del reporte")
    return pcm_digest(pcm)


def inspect_bank(m,c,p,l,bank,request,captured=None):
    limit=time.monotonic()+6
    read=lambda pos:m.memory(H+pos)
    while read(l["stack_b"]+24)!=1:
        require(time.monotonic()<limit,"el consumidor aislado no completo el banco: "+
                (c/"debug.log").read_text("ascii"))
        time.sleep(.01)
    m.command("stop")
    base=read(l["root_pa"])-13*PAGE
    require(base%PAGE==0 and PAGE<=base<=128*1024*1024-33*PAGE,"raices SMP del banco")
    m.command("pmemsave",val=base,size=33*PAGE,filename="audio-isolated.bin")
    raw=bytearray((c/"audio-isolated.bin").read_bytes())
    require(raw[30*PAGE:33*PAGE]==bank.ljust(3*PAGE,b"\0"),"banco fisico alterado")
    for i in range(3):
        off=l["low_b"]+2*PAGE+8*(4+i)
        leaf,=struct.unpack_from("<Q",raw,off)
        require(leaf&~0x20==((1<<63)|base+(30+i)*PAGE|5),"el banco no es R/NX privado")
        struct.pack_into("<Q",raw,off,0)
    pages(raw[:28*PAGE],base,True)
    for idx,root in ((2,13),(4,20)):
        require(f"CR3={base+root*PAGE:016x}" in registers(m,idx),"CR3 distinto al esperado")
    n,digest,rejected,done,seen,prefix=struct.unpack_from("<6Q",raw,l["stack_b"])
    require((n,digest,rejected,done,seen)==(104,mix_digest(bank,request),2,1,int.from_bytes(request,"little")),
            "PCM o peticion fuera de contrato")
    require(prefix==mix_digest(bank,request,20160),"prefijo PCM del proceso aislado")
    require(captured is None or prefix==captured,
            "el proceso aislado no reprodujo el mismo PCM que Doom")
    calls=lambda cpu:struct.unpack_from("<I",raw,l["slots"]+cpu*PAGE+152)[0]
    require(calls(2)==9 and calls(4)==114 and read(l["stack_a"])==0x50524f44,
            "el productor siguio enviando")
    # Dejar que venza la sesion y confirmar retirada fisica de las tres PTE.
    m.command("cont")
    limit=time.monotonic()+7
    while any(read(l["low_b"]+2*PAGE+8*i) for i in (4,5,6)):
        require(time.monotonic()<limit,"el banco siguio mapeado tras la baja")
        time.sleep(.025)
    m.command("stop")
    require(not any(read(l["low_b"]+2*PAGE+8*i) for i in (4,5,6)),
            "reaparecio el prestamo de la sesion retirada")
    return dict(state="qemu",game=False,source="Freedoom DSPISTOL",producer_calls=9,
                consumer_waits=104,pcm_frames=24960,bank_pages=3,bank_a="absent",
                bank_b="R/NX",separate_cr3=True,rejected_requests=rejected,
                full_voice=True,bank_revoked=True,voice_order=request.hex(),matched_game_pcm=captured is not None,
                pcm_witness=f"{digest:016x}")


def inspect_restart(m,c,p,l,bank,first):
    limit=time.monotonic()+7
    debug=c/"debug.log"
    while debug.read_text("ascii")!="PR":
        require(time.monotonic()<limit,"reapertura no concluyo: "+debug.read_text("ascii"))
        time.sleep(.025)
    m.command("stop")
    base=m.memory(H+l["root_pa"])-13*PAGE
    require(base%PAGE==0 and PAGE<=base<=128*1024*1024-33*PAGE,"base fisica de reapertura")
    m.command("pmemsave",val=base,size=33*PAGE,filename="audio-restart.bin")
    raw=(c/"audio-restart.bin").read_bytes()
    pages(raw[:28*PAGE],base,False)
    slot=lambda idx:l["slots"]+idx*PAGE
    u32=lambda off:struct.unpack_from("<I",raw,off)[0]
    u64=lambda off:struct.unpack_from("<Q",raw,off)[0]
    require(all(u32(slot(i)+156)==2 for i in range(12)),"faltan recargas al cerrar")
    require(all(u32(slot(i))==1 for i in (2,4)),"retiro sin cierre normal")
    require(u32(l["slots"]+228)==0x40000,"no hubo nueva sesion")
    require(u32(slot(2)+136)==1,"no se rechazo el token anterior")
    require(not any(raw[l["stack_a"]:l["stack_b"]+PAGE]),"quedo estado de la pila retirada")
    second=bytearray(first)
    second[2]=2
    second[5]//=2
    old_a=l["slots"]+3248
    old_b=old_a+128
    require(u64(old_a+64)==int.from_bytes(first,"little") and
            u64(slot(2)+128)==int.from_bytes(second,"little"),"ordenes no corresponden a cada sesion")
    proofs=(u64(old_b+64),u64(slot(4)+128))
    require(proofs==(mix_digest(bank,first),mix_digest(bank,second)) and proofs[0]!=proofs[1],
            "PCM nuevo incorrecto o viejo reutilizado")
    return dict(state="qemu",same_boot=True,game=False,source="Freedoom DSPISTOL",
                session_generations=[1,2],stale_voice_orders_rejected=2,stale_ipc_token_rejected=True,
                silence_before_voice=True,pcm_frames_each=24960,second_volume=second[5],
                bank_revoked=True,final_tlb_acks=12,pcm_witness=[f"{v:016x}" for v in proofs])


def inspect_live_game(m,c,p,l,bank,plan,stream=False,listen=False,flow=False,output=False):
    segment=plan["segments"][2]
    where=l["game_data"]+plan["witnesses"]["bmo_pair_game"]-segment["va"]
    require(l["game_data"]<=where and where+48<=l["game_data"]+segment["pages"]*PAGE,
            "testigo de Doom fuera de su segmento")
    try:
        forwarded, delivery = audio_pair_stream.capture(m,c,l,listen,where,flow) if stream else (None,None)
    except ValueError:
        m.command("stop")
        base=m.memory(H+l["root_pa"])-13*PAGE
        m.command("pmemsave",val=base+where,size=48,filename="flow-fault.bin")
        print("audio flujo:",struct.unpack("<6Q",(c/"flow-fault.bin").read_bytes()),flush=True)
        for cpl in (2,4):
            slot=H+l["slots"]+cpl*PAGE
            print(cpl,{i:hex(m.memory(slot+i)) for i in (112,136,152,160,168,216,240,248)},flush=True)
        raise
    limit=time.monotonic()+10
    read=lambda label:m.memory(H+l[label])
    while m.memory(H+l["stack_b"]+24)!=1:
        debug=(c/"debug.log").read_text("ascii")
        if time.monotonic()>=limit or debug!="P":
            m.command("stop")
            base=read("root_pa")-13*PAGE
            bmo=l["game_data"]+plan["witnesses"]["bmo_pair_game"]-plan["segments"][2]["va"]
            m.command("pmemsave",val=base+bmo,size=48,filename="game-fail.bin")
            print("Testigo motor:",struct.unpack("<6Q",(c/"game-fail.bin").read_bytes()),flush=True)
            for cpu in (2,4):
                off=l["slots"]+cpu*PAGE
                print(cpu,{key:hex(m.memory(H+off+key)) for key in (112,136,152,160,168,216,240,248)},flush=True)
            raise ValueError("el juego no completo su voz: "+debug)
        time.sleep(.015)
    device=None
    if output:
        from tools.amd.audio_pair_device import observe_device
        device=observe_device(m,c,l,where)
    m.command("stop")
    base=read("root_pa")-13*PAGE
    require(base%PAGE==0 and PAGE<=base<game.RAM-l["game_end"],"base fisica")
    def dump(label,offset,size):
        m.command("pmemsave",val=base+offset,size=size,filename=label)
        return (c/label).read_bytes()
    raw=dump("smp-live.bin",0,33*PAGE)
    table=dump("doom-pts.bin",l["game_pts"],game.PT_COUNT*PAGE)
    clean=game.verify_tables(raw,base,l,plan,table)
    if output:
        from tools.amd.audio_pair_device import verify_aliases
        verify_aliases(raw,clean,base,l)
    pcm_leaves=game.verify_pcm_leaves(raw,clean,base,l)
    for i in range(3):
        off=l["low_b"]+2*PAGE+(4+i)*8
        leaf,=struct.unpack_from("<Q",raw,off)
        require(leaf&~0x20==((1<<63)|(base+(30+i)*PAGE)|5),"banco exclusivo del audio")
        struct.pack_into("<Q",clean,off,0)
    pages(clean[:28*PAGE],base,True)
    n,digest,_,done,order=struct.unpack_from("<5Q",raw,l["stack_b"])
    frame,key,sent,last,stopped,err=struct.unpack("<6Q",dump("game-witness.bin",where,48))
    calls=struct.unpack_from("<I",raw,l["slots"]+2*PAGE+152)[0]
    require(last>=18 and key==1 and sent==order and err==0 and calls==1
            and ((frame>last and stopped==2) if flow else (frame==last and stopped==1)),
            "orden no originada en el motor")
    request=order.to_bytes(8,"little")
    if delivery is not None:
        middle=delivery["while_mixing"]
        middle_frame=middle["motor_frames"]
        require((last<middle_frame<frame if flow else middle_frame==frame)
                and middle["voice_order"]==request.hex(),
                "la orden o el avance de Doom no coincide entre observaciones")
    data=dump("guest-pcm.bin",l["game_pcm"],game.PCM_PAGES*PAGE)
    pcm=data[:game.PCM_BYTES]
    require(n==game.PCM_BLOCKS and done==1 and not any(data[game.PCM_BYTES:]),"tamano PCM")
    require(pcm==reference_pcm(bank,request) and digest==pcm_digest(pcm),
            "PCM del invitado distinto del oraculo")
    require(forwarded is None or forwarded==pcm,"el puente no entrego el mismo PCM del invitado")
    for idx,root in ((2,13),(4,20)):
        require(f"CR3={base+root*PAGE:016x}" in registers(m,idx),"CR3 no independiente")
    m.command("cont")
    limit=time.monotonic()+8
    first=H+pcm_leaves
    while m.memory(first):
        require(time.monotonic()<limit,"se mantuvo la concesion PCM tras terminar")
        time.sleep(.025)
    m.command("stop")
    after=dump("audio-post-close.bin",l["low_b"]+2*PAGE,PAGE)
    index=pcm_leaves-l["low_b"]-2*PAGE
    require(not any(after[index:index+game.PCM_PAGES*8]) and not any(after[32:56]),
            "quedaron hojas de PCM o del banco")
    with wave.open(str(c/"freedoom-disparo-aislado.wav"),"wb") as wav_out:
        wav_out.setparams((2,2,48000,0,"NONE","not compressed"))
        wav_out.writeframes(pcm)
    shutil.copyfile(WAD.with_name("COPYING.txt"),c/"Freedoom-COPYING.txt")
    row=dict(state="qemu",same_boot=True,game=True,display=False,scripted_input=True,
                motor_frames=frame,producer_calls=calls,engine_stalled=not flow,separate_cr3=True,
                doom_memory_in_audio=False,audio_pcm_in_doom=False,pcm_frames=game.PCM_FRAMES,
                pcm_blocks=n,pcm_block_ms=5,pcm_rate=48000,pcm_pages=game.PCM_PAGES,
                pcm_sha256=sha256(pcm),pcm_guest_capture=True,pcm_matches_oracle=True,
                pcm_unmapped=True,pcm_wav="run/freedoom-disparo-aislado.wav",delivery=delivery,
                voice_order=request.hex(),pcm_witness=f"{digest:016x}",audio_device=output)
    if device is not None:
        row["device_output"]=device
    return row


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--isolated-voice",action="store_true",help="Banco real R/NX prestado solo al consumidor")
    parser.add_argument("--from-doom",type=Path,help="Reproducir la orden capturada en report.json de Doom Q35")
    parser.add_argument("--restart-voice",action="store_true",help="Dos sesiones CPL3 en un solo arranque")
    parser.add_argument("--live-game",action="store_true",help="Ejecutar Doom en el productor y mezclar por IPC en el mismo SMP")
    parser.add_argument("--game-flow",action="store_true",help="Doom avanza durante la mezcla aislada")
    parser.add_argument("--ac97-device",action="store_true",help="Salida AC97 virtual del mezclador independiente")
    parser.add_argument("--restart-device-service",action="store_true",help="Recrear el mezclador sin reiniciar Doom")
    delivery=parser.add_mutually_exclusive_group()
    delivery.add_argument("--listen",action="store_true",help="Escuchar el PCM aislado con WaveOut; requiere --live-game")
    delivery.add_argument("--stream-check",action="store_true",help="Verificar el puente durante la mezcla, sin parlantes")
    opts=parser.parse_args()
    if opts.restart_device_service and not opts.ac97_device:
        parser.error("--restart-device-service requiere --ac97-device")
    if opts.ac97_device and not opts.game_flow:
        parser.error("--ac97-device requiere --game-flow")
    if opts.game_flow and not (opts.live_game and opts.stream_check):
        parser.error("--game-flow requiere --live-game --stream-check")
    if (opts.listen or opts.stream_check) and not opts.live_game:
        parser.error("--listen y --stream-check requieren --live-game")
    if opts.live_game:
        if opts.restart_voice or opts.from_doom:
            parser.error("--live-game usa el motor real, sin repeticion externa")
        opts.isolated_voice=True
    if opts.restart_voice:
        opts.isolated_voice=True
    if opts.from_doom and not opts.isolated_voice:
        parser.error("--from-doom requiere --isolated-voice")
    folder=Path(tempfile.mkdtemp(prefix="audio-pair-",dir=ROOT/"build/host")).relative_to(ROOT)
    print(folder,flush=True)
    index,bank=pistol() if opts.isolated_voice else (None,None)
    request=voice_order(index,opts.from_doom) if bank else None
    image,l,client,plan=build(folder,bank,request,opts.restart_voice,opts.live_game,opts.game_flow,opts.ac97_device,opts.restart_device_service)
    captured=captured_digest(opts.from_doom) if opts.from_doom else None
    check=(lambda m,c,p:inspect_bank(m,c,p,l,bank,request,captured)) if bank else (lambda m,c,p:observe(m,c,p,l))
    if opts.restart_voice:
        check=lambda m,c,p:inspect_restart(m,c,p,l,bank,request)
    def config(args,name,bridge):
        args=machine(args,name,bridge)
        if opts.live_game:
            args[args.index("-m")+1]="256M"
        if opts.ac97_device:
            args+=["-device","amd-iommu,dma-remap=on","-device","AC97,addr=1b.0,audiodev=pair",
                   "-audiodev","wav,id=pair,path=pair-ac97.wav,out.frequency=48000,out.channels=2,out.format=s16"]
        return args
    if opts.live_game:
        check=lambda m,c,p:inspect_live_game(m,c,p,l,bank,plan,opts.listen or opts.stream_check,opts.listen,opts.game_flow,opts.ac97_device)
    if opts.restart_device_service:
        from tools.amd.audio_pair_device import inspect_restart_device
        check=lambda m,c,p:inspect_restart_device(m,c,l,plan,lambda order:reference_pcm(bank,order))
    row=boot((folder/"run").resolve(),image,check,configure_machine=config)
    row.update(game_order_replayed=bool(opts.from_doom),elf_sha256=sha256(image),client_bytes=len(client),client_sha256=sha256(client))
    if opts.ac97_device:
        from tools.amd.audio_pair_device import verify_output
        verify_output(folder/"run",row)
    if opts.game_flow:
        row["timing"]="scripted_no_hpet"
    (folder/"report.json").write_text(json.dumps(row,indent=2)+"\n","ascii")
    print("GREEN audio CPL3 concurrente" if opts.game_flow else "GREEN audio CPL3 con productor detenido",row)


if __name__=="__main__":
    main()
