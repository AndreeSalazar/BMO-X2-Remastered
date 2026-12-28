"""Prueba de foco y puntero por espacio a traves del raton de QEMU."""
import struct
import time

from tools.core.resources import process_seconds
from tools.platform.platform_contract import require, sha256

START = (8,400,300)


def route():
    # El oraculo indica destinos explicitos. No consulta el estado del invitado.
    path = []
    seats = [(n,400,300) for n in range(9)]

    def step(action, target=None):
        previous = path[-1][1] if path else START
        path.append((action,previous if target is None else target))

    def switch(n):
        step("+meta_l")
        step("+kp_"+str(n+1),seats[n])
        step("-kp_"+str(n+1))
        step("-meta_l")

    def move(x,y):
        v,a,b = path[-1][1]
        while (a,b)!=(x,y):
            dx,dy = (max(-100,min(100,d)) for d in (x-a,y-b))
            a,b = a+dx,b+dy
            step((dx,dy),(v,a,b))

    for n in range(9):
        switch(n)
        panel = 1+n%2
        x,y = (555 if panel==1 else 710),16+n
        move(x,y)
        step("press",(n+256*panel,x,y))
        step("release")
        move(243+35*n,205+14*n)
        seats[n] = path[-1][1]

    # El puntero queda sobre el panel. Un clic dentro no debe cerrarlo.
    step("press")
    step("release")
    for n in range(9):
        switch(n)
    # El hueco de seis pixeles entre dos botones no selecciona nada.
    move(222,548)
    step("press")
    step("release")
    move(193,548)
    step("press",seats[0])
    step("unplug")
    move(100,440)
    step("press",(0,100,440))
    step("release")
    move(0,0)
    step((-30,-30))
    move(799,599)
    step((20,20))
    move(400,300)
    return path


def plan():
    prior = START
    updated = full = partial = 0
    lines = 600
    result = []
    for action,target in route():
        if prior!=target:
            updated += 1
            if isinstance(action,tuple):
                visible = {y for top in (prior[2],target[2]) for y in range(top,min(top+16,600))}
                lines = len(visible)
                partial += lines
            else:
                lines = 600
                full += 1
        result.append((action,target,updated,lines))
        prior = target
    return result,dict(messages=len(result),updates=updated,full=full,cursor_rows=partial)


def check_mouse(m,case,proc,events,frames,page,field,wait,idle,ports,shot):
    expected,stats = plan()
    start,cpu = time.perf_counter_ns(),process_seconds(proc)
    irqs = field("irq_count")
    screens = []
    for index,(action,(view,x,y),delta,lines) in enumerate(expected,1):
        if action=="unplug":
            m.command("device_del",id="mouse")
            ports(1)
            m.command("device_add",driver="usb-mouse",id="mouse2",bus="input_xhci.0",port="2")
            ports(3)
        else:
            if isinstance(action,tuple):
                inputs = [dict(type="rel",data=dict(axis=a,value=v))
                          for a,v in zip(("x","y"),action) if v]
            elif action in ("press","release"):
                inputs = [dict(type="btn",data=dict(button="left",down=action=="press"))]
            else:
                inputs = [dict(type="key",data=dict(down=action[0]=="+",
                          key=dict(type="qcode",data=action[1:])))]
            m.command("input-send-event",events=inputs)
        wait(lambda: struct.unpack_from("<Q",page(20))[0]>=events+index and idle(),
             f"raton {index} {action}")
        count,_,state,point,copied = struct.unpack_from("<5Q",page(20))
        require((count,state,point,copied)==(events+index,((frames+delta)<<32)|view,x|(y<<16),lines),
                f"paso {index} {action} esperado {view} {x} {y} {lines}, recibido "
                f"{state & 65535} {point & 65535} {point>>16} {copied} ({count})")
        require(field("waiting","b")==1,"sin WAIT tras el raton")
        screens.append(shot())
        if action=="press" and view==0x205:
            m.command("screendump",filename="pointer.png",format="png")
            stats["png"] = sha256((case/"pointer.png").read_bytes())
    end = process_seconds(proc)
    stats.update(irq_delta=field("irq_count")-irqs,seconds=(time.perf_counter_ns()-start)/1e9,
                 cpu_seconds=None if cpu is None or end is None else round(end-cpu,4),
                 screens=screens)
    return stats
