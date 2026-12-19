"""Sonda Ryzen 5/10/11. QEMU comprueba recibos; no puntua el Ryzen."""
import argparse
import itertools
import json
import re
import shutil
import struct
import tempfile
from pathlib import Path

import capstone as cs

from tools.amd.amd_bench import configure
from tools.amd.amd_contract import DIR
from tools.amd.master_bench import WORKERS
from tools.core.qmp import registers
from tools.input.input_bench import boot
from tools.platform.platform_contract import H, LLVM, PAGE, ROOT, require, run, sha256

CONFIG=ROOT/"kernel/boot/ryzen_timing.conf"
REST_SOURCE=DIR+"diagnostics/timing_wait.inc"
REST_FIELDS=struct.Struct("<6I")
SOURCES=[DIR+p for p in ("bootstrap/boot.asm","identity/profile.inc","topology/topology.inc",
    "smp/master.inc","smp/worker.inc","diagnostics/timing.inc","diagnostics/timing_data.inc",
    "bootstrap/boot.ld")]+["kernel/entry/limine.inc","kernel/metal/display.inc","kernel/metal/font.inc"]
WIDTHS=list(itertools.chain.from_iterable(itertools.permutations((5,10,11))))*18
ROUNDS=len(WIDTHS)
SAMPLES=ROUNDS//3
TOTAL=sum(range(110*256))
PH=struct.Struct("<II6Q")
STAMP=struct.Struct("<2I")
ALLOWED=set(("add and bt bts call cld cli cmovb cmp cpuid dec div hlt imul inc ja jae jb jbe jc je jmp jns jne jnz jz "
             "lea lfence lodsd loop mfence mov movabs movzx or out pause rdtscp rep movsb ret rol shl shr "
             "stosd sub test xor").split())


def assemble(folder,rest=False,model=False):
    require(not model or rest,"modelo solo con reposo")
    folder.mkdir()
    obj=folder/"timing.o"
    flags=["-DAMD_REST=1"] if rest else []
    if model:
        flags.append("-DAMD_REST_MODEL=1")
    run("nasm","-Wall","-Werror","-w-reloc-rel-dword","-DAMD_MASTER=1","-DAMD_TIMING=1",
        *flags,"-I","kernel/","-f","elf64","-MD",folder/"asm.d","-MT","timing.o",
        DIR+"bootstrap/boot.asm","-o",obj)
    paths=(folder/"asm.d").read_text().replace("\\\n"," ").split()[2:]
    sources=set(SOURCES)-{DIR+"bootstrap/boot.ld"}
    if rest:
        sources.add(REST_SOURCE)
    require(set(paths)==sources and len(paths)==len(sources),"dependencias NASM no previstas")
    args=[LLVM/"ld.lld.exe","-T",DIR+"bootstrap/boot.ld","-z","max-page-size=4096",
          "--build-id=none",obj]
    run(*args,"-o",folder/"symbols.elf")
    run(*args,"--strip-all","-o",folder/"entry.elf")
    labels={}
    for ln in run(LLVM/"llvm-nm.exe","-n",folder/"symbols.elf").splitlines():
        address,kind,name=ln.split()
        if kind.lower()!="a":
            labels[name]=int(address,16)-H
    return (folder/"entry.elf").read_bytes(),labels


def inspect(image,l,rest=False):
    size=l["code_end"]
    require(image[:7]==b"\x7fELF\x02\x01\x01" and l["_start"]==0 and 0<size<=PAGE
            and struct.unpack_from("<HHIQQ",image,16)==(2,62,1,H,64)
            and struct.unpack_from("<3H",image,52)==(64,56,2),"cabecera ELF de la sonda")
    code,data=(PH.unpack_from(image,64+i*PH.size) for i in range(2))
    require(code==(1,5,PAGE,H,H,size,size,PAGE) and data[:5]==(1,6,2*PAGE,H+PAGE,H+PAGE)
            and data[6:]==(14*PAGE,PAGE) and data[5]<=PAGE and
            l["timed_bank"]==2*PAGE and l["end_slots"]==15*PAGE and l["slots"]==3*PAGE and
            l["timed_sorted"]==l["timed_bank"]+ROUNDS*STAMP.size,"segmentos W^X y RAM")
    raw=image[PAGE:PAGE+size]
    decoder=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    decoder.detail=True
    ops=list(decoder.disasm(raw,0))
    starts={i.address for i in ops}
    require(sum(i.size for i in ops)==size,"RX no decodificable")
    wait_ops=[i for i in ops if i.mnemonic in ("monitorx","mwaitx")]
    require([i.bytes.hex() for i in wait_ops]==(["0f01fa","0f01fb"] if rest else []),
            "instrucciones de espera distintas")
    if rest:
        monitor,wait=wait_ops
        require(monitor.address==l["partition.rest_native"]+8
                and monitor.address<l["partition.rest_recheck"]<wait.address<l["partition.rest_return"],
                "armado, relectura y espera fuera de orden")
        regs=raw[wait.address-12:wait.address]
        require(regs.endswith(bytes.fromhex("31c0bb00200000b902000000")),"temporizador MWAITX sin cota")
    for i in ops:
        allowed=ALLOWED|{"rep movsb","monitorx","mwaitx"} if rest else ALLOWED|{"rep movsb"}
        require(i.mnemonic in allowed,i.mnemonic+" fuera del perfil")
        if i.group(cs.CS_GRP_JUMP) or i.mnemonic in ("call","loop"):
            a=i.operands[0]
            require(a.type==cs.CS_OP_IMM and a.imm in starts,"salto fuera del ELF")
        if i.mnemonic=="out":
            require(i.op_str=="0xe9, al","entrega de diagnostico no autorizada")
    require([i.mnemonic for i in ops].count("rdtscp")==1 and not any(
        i.mnemonic in ("sti","wrmsr","syscall") for i in ops),"autoridad adicional en la sonda")
    offset=PAGE+l["timed_widths"]
    require(image[offset:offset+ROUNDS]==bytes(WIDTHS),"orden de 6 permutaciones")
    return dict(rx_bytes=size,data_bytes=data[6],elf_bytes=len(image),rounds=ROUNDS,
                samples_per_mode=SAMPLES,variant="rest" if rest else "spin",
                sources={f:sha256((ROOT/f).read_bytes()) for f in SOURCES+([REST_SOURCE] if rest else [])})


def rank(values):
    return sorted(values)[(len(values)-1)//2],sorted(values)[(99*len(values)+99)//100-1]


def verify_slots(raw,l,rest=False,model=False):
    require(len(raw)==12*PAGE,"recibos de los 12 LAPIC")
    owners=[]
    for ap in range(12):
        off=ap*PAGE
        ack,signature,lapic,core,origin=struct.unpack_from("<5I",raw,off)
        require((ack,signature,lapic,core,origin)==(ROUNDS,0xa20f12,ap,0x100+ap//2,0xb0000),
                f"identidad de ejecutor {ap}")
        for i,w in enumerate(WIDTHS):
            schedule=WORKERS[w]
            blocks=range(schedule.index(ap),110,w) if ap in schedule else ()
            expected=(TOTAL,110) if ap==0 else (sum(65536*b+32640 for b in blocks),len(blocks))
            require(struct.unpack_from("<2I",raw,off+128+i*8)==expected,"suma por ejecutor o ronda")
        slot=raw[off:off+PAGE]
        stack=struct.unpack_from("<Q",slot,24)[0]
        tail=slot[128+ROUNDS*8:]
        if ap==0:
            require(tail[-8:]==struct.pack("<Q",H+l["timing_finish.after_wait_quantiles"]),
                    "retorno del BSP fuera de la pila del ensayo")
            tail=tail[:-8]
        unused=60 if rest else 36
        require(stack==H+(4+ap)*PAGE and not any(slot[unused:64]+slot[68:128]+tail),
                "pila o escritura ajena al registro")
        row=dict(lapic=ap,core=core&255,role="master" if ap==0 else "worker",smt_sibling=ap^1)
        if rest:
            mode,entered,races,empty,fallback,armed=REST_FIELDS.unpack_from(slot,36)
            modeled=model and ap==1
            require((mode,entered,races,empty,armed)==((2,0,1,1,1) if modeled else (0,0,0,0,0))
                    and fallback<=sum(ap!=0 and ap not in WORKERS[w] for w in WIDTHS),
                    "espera atribuida a un ejecutor o fuente incorrectos")
            row.update(mode=mode,native_waits=entered,races=races,empty=empty,fallback_rounds=fallback)
        owners.append(row)
    return owners


def verify_trace(raw):
    require(len(raw)==ROUNDS*STAMP.size,"registro TSC incompleto")
    elapsed={w:[] for w in WORKERS}
    waiting={w:[] for w in WORKERS}
    for w,(total,collect) in zip(WIDTHS,STAMP.iter_unpack(raw)):
        require(0<collect<total,"duracion medida fuera de contrato")
        elapsed[w].append(total)
        waiting[w].append(collect)
    return [(w,rank(elapsed[w]),rank(waiting[w])) for w in WORKERS]


def machine(args,name,bridge):
    args=configure(args,name,bridge)
    i=args.index("-cpu")+1
    args[i]+=",+rdtscp"
    return args


def capture(m,case,l,expected,rest=False,model=False):
    require((case/"debug.log").read_bytes()==expected.encode(),"marca final de la sonda")
    m.command("stop")
    def read(name,size):
        file=name+".bin"
        m.command("memsave",val=H+l[name],size=size,filename=file)
        raw=(case/file).read_bytes()
        require(len(raw)==size,"captura "+name)
        return raw
    if expected!="M":
        status=read("status",4)[0]
        require(status==ord(expected),"fallo no publicado")
        return dict(status=expected)
    cpus=m.command("query-cpus-fast")
    require(len(cpus)==12 and len({t["thread-id"] for t in cpus})==12,"ejecutores QEMU")
    for t in cpus:
        i=t["cpu-index"]
        props=t["props"]
        require((props["socket-id"],props["core-id"],props["thread-id"])==(0,*divmod(i,2)),
                "Q35 sin los pares SMT de prueba")
        r=registers(m,i)
        require("HLT=1" in r and f"RIP={H+l['park']+1:016x}" in r,"no termino en HLT")
    owners=verify_slots(read("slots",12*PAGE),l,rest,model)
    series=verify_trace(read("timed_bank",ROUNDS*STAMP.size))
    start,issue,end=struct.unpack("<3Q",read("timed_started",24))
    require(0<start<issue<end,"ultimo triple no monotono")
    n=26 if rest else 20
    words=struct.unpack(f"<{n}I",read("results",4*n))
    expected=(0,4095,0xa20f12,0xb0000,1,SAMPLES,*[n for _,a,_ in series for n in a],
              *[n for _,_,a in series for n in a],110,TOTAL)
    if rest:
        fallback=sum(e["fallback_rounds"] for e in owners)
        require(fallback>0,"QEMU no ejercito PAUSE de reserva")
        expected+=(0,0,int(model),int(model),fallback,2 if model else 0)
    require(words==expected,"estadisticas del BSP no coinciden")
    m.command("screendump",filename="screen.ppm")
    ppm=(case/"screen.ppm").read_bytes()
    prefix=b"P6\n800 600\n255\n"
    require(ppm.startswith(prefix) and len(ppm)==len(prefix)+800*600*3,"captura VGA")
    # Cotejar todos los numeros observados contra el bitmap de la sonda.
    font=read("glyphs",64*5)
    data=ppm[len(prefix):]
    for row in range(n//2):
        values=f"{words[2*row]:08X} {words[2*row+1]:08X}"
        for col,char in enumerate(values,13):
            glyph=font[(ord(char)-32)*5:(ord(char)-31)*5]
            for bit_x,column in enumerate(glyph,1):
                for bit_y in range(7):
                    off=((24*(row+2)+4+2*bit_y)*800+16*col+2*bit_x)*3
                    ink="31ebce" if row==0 else "abb9d4"
                    require(data[off:off+3]==bytes.fromhex(ink if column&(1<<bit_y) else "090f20"),
                            "numeral VGA distinto del recibo")
    m.command("screendump",filename="screen.png",format="png")
    return dict(status="M",bsp=0,owners=owners,parked_at_end=12,
                reserve_during_round="model_no_mwaitx" if model else "pause",
                synthetic_ticks=[dict(workers=w,total=a,dispatch_end_to_confirmed=b) for w,a,b in series],
                screen_sha256=sha256(data),no_audio_usb=True)


def prepare(folder,image,spec):
    # Solo una carpeta de salida. No enumera unidades ni modifica el firmware.
    stage=folder/"esp"
    fallback=stage/"EFI/BOOT"
    app=stage/"EFI/BMO-X2"
    fallback.mkdir(parents=True)
    app.mkdir()
    loader=ROOT/"build/limine/limine-binary/BOOTX64.EFI"
    expected=json.loads((ROOT/"kernel/manifest.json").read_bytes())["bootloader"]["efi_sha256"]
    require(sha256(loader.read_bytes())==expected,"cargador Limine distinto")
    shutil.copyfile(loader,fallback/"BOOTX64.EFI")
    shutil.copyfile(CONFIG,stage/"limine.conf")
    (app/"entry.elf").write_bytes(image)
    files={p.relative_to(stage).as_posix():sha256(p.read_bytes()) for p in
           (fallback/"BOOTX64.EFI",stage/"limine.conf",app/"entry.elf")}
    (folder/"manifest.json").write_text(json.dumps(dict(state="prepared_not_booted",files=files,**spec),indent=2)+"\n","ascii")
    return stage


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--prepare",action="store_true",help="Preparar carpeta ESP de prueba, no instalar")
    p.add_argument("--rest",action="store_true",help="Variante de reserva con MONITORX/MWAITX acotado")
    args=p.parse_args()
    folder=Path(tempfile.mkdtemp(prefix="master-timing-",dir=ROOT/"build/host")).resolve()
    print(folder,flush=True)
    image,l=assemble(folder/"first",args.rest)
    require((image,l)==assemble(folder/"repeat-build",args.rest),"doble enlace no reproducible")
    spec=inspect(image,l,args.rest)
    if args.prepare:
        print("PREPARADO, NO ARRANCADO:",prepare(folder,image,spec))
        return
    bad=PAGE+l["partition.sum"]
    require(image[bad:bad+2]==bytes.fromhex("01c2"),"control de suma")
    corrupted=image[:bad]+bytes.fromhex("29c2")+image[bad+2:]
    cases={}
    for name,blob,state in (("normal",image,"M"),("repeat",image,"M"),
                            ("no_smt",image,"C"),("bad_sum",corrupted,"E")):
        cases[name]=boot(folder/name,blob,lambda m,c,p:capture(m,c,l,state,args.rest),
                         local=True,survey="timing",configure_machine=machine)
        print(name,state,flush=True)
    model_sha256=None
    if args.rest:
        test,model_labels=assemble(folder/"race-model",rest=True,model=True)
        inspect(test,model_labels,rest=True)
        model_sha256=sha256(test)
        cases["race_model"]=boot(folder/"race",test,
            lambda m,c,p:capture(m,c,model_labels,"M",rest=True,model=True),
            local=True,survey="timing",configure_machine=machine)
        print("race_model M: relectura y despertar sin trabajo; sin MWAITX nativo",flush=True)
    (folder/"report.json").write_text(json.dumps(dict(state="qemu",elf_sha256=sha256(image),
        model_sha256=model_sha256,cases=cases,**spec),indent=2)+"\n","ascii")
    print("GREEN QEMU: 12 CPU, 324 rondas, 108 por modo; no es rendimiento en metal.")


if __name__=="__main__":
    main()
