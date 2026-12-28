"""Contrato del puerto Q35, su unico cliente y las cuatro paginas de DTE."""
from tools.platform.platform_contract import PAGE, require


def check_bridge(ops, labels, sequence):
    read = ("call", "pci_read")
    fail = ("jne", "find_usb.bad")
    bad = ("je", "find_usb.bad")
    port, window = labels["bridge_selector"], labels["bridge_window"]
    usb = labels["pci_device"]
    require(port == labels["resume_end"] and window == port+4 == labels["state_end"]-4,
            "estado del puente")
    sequence("find_usb.scan", [
        "mov eax, ebx", read, "cmp ax, -1", ("je", "find_usb.next"), "mov edi, eax",
        "lea eax, [rbx + 0xc]", read, "shr eax, 0x10", "and al, 0x7f", "mov ebp, eax",
        "lea eax, [rbx + 8]", read, "shr eax, 8", "cmp ebx, 0x80010000",
        ("jae", "find_usb.child"), "test bpl, bpl", ("jne", "find_usb.port"),
        "cmp eax, 0xc0330", bad, "cmp edi, 0xd1b36", bad], "find_usb.next")
    sequence("find_usb.next", ["add ebx, 0x100", "cmp ebx, 0x80020000", ("jb", "find_usb.scan"),
        ("mov", "ebx, dword ptr {}", usb), "test ebx, ebx", ("jne", "find_usb.route")], "find_usb.bad")
    sequence("find_usb.bad", ["mov al, 0x50", "out 0xe9, al", ("jmp", "domain_stop")], "find_usb.child")
    sequence("find_usb.child", ["cmp ebx, 0x80010000", fail, ("cmp", "dword ptr {}, 0", port), bad,
        "test bpl, bpl", fail, "cmp edi, 0xd1b36", fail, "cmp eax, 0xc0330", fail,
        ("mov", "dword ptr {}, ebx", usb), ("jmp", "find_usb.next")], "find_usb.port")
    sequence("find_usb.port", ["cmp bpl, 1", fail, "cmp edi, 0xc1b36", fail, "cmp eax, 0x60400", fail,
        ("cmp", "dword ptr {}, 0", port), fail, ("mov", "dword ptr {}, ebx", port),
        "lea eax, [rbx + 0x18]", read, "and eax, 0xffffff", "cmp eax, 0x10100", fail,
        "lea eax, [rbx + 0x20]", read, "test eax, 0xf000f", fail,
        ("mov", "dword ptr {}, eax", window), ("jmp", "find_usb.next")], "find_usb.reject")
    reject = ("jne", "bridge_route.reject")
    sequence(labels["pci_read"]-5, [("jmp", "bridge_route")], "pci_read")
    sequence("bridge_route", ["shr rax, 0x14", ("mov", "edx, dword ptr {}", window),
        "mov ecx, edx", "shr edx, 0x14", "cmp rax, rdx", ("ja", "bridge_route.reject"),
        "movzx ecx, cx", "shr ecx, 4", "cmp eax, ecx", ("jb", "bridge_route.reject"),
        "mov r12d, ebx", "shr r12d, 8", "movzx r12d, r12w", ("mov", "edi, dword ptr {}", port),
        "lea eax, [rdi + 4]", read, "and al, 6", "cmp al, 6", reject,
        "lea eax, [rdi + 0x3c]", read, "cmp ah, 1", reject, ("cmp", "al, byte ptr {}", labels["irq_line"]),
        reject, ("jmp", "check_ivrs")], "bridge_route.reject")
    sequence("bridge_route.reject", [("jmp", "find_usb.bad")],
             "aux_end" if "service_gate" in labels else "critical_end")
    invalid = ("jne", "check_ivrs.bad")
    short = ("jb", "check_ivrs.bad")
    sequence("check_ivrs.record", ["cmp ecx, 4", short, "cmp byte ptr [rsi], 2",
        ("je", "check_ivrs.select"), "cmp byte ptr [rsi], 3", ("jne", "check_ivrs.special"),
        "cmp ecx, 8", short, "movabs rax, 0x1ff0400010003", "cmp qword ptr [rsi], rax",
        invalid, "bts ebx, 1", short, ("jmp", "check_ivrs.wide")], "check_ivrs.special")
    sequence("check_ivrs.special", ["cmp byte ptr [rsi], 0x48", invalid, "cmp ecx, 8", short,
        "movabs rax, 0x100a00000000048", "cmp qword ptr [rsi], rax", invalid,
        "sub ecx, 4", "add rsi, 4", ("jmp", "check_ivrs.skip")], "check_ivrs.bad")
    sequence("check_ivrs.select", ["cmp byte ptr [rsi + 2], 0", invalid,
        ("mov", "al, byte ptr {}", port+1), "cmp byte ptr [rsi + 1], al", ("jne", "check_ivrs.skip"),
        "cmp byte ptr [rsi + 3], 0", invalid, "bts ebx, 0", short], "check_ivrs.skip")
    sequence("check_ivrs.skip", ["add rsi, 4", "sub ecx, 4", short, ("jne", "check_ivrs.record"),
        "cmp ebx, 3", invalid, "inc edi", "cmp edi, 0x11", ("je", "check_ivrs.block"),
        "test ebp, ebp", invalid])
    bases = [i.address for i in ops if i.mnemonic == "lea" and i.op_str == "rax, [r14 + 0x10003]"]
    require(len(bases) == 1 and labels["domain_launch"] < bases[0] < labels["submit_dma"], "DTE de 16 KiB")
    sequence(bases[0], ["lea rax, [r14 + 0x10003]", ("mov", "qword ptr {}, rax", 12*PAGE),
        ("cmp", "qword ptr {}, rax", 12*PAGE), ("jne", "domain_stop")])
    sequence(labels["check_windows.receipt"]+8, ["shl r12d, 5", ("lea", "rdi, {}", labels["devices"]),
        "lea rax, [r14 + 0x14203]", "bts rax, 0x3d", "bts rax, 0x3e",
        "mov qword ptr [rdi + r12], rax", "mov qword ptr [rdi + r12 + 8], 1",
        "add rax, 0xdfe", ("mov", "qword ptr {}, rax", labels["io_pt"]+8)])
