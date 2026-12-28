"""USB e IPC entre dos procesos, solo Q35. Sin acceso a discos del anfitrion."""
import argparse
import json
import random
import re
import shutil
import socket
import struct
import subprocess
import tempfile
import time
from pathlib import Path

from tools.input.input_contract import (analyze, assemble, dependencies, variants, H, PAGE, ROOT,
                            LLVM, run, require, sha256)
from tools.core.resources import source_lines, process_seconds
from tools.input.usb_bench import controller_args, inject
from tools.core.qmp import Monitor
from tools.input.input_dma import BLOCKED, capture, verify_order
from tools.input.input_inventory import configure, inventory, rejected_pci, REJECT, TOPOLOGIES, BRIDGE_TOPOLOGIES, CPU_MODELS


EARLY=("virgin","queued","paused")
STRESS={"persistent":0x5842,"active_spin":0x5843,"moved_fault":0x5844,"renew_reader":0x5845}
FORCED={"moved_fault":"KGFQR","active_twice":"KFQR","stale_final":"KFQR","active_spin":"KFQR","active_fault":"KGFQR","active_page":"KPFQR"}
FAILED={"dma_pending":"KFTZ","lost_cap":"KFTZ","reset_dma":"KFQPZ","reset_spin":"KFQZ","reset_live":"KFQZ"}
REBUILD=("renew_reader","renew_stall","reader_twice")
RESTART=("restart","relocated_restart","combined","exhaust",*FORCED,*FAILED)


def stage_esp(case,image,bridge,local,parked,survey,prepared,main_config=False):
    esp=case/"esp"
    require(not main_config or (not any((prepared,bridge,local,parked,survey))
                                and case.resolve().is_relative_to((ROOT/"build/host").resolve())),
            "Arranque_Principal solo en la ESP virtual Q35 bajo build/host")
    if prepared is not None and survey in ("retire_menu","branch_menu","owner_menu","revoke_menu","active_menu","segment_menu","route_menu","gsi_menu"):
        from tools.amd.retire_media import check_package
        require(local and not bridge and not parked and
                case.resolve().is_relative_to((ROOT/"build/host").resolve()),"menu 06 solo en banco")
        segment = survey in ("segment_menu","route_menu","gsi_menu")
        check_package(prepared,branch=survey!="retire_menu",
                      owner=segment or survey in ("owner_menu","revoke_menu","active_menu"),
                      revoke=segment or survey in ("revoke_menu","active_menu"),active=segment or survey=="active_menu",
                      segment=segment,route=survey in ("route_menu","gsi_menu"),gsi=survey=="gsi_menu")
        require(image in [prepared[path] for path in prepared if path.endswith(".elf")],"ELF ajeno")
        for relative,raw in prepared.items():
            target=esp/relative
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(raw)
        (esp/"startup.nsh").write_bytes(b"fs0:\\EFI\\BMO-X2\\BOOTX64.EFI\r\n")
        return
    if prepared is not None:
        common={"limine.conf","EFI/BOOT/BOOTX64.EFI"}
        entries=set(prepared)-common
        require(survey=="timing" and local and not bridge and not parked and common<=set(prepared) and
                entries in ({"EFI/BMO-X2/entry.elf"},{"EFI/BMO-TEST/pause.elf","EFI/BMO-TEST/reposo.elf"}) and
                any(prepared[p]==image for p in entries),"ESP preparado solo para la sonda de tiempos")
        for relative,raw in prepared.items():
            target=esp/relative
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(raw)
        return
    timing=survey=="timing"
    loader=esp/("EFI/BMO-X2" if local and not timing else "EFI/BOOT")
    loader.mkdir(parents=True)
    shutil.copyfile(ROOT/"build/limine/limine-binary/BOOTX64.EFI",loader/"BOOTX64.EFI")
    target=loader if local and not timing else esp
    require(not parked or (bridge and not local),"perfil BSP exclusivo de Q35 con puente")
    config="ryzen_5_5600x.conf" if parked else "diagnostic.conf" if local else "limine.conf"
    if main_config:
        config="arranque_principal.conf"
    if survey:
        require(local and not bridge and not parked,"sonda BSP local sin dispositivos")
        config={True:"ryzen_survey.conf","ap":"ryzen_ap.conf","ipi":"ryzen_ipi.conf","retire":"ryzen_retire.conf",
                "active":"ryzen_active.conf","revoke":"ryzen_revoke.conf","branch":"ryzen_branch.conf","owner":"ryzen_owner.conf",
                "route17":"ryzen_route.conf",
                "rust":"ryzen_rust.conf","recovery":"ryzen_recovery.conf","timing":"ryzen_timing.conf"}[survey]
    shutil.copyfile(ROOT/"kernel/boot"/config,target/"limine.conf")
    payload=esp/"EFI/BMO-X2" if timing else target
    if timing:
        payload.mkdir(parents=True)
    (payload/"entry.elf").write_bytes(image)
    if local and not timing:
        (esp/"startup.nsh").write_bytes(b"fs0:\\EFI\\BMO-X2\\BOOTX64.EFI\r\n")


def boot(case,image,observe,bridge=False,local=False,configure_machine=configure,
         parked=False,survey=False,interactive=False,interactive_title=None,prepared=None,before_boot=None,main_config=False):
    require(prepared is None or not interactive,"verificacion de ESP sin ventana")
    require(before_boot is None or (prepared is not None and survey in ("timing","retire_menu","branch_menu","owner_menu","revoke_menu","active_menu","segment_menu","route_menu","gsi_menu") and not interactive),
            "seleccion automatizada solo en menu QEMU de la sonda")
    stage_esp(case,image,bridge,local,parked,survey,prepared,main_config)
    q=LLVM.parent.parent/"qemu/qemu-system-x86_64.exe"
    for name,src in [("code","edk2-x86_64-code.fd"),("vars","edk2-i386-vars.fd")]:
        shutil.copyfile(q.parent/"share"/src,case/(name+".fd"))
    if interactive:
        require(case.name=="live" and not (local or bridge or parked or survey),"visor Q35 directo")
        visible_args=controller_args(q)
        if interactive_title is not None:
            visible_args=configure_machine(visible_args,case.name,False)
        # QEMU usa comas dentro de -name aunque el argumento sea unico.
        title = (interactive_title or "BMO-X2_R / USB Desktop").replace(",", ",,")
        visible_args += ["-global","hpet.msi=on","-name",title]
        if observe is None:
            subprocess.run(visible_args,cwd=case,check=True)
            return
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        addr=sock.getsockname()
    args=(visible_args if interactive else
          configure_machine(controller_args(q),case.name,bridge)+
          ["-display","none","-no-shutdown","-trace","enable=amdvi_*,file=trace"])
    args+=["-qmp",f"tcp:127.0.0.1:{addr[1]},server=on,wait=off"]
    if case.name.startswith("usb_b_fence"):
        (case/"events").write_text("amdvi_*\npci_cfg_write\nusb_xhci_reset\n","ascii")
        args[args.index("-trace")+1] = "events=events,file=trace"
    if not interactive and case.name != "no_msi":
        args += ["-global", "hpet.msi=on"]
    with subprocess.Popen(args,cwd=case) as proc:
        try:
            until=time.monotonic()+(75 if survey=="active" else 25)
            while True:
                try:
                    conn=socket.create_connection(addr,timeout=5)
                    break
                except ConnectionRefusedError:
                    require(proc.poll() is None and time.monotonic()<until,"QMP")
                    time.sleep(.1)
            with conn,conn.makefile("rwb") as stream:
                m=Monitor(stream)
                if before_boot is not None:
                    before_boot(m,case)
                    until=time.monotonic()+25
                while not (case/"debug.log").stat().st_size:
                    require(time.monotonic()<until,"sin entrada")
                    time.sleep(.02)
                time.sleep(.25)
                result=observe(m,case,proc)
                if not interactive and proc.poll() is None:
                    m.command("quit")
            proc.wait(timeout=5)
            return result
        finally:
            if proc.poll() is None:
                proc.terminate()


def inspect(m,case,proc,name,labels):
    result = observe(m,case,proc,name,labels)
    if name in CPU_MODELS or name=="dual":
        cpus=m.command("query-cpus-fast")
        def feature(key):
            return m.command("qom-get",path=cpus[0]["qom-path"],property=key)
        result["cpu"]=dict(count=len(cpus),model=feature("model-id"),vendor=feature("vendor"),
                           mmx=feature("mmx"),syscall=feature("syscall"))
        require(len(cpus)==1+(name=="dual") and feature("mmx")==(name!="no_mmx")
                and feature("syscall")==(name!="no_syscall"),"configuracion CPUID")
    if name not in REJECT and name != "no_msi":
        def physical(n):
            m.command("pmemsave",val=base+n*PAGE,size=PAGE,filename="receipt.bin")
            return (case/"receipt.bin").read_bytes()
        registers = m.command("human-monitor-command",**{"command-line":"info registers"})
        base = int(re.search(r"CR3=([0-9a-fA-F]+)",registers)[1],16)-5*PAGE
        capture(name,result,base,physical)
    return result


def observe(m,case,proc,name,labels):
    def regs():
        return m.command("human-monitor-command",**{"command-line":"info registers"})

    def debug():
        return (case/"debug.log").read_text("ascii")

    if name in REJECT:
        require(debug()==REJECT[name] and "HLT=1" in regs(),f"{name}: rechazo inesperado {debug()}")
        result = dict(debug=debug(),authorized=False,**rejected_pci(m,name))
        if name == "no_ivrs":
            def functions(devices):
                for dev in devices:
                    yield dev
                    if "pci_bridge" in dev:
                        yield from functions(dev["pci_bridge"].get("devices", []))
            devices = [dev for bus in m.command("query-pci") for dev in functions(bus["devices"])]
            iommu = any((dev["id"]["vendor"], dev["id"]["device"]) == (0x1022, 0x1419) for dev in devices)
            usb = any(dev.get("qdev_id") == "input_xhci" for dev in devices)
            require(not iommu and usb, "fixture no_ivrs sin inventario independiente")
            result.update(iommu_present=iommu, usb_present=usb)
        return result
    base=int(re.search(r"CR3=([0-9a-fA-F]+)",regs())[1],16)-5*PAGE
    extra=35 if "ryzen_dte" in labels else 3 if "bridge_selector" in labels else 0
    require(0<base<=0xfffe9000-(extra+4*int("service_gate" in labels))*PAGE and not base%PAGE,"CR3 invalido")

    def page(n):
        # Los indices logicos posteriores a la tabla se desplazan juntos.
        count = 1+extra if n==16 else 1
        if n>=17:
            n+=extra
        m.command("pmemsave",val=base+n*PAGE,size=count*PAGE,filename=f"frame{n}")
        return (case/f"frame{n}").read_bytes()

    def field(key,kind="g"):
        return m.memory(H+labels[key],kind)

    def wait(check,what):
        end=time.monotonic()+8
        while not check():
            require(time.monotonic()<end, f"{name}: {what} en {case}, {debug()} {regs()[:458]}")
            time.sleep(.006)

    def asleep():
        r=regs()
        return "HLT=1" in r and f'RIP={H+labels["device_resume"]:016x}' in r

    if name=="no_msi":
        require(debug()=="KC!" and "HLT=1" in regs() and not field("period"),"HPET sin MSI")
        return dict(debug=debug(),clock=False)
    retired=(name.startswith("reader_") and name not in REBUILD) or name in ("driver_spin","bad_resume")
    if retired:
        wait(lambda: debug().endswith("Z"), "retirada")
    if name=="no_receipt":
        wait(lambda: debug().endswith("Z"),"parada antes de publicar USB")
    hardware=inventory(m,case,field,page,retired or name=="no_receipt")

    require(("group" in hardware)==("bridge_selector" in labels),"perfil de aislamiento")

    def stopped(frames):
        tail, marker = BLOCKED[name]
        wait(lambda: debug().endswith("Z"),"parada por recibo")
        require(debug()==marker and "HLT=1" in regs() and "RCX=0000000000000000" in regs(),
                "espera DMA sin limite o reentrada")
        require(not any(page(21)) if tail<128 else len(frames)==2,"uso prematuro de reserva")
        require(not any(page(11)+page(17)) and field("closed","b")==5 and not any(
                field(k) for k in ("domain_handle","tx","rx","cancel_grant","mail")),
                "autoridad tras fallo de recibo")
        inventory(m,case,field,page,True)
        return dict(hardware=hardware,debug=marker,frames=frames,halted=True,ipc=ledger(True),
                    handles=0,dma_leaves=0,user_leaves=0)

    def ledger(terminal=False):
        meta=page(1)
        keys=("space_due","space_waits","space_ok","space_late","space_cancel","overlap",
              "discarded","quota_denied","resumed","rx_abort")
        values={k:struct.unpack_from("<Q",meta,labels[k]-PAGE)[0] for k in keys}
        require(not values["space_due"] and not meta[labels["space_reply"]-PAGE],"TX pendiente")
        require(values["space_waits"]==sum(values[k] for k in ("space_ok","space_late","space_cancel")),
                "TX perdido o doble resultado")
        require(field("sent")==field("received")+values["discarded"],"palabra sin destino")
        require(meta[labels["credits"]-PAGE]==(0 if terminal else 64),"cuota sin restaurar")
        if terminal:
            require(not meta[labels["waiting"]-PAGE] and field("ticket")==values["rx_abort"]+
                    sum(field(k) for k in ("wait_words","timeouts","cancelled","external")),
                    "cierre RX sin resultado")
        return values

    if name=="no_receipt":
        return stopped([])
    if retired:
        target={"reader_kernel":H,"reader_mmio":0x406000,"reader_dma":0x405000,"reader_spin":0,"reader_gp":0,"driver_spin":0,"bad_resume":0}[name]
        require(debug()==("KPZ" if target else "KGZ" if name=="reader_gp" else "KVZ" if name=="bad_resume" else "KFQZ" if name=="driver_spin" else "KZ") and field("last_fault")==target,"destino")
        require(field("expired")==int(name.endswith("_spin"))+int(name=="driver_spin") and not any(page(11)+page(17)),"paginas residuales")
        require(not any(field(k) for k in ("tx","rx","cancel_grant","domain_handle","mail")),"handles residuales")
        return dict(hardware=hardware,debug=debug(),ipc=ledger(True),cr2=hex(target) if target else None,expired=field("expired"),
                    dma_leaves=0,user_leaves=0,handles=0)

    words=[]
    def expect(*values):
        words.extend(values)
        def received():
            raw=page(20)
            n=struct.unpack_from("<Q",raw)[0]
            if n<len(words):
                return False
            tail=struct.unpack_from("<128Q",raw,256)
            require(n==len(words) and all(tail[i%128]==words[i] for i in range(max(n-128,0),n)),
                    f"{name}: evento {n} en {case}, esperaba {len(words)} {words[-6:]}, obtuvo {tail[:14]}")
            return True
        wait(received,"diario de consumidor")

    def online(mask):
        wait(lambda: struct.unpack_from("<I",page(13),40)[0]==mask and asleep(),"puertos "+str(mask))

    def tables(gen):
        online(3)
        dma=(18 if gen==1 else 21)+extra
        nx=1<<63
        leaves={2:nx|base+13*PAGE|7,3:base+12*PAGE|5,4:base+14*PAGE|5,5:nx|base+dma*PAGE|7}
        leaves.update({6+i:nx|int(hardware["bar"],16)+i*PAGE|31 for i in range(3)})
        for i,pte in enumerate(struct.unpack("<512Q",page(11))):
            require((pte & ~0x60 if i in leaves else pte)==leaves.get(i,0),f"PTE {i}")
        expected=bytearray(PAGE)
        struct.pack_into("<Q",expected,8,0x6000000000000001|base+dma*PAGE)
        require(page(17)==expected,"alias DMA")
        dte=bytearray(struct.pack("<4Q",1,0,0,0)*128*(1+extra))
        struct.pack_into("<QQ",dte,hardware["rid"]*32,0x6000000000000203|base+(17+extra)*PAGE,1)
        require(page(16)==dte,"DTE")
        require([field(k) for k in ("domain_handle","tx","rx","cancel_grant")]==[(gen<<16)+i for i in (3,4,5,6)],"tokens")
        return base+dma*PAGE

    def attach(driver,new,port):
        m.command("device_add",driver=driver,id=new,bus="input_xhci.0",port=str(port))

    early=name in EARLY
    first=tables(2 if early else 1)
    if early:
        require(debug()=="KFQR","no se recupero el contexto")
        prefix={"virgin":[],"queued":[0],"paused":[0,2**64-1]}[name]
        expect(*prefix,0,2**64-1,0x20003)
    else:
        expect(0,2**64-1,0x10003,*([0x80000000+n for n in range(61)] if name=="quota" else []))
    controller=int(name in ("recovery","combined"))
    require(struct.unpack_from("<I",page(13),48)[0]==controller,"recuperacion inicial")
    def accounting(final=False):
        # Un tick puede entrar entre la observacion y la pausa de QMP.
        if final:
            # El credito se repone al despertar, no al entrar en HLT.
            wait(lambda: asleep() and field("credits","b")==64,"cuota tras despertar")
        for _ in range(8):
            online(3)
            m.command("stop")
            if asleep():
                break
            m.command("cont")
        else:
            raise ValueError("fuera del reposo durante captura de recursos")
        try:
            meta=page(1)
            get=lambda key: struct.unpack_from("<Q",meta,labels[key]-PAGE)[0]
            leaves=lambda n: sum(bool(v&1) for v in struct.unpack("<512Q",page(n)))
            require(meta[labels["paused"]-PAGE]==meta[labels["late_reply"]-PAGE]==0,"contexto pendiente")
            require(get("ticket")==1+sum(get(k) for k in ("wait_words","timeouts","cancelled","external")),
                    "espera perdida o doble resultado")
            return dict(usuario=leaves(11),dma=leaves(17),handles=sum(bool(get(k)) for k in ("tx","rx","cancel_grant","domain_handle")),
                        pendientes=get("sent")-get("received")-get("discarded"),esperas=meta[labels["waiting"]-PAGE],
                        propietario=meta[labels["owner"]-PAGE],buzon=meta[labels["full"]-PAGE])
        finally:
            m.command("cont")

    initial=accounting()
    require(initial==dict(usuario=7,dma=1,handles=4,pendientes=0,esperas=1,propietario=1,buzon=0),
            "recursos iniciales")
    prior=field("ticks")
    start,cpu=time.monotonic(),process_seconds(proc)
    time.sleep(.22)
    end=process_seconds(proc)
    idle=dict(wall_seconds=round(time.monotonic()-start,4),ticks=field("ticks")-prior,
              qemu_cpu_seconds=None if cpu is None else round(end-cpu,4))
    require(idle["ticks"]>0 and field("timeouts")>0,"reloj sin progreso")
    down,up,press,motion,release=0x10104,0x10004,0x20100,0x3fc07,0x20000
    frames=[first]
    seed=STRESS.get(name)
    load=None
    retired_dma=sha256(page(18)) if early else None
    inject(m,0)
    expect(down)
    replaced=0
    if name in REBUILD:
        # La pila del lector anterior desaparece. No leer datos residuales.
        inject(m,2)
        wait(lambda: debug()=="KLQR" and field("sent")>=8,"reentrada del lector")
        frames.append(tables(2))
        retired_dma=sha256(page(18))
        replaced=len(words)+1
        words.clear()
        expect(0x40000,0,2**64-1,0x20003)
        wait(lambda: struct.unpack_from("<Q",page(20),24)[0]==1,"primer plazo del lector nuevo")
        stack=page(20)
        clean = bytearray(stack[32:256]+stack[288:1536])
        if "service_gate" in labels:
            require(struct.unpack_from("<5Q",stack,128)==(0x40010,0x40011,0,0,0),
                    "servicio del lector anterior")
            clean[96:112] = bytes(16)
        require(struct.unpack_from("<Q",stack,8)[0]==0x20005 and not any(clean),
                "pila antigua del lector")
        require(not field("cancelled") and field("generation","b")==2,"cierre duplicado")
        inject(m,1)
        inject(m,3)
        inject(m,0)
        expect(down)
        if name=="reader_twice":
            inject(m,2)
            wait(lambda: debug()=="KLQRZ","segunda baja del lector")
            expect(press)
            require(not any(page(11)+page(17)) and not any(field(k) for k in
                    ("tx","rx","cancel_grant","domain_handle","mail")),"autoridad residual")
            inventory(m,case,field,page,True)
            return dict(hardware=hardware,debug=debug(),ipc=ledger(True),frames=frames,
                        reader_words=len(words),replaced=replaced,dma_leaves=0,user_leaves=0,handles=0)
        inject(m,1)
        expect(up)
        inject(m,2)
        expect(press,motion)
        inject(m,3)
        expect(release)
    elif name in RESTART or name in BLOCKED:
        inject(m,2)
        if name in ("stale_dma","stale_reopen"):
            return stopped(frames)
        if name in FAILED:
            quarantine=None
            if name=="reset_spin":
                wait(lambda: "Q" in debug(),"cuarentena")
                m.command("stop")
                try:
                    require(debug()=="KFQ" and field("closed","b")==3,"fase de reset")
                    pt=struct.unpack("<512Q",page(11))
                    nx=1<<63
                    leaves={2:nx|base+13*PAGE|7,3:base+12*PAGE|5,4:base+14*PAGE|5,
                            6:nx|int(hardware["bar"],16)|31}
                    require(all((pte & ~0x60 if n in leaves else pte)==leaves.get(n,0)
                                for n,pte in enumerate(pt)),"ventana de reset")
                    require(not any(page(17)+page(21)) and not field("tx") and not field("cancel_grant")
                            and field("rx")==0x20005 and field("domain_handle")==0x20007,
                            "permiso excesivo durante reset")
                    quarantine=dict(leaves=sorted(leaves),dma_leaves=0,driver_grant="0x20007")
                finally:
                    m.command("cont")
            wait(lambda: debug().endswith("Z"),"fallo de reset")
            expect(press,motion,up,release)
            require(debug()==FAILED[name] and field("cancelled")==1 and
                    field("expired")==int(name=="reset_spin") and
                    field("last_fault")==(0x405000 if name=="reset_dma" else 0),"causa del cierre")
            require(not any(page(11)+page(17)) and not any(field(k) for k in
                    ("tx","rx","cancel_grant","domain_handle","mail")),"autoridad tras reset")
            require(not any(page(21)) and struct.unpack_from("<Q",page(20))[0]==8,"segundo DMA")
            inventory(m,case,field,page,True)
            return dict(hardware=hardware,debug=debug(),ipc=ledger(True),frames=frames,reader_words=len(words),
                        quarantine=quarantine,expired=field("expired"),cr2=hex(field("last_fault")),cancelled=1,
                        dma_leaves=0,user_leaves=0,handles=0)
        wait(lambda: debug()==FORCED.get(name,"KQR") and field("sent")>=9,"reinicio")
        frames.append(tables(2))
        retired_dma=sha256(page(18))
        require(field("last_fault")==(0x400000 if name=="active_page" else 0),"direccion de fallo")
        require(struct.unpack_from("<I",page(13),12)[0]==0,"permiso de reset residual")
        expect(press,motion,up,release,0,2**64-1,0x20003)
        require(field("cancelled")==1 and field("denied")>=12,"instancia obsoleta")
        inject(m,1)
        inject(m,3)
        inject(m,0)
        expect(down)
        if name in ("exhaust","active_twice","stale_final"):
            inject(m,2)
            if name=="stale_final":
                return stopped(frames)
            wait(lambda: debug()==("KFQRFZ" if name=="active_twice" else "KQRZ"),"cupo terminal")
            expect(press,motion,up,release)
            require(field("cancelled")==2 and field("generation","b")==2,"generacion reciclada")
            require(not any(page(11)+page(17)) and not any(field(k) for k in
                    ("tx","rx","cancel_grant","domain_handle","mail")),"autoridad residual")
            return dict(hardware=hardware,debug=debug(),ipc=ledger(True),frames=frames,reader_words=len(words),cancelled=2,
                        dma_leaves=0,user_leaves=0,handles=0)
        if name=="combined":
            m.command("device_del",id="kbd")
            expect(up)
            online(2)
            attach("usb-kbd","kbd2",1)
            online(3)
            inject(m,1)
            inject(m,0)
            expect(down)
        inject(m,1)
        expect(up)
    elif name=="persistent":
        m.command("device_del",id="kbd")
        expect(up)
        online(2)
        inject(m,2)
        expect(press,motion)
        m.command("device_del",id="mouse")
        expect(release)
        online(0)
        attach("usb-mouse","mouse2",2)
        online(2)
        attach("usb-kbd","kbd2",1)
        online(3)
        inject(m,1)
        inject(m,3)
    else:
        inject(m,1)
        expect(up)
        inject(m,2)
        expect(press,motion)
        inject(m,3)
        expect(release)

    if seed is not None:
        rng=random.Random(seed)
        samples=[]
        start,cpu=time.perf_counter_ns(),process_seconds(proc)
        for _ in range(1024):
            keyboard=rng.getrandbits(1)
            begin=time.perf_counter_ns()
            if keyboard:
                inject(m,0)
                expect(down)
                inject(m,1)
                expect(up)
            else:
                inject(m,2)
                expect(press,motion)
                inject(m,3)
                expect(release)
            samples.append(time.perf_counter_ns()-begin)
        elapsed=(time.perf_counter_ns()-start)/1e9
        end=process_seconds(proc)
        samples.sort()
        load=dict(cycles=len(samples),wall_seconds=round(elapsed,4),
                  qemu_cpu_seconds=None if cpu is None else round(end-cpu,4),
                  cycle_qmp_us={f"p{n}":round(samples[(n*len(samples)+99)//100-1]/1000,1)
                                for n in (50,95,99,100)})
    if retired_dma is not None:
        require(retired_dma==sha256(page(18)),"escritura en marco retirado")
    tables(len(frames)+int(early))
    final=accounting(True)
    require(initial==final,"fuga de recursos")
    expect()
    status=struct.unpack_from("<I",page(13),48)[0]
    require(status==controller,"recuperacion de controlador")
    stats={k:field(k) for k in ("sent","received","blocked","denied","cancelled","timeouts","irq_count","turns","expired","spurious")}
    ipc=ledger()
    require(ipc["overlap"]>0 and not ipc["space_cancel"],"sin esperas simultaneas")
    require(ipc["resumed"]==int(name=="paused") and ipc["discarded"]==int(name=="queued")
            and ipc["quota_denied"]==2*int(name=="quota"),"recuperacion o cuota")
    if early:
        require(stats["cancelled"]==int(name=="queued"),"cancelacion inventada")
    if name in ("space_tick","space_equal","space_after"):
        replies=struct.unpack_from("<I",page(13),92)[0]
        require(ipc["space_late"]==replies>0 and
                (name=="space_tick" or not ipc["space_ok"]),"plazo TX")
        ipc["rust_timeouts"]=replies
    delivered=len(words)+replaced-1 if replaced else len(words)-2*(len(frames)-1)
    require(stats["received"]==delivered
            and stats["blocked"]==(0 if name=="virgin" else 2) and not field("mail")
            and stats["denied"]>=5 and stats["expired"]==int(name in ("active_spin","renew_stall")),"contabilidad IPC")
    require((stats["irq_count"]==0)==(name in ("silent","combined")),"ruta de interrupcion")
    m.command("stop")
    meta=page(1)
    timing={k:struct.unpack_from("<Q",meta,labels[k]-PAGE)[0] for k in
            ("period","rescues","slices","preempt_driver","preempt_reader","ticket","external",
             "late","stale","wait_words","timeouts","cancelled","ticks")}
    timing["samples"]=struct.unpack_from("<3I",meta,labels["samples"]-PAGE)
    m.command("cont")
    timing["reply"]=struct.unpack_from("<i",page(13),88)[0]
    timing["receiver"]=struct.unpack_from("<Q",page(20),16)[0]
    require(300000<=min(timing["samples"])<=max(timing["samples"])<=500000
            and timing["period"]==sorted(timing["samples"])[1],"mediana HPET")
    require(timing["ticks"]==timing["slices"]+timing["rescues"],"doble tick")
    overdue=int(name in ("cancel_equal","cancel_after"))
    require(timing["late"]==overdue and timing["reply"]==-5*overdue and
            timing["external"]==timing["receiver"]+bool(replaced)==len(frames)+int(name in ("queued","paused"))-overdue and
            timing["stale"]==1+2*(len(frames)+int(name in ("queued","paused"))),"cancelacion obsoleta o duplicada")
    require(struct.unpack_from("<Q",page(20),24)[0]==1,"sin timeout del receptor")
    if name in ("preempt","lost_slice"):
        require(min(timing["preempt_driver"],timing["preempt_reader"])>0,"falta relevo bidireccional")
    require((timing["slices"]==0)==(name=="lost_slice") and timing["ticks"]>0,"fuente de turno")
    if name=="space_tick":
        require(timing["preempt_reader"]>0,"falta desalojo por plazo TX")
    if replaced:
        ipc["replaced"]=replaced
    return dict(hardware=hardware,ipc=ipc,timing=timing,debug=debug(),frames=frames,seed=seed,retired_dma=retired_dma,
                before=initial,after=final,reader_words=len(words),reader_digest=sha256(struct.pack(f"<{len(words)}Q",*words)),
                controller_recoveries=status,idle=idle,load=load,**stats)


def verify_rejection(trace):
    require("amdvi_iotlb_reset" in trace,"sin traza AMD-Vi")
    require(not re.search(r"amdvi_(?:devtab_inval|pages_inval|translation_result|page_fault|mmio_write)",trace),
            "actividad de dominio tras rechazo")


def verify_no_ivrs(trace,result):
    # En este control el banco retira deliberadamente el dispositivo AMD-Vi.
    # El inventario QMP y el rechazo del invitado son obligatorios; una traza
    # vacia sin ambos recibos NO es prueba. El resto de controles conserva reset.
    require(result.get("debug")=="KA!" and result.get("authorized") is False
            and result.get("iommu_present") is False and result.get("usb_present") is True
            and not trace.strip() and "completion" not in result, "no_ivrs sin rechazo demostrado")

def verify_trace(case,name,result):
    trace=(case/"trace").read_text("ascii")
    if name in REJECT or name=="no_msi":
        if name=="no_ivrs":
            verify_no_ivrs(trace,result)
        else:
            verify_rejection(trace)
        result.update(invalidations=0,rejected_dma=[])
        return
    bdf=result["hardware"]["bdf"]
    extra=3 if "group" in result["hardware"] else 0
    base=int(result["completion"]["address"],16)-PAGE-504
    config=re.findall(r"amdvi_mmio_write AMDVI_MMIO_DEVICE_TABLE write addr 0x0, size 8, val (0x[0-9a-f]+)",trace)
    require(config==[hex(base+16*PAGE+extra)],"base o longitud DTE")
    require(re.findall(r"amdvi_devtab_inval .*?devid: (\S+)",trace)==[bdf],"RID de invalidacion")
    faults=re.findall(r"amdvi_page_fault .*?address (0x[0-9a-f]+)",trace)
    require(faults==(["0x2080","0x2084","0x2088","0x208c"] *({"combined":2,"recovery":1}.get(name,0))),"fallos DMA")
    invalid=re.findall(r"amdvi_pages_inval .*?domain (0x\w+)",trace)
    retired=name in FAILED or name.startswith("reader_") or name in ("driver_spin","bad_resume")
    count=3 if name in ("exhaust","active_twice","reader_twice") else 1 if retired else 2 if name in RESTART+EARLY+REBUILD else 0
    if name in BLOCKED:
        count=BLOCKED[name][0]//32-1
    require(invalid==["0x1"]*count,"retiro DMA")
    segments=trace.split("amdvi_pages_inval")
    targets=[]
    for index,part in enumerate(segments):
        addresses=set()
        if (name in RESTART+REBUILD and index==1) or (name in EARLY and index<2):
            require("amdvi_translation_result" not in part,"DMA durante cuarentena")
        for dev,io,phys in re.findall(r"amdvi_translation_result devid: (\S+) gpa (0x\w+) hpa (0x\w+)",part):
            require(dev==bdf,"traduccion para otra funcion")
            if io in faults:
                require(not int(phys,16),"traduccion indebida")
            else:
                require(0x1000<=int(io,16)<0x2000,"IOVA")
                addresses.add(int(phys,16))
        if addresses:
            require(len(addresses)==1,"mezcla de dominios")
            targets.extend(addresses)
    require(targets==result.get("frames",[]),f"marcos DMA {targets}")
    result["invalidations"]=len(invalid)
    verify_order(trace,name,result)
    result["rejected_dma"]=faults

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record",action="store_true")
    parser.add_argument("--bridge",action="store_true")
    args=parser.parse_args()
    bridge=args.bridge
    extra=3 if bridge else 0
    source_lines(ROOT)
    manifest=json.loads((ROOT/"kernel/manifest.json").read_bytes())
    pin=manifest["input_bridge" if bridge else "input_pair"]
    nasm=run("nasm","-v")
    require(nasm.startswith("NASM version 3.02 "),"NASM")
    require(sha256((ROOT/"build/limine/limine-binary/BOOTX64.EFI").read_bytes())
            ==manifest["bootloader"]["efi_sha256"],"cargador")
    folder=Path(tempfile.mkdtemp(prefix="pair-",dir=ROOT/"build/host"))
    print(folder,flush=True)
    for key in ("first","repeat"):
        build=folder/key
        build.mkdir()
        image,clients,labels=assemble(build,bridge)
        deps=dependencies(build)
        contract,sites=analyze(image,clients,labels,deps)
        require(contract==pin and sites==(ROOT/pin["sites"]).read_bytes(),"contrato sin autorizar")
    def aux(name):
        return (13+extra)*PAGE+labels[name]-(22+extra)*PAGE

    reset=aux("reset_only")
    command=image.index(bytes.fromhex("66b8020466ef"),reset)+2
    fresh=aux("rebuild_reader")
    receipt=aux("check_windows.receipt")
    scan=aux("find_usb.scan")
    mask=image.index(bytes.fromhex("b9840000c0b800470400"),PAGE,PAGE+labels["critical_end"])
    if bridge:
        scan_checks=(aux("find_usb.child")+2,aux("find_usb.port")+50,
                     aux("check_ivrs.record")+22,PAGE+labels["bridge_route"]+3,
                     image.index(bytes.fromhex("498d8603000100"))+3,PAGE+labels["bridge_selector"])
    else:
        scan_checks=(scan+24,scan+42,aux("find_usb.xhci")+2)
    checks=(PAGE+labels["_start.cpu"]+11,PAGE+labels["_start.cpu"]+28,
            aux("reset_only.pending")+3,aux("reset_only.pending")-6,aux("reset_only.cap")+28,
            PAGE+labels["domain_map"]+2,PAGE+labels["domain_map"]+23,(8+extra)*PAGE-1,
            mask+7,PAGE+labels["client_fault"],PAGE+labels["domain_fault.clear_usb"],
            *scan_checks,
            PAGE+labels["clear_channel"]+10,PAGE+labels["domain_fault.clear_usb"]+9,
            PAGE+labels["pair_gate.reject"]+1,aux("inventory.reject_madt")+1,
            receipt-16,receipt+5,PAGE+labels["submit_dma.poll"]-4,
            PAGE+labels["submit_dma.done"]+10,PAGE+labels["dma_reopen"]-9,
            PAGE+labels["dma_receipt"],6*PAGE+120,fresh+16,fresh+31,fresh+95,PAGE+labels["reader_entry"]+4,
            aux("reader_loss")+6,command,PAGE+labels["space_due"],PAGE+labels["credits"],
            PAGE+labels["clear_client"]+6,PAGE+labels["retire_driver"]+6,
            aux("resolve_space.compare")+7)
    for offset in (*checks,reset+95,68,PAGE+labels["memory_response"]-24,PAGE+labels["lapic_pa"],6*PAGE,PAGE+labels["pair_gate"],PAGE+labels["idt"]+14*16,
                   PAGE+labels["idt"]+49*16,(13+extra)*PAGE,aux("sample_resume")-2,
                   PAGE+labels["early_tss"]+36,PAGE+labels["reader_limit"]+6,3*PAGE,5*PAGE+20,(10+extra)*PAGE):
        changed=bytearray(image)
        changed[offset]^=4 if offset==command else 1
        try:
            bad,_=analyze(bytes(changed),clients,labels,deps)
        except ValueError:
            continue
        require(offset not in checks and bad["modules"]!=pin["modules"],"mutacion aceptada")
    report=dict(state="qemu",state_page_used=labels["state_end"]-PAGE,
                state_page_free=2*PAGE-labels["state_end"],resume_map_bytes=labels["resume_end"]-labels["driver_limit"],nasm=nasm,rustc=run("rustc","--version"),
                qemu=run(LLVM.parent.parent/"qemu/qemu-system-x86_64.exe","--version").splitlines()[0],
                machine="q35 TCG qemu64 128 MiB, INTx AMD-Vi xAPIC HPET MSI, variantes en input_inventory.py",
                kernel_bytes=pin["bytes"],data_bytes=pin["data_bytes"],critical_bytes=pin["critical_bytes"],reserved_bytes=(23+extra)*PAGE,
                elf_bytes=len(image),clients=pin["clients"],cpu_w=None,cpu_c=None,repeat=True,cases={})
    probes=variants(image,labels)
    cases={"persistent":image,"no_msi":image,**dict.fromkeys(BRIDGE_TOPOLOGIES if bridge else TOPOLOGIES,image),
           "relocated_restart":probes["restart"],"moved_fault":probes["active_fault"],**probes}
    for name,blob in cases.items():
        case=folder/name
        result=boot(case,blob,lambda m,c,p: inspect(m,c,p,name,labels),bridge)
        result["image_sha256"]=sha256(blob)
        verify_trace(case,name,result)
        report["cases"][name]=result
        print("GREEN",name,result.get("reader_words"),result["debug"],flush=True)
    baseline=report["cases"]["persistent"]["hardware"]
    moved=report["cases"]["relocated"]["hardware"]
    keys=("amd","irq") if bridge else ("bar","rid","irq","amd")
    require(all(baseline[k]!=moved[k] for k in keys) and
            (not bridge or baseline["group"]["port"]!=moved["group"]["port"]),"topologia sin cambio")
    require(report["cases"]["moved_fault"]["hardware"]==moved,"reinicio sin reubicar")
    require(len(set(STRESS.values()))==len(STRESS) and
            all(report["cases"][k]["load"]["cycles"]==1024 for k in STRESS),"resistencia incompleta")
    out=ROOT/"Reports" if args.record else folder
    (out/("input-bridge.json" if bridge else "input.json")).write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")


if __name__=="__main__":
    main()
