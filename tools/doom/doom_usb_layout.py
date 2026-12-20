"""Carga experimental de Doom sobre el lector USB Q35, solo para bancos."""
import json
import struct

import capstone as cs

from tools.doom.doom_iwad import WAD
from tools.doom.doom_launch import PH, inspect
from tools.desktop.live_bench import build
from tools.input.input_contract import resume_map
from tools.platform.platform_contract import H, LLVM, PAGE, ROOT, require, run, sha256

ORIGIN=0x800000
BITMAP=0x06000000
NX=1<<63
RAM=256*1024*1024
TAGS=("doom_code","doom_const","doom_data","doom_stack","doom_wad","doom_bits")


def put(path,data):
    path.write_text(data,"ascii",newline="\n")


def overlay(folder,video=False,hud=False,clock=False,stall=False,ac97=False,queue=False,hold_irq=False,recover=False,revoke=False,mask_ack=False):
    def patch(name,*pairs):
        dst=folder/name
        raw=(dst if dst.is_file() else ROOT/"kernel"/name).read_text("ascii")
        for a,b in pairs:
            require(raw.count(a)==1,"fuente base distinta: "+name)
            raw=raw.replace(a,b)
        dst.parent.mkdir(parents=True,exist_ok=True)
        put(dst,raw)

    video_inc="%ifdef INPUT_DESK\n    %include \"live/video.inc\""
    scanline="%ifdef INPUT_DESK\n    %include \"live/scanline.inc\""
    patch("input/boot.asm",
        (video_inc,"%ifdef INPUT_DESK\n    ; Solo Q35 experimental."),
        (scanline,scanline+('\n    %include "live/video.inc"' if video else "")
         +'\n    %include "doom_usb_map.inc"' if video else
         "%ifdef INPUT_DESK\n    %include \"doom_usb_map.inc\""),
        ('%include "input/state.inc"','%include "input/state.inc"\n%include "doom_usb_payload.inc"'))
    if hud or clock:
        original=(folder/"input/boot.asm").read_text("ascii")
        instance='%include "doom_usb_map.inc"'
        require(original.count(instance)==1,"inclusion del recibo")
        put(folder/"input/boot.asm",original.replace(instance,
            instance+'\n    %include "doom_hud_receipt.inc"'))
    if hud:
        patch("live/scanline.inc",(
            "    cmp rax, 1\n    jne pair_gate.invalid\n    cmp rsi, 8\n    jne pair_gate.invalid",
            "    dec rax\n    sub rsi, 8\n    or rax, rsi\n    jne pair_gate.invalid"),(
            "    rep movsq\n    jmp success",
            "    rep movsq\n    cmp edx, 599\n    je doom_hud_receipt\n    jmp success"))
    if clock:
        patch("input/gate.inc",(
            "    or rax, rdx\n    jnz .invalid\n    cmp rsi, 1",
            "    or rax, rdx\n    jnz .invalid\n    cmp rsi, 2\n    je doom_hud_receipt\n    cmp rsi, 1"),(
            "    add rax, DEADLINE\n    jc domain_stop","    add rax, QUANTUM\n    jc domain_stop"))
    if video:
        patch("live/video.inc",
            ("    lea rsi, [driver_fx]\n    lea rdi, [reader_fx]\n    mov cl, 64\n    rep movsq",
             "    ; doom_map inicializa el receptor."),
            ("    cmp rax, 128*1024*1024","    cmp rax, 256*1024*1024"),
            ("    jmp publish_domain","    jmp doom_map"))
    else:
        patch("input/pci.inc",("%ifdef INPUT_DESK\n    jmp video_map","%ifdef INPUT_DESK\n    jmp doom_map"))
        patch("input/gate.inc",("    jne scanline","    jne refuse"))
    patch("input/transfer.inc",(
        "    mov rax, cr3\n    lea rdx, [rax+(14+DTE_EXTRA)*PAGE+5]",
        "    mov rax, cr3\n    lea rdx, [rax+doom_pd_delta+7]\n"
        "    mov [abs H+23*PAGE], rdx\n    lea rdx, [rax+(14+DTE_EXTRA)*PAGE+5]"),(
        "to_driver:\n    fxsave64 [reader_fx]\n    mov rax, cr3",
        "to_driver:\n    fxsave64 [reader_fx]\n    mov rax, cr3\n"
        "    lea rdx, [rax+5*PAGE+7]\n    mov [abs H+23*PAGE], rdx"))
    patch("input/schedule.inc",(
        "    cmp qword [rsp+24], 0x402600\n    jb .bad\n    cmp qword [rsp+24], 0x402ff8\n    ja .bad",
        """    cmp qword [rsp+24], 0x402600
    jb .bad
    cmp qword [rsp+24], 0x402ff8
    jbe .stack_ok
    cmp byte [owner], 2
    jne .bad
    cmp qword [rsp+24], DOOM_STACK_LOW
    jb .bad
    cmp qword [rsp+24], DOOM_STACK_TOP
    ja .bad
.stack_ok:"""),(
        """    sub rax, 0x400000
    cmp rax, READER_BYTES
    jae .bad
    bt dword [reader_bits], eax
    jnc .bad""",
        """    cmp rax, DOOM_ENTRY_LO
    jae doom_validate_ip
    sub rax, 0x400000
    cmp rax, READER_BYTES
    jae .bad
    bt dword [reader_bits], eax
    jnc .bad
.doom_ip_ok:"""),(
        "    cmp qword [tick(reader_budget)], 16","    cmp qword [tick(reader_budget)], 128"))
    if video:
        patch("input/lifetime.inc",("    je rebuild_reader","    je terminal"))
        patch("input/rebuild.inc",(
            (ROOT/"kernel/input/rebuild.inc").read_text("ascii"),
            "reader_loss:\n    jmp domain_fault\n"))
    else:
        patch("input/rebuild.inc",("    mov byte [closed], 4\n    jmp domain_fault","    jmp domain_fault"))
    if stall:
        require(clock and not hud,"perfil Q35 de atasco solo con reloj y sin HUD")
        # La ruta normal solo cambia el PC de un JMP fijo a su delegado.
        map_code=(ROOT/"kernel/doom_usb/doom_usb_map.inc").read_text("ascii")
        anchor="    jmp schedule.doom_ip_ok"
        require(map_code.count(anchor)==1,"desvio de reloj no localizado")
        put(folder/"doom_usb_map.inc",map_code.replace(anchor,
            "    cmp eax, 0x10\n    jne .other\n    or byte [rsp+8], 0x20\n.other:\n"+anchor))
    if ac97:
        require(clock and not (stall or hud),"AC97 necesita reloj sin HUD")
        boot=folder/"input/boot.asm"
        put(boot,boot.read_text("ascii").replace('%include "input/reset.inc"',
            '%include "doom_ac97.inc"'))
        # El banco de un clip no reabre USB ni el prestamo PCM.
        lifetime=(folder/"input/lifetime.inc").read_text("ascii")
        patch("input/lifetime.inc",(
            lifetime.split("restart:",1)[1].split("terminal:",1)[0],
            "\n    jmp domain_fault\nreset_gate:\n    jmp domain_fault\ndma_reopen:\n    jmp domain_fault\n"),(
            "terminal:\n    mov qword", "terminal:\n    cmp byte [abs H+501*PAGE+0x114],1\n    jne .quiesced\n    call ac97_stop\n.quiesced:\n    mov qword"),(
            lifetime.split("    cmp byte [hot(closed)], 4",1)[1].split("restart:",1)[0],
            "\n    jmp terminal\n\n"),(
            "    cmp byte [hot(closed)], 4","    ; Fin de entrada sin reinstalar el canal."))
        if queue:
            # Misma puerta USB, con desplazamientos compactos tras salvar RBP.
            boot_text=boot.read_text("ascii")
            anchor="%ifdef INPUT_UNIFIED\n    %define hot(x)"
            require(boot_text.count(anchor)==1,"macros compactas no localizadas")
            put(boot,boot_text.replace(anchor,"%if 1\n    %define hot(x)"))
            irq_edits=[]
            if recover:
                irq_edits.append(("    mov al, 0x20\n    out 0xa0, al\n    out 0x20, al\n"
                                  "    inc qword [irq_count]\n    mov byte [reason], 1",
                                  "    inc qword [irq_count]\n    mov byte [reason], 1\n.audio_eoi:"
                                  "\n    mov al, 0x20\n    out 0xa0, al\n    out 0x20, al"))
                patch("input/schedule.inc",
                      ("%ifdef INPUT_UNIFIED\n    push rbx\n    lea rbx", "%if 1\n    push rbx\n    lea rbx"),
                      ("%ifndef INPUT_UNIFIED\n    push rbx\n%endif", ""),
                      ("%ifdef INPUT_UNIFIED\n    pop rbx\n%endif", "    pop rbx"))
            patch("input/irq.inc",("    not al\n    out 0xa1, al",f"    not al\n    and al, {0xff if hold_irq else 0xf7:#x}\n    out 0xa1, al"),
                  ("    in al, 0xa0\n    cmp al, [irq_bit]","    in al, 0xa0\n    cmp al, 8\n    je ac97_on_irq\n    cmp al, [irq_bit]"),*irq_edits)
        gate=[("    jne scanline","    jne ac97_gate")]
        if recover:
            # USB sigue igual, salvo la ruta de reset que este perfil no concede.
            gate.append(("    cmp byte [hot(closed)], 3\n    je reset_gate\n",""))
            patch("input/schedule.inc",(
                "    cmp byte [tick(closed)], 3\n    jne .normal\n"
                "    cmp qword [tick(driver_budget)], 16\n    jb .same\n    jmp .expired\n.normal:\n",""))
        patch("input/gate.inc",*gate)
        patch("input/pci.inc",("    lea rdi, [devices]","    lea rdi, [ac97_dte]"),
              ("    mov [commands], r12w","    mov [commands+16], r12w"),
              ("    lea rdi, [commands+16]","    lea rdi, [commands+32]"))
        patch("input/state.inc",("dq 0x2000000000000000,0",f"dq {0x2000000000000050 if queue else 0x20000000000000d8:#x},0\ndq 0x2000000000000000,0"),
              ("dq 0x1000000000000000,32","dq 0x1000000000000000,48"),
              ("%assign tail 64","%assign tail 80"),("times 4096-128","times 4096-144"))
        patch("memory/domain.inc",("    lea rax, [r14 + 16*PAGE]",
                                  "    lea rax, [r14+ac97_dte_delta+1]"),
              ("    mov eax, 32","    mov eax, 48"),("    cmp al, 32","    cmp al, 48"),
              ("    mov eax, 64","    mov eax, 80"),("    mov eax, 128","    mov eax, 144"))
        if recover:
            patch("memory/domain.inc",
                  ("    cmp al, 96\n    je dma_reopen\n",""),
                  ("    cmp byte [closed], 3\n    je .retired\n",""))
            patch("input/lifetime.inc",("reset_gate:\n    jmp domain_fault\ndma_reopen:\n    jmp domain_fault\n",""))
        if revoke:
            state=(folder/"input/state.inc").read_text("ascii")
            old=state[state.index("%assign tail 80"):state.index("section .reader")]
            records="""%assign page 1
%rep 31
    dq 0x3000000200000000,page*4096
    %assign page page+1
%endrep
dq 0x1000000000000000,560
%assign page 64
%rep 31
    dq 0x3000000200000000,page*4096
    %assign page page+1
%endrep
dq 0x1000000000000000,1072
; Plantilla de cierre xHCI, se copia al final de la cola viva.
dq 0x3000000100000000,0x1000,0x1000000000000000,0
times 4096-1104 db 0
"""
            patch("input/state.inc",(old,records))
            pci=(folder/"input/pci.inc").read_text("ascii")
            old=pci[pci.index("    lea rdi, [commands+32]"):pci.index("    shl r12d, 5")]
            slots=(32,1056,1088)
            stores="".join(f"    mov [commands+{i}], eax\n" for i in slots)
            # El control cambia solo el inmediato que quita el bit Store.
            stores+=f"    sub eax, strict byte {int(mask_ack)}\n    mov [commands+544], eax\n"
            patch("input/pci.inc",(old,stores))
            domain=(folder/"memory/domain.inc").read_text("ascii")
            shutdown=domain[domain.index("    mov eax, 80"):domain.index(".retired:")]
            patch("memory/domain.inc",
                  ("    mov eax, 48\n; BSP", "    mov eax, 48\n    call wait_dma\n    jmp domain_started\n; BSP"),
                  ("submit_dma:", "wait_dma:"),
                  ("    cmp al, 48\n    jne domain_fault.retired\n%else",
                   "    ret\ndomain_started:\n%else"),
                  (shutdown,"    jmp ac97_usb_retire\n"))
            domain=(folder/"memory/domain.inc").read_text("ascii")
            failed=domain[domain.index(".failed:"):domain.index(".done:")]
            patch("memory/domain.inc",(failed,""" .failed:
    mov qword [domain_handle], 0
    mov byte [closed], 5
    mov al, 'D'
    out 0xe9, al
    jmp domain_fault
""".lstrip()))
            # Restaurar el mismo mapa xHCI con las escrituras compactas de Q35.
            domain=(folder/"memory/domain.inc").read_text("ascii")
            ready=domain[domain.index("domain_ready:"):domain.index("driver_frame:")]
            compact=ready.replace("%ifdef INPUT_UNIFIED","%if 1").replace(
                "%ifdef INPUT_PAIR\n    cmp byte [generation], 1\n    je .first\n    add rax, 3*PAGE\n.first:\n%endif\n","")
            patch("memory/domain.inc",(ready,compact),
                  ("    cmp byte [spin_probe], 3\n    jne prepare_client\n",""))
            # Mismo reloj y mismas comprobaciones; desplazamientos cortos.
            clock_path=folder/"input/clock.inc"
            base_clock=(ROOT/"kernel/input/clock.inc").read_text("ascii")
            put(clock_path,base_clock.replace("%ifdef INPUT_UNIFIED","%if 1"))
        code=(ROOT/"kernel/doom_usb/doom_usb_map.inc").read_text("ascii")
        put(folder/"doom_usb_map.inc",code.replace("    jmp publish_domain",
            "    call ac97_prepare\n    jmp publish_domain"))
    layout=(ROOT/"kernel/input/boot.ld").read_text("ascii")
    for a,b in (
        ("    aux PT_LOAD FLAGS(5);","""    aux PT_LOAD FLAGS(5);
    doom_tables PT_LOAD FLAGS(6);
    doom_ro PT_LOAD FLAGS(4);
    doom_rw PT_LOAD FLAGS(6);
    doom_asset PT_LOAD FLAGS(4);"""),
        ("    /DISCARD/",'''    .doom_tables ALIGN(4096) (NOLOAD) : { *(.doom_tables) } :doom_tables
    doom_pd_delta = doom_pd - (_start + 5*4096);
    doom_pts_delta = doom_pts - _start;
    .doom_code ALIGN(4096) : { *(.doom_code) } :doom_ro
    .doom_const ALIGN(4096) : { *(.doom_const) } :doom_ro
    .doom_bits ALIGN(4096) : { *(.doom_bits) } :doom_ro
    .doom_data ALIGN(4096) : { *(.doom_data) } :doom_rw
    .doom_bss (NOLOAD) : { *(.doom_bss) } :doom_rw
    .doom_stack ALIGN(4096) (NOLOAD) : { *(.doom_stack) } :doom_rw
    .doom_wad ALIGN(4096) : { *(.doom_wad) } :doom_asset
    doom_end = .;
    doom_end_delta = doom_end - _start;
    /DISCARD/''')):
        require(layout.count(a)==1,"linker base")
        layout=layout.replace(a,b)
    if ac97:
        layout=layout.replace("    .doom_wad ALIGN", """    .doom_ac97 ALIGN(4096) (NOLOAD) : { *(.doom_ac97) } :doom_rw
    ac97_delta = ac97_bdl - _start;
    ac97_dte_delta = ac97_dte - _start;
    doom_data_delta = ADDR(.doom_data) - _start;
    .doom_wad ALIGN""")
    put(folder/"boot.ld",layout)


def create_payload(folder,app,plan,clock=False):
    raw=app.read_bytes()
    spec=inspect(raw,ORIGIN)
    require(sha256(raw)==plan["sha256"],"ELF distinto del enlace")
    flags=(5,NX|5,NX|7,NX|7)
    entries=[]
    for s,tag,flag in zip(spec["segments"],TAGS,flags):
        entries.append((s["va"],s["pages"],flag))
        offset,size=s["offset"],s["file_bytes"]
        if size:
            (folder/(tag+".bin")).write_bytes(raw[offset:offset+size])
    text=spec["segments"][0]
    end=text["file_bytes"]
    bitmap=bytearray(((end+63)//64)*8)
    cpu=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    cpu.skipdata=True
    for inst in cpu.disasm(raw[text["offset"]:text["offset"]+end],ORIGIN):
        if inst.id:
            delta=inst.address-ORIGIN
            bitmap[delta>>3]|=1<<(delta&7)
    (folder/"doom_bits.bin").write_bytes(bitmap)
    asset=WAD.read_bytes()
    require(len(asset)==spec["iwad"]["bytes"] and sha256(asset)==spec["iwad"]["sha256"],"IWAD")
    (folder/"doom_wad.bin").write_bytes(asset)
    page=lambda n:(n+PAGE-1)//PAGE
    entries.extend(((spec["iwad"]["va"],page(len(asset)),NX|5),(BITMAP,page(len(bitmap)),NX|5)))
    data,stack=spec["segments"][2:]
    cfg=dict(DOOM_ENTRY_LO=ORIGIN,DOOM_ENTRY_BYTES=end,DOOM_STACK_LOW=stack["va"],
        DOOM_STACK_TOP=spec["stack_top"],DOOM_DATA_BSS=data["pages"]*PAGE-data["file_bytes"],
        DOOM_STACK_BYTES=stack["mem_bytes"])
    queue=plan.get("ac97_queue",False)
    if plan.get("ac97_single_clip") or queue:
        name="bmo_doom_ac97_dma" if queue else "bmo_audio_capture"
        offset=plan["witnesses"][name]-data["va"]
        pages=30 if queue else 22
        require(offset%PAGE==0 and data["file_bytes"]<=offset<=data["pages"]*PAGE-pages*PAGE,
                "PCM no dedicado en la BSS del juego")
        cfg["DOOM_AC97_PCM"]=offset
    put(folder/"doom_sizes.inc","\n".join(f"%define {k} {v}" for k,v in cfg.items())+"\n")
    displacement=" - H" if clock else ""
    put(folder/"doom_desc.inc","doom_desc:\n"+"\n".join(
        f"    dq {va//PAGE}, {tag}{displacement}, {pages}, {access}"
        for (va,pages,access),tag in zip(entries,TAGS))+"\n")
    prefix=bytes.fromhex("4889c80f05c3")+bytes(10)
    stub=prefix+b"".join(bytes([op])+struct.pack("<I",value) for op,value in (
        (0xbc,spec["stack_top"]),(0xbf,spec["iwad"]["va"]),(0xbe,len(asset)),
        (0xb8,spec["entry"])))+bytes.fromhex("ffe0")
    (folder/"reader.bin").write_bytes(stub)
    (folder/"reader.bits").write_bytes(resume_map("reader",stub,len(stub)))
    return entries,len(stub)


def image(folder,app,plan,video=False,hud=False,clock=False,stall_redirect=True,hold_irq=False,revoke=False,mask_ack=False):
    folder.mkdir()
    base=folder/"baseline"
    base.mkdir()
    build(base)
    for name in ("driver.bin","driver.bits"):
        (folder/name).write_bytes((base/"first"/name).read_bytes())
    driver=(folder/"driver.bin").read_bytes()
    entries,stub=create_payload(folder,app,plan,clock)
    require(not (hud or clock) or video,"perfil requiere scanout")
    stall=bool(plan.get("audio_stall")) and stall_redirect
    queue=plan.get("ac97_queue",False)
    ac97=plan.get("ac97_single_clip",False) or queue
    require(not hold_irq or queue,"solo la cola admite el control sin IRQ")
    recover=plan.get("ac97_recover",False)
    require(not (hold_irq and recover),"el control sin IRQ es para la cola sin reapertura")
    require(not revoke or recover,"revocacion DMA requiere la variante de reapertura")
    require(not mask_ack or revoke,"control de acuse requiere revocacion")
    overlay(folder,video,hud,clock,stall,ac97,queue,hold_irq,recover,revoke,mask_ack)
    dbits=struct.unpack_from("<I",(folder/"driver.bits").read_bytes())[0]
    obj=folder/"boot.o"
    clock_flags=["-DDOOM_REAL_CLOCK=1"] if clock else []
    if queue:
        clock_flags.append("-DAC97_QUEUE=1")
    if recover:
        clock_flags.append("-DAC97_RECOVER=1")
    if revoke:
        clock_flags.append("-DAC97_REVOKE=1")
    run("nasm","-f","elf64","-Wall","-Werror","-w-reloc-rel-dword","-w-reloc-abs-dword",
        "-w-reloc-abs-qword","-DINPUT_DESK=1",f"-DREADER_BYTES={stub}",f"-DDRIVER_BYTES={dbits}",*clock_flags,
        "-I",folder.as_posix()+"/","-I","kernel/","-I","kernel/doom_usb/","-p",
        folder/"doom_sizes.inc","-o",obj,folder/"input/boot.asm")
    run(LLVM/"ld.lld.exe","--build-id=none","-z","max-page-size=4096","-T",
        folder/"boot.ld",obj,"-o",folder/"symbols.elf")
    elf=folder/"entry.elf"
    run(LLVM/"llvm-objcopy.exe","--strip-all",folder/"symbols.elf",elf)
    labels={}
    for row in run(LLVM/"llvm-nm.exe","-n",folder/"symbols.elf").splitlines():
        addr,kind,name=row.split()
        if kind.lower()!="a":
            labels[name]=int(addr,16)-H
    raw=elf.read_bytes()
    lengths=[]
    cpu=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    count=struct.unpack_from("<H",raw,56)[0]
    require(count==10,"segmentos supervisor")
    for idx in range(count):
        kind,flags,off,va,pa,files,mem,align=PH.unpack_from(raw,64+idx*PH.size)
        require(kind==1 and va==pa and flags in (4,5,6) and files<=mem
                and off+files<=len(raw) and va%align==0,"PT_LOAD supervisor")
        if flags==5:
            require(files==mem<=PAGE and sum(op.size for op in cpu.disasm(
                raw[off:off+files],va))==files,"RX supervisor no verificable")
            lengths.append(files)
    contract=json.loads((ROOT/"kernel/doom_usb/manifest.json").read_bytes())
    key=("clock_hud_rx_bytes" if hud else "clock_rx_bytes") if clock else (
        "hud_rx_bytes" if hud else "video_rx_bytes" if video else "rx_bytes")
    if stall:
        key="stall_rx_bytes"
    if ac97:
        key=("ac97_revoke_rx_bytes" if revoke else "ac97_recover_rx_bytes" if recover
             else "ac97_queue_rx_bytes" if queue else "ac97_rx_bytes")
    expected=contract.get(key)
    if expected is None:
        raise ValueError(f"falta fijar {key}: {lengths}")
    require(lengths==expected and sum(lengths)<=8192
            and labels["doom_code"]-labels["doom_pd"]==contract["table_pages"]*PAGE,"presupuesto de la variante")
    require(raw[3*PAGE:4*PAGE]+raw[5*PAGE:5*PAGE+len(driver)-PAGE]
            ==driver,"driver no coincide con Q35")
    return raw,labels,entries,lengths
