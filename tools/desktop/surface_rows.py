"""QEMU: transporte 640x400 entre dos contextos con un solo prestamo."""
import json
import re
import struct
import tempfile
import time
from pathlib import Path

from tools.desktop.live_bench import build
from tools.desktop.refresh import unchanged_kernel
from tools.input.input_bench import boot
from tools.input.input_contract import analyze, assemble, dependencies
from tools.platform.platform_contract import H, PAGE, ROOT, require, sha256

HEADER=b"P6\n800 600\n255\n"


def expected(seq):
    rgb=bytearray()
    for y in (j*400//600 for j in range(600)):
        for x in (i*640//800 for i in range(800)):
            rgb.extend(((x+seq*31)&255,(y*3+seq*17)&255,(x^y^(seq*53))&255))
    return sha256(rgb)


def observe(m,case,labels,wanted):
    def regs():
        return m.command("human-monitor-command",**{"command-line":"info registers"})

    base=int(re.search(r"CR3=([0-9a-fA-F]+)",regs())[1],16)-5*PAGE
    require(PAGE<=base<=128*1024*1024-42*PAGE,"reserva apps")

    def qwords(page,n):
        m.command("pmemsave",val=base+page*PAGE,size=n*8,filename="sample.bin")
        return struct.unpack("<"+str(n)+"Q",(case/"sample.bin").read_bytes())

    events=3
    def idle():
        end=time.monotonic()+20
        while time.monotonic()<end:
            s=regs()
            if "HLT=1" in s and f'RIP={H+labels["device_resume"]:016x}' in s:
                state=qwords(20,8)
                if state[0]==events:
                    require(m.memory(H+labels["sent"])==m.memory(H+labels["received"])==events
                            and m.memory(H+labels["active_service"])==0,"turno o cola pendiente")
                    return state
            time.sleep(.005)
        raise ValueError(f"plazo de evento {events}: {(case/'debug.log').read_bytes()}")

    def key(code):
        nonlocal events
        start=time.perf_counter()
        states=[]
        for down in (True,False):
            m.command("input-send-event",events=[dict(type="key",data=dict(
                key=dict(type="qcode",data=code),down=down))])
            events+=1
            states.append(idle())
        return states[-1], round((time.perf_counter()-start)*1000,2)

    def picture(name,reference):
        m.command("screendump",filename=name+".ppm")
        shot=(case/(name+".ppm")).read_bytes()
        require(shot.startswith(HEADER) and len(shot)==len(HEADER)+800*600*3,"RGB")
        digest=sha256(shot[len(HEADER):])
        require(digest==reference,"pixeles distintos "+name)
        return digest

    idle()
    a,ms_a=key("f4")
    require(a[2]==2<<32 and a[4]==600 and a[5]==0x10010 and a[7]==1,"recibo A")
    a_rgb=picture("a",wanted[0])
    b,ms_b=key("f5")
    require(b[2]==a[2] and b[5]==a[5] and b[7]==2,"B publico algo")
    b_rgb=picture("b_rejected",a_rgb)
    c,ms_c=key("f7")
    require(c[2]==3<<32 and c[4]==600 and c[5]==a[5] and c[7]==3,"recibo C")
    c_rgb=picture("c",wanted[1])
    require(c_rgb!=a_rgb and qwords(23,1)==(0,),"pendiente o imagen repetida")
    require(qwords(24,1)[0]&0xffffffff==0xde00ab,"ultimo prestamo no reutilizado")
    require((case/"debug.log").read_text("ascii")=="K","fallo del invitado")
    png="bmo-qemu-640x400.png"
    m.command("screendump",filename=png,format="png")
    shot=(case/png).read_bytes()
    require(shot.startswith(bytes.fromhex("89504e470d0a1a0a")) and
            struct.unpack_from(">II",shot,16)==(800,600),"captura PNG")
    return dict(rgb=[a_rgb,b_rgb,c_rgb],qmp_key_wait_ms=[ms_a,ms_b,ms_c],
                capture=png,capture_sha256=sha256(shot))


def main():
    p=Path(tempfile.mkdtemp(prefix="surface-rows-",dir=ROOT/"build/host")).relative_to(ROOT)
    print(p,flush=True)
    baseline=p/"baseline"
    baseline.mkdir()
    _,old,orig_l=build(baseline,apps=True)
    stage=p/"variant"
    stage.mkdir()
    blob,clients,l=assemble(stage,apps=True,apps_surface_rows=True)
    pin,_=analyze(blob,clients,l,dependencies(stage))
    contract=json.loads((ROOT/"Reports/apps-baseline.json").read_bytes())
    unchanged_kernel(old,contract)
    unchanged_kernel(blob,contract)
    require(l["reader_limit"]==orig_l["reader_limit"] and pin["bytes"]==8176,"presupuesto")
    wanted=expected(1),expected(3)
    row=boot((p/"live").resolve(),blob,lambda m,c,proc:observe(m,c,l,wanted))
    data=dict(state="qemu",engine_in_guest=False,scanout_atomic=False,
              source_size=[640,400],output_size=[800,600],loan_bytes=PAGE,
              turns_per_frame=801,scanlines_per_frame=600,results=row)
    (p/"report.json").write_text(json.dumps(data,indent=2)+"\n","ascii",newline="\n")
    print("GREEN QEMU: 640x400 con una pagina;",row["qmp_key_wait_ms"],"ms QMP; no son FPS.")


if __name__=="__main__":
    main()
