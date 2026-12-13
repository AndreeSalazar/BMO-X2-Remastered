"""Prueba continua. QMP envia entrada por USB y observa la memoria sin modificarla."""
import struct
import time
from tools.core.domain_contract import RESUME
from tools.core.resources import process_seconds

ENTRY = 0xffffffff80000000
PAGE = 4096


def require(ok, problem):
    if not ok:
        raise ValueError(problem)


def wait_for(predicate, reason):
    end = time.monotonic() + 6
    while not predicate():
        if time.monotonic() > end:
            raise ValueError(f"timeout en {reason}")
        time.sleep(.005)


def sleeping(monitor):
    regs = monitor.command("human-monitor-command", **{"command-line": "info registers"})
    return "HLT=1" in regs and "CPL=0" in regs and f"RIP={ENTRY+RESUME:016x}" in regs


def check_wait(monitor):
    # Marco de IRETQ construido por WAIT sobre la pila BSP.
    words = [monitor.memory(ENTRY + 4*PAGE - 40 + 8*n) for n in range(5)]
    require(words[:3] == [0x403004, 0x23, 2] and 0x402000 <= words[3] <= 0x402ff8
            and words[4] == 0x1b, f"marco de WAIT inesperado {words}")
    return words


def interval(proc, start, cpu):
    elapsed = time.perf_counter()-start
    seconds = process_seconds(proc)
    used = None if cpu is None or seconds is None else seconds-cpu
    return {"wall_seconds": round(elapsed, 4), "qemu_cpu_seconds": None if used is None else round(used, 4),
            "percent_one_host_cpu": None if used is None else round(100*used/elapsed, 2)}


def exercise(m, proc, inject, base, page, recovery):
    def read(offset):
        return m.memory(0x402000+offset, "w")

    def count():
        return m.memory(ENTRY+PAGE+1272)

    def ready(mask):
        wait_for(lambda: read(40) == mask and sleeping(m), f"puertos {mask}")

    ready(3)
    frame = check_wait(m)
    require(read(48) == int(recovery) and read(52) == (0x31 if recovery else 0), "recuperacion inesperada")
    irq = count()
    start, cpu = time.perf_counter(), process_seconds(proc)
    time.sleep(2)
    idle = interval(proc, start, cpu)
    require(sleeping(m) and irq == count() and read(36) == 0, "despertares en reposo")
    start, cpu = time.perf_counter(), process_seconds(proc)
    events = []

    def expect(*values):
        for value in values:
            events.append(value)
            wait_for(lambda: read(36) >= len(events), f"evento {len(events)} de {value:#x}")
            actual = read(0x100 + 4*((len(events)-1) % 64))
            require(value == actual, f"evento {len(events)} {actual:#x}, esperado {value:#x}")

    def add(driver, name, port):
        m.command("device_add", driver=driver, id=name, bus="input_xhci.0", port=str(port))

    def remove(name):
        m.command("device_del", id=name)

    down, up = 0x10104, 0x10004
    press, motion, release = 0x20100, 0x3fc07, 0x20000
    inject(m, 0)
    expect(down)
    remove("kbd")
    expect(up)
    ready(2)
    inject(m, 2)
    expect(press, motion)
    add("usb-kbd", "kbd2", 1)
    ready(3)
    remove("mouse")
    expect(release)
    ready(1)
    inject(m, 1)
    inject(m, 0)
    expect(down)
    inject(m, 1)
    expect(up)
    add("usb-mouse", "mouse2", 2)
    ready(3)
    inject(m, 3)
    inject(m, 2)
    expect(press, motion)
    inject(m, 3)
    expect(release)

    # Sin dispositivos tambien se duerme. Reordenar slots al reconectar.
    remove("kbd2")
    ready(2)
    remove("mouse2")
    ready(0)
    add("usb-mouse", "mouse3", 2)
    ready(2)
    add("usb-kbd", "kbd3", 1)
    ready(3)
    # Cruzar dos vueltas del anillo de eventos y una del diario Rust.
    for _ in range(36):
        inject(m, 0)
        expect(down)
        inject(m, 1)
        expect(up)
    inject(m, 2)
    expect(press, motion)
    inject(m, 3)
    expect(release)
    ready(3)
    active = interval(proc, start, cpu)
    total = count()
    require(total-irq >= 80 and read(36) == len(events), "faltan IRQ o eventos HID")
    require(read(56) == read(60) == 3 and read(48) == int(recovery), "cambio de sesion no previsto")
    require(m.memory(ENTRY+PAGE+2344) == 0x10003, "handle de servicio perdido")
    # IST3 conserva el ultimo marco de IRQ sobre WAIT, interrumpido en CPL0.
    ist = ENTRY + 4*PAGE - 1024 - 40
    saved = [m.memory(ist+i*8) for i in range(5)]
    require(saved[:2] == [ENTRY+RESUME, 8] and saved[2] & 512 and saved[3] == ENTRY+4*PAGE-40,
            f"marco IRQ10 inesperado {saved}")
    journal = struct.unpack("<64I", page(13, "session.bin")[256:512])
    require(all(journal[i % 64] == events[i] for i in range(len(events)-64, len(events))),
            "diario circular inconsistente")
    return {"marker": "K", "frame": base+18*PAGE, "state": "waiting", "wait_frame": frame,
            "irq10_ist3": saved, "irq10_total": total, "irq10_during_idle": 0,
            "idle": idle, "active": active, "events": len(events), "connections_each": 3,
            "release_on_unplug": ["key A", "button 1"], "both_absent_then_reverse_order": True,
            "controller_recoveries": read(48), "last_error": hex(read(52)), "online_mask": read(40)}
