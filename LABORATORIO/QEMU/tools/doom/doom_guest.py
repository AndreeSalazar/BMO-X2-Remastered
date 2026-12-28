"""Arranque de prueba del ELF Doom en CPL3 de BMO, sin servicios reales."""
import argparse
import json
import re
import struct
import tempfile
import time
import zlib
from pathlib import Path

import capstone as cs

from tools.doom.doom_iwad import WAD
from tools.doom.doom_launch import inspect, PH
from tools.input.input_bench import boot
from tools.platform.platform_contract import H, LLVM, PAGE, ROOT, require, run, sha256

ASM="kernel/doom_guest/boot.asm"
LD="kernel/doom_guest/boot.ld"
RAM=256*1024*1024
NX=1<<63
PAYLOAD=("guest_code","guest_const","guest_data","guest_stack","guest_wad")


def images(folder,app,plan,wad):
    folder.mkdir()
    raw=app.read_bytes()
    info=inspect(raw)
    require(info["segments"]==[{k:v for k,v in x.items() if k not in ("payload","payload_sha256")}
                              for x in plan["segments"]] and
            info["entry"]==plan["entry"] and sha256(raw)==plan["sha256"],
            "plan no corresponde con ELF")
    loan=wad.read_bytes()
    require(len(loan)==info["iwad"]["bytes"] and sha256(loan)==info["iwad"]["sha256"],"WAD distinto")
    (folder/"freedoom.wad").write_bytes(loan)
    constants=dict(USER_ENTRY=info["entry"],USER_STACK_TOP=info["stack_top"],WAD_VA=info["iwad"]["va"],
                   WAD_BYTES=len(loan),DATA_MAP_BYTES=info["segments"][2]["pages"]*PAGE,
                   DATA_FILE_BYTES=info["segments"][2]["file_bytes"],
                   STACK_MAP_BYTES=info["segments"][3]["pages"]*PAGE)
    directives=[f"%define {tag} {number}" for tag,number in constants.items()]
    entries=[]
    for i,(segment,flag) in enumerate(zip(info["segments"],(5,NX+5,NX+7,NX+7))):
        va,off,n=segment["va"],segment["offset"],segment["file_bytes"]
        if n:
            (folder/f"segment-{i}.bin").write_bytes(raw[off:off+n])
        else:
            require(i==3,"solo la pila carece de bytes")
        entries.append((va,segment["pages"],flag))
    entries.append((info["iwad"]["va"],(len(loan)+PAGE-1)//PAGE,NX+5))
    # Constantes requeridas ya durante la primera pasada del ensamblador.
    (folder/"guest_sizes.inc").write_text("\n".join(directives)+"\n","ascii")
    desc=["guest_desc:"]+[f"    dq {va//PAGE}, {tag}, {pages}, {flags}"
                        for (va,pages,flags),tag in zip(entries,PAYLOAD)]
    (folder/"guest_plan.inc").write_text("\n".join(desc)+"\n","ascii")
    obj=folder/"guest.o"
    run("nasm","-f","elf64","-Wall","-Werror","-w-reloc-rel-dword","-w-reloc-abs-dword","-w-reloc-abs-qword",
        "-I",folder.as_posix()+"/","-I","kernel/","-p",folder/"guest_sizes.inc",ASM,"-o",obj)
    args=[LLVM/"ld.lld.exe","-T",LD,"-z","max-page-size=4096","--build-id=none",obj]
    run(*args,"-o",folder/"symbols.elf")
    run(*args,"--strip-all","-o",folder/"entry.elf")
    labels={}
    for ln in run(LLVM/"llvm-nm.exe","-n",folder/"symbols.elf").splitlines():
        addr,kind,name=ln.split()
        if kind.lower()!="a":
            labels[name]=int(addr,16)-H
    kernel=(folder/"entry.elf").read_bytes()
    header=PH.unpack_from(kernel,64)
    require(header[:2]==(1,5) and header[2]==PAGE and header[3]==H and header[5]<=PAGE,
            "RX supervisor")
    spec=json.loads((ROOT/"kernel/manifest.json").read_bytes())["doom_guest"]
    raw_contract=(ROOT/spec["contract"]).read_bytes()
    require(sha256(raw_contract)==spec["sha256"],"contrato Doom guest")
    contract=json.loads(raw_contract)
    require(header[5]==contract["critical_rx_bytes"]<=contract["max_critical_rx_bytes"]
            and labels["guest_code"]-labels["guest_pts"]==contract["guest_page_table_pages"]*PAGE,
            "presupuesto del banco")
    cpu=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    ops=list(cpu.disasm(kernel[PAGE:PAGE+header[5]],H))
    require(sum(i.size for i in ops)==header[5] and {i.mnemonic for i in ops}==set(contract["allowed"])
            and sum(i.mnemonic=="syscall" for i in ops)==contract["syscalls"],
            "codigo supervisor no coincide con el contrato")
    require(struct.unpack_from("<3H",kernel,52)==(64,PH.size,7),"layout del banco")
    for i,flags in enumerate((5,6,4,6,4,6,4)):
        kind,access,off,va,pa,files,mem,alignment=PH.unpack_from(kernel,64+i*PH.size)
        require((kind,access,alignment)==(1,flags,PAGE) and va==pa and
                files<=mem and off+files<=len(kernel),"segmento del banco")
    return kernel,labels,entries,header[5]


def machine(args,name,bridge):
    args[args.index("-m")+1]=str(RAM//(1024*1024))+"M"
    def drop(s):
        return s.startswith(("amd-iommu","qemu-xhci","usb-kbd","usb-mouse"))
    return [a for i,a in enumerate(args)
            if not drop(str(a)) and not (a=="-device" and drop(str(args[i+1])))]


def png(rgb,width=640,height=400):
    stride=3*width
    require(len(rgb)==stride*height,"tamano RGB")
    def chunk(tag,data):
        return struct.pack(">I",len(data))+tag+data+struct.pack(">I",zlib.crc32(tag+data))
    lines=b"".join(b"\0"+rgb[i:i+stride] for i in range(0,len(rgb),stride))
    return (bytes.fromhex("89504e470d0a1a0a")+
            chunk(b"IHDR",struct.pack(">IIBBBBB",width,height,8,2,0,0,0))+
            chunk(b"IDAT",zlib.compress(lines))+chunk(b"IEND",b""))


def observe(m,case,labels,entries,plan,bad_wad=False):
    end=time.monotonic()+18
    while time.monotonic()<end:
        state=m.command("human-monitor-command",**{"command-line":"info registers"})
        debug=(case/"debug.log").read_text("ascii")
        if "HLT=1" in state and "CPL=0" in state:
            break
        time.sleep(.02)
    else:
        raise ValueError("motor no alcanzo salida: "+debug+" "+state[:240])
    require(debug.startswith("KU"),"fallo antes de CPL3: "+debug+" "+state[:210])
    base=int(re.search(r"CR3=([0-9a-fA-F]+)",state)[1],16)-5*PAGE
    require(PAGE<=base<RAM,"base CR3")
    def grab(pa,n,file):
        require(0<pa<pa+n<=RAM,"rango QMP")
        m.command("pmemsave",val=pa,size=n,filename=file)
        return (case/file).read_bytes()
    table=grab(base+labels["guest_pts"],48*PAGE,"tables.bin")
    expected={}
    for (va,pages,flag), name in zip(entries,PAYLOAD):
        i=va//PAGE
        for n in range(pages):
            expected[i+n]=(base+labels[name]+n*PAGE)|flag
    for i,(pte,) in enumerate(struct.iter_unpack("<Q",table)):
        require(pte&~0x60==expected.get(i,0),"PTE distinta "+str(i))
    branches={i//512 for i in expected}
    pd=grab(base+labels["client_pd"],PAGE,"pd.bin")
    for i,(pde,) in enumerate(struct.iter_unpack("<Q",pd)):
        want=(base+labels["guest_pts"]+i*PAGE)|7 if i in branches else 0
        require(pde&~0x20==want,"rama usuario distinta "+str(i))
    high=grab(base+labels["paging_pt"],PAGE,"supervisor.bin")
    require(all(i&4==0 for i, in struct.iter_unpack("<Q",high)),"alias supervisor en CPL3")

    def user(va,n):
        data=plan["segments"][2]
        require(data["va"]<=va and va+n<=data["va"]+data["mem_bytes"],"dato no pertenece al cliente")
        return grab(base+labels["guest_data"]+va-data["va"],n,"witness.bin")
    mark=plan["witnesses"]
    phase,=struct.unpack("<I",user(mark["bmo_doom_boot_phase"],4))
    status,=struct.unpack("<I",user(mark["bmo_doom_exit_probe"],4))
    ready,=struct.unpack("<I",user(mark["bmo_doom_frame_ready"],4))
    frames,=struct.unpack("<I",user(mark["bmo_doom_frames_after_create"],4))
    rip=m.memory(H+labels["seen_rip"])
    cs=m.memory(H+labels["seen_cs"])
    cr2=m.memory(H+labels["seen_cr2"])
    error=f"{debug}: fase {phase}, salida {status}, listo {ready}, cuadros {frames}, RIP {rip:#x}, CR2 {cr2:#x}"
    if bad_wad:
        require(debug=="KUT" and cs==0x23 and (phase,status,ready)==(1,10,0),error)
        return dict(stage="reject",phase=phase,status=status,frame=False)
    require(debug=="KUT" and cs==0x23 and phase==3 and status==0 and ready==1 and frames==150,error)
    poses=list(struct.iter_unpack("<iiI",user(mark["bmo_doom_input_pose"],60)))
    events=struct.unpack("<2I",user(mark["bmo_doom_input_events"],8))
    require(events==(2,1) and poses[0][:2]!=poses[1][:2] and poses[2]==poses[3]
            and poses[4][2]!=poses[3][2] and poses[4][:2]==poses[3][:2],
            f"entrada incorrecta: {events}, {poses}")
    xrgb=user(mark["bmo_doom_frame_probe"],640*400*4)
    colors=len(set(struct.iter_unpack("<I",xrgb)))
    require(colors>16,"cuadro sin contenido")
    rgb=bytearray(640*400*3)
    rgb[0::3],rgb[1::3],rgb[2::3]=xrgb[2::4],xrgb[1::4],xrgb[0::4]
    (case/"doom-primer-cuadro.png").write_bytes(png(rgb))
    return dict(phase=phase,status=status,frames_after_create=frames,poses=poses,events=events,colors=colors,rgb_sha256=sha256(rgb),pte_count=len(expected),
                terminal_cs=cs,boot=debug)


def run_guest(app):
    plan=json.loads(app.with_name("loader.json").read_text("ascii"))
    where=Path(tempfile.mkdtemp(prefix="doom-guest-",dir=ROOT/"build/host")).relative_to(ROOT)
    print(where,flush=True)
    kernel,labels,entries,code=images(where/"build",app,plan,WAD)
    cases={}
    for name in ("run","repeat","bad_wad_pointer"):
        bad=name=="bad_wad_pointer"
        blob=kernel
        if bad:
            # Solo cambia el argumento del banco, no las tablas ni el WAD.
            opcode=b"\xbf"+struct.pack("<I",plan["iwad"]["va"])
            rx=kernel[PAGE:PAGE+code]
            require(rx.count(opcode)==1,"sitio de entrega IWAD")
            pos=PAGE+rx.index(opcode)+1
            blob=kernel[:pos]+bytes(4)+kernel[pos+4:]
        cases[name]=boot((where/name).resolve(),blob,
            lambda m,c,proc:observe(m,c,labels,entries,plan,bad),configure_machine=machine)
    result=cases["run"]
    require(result==cases["repeat"],"primer cuadro no reproducible")
    (where/"report.json").write_text(json.dumps(dict(state="qemu",engine_in_guest=True,
        keyboard=False,input_replay=True,clock="fixture",display_device=False,supervisor_rx_bytes=code,
        usb_replay=plan.get("usb_replay"),elf_sha256=plan["sha256"],guest_image_sha256=sha256(kernel),
        result=result,cases=cases),indent=2)+"\n","ascii")
    print("GREEN QEMU: cuadro producido por Doom en CPL3",result)


    return where/"report.json"


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("elf",type=Path,help="doom.elf verificado por doom_launch")
    args=p.parse_args()
    run_guest(args.elf)


if __name__=="__main__":
    main()
