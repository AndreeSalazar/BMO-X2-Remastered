"""Contrato del ELF integrado de entrada Q35. Los controles nunca se instalan."""
import json
import os
import struct
from pathlib import Path

import capstone as cs
from tools.core import core_lock
from tools.platform.platform_contract import ROOT, run, LLVM, H, PAGE, sha256, require

MODULES = [
    ("_start","entry/q35.inc","Entrega, pila, marca y requisitos CPUID","no_syscall"),
    ("install_paging_root","memory/paging_root.inc","Separar CPL y guardas","reader_kernel"),
    ("install_early_tables","cpu/early_tables.inc","Instalar GDT, IDT y TSS","reader_dma"),
    ("wake_fault","entry/q35.inc","Validar estado FX","reader_spin"),
    ("domain_map","memory/domain.inc","Confirmar cada lote AMD-Vi y retirar PCI","stale_dma"),
    ("device_setup","time/device_irq.inc","Preparar PIC y puerta","silent"),
    ("pair_gate","input/gate.inc","Resolver tokens y buzon","persistent"),
    ("to_reader","input/transfer.inc","Separar PT, FX y esperas","reader_mmio"),
    ("clear_client","input/lifetime.inc","Retirar y reiniciar una vez","restart"),
    ("schedule","input/schedule.inc","Conservar y alternar marcos CPL3","driver_spin"),
    ("clock_open","input/clock.inc","Calibrar xAPIC con HPET y armar rescate","no_msi"),
    ("sleep_input","input/irq.inc","Dormir, rescatar y limitar CPU","reader_spin"),
    ("inventory","input/acpi.inc","Admitir RSDP XSDT MADT HPET e IVRS","bad_sum"),
    ("find_usb","input/pci.inc","Descubrir una funcion xHCI y su ruta INTx","duplicate_usb"),
    ("check_ivrs","input/pci.inc","Exigir cobertura y cotejar IOMMU con PCI","bad_rid"),
    ("check_windows","input/pci.inc","Separar MMIO de RAM y publicar DTE por RID","alias_mmio"),
    ("reset_only","input/reset.inc","Impedir reset con PCIe pendiente y acotar Rust sin DMA","dma_pending"),
    ("enqueue","input/queue.inc","Acotar credito y resolver WAIT de espacio","quota"),
    ("reader_loss","input/rebuild.inc","Renovar el lector sin heredar estado","reader_twice"),
]


def resume_map(role,blob,end):
    # CALL y EXIT son secciones fijas. Descartar huecos y datos de solo lectura.
    require(16<end<=len(blob),"rango RX de usuario")
    bits=bytearray(((end+63)//64)*8)
    cpu=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    chunks=[(0,6),(16,end)]
    if role=="driver":
        chunks.append((8,10))
    for a,b in chunks:
        ops=list(cpu.disasm(blob[a:b],a))
        require(sum(op.size for op in ops)==b-a,"hueco en texto de cliente")
        for op in ops:
            bits[op.address//8] |= 1<<(op.address%8)
    return struct.pack("<I",end)+bits


def assemble(folder, bridge=False, unified=False, parked=False, workspaces=False, live=False, apps=False,
             apps_recovery=False, apps_doom_preview=False, live_surface=False, apps_surface_ipc=False,
             apps_surface_rows=False, live_doom_input=False, live_text=False, live_cabina=False, cabina_theme="neon", cabina_hardware=False, cabina_tabs=False,
             cabina_audio=None, cabina_delegate=None, text_atlas=None, night=False, graphite_atlas=None, desktop_session=None, session_cursor=None, terminal_atlas=None, probe11=False, probe12=False, probe13=False, probe15=False, probe16=False, grafito_shell_atlas=None, grafito_windows_atlas=None, grafito_render_service=False):
    if probe16:
        probe15 = True
    require(not (probe13 and probe15),"perfiles de laboratorio incompatibles")
    if probe13 or probe15:
        probe12 = True
    if probe12:
        probe11 = True
    if probe11:
        require(not any((bridge,unified,parked,apps,live,workspaces)),"11 solo Q35 directo")
    require(cabina_tabs or (cabina_audio is None and cabina_delegate is None),
            "recibo importado requiere pestanas de Cabina")
    require(cabina_audio is None or cabina_delegate is None,"un solo recibo por panel")
    require(not cabina_tabs or cabina_hardware,"pestanas requieren el perfil Hardware")
    require(not cabina_hardware or live_cabina,"hardware exclusivo de Cabina")
    require(cabina_theme in ("neon","grafito","menta") and
            (cabina_theme=="neon" or live_cabina),"paleta exclusiva de Cabina")
    require(not (live_surface or live_doom_input or live_text or live_cabina) or live,"fixture requiere escritorio directo")
    require(sum((live_surface,live_doom_input,live_text,live_cabina))<=1,"fixtures live incompatibles")
    require(not (apps_recovery or apps_doom_preview) or apps,"fixture requiere el perfil apps")
    require(not (apps_surface_ipc or apps_surface_rows) or apps,"fixture requiere apps")
    require(sum((apps_recovery,apps_doom_preview,apps_surface_ipc,apps_surface_rows))<=1,
            "fixtures incompatibles")
    require(text_atlas is None or (apps and not any((apps_recovery,apps_doom_preview,apps_surface_ipc,apps_surface_rows))),
            "atlas solo en banco de Texto con el perfil de aplicaciones")
    require(not night or (apps and text_atlas is None and not any((apps_recovery,apps_doom_preview,apps_surface_ipc,apps_surface_rows))),
            "Noche solo en el escritorio de aplicaciones")
    require(graphite_atlas is None or night,"Grafito requiere el perfil visual de apps")
    require(not desktop_session or (apps and not any((text_atlas,night,apps_recovery,apps_doom_preview,apps_surface_ipc,apps_surface_rows))),
            "sesion integrada solo en el escritorio de apps")
    require(session_cursor is None or desktop_session is not None,"puntero de la sesion integrada")
    require(terminal_atlas is None or (apps and not any((text_atlas,night,desktop_session,apps_recovery,apps_doom_preview,apps_surface_ipc,apps_surface_rows))),
            "terminal solo en banco apps aislado")
    require(grafito_shell_atlas is None or (apps and not any((text_atlas,night,desktop_session,terminal_atlas,apps_recovery,apps_doom_preview,apps_surface_ipc,apps_surface_rows))),
            "Grafito shell solo en banco apps aislado")
    require(not grafito_render_service or grafito_shell_atlas is not None, "raster service requires Grafito atlas")
    require(grafito_windows_atlas is None or (apps and not any((grafito_shell_atlas,text_atlas,night,desktop_session,terminal_atlas,apps_recovery,apps_doom_preview,apps_surface_ipc,apps_surface_rows))),
            "Grafito ventanas solo en banco apps aislado")
    ld=LLVM/"ld.lld.exe"
    clients={}
    limits=[]
    for role,base in (("driver",0x403000),("reader",0x400000)):
        raw=folder/(role+".bin")
        flags=["--cfg","unified"] if unified and role=="reader" else []
        if workspaces and role=="reader":
            require(unified and bridge and not parked,"perfil de escritorios")
            flags += ["--cfg","workspaces"]
        source = f"ring3/input/{role}.rs"
        extra=[]
        env=None
        if live and role=="reader":
            require(not (bridge or unified or parked or workspaces),"perfil de escritorio directo")
            source = "ring3/desktop/qemu/live_surface.rs" if live_surface else "ring3/desktop/qemu/live.rs"
            if live_cabina:
                source = 'ring3/desktop/apps/cabina/live_cabina_hw.rs' if cabina_hardware else 'ring3/desktop/apps/cabina/live_cabina.rs'
                if cabina_tabs:
                    flags += ["--cfg","cabina_tabs"]
                    if cabina_audio is not None:
                        flags += ["--cfg","cabina_audio"]
                        env = dict(os.environ,BMO_CABINA_DOOM=cabina_audio[0],
                                   BMO_CABINA_MIXER=cabina_audio[1])
                    if cabina_delegate is not None:
                        flags += ["--cfg","cabina_delegate"]
                        env = dict(os.environ,BMO_CABINA_READY=cabina_delegate[0],
                                   BMO_CABINA_PROGRESS=cabina_delegate[1],
                                   BMO_CABINA_DONE=cabina_delegate[2])
                if cabina_theme!="neon":
                    flags += ["--cfg","cabina_"+cabina_theme]
            if live_text:
                source = "ring3/desktop/qemu/live_text.rs"
                flags += ["-Cjump-tables=no"]
            if live_doom_input:
                from tools.doom.native_c import compile_guest
                source = "ring3/desktop/doom/live_doom_input.rs"
                extra.append(compile_guest(folder,"tools/doom/doom_input.c","-fno-jump-tables"))
            limits.append("-DINPUT_DESK=1")
        if apps and role=="reader":
            require(not (bridge or unified or parked or workspaces or live),"perfil de aplicaciones")
            flags += ["--cfg","apps"]
            if apps_recovery:
                flags += ["--cfg","app_recovery_demo"]
            if apps_doom_preview:
                flags += ["--cfg","app_doom_preview"]
            source = "ring3/desktop/qemu/live_surface_ipc.rs" if (apps_surface_ipc or apps_surface_rows) else "ring3/desktop/qemu/live.rs"
            if apps_surface_rows:
                flags += ["--cfg","app_surface_rows"]
            if text_atlas is not None:
                source = "ring3/desktop/qemu/live_text.rs"
                flags += ["--cfg","text_fonts","-Cjump-tables=no"]
                env = dict(os.environ,BMO_TEXT_ATLAS=os.path.relpath(text_atlas,(ROOT/source).parent).replace("\\","/"))
            if night:
                from tools.desktop.window_style import overlay
                source=overlay(folder,graphite=graphite_atlas is not None)
                if graphite_atlas is not None:
                    env=dict(os.environ,BMO_GRAPHITE_FONT=os.path.relpath(graphite_atlas,ROOT/"ring3/desktop/style").replace("\\","/"))
            if desktop_session:
                source="ring3/desktop/qemu/workspace_session.rs"
                flags += ["-Cjump-tables=no"]
                env=dict(os.environ,BMO_WORKSPACE_FONT=os.path.relpath(desktop_session,ROOT/"ring3/desktop/qemu").replace("\\","/"))
                if session_cursor is not None:
                    flags += ["--cfg","workspace_breeze"]
                    env["BMO_WORKSPACE_CURSOR"]=os.path.relpath(session_cursor,ROOT/"ring3/desktop/qemu").replace("\\","/")
            if terminal_atlas is not None:
                source="ring3/desktop/apps/terminal/live_terminal.rs"
                flags += ["-Cjump-tables=no"]
                env=dict(os.environ,BMO_TERMINAL_FONT=os.path.relpath(terminal_atlas,(ROOT/source).parent).replace("\\","/"))
            if grafito_shell_atlas is not None:
                source="ring3/desktop/grafito/live_render_service.rs" if grafito_render_service else "ring3/desktop/grafito/live.rs"
                flags += ["-Cjump-tables=no"]
                env=dict(os.environ,BMO_GRAFITO_FONT=os.path.relpath(grafito_shell_atlas,ROOT/"ring3/desktop/grafito").replace("\\","/"))
            if grafito_windows_atlas is not None:
                source="ring3/desktop/grafito/live_windows.rs"
                flags += ["-Cjump-tables=no"]
                env=dict(os.environ,BMO_GRAFITO_FONT=os.path.relpath(grafito_windows_atlas,(ROOT/source).parent).replace("\\","/"))
            limits.append("-DINPUT_APPS=1")
        run("rustc",*flags,"--out-dir",folder,"--crate-type=lib","--edition=2024","--target","x86_64-unknown-none","-Dwarnings",
            "-Copt-level=z","-Cpanic=abort","-Crelocation-model=static",
            f"--emit=dep-info={folder/(role+'.d')},obj={folder/(role+'.o')}",source,env=env)
        layout=folder/(role+".map")
        run(ld,"-m","elf_x86_64","-Map="+str(layout),f"--defsym=base={base}","-T","ring3/input/client.ld","--oformat=binary",
            "--gc-sections",folder/(role+".o"),*extra,"-o",raw)
        clients[role]=raw.read_bytes()
        rows=[line.split() for line in layout.read_text().splitlines()]
        text=[r for r in rows if len(r)==5 and r[4]==".text"]
        require(len(text)==1 and int(text[0][0],16)==base+16,"texto del cliente")
        end=16+int(text[0][2],16)
        limits.append(f"-D{role.upper()}_BYTES={end}")
        (folder/(role+".bits")).write_bytes(resume_map(role,clients[role],end))
    obj=folder/"kernel.o"
    if probe11:
        limits.extend(("-DINPUT_PARKED=1","-DINPUT_PROBE11=1"))
    if probe13:
        limits.append("-DINPUT_PROBE13=1")
    if probe12:
        limits.append("-DINPUT_PROBE12=1")
    if probe16:
        limits.append("-DINPUT_PROBE16=1")
    if probe15:
        limits.append("-DINPUT_PROBE15=1")
    if parked:
        require(unified,'se requiere unified')
        limits.append('-DINPUT_PARKED=1')
    if unified:
        require(bridge,"servicios requieren puente")
        limits.append("-DINPUT_UNIFIED=1")
    if bridge:
        limits.append("-DINPUT_BRIDGE=1")
    run("nasm",*limits,"-Wall","-w-reloc-rel-dword","-w-reloc-abs-dword","-Werror","-f","elf64","-I","kernel/",
        "-I",folder.as_posix()+"/","-MD",folder/"asm.d","-MT","kernel.o","-o",obj,"kernel/input/boot.asm")
    args=["-T","kernel/input/boot.ld","-z","max-page-size=4096","--build-id=none",obj]
    run(ld,*args,"-o",folder/"symbols.elf")
    run(ld,*args,"--strip-all","-o",folder/"entry.elf")
    labels={}
    for line in run(LLVM/"llvm-nm.exe","-n",folder/"symbols.elf").splitlines():
        addr,kind,name=line.split()
        labels[name]=int(addr,16)-H
    entries=[row for row in (folder/"driver.map").read_text().splitlines() if row.endswith(" driver::retire")]
    require(len(entries)==1,"entrada de retirada")
    labels["rust_retire"]=int(entries[0].split()[0],16)-0x403000
    if apps:
        worker, = [row.split() for row in (folder/"reader.map").read_text().splitlines()
                   if row.endswith(" app_worker")]
        labels["app_worker"] = int(worker[0],16)-0x400000
    image = (folder/"entry.elf").read_bytes()
    # Seleccion por el perfil solicitado al ensamblar, no por etiquetas NASM.
    # Escritorios y aplicaciones tienen otros clientes y contratos propios.
    if not (live or apps or workspaces):
        if probe11:
            profile = "usb16" if probe16 else "usb15" if probe15 else "usb13" if probe13 else "usb12" if probe12 else "usb11"
        elif unified:
            profile = "parked" if parked else "unified"
        else:
            profile = "input_bridge" if bridge else "input_pair"
        core_lock.check_image(profile, image)
    return image,clients,labels


def dependencies(folder):
    raw = (folder/"asm.d").read_text().replace("\\\n"," ").replace("\\ ","|")
    names = [n.replace("|"," ") for n in raw.split()[2:]]
    order = ("driver.bits","reader.bits","driver.bin","reader.bin")
    if "kernel/apps/gate.inc" in names:
        order = ("driver.bits","driver.bin","reader.bin","reader.bits")
    require(names[-len(order):]==[(folder/n).as_posix() for n in order], "incbin externo")
    files = set(names[:-len(order)]) | {"kernel/input/boot.ld","ring3/input/client.ld"}
    if "kernel/cpu/amd/ryzen_5_5600x/topology/parked.inc" in files:
        files.add("kernel/boot/ryzen_5_5600x.conf" if "kernel/input/bridge.inc" in files
                  else "kernel/boot/limine.conf")
    for role in ("driver","reader"):
        line = (folder/(role+".d")).read_text().splitlines()[0].rsplit(": ",1)[1]
        files.update((ROOT/path).resolve().relative_to(ROOT).as_posix() for path in line.split())
    require(all((ROOT/p).resolve().is_relative_to(ROOT) for p in files),"dependencia externa")
    return {p:sha256((ROOT/p).read_bytes()) for p in sorted(files)}


def variants(image,labels):
    bridge = "bridge_selector" in labels
    extra = 35 if "ryzen_dte" in labels else 3 if bridge else 0
    unified = "service_gate" in labels
    def patch(pos,before,after):
        require(len(before)==len(after) and image[pos:pos+len(before)]==before,"mutacion inesperada")
        return image[:pos]+after+image[pos+len(before):]

    def one(data):
        code=image[PAGE:PAGE+labels["critical_end"]]
        require(code.count(data)==1,"control ambiguo")
        return PAGE+code.index(data)+len(data)-4

    entry = (10+extra)*PAGE+16
    trap = lambda address: patch(entry,image[entry:entry+8],b"\x48\x8b\x04\x25"+struct.pack("<I",address))
    mode = one(bytes.fromhex("c704252020400002000000"))
    cpu=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    cpu.detail=True
    hits=[i.address+i.imm_offset for i in cpu.disasm(image[PAGE:PAGE+labels["install_paging_root"]],PAGE)
          if i.mnemonic=="mov" and i.imm_size==4 and i.operands[-1].imm==0x10003]
    require(len(hits)==1,"token de arranque ambiguo")
    token=hits[0]
    # En la variante de agotamiento el driver consulta su generacion en lugar
    # del indicador de retirada. Se detiene tras tres eventos en las dos altas.
    driver=image[3*PAGE:4*PAGE]
    cpu.skipdata=True
    reads=[i for i in cpu.disasm(driver,3*PAGE)
           if i.mnemonic=="mov" and i.op_str=="eax, dword ptr [0x402044]"]
    require(len(reads)==1 and reads[0].disp_size==4,"control de agotamiento ambiguo")
    pos=reads[0].address+reads[0].disp_offset
    exhaust=patch(pos,struct.pack("<I",0x402044),struct.pack("<I",0x402008))
    mixed=bytearray(patch(mode,b"\2",b"\3"))
    mixed[PAGE+labels["silent"]]=1
    mixed[4*PAGE+68]=1
    # Sustituir solo la lectura de tiempo en CANCEL. La comparacion y
    # todas las decisiones de la puerta permanecen intactas.
    at=labels["pair_gate.cancel_compare"]-8
    read=bytes.fromhex("488b0425f0000180")
    boundary=bytes.fromhex("488b05")+struct.pack("<i",labels["due"]-at-7)+b"\x90"
    after=bytes.fromhex("48c7c0ffffffff90")
    pressure=bytearray(image)
    for frame in (4,11+extra):
        require(pressure[frame*PAGE+80]==0,"testigo de carga sucio")
        pressure[frame*PAGE+80]=1
    rescue=bytearray(pressure)
    rescue[PAGE+labels["lost"]]=1
    bad=bytearray(patch(3*PAGE+16,image[3*PAGE+16:3*PAGE+18],bytes.fromhex("ebfe")))
    bad[PAGE+labels["driver_limit"]+6] &= 0xfe
    def aux(label):
        return labels[label]-9*PAGE

    # Controles de corrupcion locales, nunca escrituras sobre el firmware.
    inventory=image[aux("find_usb"):aux("check_ivrs")]
    # En puente alterar solo la cota superior del rango esperado.
    rid=bytes.fromhex("0300010004ff0100" if bridge else "0fb6c74189c4")
    if bridge:
        inventory=image[aux("find_usb"):aux("check_windows")]
    require(inventory.count(rid)==1,"origen del RID")
    rsdp=PAGE+labels["rsdp_response"]-24
    # Solo en los ELF adversos. Interrumpir retire antes de su primer
    # acceso al BAR, sin alterar la intervencion de Ring 0.
    pos=labels["rust_retire"]
    retire=(3 if pos<PAGE else 4)*PAGE+pos
    stop=bytes.fromhex("c704254060400000000000")
    require(image[retire:retire+12]==b"\x50"+stop,"retirada del driver")
    reset=bytes.fromhex("c704254060400002000000")
    probe=bytes.fromhex("bf44604000be01080000")
    require(driver.count(probe)==1,"testigo de reset")
    before=driver.rindex(stop,0,driver.index(probe))
    require(driver.count(reset,before,driver.index(probe))==1,"reset del driver")
    jump=bytes.fromhex("6a035e6a01594889df31d2")
    finish=driver.index(jump,driver.index(probe))
    def crash(instruction,control=b""):
        data=bytearray(image)
        data[4*PAGE+68]=1
        data[retire:retire+len(instruction)]=instruction
        data[3*PAGE+before:3*PAGE+before+len(control)]=control
        return bytes(data)
    spin=bytes.fromhex("ebfe")
    fault=bytes.fromhex("488b042500504000")
    ud=bytes.fromhex("0f0b")
    repeated=bytearray(exhaust)
    repeated[retire:retire+2]=ud
    # Interrumpir el emisor cuando el lector aun no inicio, cuando
    # la palabra esta pendiente y cuando el lector tiene un marco de IRQ.
    first=bytes.fromhex("6a01594889df4889ce31d2e8")
    tag=bytes.fromhex("41ba7856341241b9")+struct.pack("<I",450_000_000)
    tail=bytes.fromhex("483d78563412")
    require(all(driver.count(b)==1 for b in (first,tag,tail)),"sondas de entrega")
    virgin=3*PAGE+driver.index(first)
    work=3*PAGE+driver.index(tag)
    end=3*PAGE+driver.index(tail)
    require(virgin<work<end,"orden de trabajo")
    queued=bytearray(pressure)
    queued[work:work+2]=ud
    paused=bytearray(pressure)
    paused[work+8:work+12]=struct.pack("<I",60_000_000)
    paused[end:end+2]=ud
    # El mismo HPET que en CANCEL. Igualdad y lectura posterior.
    decision=aux("resolve_space.compare")-8
    due=bytes.fromhex("488b05")+struct.pack("<i",labels["space_due"]-labels["resolve_space.compare"]+1)+b"\x90"
    slow=bytearray(image)
    slow[(11+extra)*PAGE+80]=2
    stamp=aux("wait_space.busy")
    limit=image.index(struct.pack("<I",5_000_000),stamp,aux("resolve_space"))
    slow[limit:limit+4]=struct.pack("<I",1_250_000)
    # En la segunda baja el control debe cerrar aun con la pila limpia.
    reader=image[(10+extra)*PAGE:(11+extra)*PAGE]
    guard=bytes.fromhex("0fb604255820400083f802")
    require(reader.count(guard)==1,"testigo del lector")
    pos=reader.index(guard)
    again=(10+extra)*PAGE+reader.index(bytes.fromhex("83f801"),pos,pos+24)+2
    # Sustituir solo el dato del recibo. La cabeza de comandos si avanza.
    def stale(blob, tail):
        offset=6*PAGE+tail-8
        require(struct.unpack_from("<Q",blob,offset)==(tail,),"recibo inesperado")
        return blob[:offset]+struct.pack("<Q",tail-32)+blob[offset+8:]
    # El control sin Store deja el recibo en cero aunque la cola avance.
    store=aux("check_windows.receipt")-16
    # Simular respuestas de PCI solo en imagenes adversas. Conservar
    # el selector, las comparaciones y toda la retirada del controlador.
    def pci_reply(offset, value):
        pos = aux("reset_only.pending")+offset
        target = labels["reset_only.pending"]+offset
        require(image[pos:pos+5]==b"\xe8"+struct.pack("<i",labels["pci_read"]-target-5),
                "lectura PCI inesperada")
        data = crash(ud)
        return data[:pos]+b"\xb8"+struct.pack("<I",value)+data[pos+5:]
    controls = dict(dma_pending=pci_reply(-5,1<<21), lost_cap=pci_reply(-18,0xff))
    if bridge:
        # Solo en la sonda, sustituir la lectura de la ventana por una
        # apertura que termina antes del BAR. Mantener las ramas reales.
        read_window = labels["bridge_route"]+4
        load = bytes.fromhex("8b15")+struct.pack("<i",labels["bridge_window"]-read_window-6)
        controls["bad_window"] = patch(aux("bridge_route")+4 if unified else PAGE+read_window,load,bytes.fromhex("ba0000000090"))
    if unified:
        from tools.services.unified_contract import FAULTS
        for i,case in enumerate(FAULTS,1):
            controls[case]=patch((11+extra)*PAGE+96,b"\0",bytes([i]))
    return dict(**controls,no_receipt=patch(store,b"\xf9",b"\xf8"),stale_dma=stale(crash(ud),64),
                stale_reopen=stale(crash(ud),96),stale_final=stale(bytes(repeated),128),
                reader_twice=patch(again,b"\1",b"\0"),
                renew_reader=patch((11+extra)*PAGE+88,b"\0",b"\1"),
                renew_stall=patch((11+extra)*PAGE+88,b"\0",b"\2"),
                virgin=patch(virgin,first[:2],ud),queued=bytes(queued),paused=bytes(paused),
                quota=patch(4*PAGE+84,b"\0",b"\1"),space_tick=bytes(slow),
                space_equal=patch(decision,read,due),space_after=patch(decision,read,after),
                active_twice=bytes(repeated),active_spin=crash(spin),active_fault=crash(bytes.fromhex("fa")),
                active_page=crash(bytes.fromhex("488b042500004000")),
                reset_dma=crash(ud,fault),reset_spin=crash(ud,spin),
                reset_live=crash(ud,b"\xe9"+struct.pack("<i",finish-before-5)),
                no_rsdp=patch(rsdp,b"C",b"B"),
                bad_sum=patch(aux("table_sum"),bytes.fromhex("31c0"),bytes.fromhex("b001")),
                bad_span=patch(aux("inventory.scan"),bytes.fromhex("488b03"),bytes.fromhex("31c090")),
                bad_rid=patch(aux("find_usb")+inventory.index(rid),rid,bytes.fromhex("0300010004fe0100" if bridge else "41bc7f000000")),
                alias_mmio=patch(aux("check_windows.window"),bytes.fromhex("488b04ee"),bytes.fromhex("488b0690")),
                bad_resume=bytes(bad),preempt=bytes(pressure),lost_slice=bytes(rescue),
                cancel_equal=patch(PAGE+at,read,boundary),
                cancel_after=patch(PAGE+at,read,after),
                restart=patch(4*PAGE+68,b"\0",b"\1"), combined=bytes(mixed), exhaust=exhaust,
                silent=patch(PAGE+labels["silent"],b"\0",b"\1"),
                recovery=patch(mode,b"\2",b"\3"),
                missing=patch(token,b"\3",b"\0"),
                driver_spin=patch(3*PAGE+16,image[3*PAGE+16:3*PAGE+18],b"\xeb\xfe"),
                reader_spin=patch(entry,image[entry:entry+2],b"\xeb\xfe"),
                reader_gp=patch(entry,image[entry:entry+1],bytes([0xfa])),
                reader_kernel=trap(0x80000000),reader_dma=trap(0x405000),reader_mmio=trap(0x406000))


def check_completion(ops, labels, touches):
    """Verificar origen, destino y secuencia de los cuatro lotes en el ELF."""
    def index(key):
        return next((j for j,i in enumerate(ops) if i.address==labels[key]), -1)

    def relative(i, addr):
        return (i.operands[0].type==cs.CS_OP_MEM and i.operands[0].mem.base==cs.x86.X86_REG_RIP
                and i.address+i.size+i.disp==addr and i.operands[0].size==8)

    def jumps(i, mnemonic, key):
        return i.mnemonic==mnemonic and i.operands[0].imm==labels[key]

    def tail(i, value):
        return i.mnemonic=="mov" and i.op_str==f"eax, {hex(value)}"

    start=index("check_windows.receipt")
    require(start>=3,"sin escritura de recibos")
    pa,ptr,count,store,step,repeat=ops[start-3:start+3]
    require(pa.mnemonic=="lea" and pa.op_str==f"eax, [r14 + {hex(labels['dma_receipt']+1)}]"
            and ptr.mnemonic=="lea" and ptr.operands[0].reg==cs.x86.X86_REG_RDI
            and ptr.operands[1].mem.base==cs.x86.X86_REG_RIP
            and ptr.address+ptr.size+ptr.disp==labels["commands"]+16
            and count.mnemonic=="mov" and count.op_str=="ecx, 4"
            and store.mnemonic=="mov" and store.op_str=="dword ptr [rdi], eax"
            and step.mnemonic=="add" and step.op_str=="rdi, 0x20"
            and jumps(repeat,"loop","check_windows.receipt"),"destinos de Completion Wait")
    submit=index("submit_dma")
    flush=index("domain_fault.flush")
    reopen=index("dma_reopen")
    if "finish16" in labels:
        closed = (reopen==index("restart") and jumps(ops[reopen],"jmp","domain_stop")
                  and ops[reopen+1].address==labels["terminal"])
    else:
        closed = tail(ops[reopen-2],96) and jumps(ops[reopen-1],"jmp","submit_dma")
    require(min(submit,flush,reopen)>4 and tail(ops[submit-1],32)
            and tail(ops[flush-4],64) and touches(ops[flush-3],"generation")
            and ops[flush-3].mnemonic=="cmp" and ops[flush-3].operands[1].imm==1
            and jumps(ops[flush-2],"je","domain_fault.flush") and tail(ops[flush-1],128)
            and closed
            and jumps(ops[flush],"jmp","submit_dma"),"secuencia de lotes AMD-Vi")
    send,bound,poll,ok,pause,again=ops[submit:submit+6]
    require(send.mnemonic=="mov" and relative(send,13*PAGE+8) and send.operands[1].reg==cs.x86.X86_REG_RAX
            and bound.mnemonic=="mov" and bound.op_str=="ecx, 0x1000"
            and poll.address==labels["submit_dma.poll"] and poll.mnemonic=="cmp"
            and relative(poll,labels["dma_receipt"]) and poll.operands[1].reg==cs.x86.X86_REG_RAX
            and jumps(ok,"je","submit_dma.done") and pause.mnemonic=="pause"
            and jumps(again,"loop","submit_dma.poll") and again.address+again.size==labels["submit_dma.failed"],
            "espera de recibo no acotada")
    done=index("submit_dma.done")
    fail=ops[submit+6:done]
    require(len(fail)==12 and fail[5].op_str=="ax, 0x400" and fail[6].mnemonic=="out"
            and fail[7].mnemonic=="mov" and relative(fail[7],14*PAGE+8) and fail[7].operands[1].imm==0
            and fail[8].mnemonic=="mov" and touches(fail[8],"closed") and fail[8].operands[1].imm==5
            and jumps(fail[-1],"jmp","domain_fault.retired"),"cierre por recibo perdido")
    head,bad,second,grant,first,retire=ops[done:done+6]
    require(head.mnemonic=="cmp" and relative(head,13*PAGE) and head.operands[1].reg==cs.x86.X86_REG_RAX
            and jumps(bad,"jne","submit_dma.failed") and second.mnemonic==first.mnemonic=="cmp"
            and second.op_str=="al, 0x60" and jumps(grant,"je","dma_reopen")
            and first.op_str=="al, 0x20" and jumps(retire,"jne","domain_fault.retired"),
            "cabeza de cola o reentrada incorrecta")


def check_inventory_and_cleanup(ops, labels):
    """Comprobar en el ELF las decisiones de PCI y los dos borrados compactos."""
    by_address = {i.address: i for i in ops}

    def sequence(start, expected, end=None):
        # Las ramas se contrastan por destino enlazado, no por longitud.
        pos = labels[start] if isinstance(start, str) else start
        for spec in expected:
            op = by_address.get(pos)
            require(op is not None, f"falta instruccion en {pos}")
            if isinstance(spec, tuple) and len(spec) == 3:
                mnemonic, operands, target = spec
                mem = [a for a in op.operands if a.type == cs.CS_OP_MEM]
                displacement = f"[rip {'-' if op.disp < 0 else '+'} {hex(abs(op.disp))}]"
                ok = (op.mnemonic == mnemonic and len(mem) == 1 and mem[0].mem.base == cs.x86.X86_REG_RIP
                      and pos + op.size + op.disp == target and op.op_str == operands.format(displacement))
            elif isinstance(spec, tuple):
                mnemonic, target = spec
                ok = (op.mnemonic == mnemonic and op.operands[0].type == cs.CS_OP_IMM
                      and op.operands[0].imm == labels[target])
            elif isinstance(spec, bytes):
                ok = op.bytes == spec
            else:
                ok = (op.mnemonic + " " + op.op_str).strip() == spec
            require(ok, f"contrato de {start} en {pos} {op.mnemonic} {op.op_str} / {spec}")
            pos += op.size
        if end:
            require(pos == labels[end], f"salida de {start}")
        return pos

    if "video_map" in labels:
        from tools.desktop.live_contract import check_video
        check_video(ops,labels,sequence)
    read = ("call", "pci_read")
    fail = ("jne", "find_usb.bad")
    parked = "inventory.parked" in labels
    first = ["mov eax, 1","cpuid"]
    if parked:
        first = ["xor eax, eax","inc eax","cpuid","cmp eax, 0xa20f12",("jne","_start.no_framebuffer")]
        bad = ("jne","inventory.reject_map")
        sequence("inventory.vendor",["xor eax, eax","cpuid","cmp ebx, 0x68747541",bad,
                 "cmp edx, 0x69746e65",bad,"cmp ecx, 0x444d4163",bad])
        bad = ("jne","inventory.reject_madt")
        sequence("inventory.clear_lapic",["xor r8d, r8d","cmp dword ptr [rsi + 0x28], 1",bad])
        sequence("inventory.cpu",["cmp ecx, 8",bad,"cmp dword ptr [rsi + 4], 1",
                 ("jb","inventory.advance"),bad,"movzx eax, byte ptr [rsi + 3]","cmp al, 0xc",
                 ("jae","inventory.reject_madt"),"bts r8d, eax",("jb","inventory.reject_madt"),
                 ("jmp","inventory.advance")],"inventory.io")
        sequence("inventory.parked",["cmp r8d, 0xfff",bad,("jmp","find_usb")],"acpi_span")
    sequence("_start.cpu", first+[
        "not edx", "test edx, 0x7810261", ("jne", "_start.no_framebuffer"),
        "mov eax, 0x80000001", "cpuid", "not edx", "test edx, 0x20100800", ("jne", "_start.no_framebuffer"),
        ("mov", "qword ptr {}, 0x10003", labels["domain_handle"]), ("jmp", "install_paging_root")],
        "_start.no_framebuffer")
    sequence("_start.no_framebuffer", [("jmp","domain_stop")], "install_paging_root")
    require(not any(i.mnemonic in ("rdmsr","wrmsr") and i.address<labels["install_paging_root"]
                    for i in ops), "MSR antes de CPUID")
    reject = ("jne", "reset_only.blocked")
    lab = "branch15" in labels
    if not lab:
        sequence("reset_only", [("cmp","qword ptr {}, 0",14*PAGE+8), ("jne","domain_stop"),
            ("mov","byte ptr {}, 3",labels["closed"])], "reset_only.cap")
    def siblings(base,key,fail):
        return [f"mov ecx, {base}","add ecx, 0x100","mov eax, ecx",read,"cmp eax, -1",fail,
                "mov eax, ecx","and ah, 7","cmp ah, 7",("jne",key+".sibling")]
    recheck = []
    if "find_usb.sibling" in labels:
        require(parked and "bridge_selector" not in labels,"perfil 11")
        recheck = ["mov eax, edi",read,"cmp eax, 0xd1b36",reject,
                   "lea eax, [rdi + 4]",read,"cmp ax, 0x400",reject,
                   "lea eax, [rdi + 0xc]",read,"test eax, 0xff0000",reject]
        recheck += siblings("edi","reset_only",reject)
    if lab:
        from tools.input.branch15_contract import check_branch
        check_branch(labels, sequence)
    else:
        sequence("reset_only.cap", [("mov","edi, dword ptr {}",labels["pci_device"]),*recheck,
            "lea eax, [rdi + 0x34]", read, "cmp al, 0xa0", reject,
            "mov eax, edi", "mov al, 0xa0", read, "cmp al, 0x10", reject,
            "mov eax, edi", "mov al, 0xa8", read], "reset_only.pending")
        sequence("reset_only.pending", ["bt eax, 0x15", ("jae", "reset_only.ready")], "reset_only.blocked")
        sequence("reset_only.blocked", ["mov al, 0x54", "out 0xe9, al", ("jmp","domain_fault")],
                 "reset_only.ready")
        sequence("reset_only.ready", [("mov","qword ptr {}, 0x20007",labels["domain_handle"])])
    unified = "service_gate" in labels
    aux_frame = 57 if "ryzen_dte" in labels else 29 if unified else 25 if "bridge_selector" in labels else 22
    extent = (aux_frame+1)*PAGE
    if unified:
        from tools.services.unified_contract import check_mapping
        check_mapping(labels, ops, sequence)
    else:
        sequence("domain_map", [
            f"mov eax, {2**32-extent:#x}", "cmp r14, rax", ("ja", "domain_stop"),
            "mov rax, r12", "sub rax, r14", f"cmp rax, {extent:#x}", ("jb", "domain_stop"),
            f"lea rax, [r14 + {aux_frame*PAGE+1:#x}]",
            ("mov", "qword ptr {}, rax", labels["paging_pt"]+8*aux_frame),
            ("cmp", "qword ptr {}, 0x10003", labels["domain_handle"]),
            ("jne", "domain_stop"), ("jmp", "inventory")])
    virtual = (["mov eax, 1","cpuid","bt ecx, 0x1f",("jae","find_usb.bad"),
                "shr ebx, 0x18",fail] if recheck else [])
    sequence("find_usb", [*virtual,"mov ebx, 0x80000000"], "find_usb.scan")
    if "bridge_selector" in labels:
        from tools.input.bridge_contract import check_bridge
        check_bridge(ops, labels, sequence)
    else:
        sequence("find_usb.scan", [
            *(["cmp ebx, 0x80003000",("je","branch15")] if lab else []),
            "mov eax, ebx", read, "cmp ax, -1", ("je", "find_usb.next"), "mov edi, eax",
            "lea eax, [rbx + 0xc]", read, "test eax, 0x7f0000", fail,
            "lea eax, [rbx + 8]", read, "shr eax, 8", "cmp eax, 0xc0330", ("je", "find_usb.xhci"),
            "cmp edi, 0xd1b36", ("je", "find_usb.bad")], "find_usb.next")
        usb = labels["pci_device"]
        sequence("find_usb.next", ["add ebx, 0x100", "cmp ebx, 0x80010000", ("jb", "find_usb.scan"),
            ("mov", "ebx, dword ptr {}", usb), "test ebx, ebx", ("jne", "find_usb.route")], "find_usb.bad")
        sequence("find_usb.bad", ["mov al, 0x50", "out 0xe9, al", ("jmp", "domain_stop")], "find_usb.xhci")
        slot_check = []
        if recheck:
            slot_check = ["test bh, 7",fail,*siblings("ebx","find_usb",fail),
                          "lea eax, [rbx + 0xc]",read,"test eax, 0xff0000",fail]
        sequence("find_usb.xhci", ["cmp edi, 0xd1b36", fail, ("cmp", "dword ptr {}, 0", usb), fail,
            "cmp ebx, 0x80008000", ("jae", "find_usb.bad"), *slot_check, ("mov", "dword ptr {}, ebx", usb),
            ("jmp", "find_usb.next")], "find_usb.reject")
    sequence("find_usb.reject", [("jmp", "find_usb.bad")])
    sequence("check_ivrs.reject", [("jmp", "check_ivrs.bad")])

    for src, dst in (("pair_gate.reject", "domain_fault"), ("retire_driver.bad", "domain_fault"),
                     ("bad_client_frame", "domain_stop"), ("clock_open.reject", "clock_open.fail"),
                     ("device_irq.bad", "domain_stop"), ("watch_irq.bad", "domain_stop"),
                     ("clock_tick.bad", "domain_stop"), ("inventory.reject_map", "bad_acpi"),
                     ("inventory.reject_madt", "bad_acpi")):
        sequence(src, [("jmp", dst)])

    # El canal tambien se retira si falla la cola antes de limpiar USB.
    # Exigir DF=0 desde arranque, excepciones, turnos y la mascara de SYSCALL.
    sequence("_start", ["cli", "cld"])
    for entry in ("client_fault", "page_fault", "driver_trap", "schedule"):
        sequence(entry, ["cld"])
    masks = [op.address for op in ops if op.mnemonic == "mov" and op.op_str == "ecx, 0xc0000084"]
    require(len(masks) == 1 and all(op.mnemonic not in ("std", "popfq") for op in ops),
            "direccion de borrado")
    sequence(masks[0], ["mov ecx, 0xc0000084", "mov eax, 0x44700", "xor edx, edx", "wrmsr"])
    if "remote_start" in labels:
        from tools.input.remote_contract import check
        check(labels,sequence)
    sequence("domain_fault.retired", [("mov", "qword ptr {}, 0", labels["domain_handle"]),
        "mov rax, cr3", "mov cr3, rax", ("jmp", "channel_close")])
    if not unified:
        sequence("channel_close", [("jmp", "remote_close" if "remote_start" in labels and "finish16" not in labels else "ledger_close")])
    require([labels[k] for k in ("tx", "rx", "cancel_grant", "mail", "sent")] ==
            [labels["tx"] + i*8 for i in range(5)], "orden del canal")
    for start, target, count in ((labels["clear_channel"], labels["tx"], 4),
                                 (labels["domain_fault.clear_usb"]-2, labels["client_pt"]+24, 6)):
        address = sequence(start, ["xor eax, eax"] + (["cld"] if count == 6 else []))
        base = "lea rdi, [rbp - 0x70]" if unified and count==4 else ("lea", "rdi, {}", target)
        sequence(address, [base,
                           f"mov ecx, {count}", bytes.fromhex("f348ab")])


def analyze(image,clients,labels,deps,*,live_text=False):
    bridge = "bridge_selector" in labels
    reserve = "ryzen_dte" in labels
    if reserve:
        require("remote_start" in labels and not bridge and "service_gate" not in labels and
                labels["ryzen_dte"]==labels["devices"],"reserva exclusiva 13")
    extra = 35 if reserve else 3 if bridge else 0
    unified = "service_gate" in labels
    apps = "service_view" in labels
    pool = 19 if apps else 4 if unified else 0
    lab = "branch15" in labels
    state_end = labels["state_end"]
    if lab:
        profile = "usb16" if "finish16" in labels else "usb15"
        core_lock.check_image(profile,image)
        require("remote_start" in labels and not (reserve or bridge or unified)
                and labels["branch_records"]==state_end and labels["branch_pass"]==state_end+20
                and labels["branch_end"]==state_end+24,"estado de USB B")
        state_end = labels["branch_end"]
    definitions = MODULES.copy()
    live = "video_map" in labels
    if apps:
        require(live and unified and not bridge, "aplicaciones solo Q35 directo")
        definitions.insert(10,("service_gate","apps/gate.inc","Prestar, temporizar y limpiar una instancia","worker_dma"))
        definitions.insert(-1,("video_map","live/video.inc","Prestamo supervisor 800x600","bad_pitch"))
        definitions.insert(-1,("scanline","live/scanline.inc","Copiar una fila del compositor","bad_line"))
    elif live:
        require(not bridge and not unified and "scanline" in labels,"escritorio directo")
        definitions.insert(10,("video_map","live/video.inc","Prestamo supervisor 800x600","bad_pitch"))
        definitions.insert(-1,("scanline","live/scanline.inc","Copiar una fila del compositor","bad_line"))
    if bridge:
        names = [item[0] for item in definitions]
        definitions.insert(names.index("clock_open"),
                           ("bridge_route","input/route.inc","Cotejar BAR e INTx con el puerto","bad_window"))
        if unified:
            route=definitions.pop(names.index("clock_open"))
            definitions.insert(names.index("clock_open"),
                               ("service_gate","unified/gate.inc","Aislar servicios del lector USB","other_loan"))
            definitions.append(route)
        usb = next(index for index,item in enumerate(definitions) if item[0]=="find_usb")
        definitions[usb] = (
            "find_usb","input/bridge.inc","Admitir solo un puerto y un hijo","shared_group")
    require(image[:7]==b"\x7fELF\x02\x01\x01" and struct.unpack_from("<HHIQQ",image,16)==(2,62,1,H,64)
            and struct.unpack_from("<HHH",image,52)==(64,56,6),"cabecera ELF")
    size=struct.unpack_from("<Q",image,96)[0]
    aux=labels["aux_end"]-(22+extra+pool)*PAGE
    require(0<aux<=PAGE and labels["clock_open"]==(22+extra+pool)*PAGE and labels["critical_end"]==size and 0<size<=PAGE and labels["_start"]==0 and state_end<=2*PAGE,"presupuesto")
    layout=[(5,1,0,size,size),(6,2,1,state_end-PAGE,11*PAGE),(4,3,12,3*PAGE,3*PAGE),
            (6,6,15,(4+extra)*PAGE,(4+extra)*PAGE),(4,10+extra,19+extra,(3+pool)*PAGE,(3+pool)*PAGE),(5,13+extra+pool,22+extra+pool,aux,aux)]
    for i,(flags,off,va,n,m) in enumerate(layout):
        require(struct.unpack_from("<II6Q",image,64+56*i)==
                (1,flags,off*PAGE,H+va*PAGE,H+va*PAGE,n,m,PAGE),"segmento incorrecto")
    require(struct.unpack_from("<Q",image,2*PAGE+48)[0]==4,"Limine v4")
    remote = "remote_start" in labels
    if remote:
        requests = image[2*PAGE:2*PAGE+320]
        require(labels["mp_response"]==PAGE+288 and
                struct.unpack_from("<9Q",requests,248)==(0xc7b1dd30df4c8b88,0x0a82e883a194f07b,
                0x95a67b819a1b857e,0xa0b61b723b6a73e0,0,0,0,0xadc0e0531bb10d03,0x9572709f31764c62)
                and struct.unpack_from("<QQ",requests,72)==(0x71ba76863cc55f63,0xb2644a48c516a487),"MP 12")
    elif "inventory.parked" in labels:
        requests = image[2*PAGE:2*PAGE+312]
        require(requests.count(struct.pack("<QQ",0xc7b1dd30df4c8b88,0x0a82e883a194f07b))==5
                and struct.unpack_from("<QQ",requests,296)==(0xadc0e0531bb10d03,0x9572709f31764c62)
                and struct.unpack_from("<QQ",requests,72)==(0x9d5827dcd881dd75,0xa3148604f6fab11b)
                and struct.unpack_from("<QQ",requests,120)==(0x71ba76863cc55f63,0xb2644a48c516a487),
                "entrega de cinco peticiones sin MP")
    for n,(name,a,b) in enumerate((
        ("direct_response",0x48dcf1cb8ad2b852,0x63984e959a98244b),
        ("memory_response",0x67cf3d9d378a806f,0xe304acdfc50c3c62),
        ("rsdp_response",0xc5e77b6b397e7b43,0x27637845accdcf3c))):
        require(labels[name]==PAGE+(144 if remote else 192)+48*n and
                struct.unpack_from("<6Q",image,PAGE+labels[name]-40)==
                (0xc7b1dd30df4c8b88,0x0a82e883a194f07b,a,b,0,0),"peticion de inventario")
    require(labels["commands"]==15*PAGE and labels["devices"]==16*PAGE and
            labels["io_pt"]==(17+extra)*PAGE and labels["dma_frame"]==(18+extra)*PAGE,"dominio")
    require([labels[k] for k in ("lapic_pa","hpet_pa","iommu_pa","bar_pa","ioapic_pa")]==
            [labels["lapic_pa"]+8*i for i in range(5)],"orden de ventanas")
    require(not any(image[PAGE+labels["lapic_pa"]:PAGE+labels["spin_probe"]]),"inventario inicial")
    require(struct.unpack_from("<HQ",image,PAGE+labels["idt_pointer"])==(1023,H+labels["idt"]),"IDTR")
    fields=("space_due","space_waits","space_ok","space_late","space_cancel","overlap",
            "discarded","quota_denied","resumed","rx_abort","space_reply")
    ledger=labels["space_due"]
    require(ledger==PAGE+416 and labels["idt_pointer"]+10<=ledger and
            all(labels[k]==ledger+8*n for n,k in enumerate(fields)) and
            labels["credits"]==ledger+81 and labels["ledger_end"]==ledger+82<=labels["early_tss"]
            and not any(image[PAGE+ledger:PAGE+labels["early_tss"]]),"estado inicial de IPC")
    tss=PAGE+labels["early_tss"]
    require(struct.unpack_from("<Q",image,tss+4)[0]==H+4*PAGE-1536 and
            struct.unpack_from("<3Q",image,tss+36)==(H+6*PAGE,H+8*PAGE,H+4*PAGE-1024)
            and struct.unpack_from("<H",image,tss+102)[0]==104,"RSP0/IST")
    require(labels["state_end"]==labels["resume_end"]+(16 if remote else 8 if bridge else 0)
            and not any(image[PAGE+labels["resume_end"]:PAGE+state_end]),"estado inicial del puerto")
    maps = [("driver","resume_end")] if apps else [("driver","reader_limit"),("reader","resume_end")]
    for role,next_label in maps:
        pos=PAGE+labels[role+"_limit"]
        end=struct.unpack_from("<I",image,pos)[0]
        require(image[pos:PAGE+labels[next_label]]==resume_map(role,clients[role],end),"mapa de retorno")
    d,r=clients["driver"],clients["reader"]
    reader_pos = labels["reader_limit"]+(-9 if apps else 1)*PAGE
    reader_end = struct.unpack_from("<I",image,reader_pos)[0]
    payload = r.ljust((3+pool)*PAGE,b"\0")
    if apps:
        require(reader_pos==13*PAGE+3072 and PAGE<len(r)<=7168,"limite RX y mapa")
        bits = resume_map("reader",r,reader_end)
        payload = r[:PAGE]+bytes(2*PAGE)+r[PAGE:].ljust(3072,b"\0")+bits.ljust(1024,b"\0")+bytes(18*PAGE)
    require(PAGE<len(d)<=2*PAGE and 0<len(r)<=(7168 if apps else PAGE) and d[:6]==r[:6]==bytes.fromhex("4889c80f05c3")
            and d[8:10]==b"\x0f\x0b","entradas de CPL3")
    require(labels["dma_receipt"]==PAGE+504==labels["early_tss"]-8,"destino de recibo")
    cmd=b"".join(struct.pack("<4Q",*( (0x2000000000000000,0) if tail==32 else
                     (0x3000000100000000,4096) ),0x1000000000000000,tail)
                 for tail in (32,64,96,128))
    require(image[3*PAGE:7*PAGE]==d[:PAGE]+bytes(PAGE)+d[PAGE:].ljust(PAGE,b"\0")+cmd.ljust(PAGE,b"\0")
            and image[(10+extra)*PAGE:(13+extra+pool)*PAGE]==payload,"pila, carga o invalidacion")
    require(image[7*PAGE:(10+extra)*PAGE]==struct.pack("<4Q",1,0,0,0)*(128*(1+extra))+bytes(2*PAGE),"dominio inicial")
    code=image[PAGE:PAGE+size]
    cpu=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    cpu.detail=True
    ops=list(cpu.disasm(code,0))
    ops.extend(cpu.disasm(image[(13+extra+pool)*PAGE:(13+extra+pool)*PAGE+aux],(22+extra+pool)*PAGE))
    starts={i.address for i in ops}
    require(sum(i.size for i in ops)==size+aux,"hueco RX")
    for n in range(64):
        key,ist={0:("client_fault",0),12:("client_error",0),13:("client_error",0),
                 16:("client_fault",0),17:("client_error",0),19:("client_fault",0),6:("driver_trap",0),8:("domain_stop",2),14:("page_fault",1),
                 48:("watch_irq",3),49:("timer_irq",3),63:("ghost_apic",3),39:("ghost_master",3),41:("device_irq",3),42:("device_irq",3),43:("device_irq",3),47:("ghost_slave",3)}.get(n,("domain_stop",0))
        at=PAGE+labels["idt"]+n*16
        require(labels[key] in starts and image[at:at+16]==
                struct.pack("<HHBBHII",labels[key]&65535,8,ist,0x8e,0x8000+(labels[key]>>16),0xffffffff,0),"IDT")
    writes,special,edges=[],[],[]
    for op in ops:
        mn=op.mnemonic
        site=f"{op.address} {mn} {op.op_str}".strip()
        if op.group(cs.CS_GRP_JUMP) or mn in ("call","loop"):
            dest=op.operands[0]
            require(dest.type==cs.CS_OP_IMM and dest.imm in starts,"salto no permitido")
            edges.append(f"{op.address}>{dest.imm}")
        if mn in ("push","call","rep movsq","rep stosq","rep stosd","fxsave64","lock cmpxchg") or any(
                a.type==cs.CS_OP_MEM and a.access & cs.CS_AC_WRITE for a in op.operands):
            writes.append(site)
        if mn in ("retfq","cpuid","lgdt","lidt","ltr","in","out","wrmsr","rdmsr","fxsave64","fxrstor64",
                  "cli","sti","hlt","iretq","ret") or "cr" in op.op_str:
            special.append(site)
    checks=[j for j,i in enumerate(ops) if i.mnemonic=="bt" and labels["schedule"]<=i.address<labels.get("remote_start",size)]
    require(len(checks)==2,"cantidad de mapas de retorno")
    for j,role in zip(checks,("driver","reader")):
        check,limit,bt=ops[j-2:j+1]
        offset=labels[role+"_limit"]
        external = apps and role=="reader"
        end=reader_end if external else struct.unpack_from("<I",image,PAGE+offset)[0]
        match = (bt.operands[0].mem.base==0 and bt.disp==0x401c04 if external else
                 bt.operands[0].mem.base==cs.x86.X86_REG_RIP and bt.address+bt.size+bt.disp==offset+4)
        require(check.mnemonic=="cmp" and check.operands[0].reg==cs.x86.X86_REG_RAX and
                check.operands[1].imm==end and limit.mnemonic=="jae" and
                match
                and bt.operands[1].reg==cs.x86.X86_REG_EAX and ops[j+1].mnemonic=="jae"
                and limit.operands[0].imm==ops[j+1].operands[0].imm==labels["schedule.bad"],
                "limite o mascara de RIP")
    # El unico retorno lejano carga el CS propio al salir de la entrega.
    far=[j for j,i in enumerate(ops) if i.mnemonic=="retfq"]
    require(len(far)==1,"retorno lejano")
    push,lea,save=ops[far[0]-3:far[0]]
    require((push.mnemonic,push.op_str,lea.mnemonic,save.mnemonic,save.op_str)==
            ("push","8","lea","push","rax") and lea.operands[0].reg==cs.x86.X86_REG_RAX and
            lea.operands[1].mem.base==cs.x86.X86_REG_RIP and
            lea.address+lea.size+lea.disp==labels["clock_open"],"CS de calibracion")
    require(all(i.address<PAGE for i in ops if i.mnemonic in
                ("wrmsr","rdmsr","lgdt","lidt","ltr","fxsave64","fxrstor64","retfq")
                or "cr" in i.op_str),"operacion fuera del bloque critico")
    # Solo estos tres auxiliares pueden volver por RET a su CALL.
    helpers={labels[k] for k in ("acpi_span","table_sum","pci_read")}
    calls=[i for i in ops if i.mnemonic=="call"]
    require({i.operands[0].imm for i in calls}==helpers and
            all(i.address+i.size in starts for i in calls),"llamadas de inventario")
    require({i.address+i.size for i in ops if i.mnemonic=="ret"}==
            {labels[k] for k in ("table_sum","bad_acpi","check_ivrs")} and
            all(labels["inventory"]<=i.address<labels["acpi_span"] or
                labels["find_usb"]<=i.address<labels["pci_read"] or
                labels["check_ivrs"]<=i.address<labels["check_windows"] or
                (lab and labels["branch15"]<=i.address<labels["enqueue"]
                 and i.operands[0].imm==labels["pci_read"]) or
                (not lab and labels["reset_only.cap"]<=i.address<labels["reset_only.pending"]
                 and i.operands[0].imm==labels["pci_read"]) or
                (bridge and labels["bridge_route"]<=i.address<(labels["aux_end"] if unified else size) and i.operands[0].imm==labels["pci_read"])
                for i in calls),
            "retorno o llamada anidada")
    # Excluir tambien direcciones incrustadas en PTE con NX y atributos.
    fixed={0xfee00000,0xfed00000,0xfed80000,0xfed82000,0xfec00000,
           0xc000000000,0xc000001000,0xc000002000}
    msi=[]
    for i in ops:
        for arg in i.operands:
            if arg.type!=cs.CS_OP_IMM:
                continue
            page=arg.imm & 0xffffffffff000
            if page in fixed:
                require(labels["clock_open"]<=i.address<labels["sample_resume"] and
                        i.mnemonic=="or" and i.op_str=="eax, 0xfee00000","MMIO fijo")
                msi.append(i.address)
            require(arg.imm & ~255 not in (0x80001000,0x80002800),"selector PCI fijo")
    require(len(msi)==1,"prefijo MSI")
    # La fase sin DMA no expone IOVA, runtime ni doorbells. Comprobar
    # destinos sobre RIP enlazado y el valor escrito en PCI Command.
    if not lab:
        setup=[i for i in ops if labels["reset_only"]<=i.address<labels["reset_gate"]]
        stores=[i for i in setup if i.mnemonic=="mov" and i.operands[0].type==cs.CS_OP_MEM]
        require([i.address+i.size+i.disp if i.operands[0].mem.base==cs.x86.X86_REG_RIP
                 else i.disp for i in stores]==[labels["closed"],labels["domain_handle"],0x40200c,
                    *[labels["client_pt"]+8*n for n in (3,4,6)]],"permiso de reset")
        require([i.operands[1].imm for i in stores[:3]]==[3,0x20007,0x20007],"token de reset")
        outputs=[j for j,i in enumerate(setup) if i.mnemonic=="out" and i.op_str=="dx, ax"]
        require(len(outputs)==1 and setup[outputs[0]-1].bytes==bytes.fromhex("66b80204")
                and setup[outputs[0]+1].op_str=="ax, dx" and setup[outputs[0]+2].op_str=="ax, 0x402",
                "bus master durante reset")
    # El contrato de los dos plazos se verifica sobre el ELF, no el listado.
    def touches(op, field):
        return any(a.type==cs.CS_OP_MEM and a.mem.base==cs.x86.X86_REG_RIP and
                   op.address+op.size+a.mem.disp==labels[field] for a in op.operands)

    if unified or live:
        labels=dict(labels,reader_fx=labels["reader_fx_addr"])
    check_inventory_and_cleanup(ops,labels)
    check_completion(ops,labels,touches)
    credit=[i for i in ops if touches(i,"credits")]
    require([i.mnemonic for i in credit]==["mov","mov","cmp","dec","mov"]
            and [i.operands[1].imm for i in credit if i.mnemonic=="mov"]==[64,64,0]
            and credit[0].address==labels["clear_client"]
            and labels["device_resume"]<credit[1].address<labels["device_irq"]
            and credit[2].address==labels["enqueue"] and credit[2].operands[1].imm==0,
            "cobro de cuota")
    tests=[(i,ops[n+1]) for n,i in enumerate(ops) if i.mnemonic=="cmp" and
           i.operands[0].type==cs.CS_OP_REG and touches(i,"space_due")]
    require([(j.mnemonic,j.operands[0].imm) for _,j in tests]==[
            ("jae",labels["resolve_space.late"]),("jb",labels["schedule.same"])]
            and tests[0][0].address==labels["resolve_space.compare"],"limite de espera TX")
    require([i.op_str for i in ops if labels["wait_space.busy"]<=i.address<labels["resolve_space"]
             and i.mnemonic=="add"]==["rax, 0x4c4b40"],"plazo HPET de TX")
    restore=[i for i in ops if labels["retire_driver"]<=i.address<labels["channel_close"]
             and i.mnemonic=="cmp"]
    require(len(restore)==5 and all(touches(op,key) and op.operands[1].imm==value
            for op,(key,value) in zip(restore,(("paused",2),("paused",0),("waiting",1),
                                               ("ticket",0),("waiting",0)))),"origen del lector")
    if not lab:
        # Solo se reconstruye el lector desde el cierre de la primera sesion.
        loss=[i for i in ops if labels["reader_loss"]<=i.address<labels["rebuild_reader"]]
        checks=(("owner",2),("generation",1),("closed",0),("waiting",0),("ticket",0))
        require(len(loss)==12 and all(op.mnemonic=="cmp" and touches(op,key)
                and op.operands[1].imm==value for op,(key,value) in zip(loss[::2],checks))
                and [i.mnemonic for i in loss[1::2]]==["jne"]*4+["je","jmp"]
                and [i.operands[0].imm for i in loss[1::2]]==[labels["domain_stop"]]+[labels["domain_fault"]]*5
                and loss[-2].mnemonic=="mov" and touches(loss[-2],"closed")
                and loss[-2].operands[1].imm==4,"baja del lector")
        fresh=[i for i in ops if labels["rebuild_reader"]<=i.address<
               (labels["bridge_route"] if unified and not apps else labels["aux_end"])]
        if unified:
            from tools.services.unified_contract import check_tasks
            check_tasks(image, labels, ops, fresh, touches)
        else:
            require(len(fresh)==18 and fresh[0].mnemonic=="xor" and fresh[0].op_str=="eax, eax"
                and touches(fresh[1],"paused") and touches(fresh[2],"reader_budget")
                and fresh[3].op_str=="edi, 0x402000" and fresh[4].op_str=="ecx, 0x200"
                and fresh[6].mnemonic=="lea" and fresh[6].operands[0].reg==cs.x86.X86_REG_RDI
                and touches(fresh[6],"reader_fx") and fresh[7].op_str=="ecx, 0x40"
                and fresh[5].mnemonic==fresh[8].mnemonic=="rep stosq","limpieza del lector")
        start=10 if unified else 11
        require(all(op.mnemonic=="mov" and touches(op,key) and op.operands[1].imm==value
                    for op,(key,value) in zip(fresh[start:start+3],(("closed",1),("generation",2),("rx",0x20005))))
                and fresh[start+3].mnemonic=="mov" and fresh[start+3].op_str=="dword ptr [0x402008], 0x20005"
                and fresh[-1].mnemonic=="jmp" and fresh[-1].operands[0].imm==labels["reader_entry"],
                "nuevo permiso RX")
    entry=next(i for i in ops if i.address==labels["reader_entry"])
    require(entry.mnemonic=="fxrstor64" and touches(entry,"reader_fx")
            and entry.address+entry.size==labels["first_reader"],"FX del lector")
    windows={labels[k] for k in ("device_resume","sample_resume")}
    require({i.address+2 for i in ops if i.mnemonic=="sti"}==windows,"ventana IF")
    for addr in windows:
        off=(13+extra+pool)*PAGE+addr-(22+extra+pool)*PAGE
        require(image[off-2:off+1]==b"\xfb\xf4\xfa","reposo fuera del contrato")
    parked="inventory.parked" in labels
    if "find_usb.sibling" in labels:
        definitions = [(key,src,*{
            "find_usb":("Exigir Q35 virtual y una funcion sin hermanos","sibling7"),
            "reset_only":("Revalidar funcion y Command antes de ofrecer reset","changed_model"),
            "inventory":("Exigir MADT de doce hilos con BSP unico ejecutor","short"),
        }.get(key,(purpose,negative))) for key,src,purpose,negative in definitions]
    if remote:
        definitions = [(k,p,"Validar doce CPU en MADT" if k=="inventory" else purpose,
                        "restart" if negative=="persistent" else negative)
                       for k,p,purpose,negative in definitions]
        definitions.insert(next(i for i,d in enumerate(definitions) if d[0]=="clock_open"),
                           ("remote_start","input/remote.inc","Retirar seis hojas antes de reciclar","lost_ack"))
    if lab:
        definitions = [dict(
            reset_only=("branch15","input/branch15.inc","Cotejar los cinco miembros antes y tras el sello",""),
            reader_loss=("reader_loss","input/boot.asm","Cerrar ante fallo del lector",""),
            clear_client=("clear_client","input/lifetime.inc","Retirar sin nueva concesion DMA","")
        ).get(d[0],d) for d in definitions]
    if "finish16" in labels:
        definitions = [(k,p,"Vaciar canal y hojas antes de la barrera" if k=="clear_client" else
                        "Exigir nueve hojas vacias y doce acuses nuevos" if k=="remote_start" else desc,n)
                       for k,p,desc,n in definitions]
    modules={}
    limits=[labels[n] for n,*_ in definitions]+[labels["aux_end"]]
    for (name,path,purpose,negative),a,b in zip(definitions,limits,limits[1:]):
        if b==(22+extra+pool)*PAGE:
            b=size
        require(a in starts and 0<b-a<=(512 if not a else 2048),"tamano de modulo")
        pos=PAGE+a if a<PAGE else (13+extra+pool)*PAGE+a-(22+extra+pool)*PAGE
        modules[name]=dict(source="kernel/"+path,binary="entry.elf",offset=a,bytes=b-a,
                           sha256=sha256(image[pos:pos+b-a]),purpose=purpose,negative=negative,
                           evidence="Reports/usb13.json" if reserve else "Reports/usb12.json" if remote else "Reports/usb11.json" if "find_usb.sibling" in labels else "Reports/parked.json" if parked else "Reports/unified.json" if unified else "Reports/input-bridge.json" if bridge else "Reports/input.json",allowed=sorted({i.mnemonic for i in ops if a<=i.address<b}))
    require(sum(m["bytes"] for m in modules.values())==size+aux,"modulos")
    require(not live_text or (live and not apps),"mapa de texto solo para el escritorio directo")
    if live:
        from tools.desktop.live_contract import probes, user_sites
        if apps:
            from tools.desktop.apps_contract import probes
        controls = probes(image,labels)
        for name,module in modules.items():
            module["evidence"] = "Reports/apps.json" if apps else "Reports/live.json"
            module["negative"] = {"video_map":"bad_pitch"}.get(name,"mutation_"+name)
    elif lab:
        from tools.input.branch15_contract import mutations
        controls = mutations(image,modules)
        for name,module in modules.items():
            module.update(evidence=f"Reports/{profile}.json",negative="mutation_"+name)
    else:
        controls = variants(image,labels)
    sites=dict(writes=writes,special=special,edges=edges,dependencies=deps,
               controls={k:sha256(v) for k,v in controls.items()})
    if live:
        # Agrupar aristas consecutivas para leer el mapa de saltos por filas.
        sites["edges"] = [" ".join(edges[j:j+4]) for j in range(0,len(edges),4)]
        sites["user"] = user_sites(r,reader_end)
        if apps or live_text:
            sites["edges"] = [" ".join(edges[j:j+10]) for j in range(0,len(edges),10)]
            user = sites["user"]
            links = [f"{k}>{v}" for k,v in user["edges"].items()]
            user["edges"] = [" ".join(links[j:j+10]) for j in range(0,len(links),10)]
        if live_text:
            rows = sites["user"]["writes"]
            sites["user"]["writes"] = [" | ".join(rows[j:j+5]) for j in range(0,len(rows),5)]
    listing = json.dumps(sites,indent=2)
    if not live:
        # Cuatro destinos por fila, sin cambiar los elementos del arreglo JSON.
        rows = [", ".join(json.dumps(edge) for edge in edges[j:j+4]) for j in range(0,len(edges),4)]
        a = listing.index('  "edges": [')
        b = listing.index("  ],",a)
        listing = listing[:a]+'  "edges": [\n    '+",\n    ".join(rows)+"\n"+listing[b:]
        require(json.loads(listing)==sites,"perdida de destinos")
    require(len(listing.splitlines())<=1000,"dividir el mapa de sitios")
    data=(listing+"\n").encode("ascii")
    return dict(image_sha256=sha256(image),bytes=size+aux,critical_bytes=size,data_bytes=(14+extra)*PAGE,
                clients={n:dict(bytes=len(x),sha256=sha256(x)) for n,x in clients.items()},
                modules=modules,sites=f"kernel/input/{profile}-sites.json" if lab else "kernel/input/usb13-sites.json" if reserve else "kernel/input/usb12-sites.json" if remote else "kernel/input/usb11-sites.json" if "find_usb.sibling" in labels else "kernel/apps/sites.json" if apps else "kernel/live/sites.json" if live else "kernel/cpu/amd/ryzen_5_5600x/contracts/parked-sites.json" if parked else "kernel/unified/sites.json" if unified else "kernel/input/bridge-sites.json" if bridge else "kernel/input/sites.json",sites_sha256=sha256(data)),data
