"""Una sola VM. Inyectar teclas por USB, observar reposo y capturar VGA."""
import re
import struct
import time

from tools.core.resources import process_seconds
from tools.desktop.live_contract import probes
from tools.desktop.pointer_qemu import check_mouse
from tools.input.input_bench import boot, inspect, verify_trace
from tools.input.input_dma import capture
from tools.input.input_inventory import inventory
from tools.platform.platform_contract import H, PAGE, require, sha256

# Qcode y vista despues del flanco. El byte bajo identifica el espacio.
STEPS = [("kp_2",0),("+meta_l",0),("2",0),("kp_1",0)]
STEPS += [("kp_"+str(n),n-1) for n in range(2,10)]
STEPS += [("kp_9",8),("unplug",8),("kp_1",8),("f2",264),("f2",8),
          ("f3",520),("esc",8),("+meta_r",8),("kp_1",0),("-meta_r",0),
          ("f2",256),("f3",512),("esc",0),("+meta_l",0),("kp_5",4),("-meta_l",4)]
# Mantener Super durante ocho vueltas completas, mas de 64 presentaciones.
STEPS += [("+meta_r",4)]+[("kp_"+str(n),n-1) for _ in range(8) for n in range(1,10)]+[("-meta_r",8)]
SHOTS = {0:"home",264:"cabin",520:"system"}


def journey(m,case,proc,l):
    def regs():
        return m.command("human-monitor-command",**{"command-line":"info registers"})

    base = int(re.search(r"CR3=([0-9a-fA-F]+)",regs())[1],16)-5*PAGE
    require(0<base<=128*1024*1024-23*PAGE and base%PAGE==0,"base del escritorio")

    def page(n):
        m.command("pmemsave",val=base+n*PAGE,size=PAGE,filename="view.bin")
        return (case/"view.bin").read_bytes()

    def field(key,kind="g"):
        return m.memory(H+l[key],kind)

    def idle():
        state = regs()
        return "HLT=1" in state and f'RIP={H+l["device_resume"]:016x}' in state

    def wait(check,why):
        end = time.monotonic()+6
        while time.monotonic()<end:
            if check():
                return
            time.sleep(.005)
        raise ValueError(f"{why}, {(case/'debug.log').read_bytes()}")

    def ports(mask):
        wait(lambda: struct.unpack_from("<I",page(13),40)[0]==mask and idle(),"puertos")

    def stable():
        wait(lambda: struct.unpack_from("<Q",page(20))[0]>=events and idle(),"entrega USB")
        seen,_,state = struct.unpack_from("<3Q",page(20))
        require((seen,state)==(events,(frames<<32)|view),f"recibo {seen} {state:x} {events} {view}")
        require(field("sent")==field("received")==events and field("waiting","b")==1,"WAIT")

    def shot():
        m.command("screendump",filename="view.ppm")
        ppm = (case/"view.ppm").read_bytes()
        require(ppm.startswith(b"P6\n800 600\n255\n") and len(ppm)==1440015,"VGA")
        if view in SHOTS and view not in pictures:
            name = SHOTS[view]+".png"
            m.command("screendump",filename=name,format="png")
            pictures[view] = sha256((case/name).read_bytes())
        return sha256(ppm[15:])

    events,frames,view = 3,1,0
    ports(3)
    stable()
    hw = inventory(m,case,field,page,False)
    result = dict(hardware=hw,frames=[base+18*PAGE])
    capture("live",result,base,page)

    def maps():
        table = struct.unpack("<512Q",page(8))
        first = table[32] & ~0x8000000000000fff
        require(first>=128*1024*1024 and first+469*PAGE<=0xfec00000,"video fuera de RAM")
        for j in range(469):
            require(table[j+32] & ~0x60 == (first+j*PAGE)|0x800000000000001b,"video supervisor")
        require(not any(table[501:]),"limite superior")
        require(page(17)==struct.pack("<2Q",0,0x6000000000000001|(base+18*PAGE))+bytes(PAGE-16),
                "solo USB en IOVA")
        require(not any(page(11)[9*8:]) and not any(page(11)[:16]),"vista del driver")
        return first

    result["video"] = hex(maps())
    pictures = {}
    screens = [[view,shot()]]
    samples = []
    ticks = field("ticks")
    wall,cpu = time.perf_counter_ns(),process_seconds(proc)
    time.sleep(.25)
    stable()
    end = process_seconds(proc)
    result["idle"] = dict(seconds=(time.perf_counter_ns()-wall)/1e9,ticks=field("ticks")-ticks,
        cpu_seconds=None if cpu is None or end is None else round(end-cpu,4))
    wall,cpu = time.perf_counter_ns(),process_seconds(proc)
    for key,target in STEPS:
        begin = time.perf_counter_ns()
        if key=="unplug":
            m.command("device_del",id="kbd")
            ports(2)
            events += 1
            stable()
            m.command("device_add",driver="usb-kbd",id="kbd2",bus="input_xhci.0",port="1")
            ports(3)
        else:
            for down in ([key[0]=="+"] if key[0] in "+-" else [True,False]):
                event = dict(type="key",data=dict(down=down,key=dict(type="qcode",data=key.lstrip("+-"))))
                m.command("input-send-event", events=[event])
                events += 1
                if target!=view:
                    frames += 1
                    view = target
                stable()
        samples.append(round((time.perf_counter_ns()-begin)/1e6,3))
        screens.append([view,shot()])
    end = process_seconds(proc)
    result["load"] = dict(seconds=(time.perf_counter_ns()-wall)/1e9,qmp_ms=samples,
        cpu_seconds=None if cpu is None or end is None else round(end-cpu,4))
    result["pointer"] = check_mouse(m,case,proc,events,frames,page,field,wait,idle,ports,shot)
    events += result["pointer"]["messages"]
    frames += result["pointer"]["updates"]
    require(hex(maps())==result["video"],"cambio de destino")
    result.update(screens=screens,pictures={SHOTS[v]:d for v,d in pictures.items()},
                  presentations=frames,events=events,debug=(case/"debug.log").read_text("ascii"))
    for k in ("sent","received","denied","irq_count","expired","last_fault","timeouts"):
        result[k] = field(k)
    return result


def trials(folder,image,labels):
    cases = {}
    for name,blob in dict(live=image,**probes(image,labels)).items():
        def sample(m,c,p):
            if name=="live":
                return journey(m,c,p,labels)
            if name=="reader_dma":
                return inspect(m,c,p,name,labels)
            regs = m.command("human-monitor-command",**{"command-line":"info registers"})
            require("HLT=1" in regs and "CPL=0" in regs,"parada")
            row = dict(debug=(c/"debug.log").read_text("ascii"))
            if name=="reader_video":
                row["fault"] = hex(m.memory(H+labels["last_fault"]))
                require(not any(m.memory(H+labels[k]) for k in ("domain_handle","rx","tx")),"baja")
            return row
        row = boot(folder/name,blob,sample)
        if name in ("live","reader_dma"):
            verify_trace(folder/name,name,row)
        elif name=="bad_pitch":
            require("amdvi_mmio_write" not in (folder/name/"trace").read_text(),"DMA antes de validar")
        row["image_sha256"] = sha256(blob)
        cases[name] = row
        print(name,row["debug"],flush=True)
    return cases
