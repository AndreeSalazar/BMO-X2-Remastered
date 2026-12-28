"""Propiedades del perfil de servicios e input_bridge en un solo ELF."""
import struct
from tools.platform.platform_contract import PAGE, require

FAULTS = ("loan_write", "other_loan", "worker_bar", "worker_ud",
          "worker_spin", "wrong_reply", "worker_usb")


def observe(m, case, row, labels):
    # Muestra en reposo o al cierre, sin depender solo del testigo de Rust.
    if "completion" not in row:
        return
    base = int(row["completion"]["address"], 16) - PAGE - 504
    def memory(offset, size):
        require(0 < base <= 0x100000000 - 30*PAGE, "base del ELF")
        m.command("pmemsave", val=base+offset, size=size, filename="services.bin")
        data = (case/"services.bin").read_bytes()
        require(len(data)==size, "captura corta")
        return data
    m.command("stop")
    try:
        slots=struct.unpack("<6Q",memory(labels["service_slots"],48))
        pool=memory(25*PAGE,4*PAGE)
        view=struct.unpack("<5Q",memory(23*PAGE+128,40))
        require(not any(slots[4:]), "turno residual")
        if not row.get("sent"):
            require(not slots[1] and not slots[3] and not any(pool), "prestamos vivos tras cierre")
            row["services"]=dict(active=0,clean=4)
            return
        mode=FAULTS.index(case.name)+1 if case.name in FAULTS else 0
        require(view[4]==mode,"control de servicio")
        if mode in (1,2,3):
            address, = struct.unpack("<Q",memory(labels["last_fault"],8))
            require(address==(0x404000,0x405000,0x406000)[mode-1],"direccion de fallo")
            row["service_cr2"]=hex(address)
        for i in range(2):
            key=slots[2*i]
            require(key==view[i] and key & 65535 == 16+i and key>>16 in (2,3,4)
                    and slots[2*i+1]==((1<<63)|base+(26+2*i)*PAGE|7),"prestamo por instancia")
            values=struct.unpack_from("<1024Q",pool,2*i*PAGE)
            require(values[0]==view[i+2] and values[512]==key and values[-1]==~key & (2**64-1)
                    and not any(values[513:-1]),"pila o prestamo mezclado")
        require(view[2]+view[3]>0, "sin entrega a trabajadores")
        if mode:
            require(view[:4]==(0x30010,0x20011,2,3), "reinicio sin progreso del vecino")
        row["services"]=dict(active=2,handles=list(view[:2]),deliveries=list(view[2:4]),fault=mode)
    finally:
        m.command("cont")


def check_mapping(l, ops, sequence):
    # La comprobacion de la extension precede incluso al borrado de las PT.
    apps = "service_view" in l
    size = (42 if apps else 30)*PAGE
    begin, = [i.address for i in ops if i.mnemonic=="mov" and i.op_str==f"eax, {2**32-size:#x}"]
    require(l["install_paging_root"]<begin<l["install_early_tables"], "limite de imagen")
    sequence(begin, [f"mov eax, {2**32-size:#x}", "cmp r14, rax", ("ja","install_paging_root.bad_map"),
        "mov rax, r12", "sub rax, r14", f"cmp rax, {size:#x}", ("jb","install_paging_root.bad_map"),
        ("lea","rdi, {}",l["paging_root"]), "xor eax, eax", "mov ecx, 0xe00", b"\xf3\x48\xab"])
    aux, pool, count = (41,23,18) if apps else (29,25,4)
    sequence("domain_map", [f"lea rax, [r14 + {aux*PAGE+1:#x}]",
        ("mov","qword ptr {}, rax",l["paging_pt"]+aux*8), ("lea","rdi, {}",l["paging_pt"]+pool*8),
        f"lea rax, [r14 + {pool*PAGE+3:#x}]", "bts rax, 0x3f", "mov ecx, "+("0x12" if apps else "4")], "domain_map.pool")
    sequence("domain_map.pool", [b"\x48\xab", "add rax, 0x1000", ("loop","domain_map.pool"),
        ("lea","rsi, {}",l["driver_fx"]), ("lea","rdi, {}",3*PAGE), "mov ecx, 0x40",
        b"\xf3\x48\xa5","sub rsi, 0x200","mov cl, 0x40",b"\xf3\x48\xa5",
        ("cmp","qword ptr {}, 0x10003",l["domain_handle"]), ("jne","domain_stop"), ("jmp","inventory")])
    if apps:
        from tools.desktop.apps_contract import check_loans
        return check_loans(l,ops,sequence)
    sequence("channel_close", [("lea","rbp, {}",l["tx"]+112),"xor eax, eax",
        ("mov","qword ptr {}, rax",l["service_slots"]+8), ("mov","qword ptr {}, rax",l["service_slots"]+24),
        "mov rdi, 0xffffffff80019000", "mov ecx, 0x800", b"\xf3\x48\xab", ("jmp","ledger_close")],
        "clear_channel")
    sequence("service_drop", ["xor eax, eax", ("lea","rdi, {}",l["client_pt"]+16),
        "mov ecx, 4", b"\xf3\x48\xab", "mov edi, dword ptr [rbp + 8]", "mov qword ptr [rbp + 8], rax",
        "mov rcx, cr3", "mov cr3, rcx", "sub edi, ecx", "and edi, 0x2000", "add rdi, -0x7ffe7000",
        "mov ecx, 0x400", b"\xf3\x48\xab","xor r9d, r9d"],"service_resume")
    sequence("service_gate.run", [("mov","qword ptr {}, rbp",l["active_service"]),
        ("mov","byte ptr {}, 3",l["owner"]), "mov rcx, qword ptr [0xffffffff800100f0]",
        "add rcx, 0x4c4b40", ("jb","domain_stop"), ("mov","qword ptr {}, rcx",l["service_due"]),
        "mov rax, qword ptr [rbp + 8]", ("mov","qword ptr {}, 0",l["client_pt"]+40),
        "sub rax, 2", ("mov","qword ptr {}, rax",l["client_pt"]+32), "sub rax, 0xffe",
        ("mov","qword ptr {}, rax",l["client_pt"]+16),"mov rax, cr3","mov cr3, rax",
        ("fxrstor64","ptr {}",3*PAGE),"add rdi, 0x10","mov rsi, rdx",
        ("lea","rsp, {}",l["stack_top"]-2048),("jmp","worker_frame")],"service_tick")
    sequence("service_tick", ["mov rax, qword ptr [0xffffffff800100f0]",
        ("cmp","rax, qword ptr {}",l["service_due"]),("jb","schedule.same"),
        ("jmp","service_late")],"service_reply")
    sequence("service_reply", ["mov rcx, qword ptr [0xffffffff800100f0]",
        ("cmp","rcx, qword ptr {}",l["service_due"]), ("jae","service_late"),
        "dec rax","dec rsi","or rax, rsi",("jne","service_fault"),
        ("mov","rbp, qword ptr {}",l["active_service"]),"sub rdi, 0x10",
        "cmp qword ptr [rbp], rdi", ("jne","service_fault"),"xor r8d, r8d","mov r9, rdx",
        ("jmp","service_resume")],"service_late")


def check_tasks(image, l, ops, fresh, touches):
    apps = "service_view" in l
    span = 48 if apps else 32
    require(l["service_pool"]==(23 if apps else 25)*PAGE and l["stack_bottom"]==3*PAGE
            and l["reader_fx"]==3*PAGE+512 and l["stack_top"]==4*PAGE
            and l["service_slots"]==l["driver_fx"]+512
            and l["active_service"]==l["service_slots"]+span and l["service_due"]==l["active_service"]+8
            and not any(image[PAGE+l["service_slots"]:PAGE+l["service_slots"]+span+16]), "reserva de servicios")
    require(len(fresh)==17 and fresh[0].op_str=="eax, eax" and touches(fresh[1],"paused")
            and touches(fresh[2],"reader_budget") and fresh[3].op_str=="edi, 0x402000"
            and fresh[4].op_str=="ecx, 0x200" and fresh[5].mnemonic=="rep stosq"
            and touches(fresh[6],"reader_fx") and touches(fresh[7],"stack_bottom")
            and fresh[8].op_str=="cl, 0x40" and fresh[9].mnemonic=="rep movsq","recrear gestor")
    if apps:
        require(l["service_view"]==l["service_slots"]+40,"ubicacion del prestamo")
        return
    gate=[i for i in ops if l["service_gate"]<=i.address<l["service_gate.no"]]
    require(len(gate)==35 and gate[3].operands[0].imm==l["service_gate.no"] and gate[2].op_str=="rax, 1"
            and gate[5].op_str=="ebx, 1" and gate[6].op_str=="ebp, ebx, 0x10"
            and gate[7].operands[1].imm+0x80000000==l["service_slots"] and touches(gate[10],"rx")
            and gate[14].op_str=="rdi, rcx" and gate[19].op_str=="word ptr [rbp + 2], -1"
            and gate[20].mnemonic=="je" and gate[21].mnemonic=="inc"
            and gate[27].op_str=="rcx, [rax + rbx + 0x15007]" and gate[28].op_str=="rcx, 0x3f"
            and gate[31].disp+0x80000000==l["client_pt"]+32 and gate[32].op_str=="cr3, rax",
            "fabrica, generacion o publicacion")
    require(sum(i.mnemonic=="stosq" and l["domain_ready"]<i.address<l["driver_frame"]
                for i in ops)==6, "seis hojas del driver")
