"""Comprobar los prestamos en el ELF, incluidos permisos, plazos y borrados."""
import struct
from tools.platform.platform_contract import PAGE, require


def check_loans(l,ops,sequence):
    pt = l["client_pt"]
    slot = l["service_slots"]
    view = l["service_view"]
    no = ("jne","service_gate.no")
    bad = ("jne","service_fault")
    wipe = bytes.fromhex("f348ab")
    require(l["owner"]==l["tx"]-6 and l["closed"]==l["tx"]-5,"estado compacto")
    sequence("service_gate",["cmp byte ptr [rbp - 0x75], 0",no,("mov","rcx, qword ptr {}",l["rx"]),
        "test rcx, rcx",("je","service_gate.no"),"cmp dil, 9",("je","scanline"),"dec rax",no,
        "mov ebx, edi","and ebx, 0xf","cmp bl, 9",("jae","service_gate.no"),
        f"lea rbp, [rbx*4 - {0x80000000-slot:#x}]","cmp byte ptr [rbp], 0",("jne","service_gate.live"),
        "lea rcx, [rcx + rbx + 0x2b]","cmp rdi, rcx",no,"dec rsi","or rsi, rdx",no,
        "cmp word ptr [rbp + 2], -1",("je","service_gate.no"),"inc word ptr [rbp + 2]",
        "add bl, 0x10","mov byte ptr [rbp], bl","mov edx, dword ptr [rbp]",("jmp","return_pair")],
        "service_gate.no")
    sequence("service_gate.no",[("jmp","refuse")],"service_gate.live")
    sequence("service_gate.live",["mov ecx, dword ptr [rbp]","cmp rdi, rcx",no,
        ("fxsave64","ptr {}",l["reader_fx"]),"dec rsi",("je","service_gate.run"),"dec rsi",no,
        "test rdx, rdx",no,"xor r8d, r8d",("jmp","service_drop")],"service_gate.run")
    sequence("service_gate.run",[("mov","qword ptr {}, rbp",l["active_service"]),
        ("mov","byte ptr {}, 3",l["owner"]),"mov rcx, qword ptr [0xffffffff800100f0]",
        "add rcx, 0x4c4b40",("jb","domain_stop"),("mov","qword ptr {}, rcx",l["service_due"]),
        "mov rcx, cr3","shl ebx, 0xd","lea rax, [rbx + rcx + 0x13005]","bts rax, 0x3f",
        ("mov","qword ptr {}, rax",view),"add rax, 2",("mov","qword ptr {}, rax",pt+32),
        "sub rax, 0x1000",("mov","qword ptr {}, rax",pt+16),"mov cr3, rcx",
        ("fxrstor64","ptr {}",3*PAGE),"add rdi, 0x10","mov rsi, rdx",
        ("lea","rsp, {}",l["stack_top"]-2048),("jmp","worker_frame")],"service_tick")
    sequence("service_tick",["mov rax, qword ptr [0xffffffff800100f0]",
        ("cmp","rax, qword ptr {}",l["service_due"]),("jb","schedule.same"),
        ("jmp","service_late")],"service_reply")
    sequence("service_reply",["mov rcx, qword ptr [0xffffffff800100f0]",
        ("cmp","rcx, qword ptr {}",l["service_due"]),("jae","service_late"),"dec rax",
        "dec rsi","or rax, rsi",bad,("mov","rbp, qword ptr {}",l["active_service"]),
        "sub rdi, 0x10","mov eax, dword ptr [rbp]","cmp rax, rdi",bad,
        "xor r8d, r8d","mov r9, rdx",("jmp","service_resume")],"service_late")
    sequence("service_late",["mov r8, 0xfffffffffffffffb",("jmp","service_fail")],"service_fault")
    sequence("service_fault",["mov r8, 0xfffffffffffffffa",
        ("mov","rbp, qword ptr {}",l["active_service"])],"service_drop")
    sequence("service_drop",["xor eax, eax",("mov","qword ptr {}, rax",view),
        ("mov","qword ptr {}, rax",pt+16),("mov","qword ptr {}, rax",pt+32),
        "mov rcx, cr3","mov cr3, rcx","movzx edi, byte ptr [rbp]","mov byte ptr [rbp], al",
        "and edi, 0xf","shl edi, 0xd","add rdi, -0x7ffe9000","mov ecx, 0x400",wipe,
        "xor r9d, r9d"],"service_resume")
    sequence("service_resume",["xor eax, eax",("mov","qword ptr {}, rax",l["active_service"]),
        ("mov","qword ptr {}, rax",l["service_due"]),("lea","rbp, {}",l["tx"]+112),
        "mov byte ptr [rbp - 0x76], 3",("jmp","map_reader")],"service_done")
    sequence("service_done",[("lea","rsp, {}",l["stack_top"]-640),"mov rax, r8","mov rdx, r9",
        ("jmp","return_pair")],"critical_end")
    sequence("map_reader",[("lea","rdi, {}",pt+24),"xor eax, eax","mov ecx, 6",wipe,
        "mov rax, cr3","lea rdx, [rax + 0xe005]",("mov","qword ptr {}, rdx",pt),
        "lea rcx, [rdx + 0x3000]",("mov","qword ptr {}, rcx",pt+8),"add rdx, 0x1002",
        "bts rdx, 0x3f",("mov","qword ptr {}, rdx",pt+16),("mov","rdx, qword ptr {}",view),
        ("mov","qword ptr {}, rdx",pt+32),"mov cr3, rax","cmp byte ptr [rbp - 0x76], 3",
        "mov byte ptr [rbp - 0x76], 2",("fxrstor64","ptr {}",l["reader_fx"]),("je","service_done")])
    sequence("to_driver",[("fxsave64","ptr {}",l["reader_fx"]),"mov rax, cr3","xor edx, edx",
        ("mov","qword ptr {}, rdx",pt),("mov","qword ptr {}, rdx",pt+8)])
    sequence("channel_close",[("lea","rbp, {}",l["tx"]+112),"xor eax, eax",
        ("mov","qword ptr {}, rax",view),("lea","rdi, {}",slot),"mov ecx, 9",
        "mov byte ptr [rdi], al","add rdi, 4",("loop","channel_close.close"),
        "mov rdi, 0xffffffff80017000","mov ecx, 0x2400",wipe,("jmp","ledger_close")],"clear_channel")
    require(sum(i.mnemonic=="stosq" and l["domain_ready"]<i.address<l["driver_frame"]
                for i in ops)==6,"seis hojas del driver")


def probes(image,l):
    def change(at,raw):
        return image[:at]+raw+image[at+len(raw):]
    pitch = image.index(struct.pack("<I",3200),l["video_map"]-9*PAGE,l["scanline"]-9*PAGE)
    entry = l["app_worker"]
    require(entry>=16 and entry+16<=7168 and entry%PAGE<=PAGE-16,"punto de control")
    at = entry+(10 if entry<PAGE else 12)*PAGE
    def read(addr):
        return bytes.fromhex("488b0425")+struct.pack("<I",addr)
    # Parar con IF=0 antes de entregar cada marco y fotografiar las 512 PTE.
    require(image[PAGE+l["service_tick"]-5]==0xe9,"salto al marco")
    # Copia de control. Rechazar la fila 300 durante el primer cuadro.
    bound = image.index(struct.pack("<I",600),l["scanline"]-9*PAGE,l["scanline.copy"]-9*PAGE)
    return dict(half_frame=change(bound,struct.pack("<I",300)),
                worker_map=change(PAGE+l["service_tick"]-5,b"\xf4"),
                manager_map=change(PAGE+l["service_done"],b"\xf4"),
                bad_pitch=change(pitch,struct.pack("<I",3204)),
                reader_video=change(10*PAGE+16,read(0x8002b000)),
                worker_dma=change(at,read(0x405000)),
                worker_spin=change(at,bytes.fromhex("ebfe")),
                worker_reply=change(at,bytes.fromhex("4883c701be0100000089f1e9")+struct.pack("<i",-entry-16)))
