"""Arrancar el escritorio en Q35 TCG y cotejar el monitor virtual con Rust."""
import argparse
import json
import re
import struct
import subprocess
import tempfile
import time

from tools.desktop.intro_preview import ANIMATION, preview
from pathlib import Path

from tools.amd.amd_bench import configure
from tools.amd.probe_versions import versions
from tools.core.qmp import registers
from tools.core.resources import process_seconds
from tools.desktop.display_contract import (DIR, REPORT, ROOT, H, PAGE, LLVM, assemble,
                                           analyze, require, sha256)
from tools.input.input_bench import boot
from tools.input.usb_bench import controller_args

NX = 1<<63
FRAMES = {"home":0,"scroll":1,"cabina":2,"system":3,"repeat":4}
FAULTS = {"read_only":0x410000,"guard":0x411000,"private":0x420000,
          "kernel_read":H+PAGE,"nx":0x410000,"video":H+512*PAGE}
CAPTURE = ROOT/"Reports/desktop-qemu.png"


def machine(args,name,bridge):
    return configure(args,"vendor" if name=="vendor" else "single",bridge)


def controls(image,l):
    cases = {"home":(image,"S",1014),"repeat":(image,"S",1014),"vendor":(image,"B",0)}
    def patch(name,pos,old,new,mark,count):
        require(len(old)==len(new) and image[pos:pos+len(old)]==old,name)
        cases[name] = image[:pos]+new+image[pos+len(new):],mark,count
    for name,x in (("scroll",300),("cabina",800),("system",1600)):
        patch(name,PAGE+l["scroll"],bytes(4),struct.pack("<I",x),"S",1014)
    patch("pitch",PAGE+324,struct.pack("<I",3200),struct.pack("<I",3196),"F",0)
    patch("timeout",PAGE+l["watchdog"]+7,struct.pack("<I",0x30000000),
          struct.pack("<I",1),"T",None)
    # Solo en los controles. Desviar el retorno de render a un hueco RX
    # del cliente y provocar la accion indicada justo en el turno elegido.
    def probe(name,serial,code,status):
        site = 0x2a00
        user = 3*PAGE
        b = bytearray(image)
        require(b[user+16:user+25].hex()=="5e5f89c2b801000000","retorno")
        b[user+16:user+21] = b"\xe9"+struct.pack("<i",site-21)
        payload = bytes.fromhex(code)
        stub = bytes.fromhex("5e5f89c281ff")+struct.pack("<I",0x10001+serial)
        stub += bytes([0x75,len(payload)])+payload+bytes.fromhex("b801000000")
        stub += b"\xe9"+struct.pack("<i",25-(site+len(stub)+5))
        require(not any(b[user+site:user+site+len(stub)]),"hueco RX")
        b[user+site:user+site+len(stub)] = stub
        cases[name] = bytes(b),status,serial
    probe("cancel",475,"be04000000","C")
    probe("stale",948,"4883ef02","D")
    probe("cancel_intro",970,"be04000000","C")
    probe("stale_intro",1013,"4883ef01","D")
    probe("video",950,"48b800002080ffffffff8b00","P")
    probe("wrong_op",1,"be06000000","D")
    probe("wrong_stack",0,"4883ec08","D")
    probe("read_only",1,"89042500004100","P")
    probe("guard",0,"89042500104100","P")
    probe("private",2,"8b042500004200","P")
    probe("kernel_read",0,"8b042500100080","P")
    probe("nx",0,"b800004100ffe0","P")
    return cases


def check_layout(folder):
    # Exigir el diagnostico concreto aun si el ensamblador detecta otros errores.
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        source = Path(tmp)/"limits.asm"
        for args,reason in (("low_pt,31","destino de lector"),("high_pt,19","destino de cierre"),
                            ("root,32","tabla de cuadro")):
            source.write_text('bits 64\n%include "'+DIR+'layout.inc"\n'
                              'low_pt:\nhigh_pt:\nroot:\nframe_list '+args+'\n',"ascii")
            r = subprocess.run(["nasm","-f","bin","-o",str(source.with_suffix(".bin")),
                                str(source)],cwd=ROOT,capture_output=True)
            require(r.returncode!=0 and reason.encode() in r.stderr,reason)


def build(folder):
    check_layout(folder)
    linked = assemble(folder/"first")
    require(linked==assemble(folder/"second"),"doble enlace")
    image,l,h,client = linked
    pin,sites = analyze(*linked)
    manifest = json.loads((ROOT/"kernel/manifest.json").read_bytes())
    require(manifest["desktop_display"]==pin and
            (ROOT/pin["sites"]).read_bytes()==sites.encode(),"contrato de escritorio")
    require(sha256((ROOT/"build/limine/limine-binary/BOOTX64.EFI").read_bytes())==
            manifest["bootloader"]["efi_sha256"],"cargador")
    cases = controls(image,l)
    require(all(v["negative"] in cases for v in pin["modules"].values()),"negativo ausente")
    changes = [68,124,180,236,272,2*PAGE+16]+[PAGE+x for x in
        (324,601,617,1119,1273,1528,1541,1572,1598,1664,1715,1749,1838,1877,2018,2074,2098,2108,2136)]
    changes += [3*PAGE+x for x in (25,4505,0x3260)]
    for pos in changes:
        bad = bytearray(image)
        bad[pos] ^= 2
        try:
            other,_ = analyze(bytes(bad),l,h,bytes(bad[3*PAGE:3*PAGE+len(client)]))
        except ValueError:
            continue
        require(other!=pin,"cambio invisible "+str(pos))
    report = dict(state="qemu",profile="desktop_display",frozen=False,machine="Q35 TCG 1 BSP",
                  sha256=pin["sha256"],code_bytes=pin["bytes"],critical_bytes=pin["critical_bytes"],
                  data_bytes=pin["data_bytes"],elf_bytes=len(image),user_bytes=475*PAGE,exposures=64,
                  rust=pin["clients"]["display"],stack_page=PAGE,transfer_bytes=PAGE,
                  frame_pages=469,visible_bytes=1920000,blocks=475,dimensions=[800,600],
                  static_controls=len(changes),cpu_w=None,cpu_c=None)
    return report,l,cases


def final_map(raw,base):
    expected = [0]*(8*512)
    def put(table,index,value):
        expected[(table-6)*512+index] = value
    for t,i,p,flags in ((6,511,7,3),(7,510,8,3),(8,0,9,3),
                        (6,0,10,7),(10,0,11,7),(11,2,12,7)):
        put(t,i,base+p*PAGE+flags)
    put(9,0,base+1)
    for i in (1,2,*range(6,14)):
        put(9,i,NX+base+i*PAGE+(1 if i==2 else 3))
    for i in range(3):
        put(9,501+2*i,NX+base+(3+i)*PAGE+3)
    put(9,496,NX+0xfee0001b)
    for i,value in enumerate(struct.unpack_from("<4096Q",raw,6*PAGE)):
        require(value&~(0x60 if expected[i] else 0)==expected[i],"PTE "+str(i))


def observe(m,c,p,image,l,status):
    until = time.monotonic()+15
    samples = {}
    while True:
        trace = (c/"debug.log").read_text()
        if trace.strip("."):
            break
        require(time.monotonic()<until,"plazo de animacion")
        if c.name=="home" and len(trace) not in samples:
            m.command("screendump",filename="screen.ppm")
            samples[len(trace)] = sha256((c/"screen.ppm").read_bytes()[-1440000:])
        time.sleep(.005)
    m.command("stop")
    mark = trace[-1]
    require(trace=="."*(len(trace)-1)+mark,"marcas de cuadro")
    require(mark==status,c.name+" "+repr(mark))
    regs = registers(m,0)
    def reg(key):
        return int(re.search(key+"=([0-9a-fA-F]+)",regs)[1],16)
    require("HLT=1" in regs and "CPL=0" in regs and reg("RIP")==H+l["stop.idle"]+1
            and not reg("RFL")&0x600,"parada")
    row = dict(debug=mark,sha256=sha256(image),cpu_seconds=process_seconds(p))
    row["waits"] = len(trace)-1
    if c.name=="home":
        row["samples"] = list(samples.values())
    if mark in ("B","F"):
        return row
    base = reg("CR3")-6*PAGE
    require(PAGE<=base<=128*1024*1024-489*PAGE and not base%PAGE and reg("CR0")&65536
            and not reg("CR4")&0x61080 and reg("RSP")==H+502*PAGE,"raiz y pila")
    m.command("pmemsave",val=base,size=489*PAGE,filename="final.bin")
    raw = (c/"final.bin").read_bytes()
    require(len(raw)==489*PAGE and raw[:l["code_end"]]==image[PAGE:PAGE+l["code_end"]] and
            raw[14*PAGE:18*PAGE]==image[3*PAGE:7*PAGE],"identidad en RAM")
    final_map(raw,base)
    phys,video,token,count,scroll,reason = struct.unpack_from("<QQQIIB",raw,l["physical"])
    require(phys==base and reason==ord(mark) and video>=128*1024*1024 and
            token==0 and not any(raw[18*PAGE:]),"limpieza terminal")
    m.command("screendump",filename="screen.ppm")
    ppm = (c/"screen.ppm").read_bytes()
    require(ppm.startswith(b"P6\n800 600\n255\n") and len(ppm)==1440015,"dimension de pantalla")
    row.update(turns=count,scroll=scroll,cr2=reg("CR2"),cleared=True,
               rgb_sha256=sha256(ppm[-1440000:]))
    if c.name=="home":
        m.command("screendump",filename="screen.png",format="png")
        row["capture_sha256"] = sha256((c/"screen.png").read_bytes())
    return row


def check(name,row,blob,status,count,reference,animation):
    require(row["sha256"]==sha256(blob) and row["debug"]==status and row["cpu_seconds"]>0
            and not row["amdvi_events"],name)
    if status in ("B","F"):
        require("turns" not in row,name)
        return
    require(row["cleared"] and (row["turns"]==count if count is not None else row["turns"]<950),
            name+" generacion")
    require(row["waits"]==min(63,max(0,row["turns"]-950)),name+" esperas")
    if name=="home":
        seen = [animation.index(v) for v in row["samples"] if v in animation]
        require(seen==sorted(seen) and len(set(seen))>=12 and any(23<=i<44 for i in seen)
                and any(44<=i<63 for i in seen),"capturas de animacion")
    if name in FAULTS:
        require(row["cr2"]==FAULTS[name],name+" fallo")
    if name in FRAMES:
        require(row["rgb_sha256"]==reference[FRAMES[name]] and row["scroll"]==
                [0,300,800,1600,0][FRAMES[name]],name+" pixeles distintos")
    elif row["turns"]>950:
        require(row["rgb_sha256"]==animation[row["turns"]-951],"ultimo cuadro completo")
    else:
        require(row["rgb_sha256"]==sha256(bytes(1440000)),name+" publicacion indebida")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--review",action="store_true")
    mode.add_argument("--record",action="store_true")
    mode.add_argument("--show",action="store_true",help="Abrir la intro e Inicio en una ventana QEMU")
    args = parser.parse_args()
    folder = Path(tempfile.mkdtemp(prefix="display-",dir=ROOT/"build/host")).relative_to(ROOT)
    print(folder,flush=True)
    header,l,cases = build(folder)
    reference = json.loads((ROOT/"Reports/desktop-host.json").read_bytes())["rgb_sha256"]
    animation = preview(folder,args.record)
    require(animation[-1]==reference[0],"destino del anfitrion")
    header["intro_rgb_sha256"] = animation
    if args.review:
        r = json.loads((ROOT/REPORT).read_bytes())
        require(all(r[k]==v for k,v in header.items()) and set(r["cases"])==set(cases),"informe")
    else:
        r = dict(**header,versions=versions(),cases={})
    require(r["versions"]["nasm"].startswith("NASM version 3.02 "),"NASM")
    for name,(blob,status,count) in cases.items():
        if not args.review:
            case = (folder/name).resolve()
            def watch(m,c,p):
                return observe(m,c,p,blob,l,status)
            row = boot(case,blob,watch,configure_machine=machine)
            row["amdvi_events"] = (case/"trace").read_text().count("amdvi_")
            r["cases"][name] = row
            print(name,row["debug"],row.get("turns"),flush=True)
        check(name,r["cases"][name],blob,status,count,reference,animation)
        if args.show:
            q = LLVM.parent.parent/"qemu/qemu-system-x86_64.exe"
            cmd = machine(controller_args(q),"home",False)
            subprocess.run([*cmd,"-name","BMO-X2_R - Desktop CPL3","-global","hpet.msi=on"],
                           cwd=case,check=True)
            return
    require(len({v["rgb_sha256"] for v in r["cases"].values() if v["debug"] in "CDPT" and not v["waits"]})==1,
            "un fallo cambio la pantalla")
    if not args.review:
        target = ROOT/REPORT if args.record else folder/"report.json"
        if args.record:
            ANIMATION.write_bytes((folder/"preview.bin").read_bytes())
            r["animation_sha256"] = sha256(ANIMATION.read_bytes())
            CAPTURE.write_bytes((folder/"home/screen.png").read_bytes())
        target.write_bytes((json.dumps(r,indent=2)+"\n").encode("ascii"))
    if args.review or args.record:
        require(sha256(ANIMATION.read_bytes())==r["animation_sha256"],"animacion")
        require(sha256(CAPTURE.read_bytes())==r["cases"]["home"]["capture_sha256"],"captura")
    print("GREEN QEMU escritorio Rust",len(cases),"casos. Sin metal.")


if __name__=="__main__":
    main()
