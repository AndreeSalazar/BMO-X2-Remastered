"""Limites de la rama observada en el ELF de laboratorio."""
from tools.platform.platform_contract import PAGE


def mutations(image, modules):
    controls = {}
    for name, mod in modules.items():
        pos = mod["offset"]
        pos += PAGE if pos < PAGE else -9*PAGE
        blob = bytearray(image)
        blob[pos] ^= 1
        controls["mutation_"+name] = bytes(blob)
    return controls


def check_branch(l, seq):
    read = ("call","pci_read")
    stop = ("jne","domain_stop")
    bad = ("jne","scan15.bad")
    reject = ("jne","find_usb.reject")
    seq("find_usb.route", ["cmp bh, 0x28",reject,("cmp","dword ptr {}, 1",l["branch_pass"]),reject])
    seq("pci_read", ["mov dx, 0xcf8","out dx, eax","mov dx, 0xcfc","in eax, dx","ret"],"check_ivrs")
    seq("branch15", ["xor r8d, r8d",("jmp","scan15")],"reset_gate")
    seq("reset_gate", [("jmp","refuse")],"reset_only")
    seq("reset_only", [("cmp","qword ptr {}, 0",14*PAGE+8),stop,
        ("cmp","dword ptr {}, 0x1fff",l["remote_done"]),stop,"mov r8d, 1"],"scan15")
    seq("scan15", [("cmp","dword ptr {}, r8d",l["branch_pass"]),stop,
        "mov ebx, 0x80003000",("lea","rsi, {}",l["branch_records"]),
        "mov edi, 8","xor ebp, ebp"],"scan15.read")
    seq("scan15.read", ["mov eax, ebx",read,"cmp ebx, 0x80003000",("je","scan15.port"),
        "cmp edi, 4",("ja","scan15.absent"),"cmp edi, 2",("je","scan15.absent"),
        "mov ecx, 0x51b36","cmp edi, 3",("jne","scan15.model"),"mov ecx, 0xd1b36"],"scan15.model")
    seq("scan15.model", ["cmp eax, ecx",bad,"lea eax, [rbx + 0xc]",read,"test eax, 0x7f0000",bad,
        "lea eax, [rbx + 8]",read,"shr eax, 8","cmp edi, 3",("je","scan15.xhci"),
        "cmp eax, 0xff00",bad,("jmp","scan15.save")],"scan15.xhci")
    seq("scan15.xhci", ["cmp eax, 0xc0330",bad,"lea eax, [rbx + 0x10]",read,
        "cmp eax, 0x81000004",bad,"lea eax, [rbx + 0x14]",read,"test eax, eax",bad,
        ("jmp","scan15.save")],"scan15.bad")
    seq("scan15.bad", ["mov al, 0x42","out 0xe9, al",("jmp","domain_stop")],"scan15.port")
    seq("scan15.port", ["cmp eax, 0xc1b36",bad,"lea eax, [rbx + 8]",read,
        "shr eax, 8","cmp eax, 0x60400",bad,"lea eax, [rbx + 0xc]",read,"and eax, 0x7f0000",
        "cmp eax, 0x10000",bad,"lea eax, [rbx + 0x18]",read,"and eax, 0xffffff",
        "cmp eax, 0x10100",bad],"scan15.save")
    seq("scan15.save", ["bts ebp, edi","lea eax, [rbx + 0x3c]",read,
        "shl eax, 0x10","mov ecx, eax","lea eax, [rbx + 4]",read,"cmp ax, -1",
        ("je","scan15.bad"),"mov cx, ax","test r8d, r8d",("jne","scan15.compare"),
        "mov dword ptr [rsi], ecx"],"scan15.compare")
    seq("scan15.compare", ["cmp dword ptr [rsi], ecx",bad,"add rsi, 4","cmp edi, 8",
        ("jne","scan15.advance"),"mov ebx, 0x80010000","xor edi, edi",("jmp","scan15.read")],
        "scan15.absent")
    seq("scan15.absent", ["cmp eax, -1",bad],"scan15.advance")
    seq("scan15.advance", ["add ebx, 0x100","inc edi","cmp edi, 0x100",("jb","scan15.read"),
        "cmp ebp, 0x11b",bad,("inc","dword ptr {}",l["branch_pass"]),"test r8d, r8d",
        ("jne","finish16" if "finish16" in l else "terminal"),"mov ebx, 0x80003000",("jmp","find_usb.next")],"enqueue")
    seq("reader_loss",[("cmp","byte ptr {}, 2",l["owner"]),stop,("jmp","domain_fault")],"rebuild_reader")
    seq("rebuild_reader",[("jmp","terminal")],"aux_end")
