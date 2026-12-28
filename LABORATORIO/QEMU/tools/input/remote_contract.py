"""Contrato enlazado de la barrera unica de USB 12."""
from tools.platform.platform_contract import require


def check(l,sequence):
    if "ryzen_dte" in l:
        check_reserve(l,sequence)
    root,ready,done = (l["remote_"+name] for name in ("root","ready","done"))
    require(root==l["resume_end"] and root%8==0 and ready==root+8 and done==root+12
            and done+4==l["state_end"],"estado MP")
    bad = "remote_start.bad"
    halt = "remote_ap.halt"
    sequence("remote_start",[
        ("mov","rsi, qword ptr {}",l["mp_response"]),"test rsi, rsi",("je",bad),
        "cmp qword ptr [rsi + 8], 0",("jne",bad),"cmp qword ptr [rsi + 0x10], 0xc",("jne",bad),
        "mov rsi, qword ptr [rsi + 0x18]","test rsi, rsi",("je",bad),
        ("mov","qword ptr {}, r13",root),"mov ecx, 0xc","xor edx, edx",
        ("lea","r8, {}",l["remote_ap"])],"remote_start.next")
    sequence("remote_start.next",[
        "mov rdi, qword ptr [rsi + rcx*8 - 8]","test rdi, rdi",("je",bad),
        "mov eax, dword ptr [rdi + 4]","cmp eax, 0xc",("jae",bad),"bts edx, eax",("jb",bad),
        "test eax, eax",("je","remote_start.skip"),"xor eax, eax",
        "lock cmpxchg qword ptr [rdi + 0x10], r8",("jne",bad)],"remote_start.skip")
    sequence("remote_start.skip",[("loop","remote_start.next"),("lock or","byte ptr {}, 1",ready),
             "mov ecx, 0x1000000"],"remote_start.wait")
    sequence("remote_start.wait",["pause",("cmp","dword ptr {}, 0xfff",ready),
             ("je","publish_domain"),("loop","remote_start.wait")],bad)
    sequence(bad,[("jmp","domain_stop")],"remote_ap")
    sequence("remote_ap",["cli","cld","mov eax, 1","cpuid","shr ebx, 0x18",("je",halt),
        "cmp ebx, 0xc",("jae",halt),"cmp ebx, dword ptr [rdi + 4]",("jne",halt),
        "mov rax, cr0","test eax, 0x10000",("je",halt),"mov rax, cr4","test eax, 0x21080",("jne",halt),
        ("mov","rax, qword ptr {}",root),"mov cr3, rax",("lock bts","dword ptr {}, ebx",ready),
        ("jb",halt),"mov ecx, 0x40000000"],"remote_ap.wait")
    sequence("remote_ap.wait",["test cl, cl",("jne","remote_ap.poll"),"pause"],"remote_ap.poll")
    strict = "finish16" in l
    abort = [("test","byte ptr {}, 0x80",done+3),("jne",halt)] if strict else []
    sequence("remote_ap.poll",[*abort,("test","byte ptr {}, 1",done),
        ("jne","remote_ap.flush"),("loop","remote_ap.wait")],halt)
    sequence(halt,["hlt",("jmp",halt)],"remote_ap.flush")
    identity = [("bt","dword ptr {}, ebx",ready),("jae",halt)] if strict else []
    sequence("remote_ap.flush",[*identity,("lea","rdi, {}",l["client_pt"]+(0 if strict else 24)),
        "xor eax, eax","mov ecx, 9" if strict else "mov ecx, 6",
        "repe scasq rax, qword ptr [rdi]",("jne",halt),"mov rax, cr3","mov cr3, rax"],"remote_ap.ack")
    sequence("remote_ap.ack",[("lock bts","dword ptr {}, ebx",done),("jmp",halt)],"remote_close")
    if strict:
        check_final(l,sequence,ready,done)
        return
    sequence("remote_close",[("lea","rdi, {}",done),"cmp dword ptr [rdi], 0x1fff",
        ("je","ledger_close"),"xor eax, eax","push 1","pop rdx","lock cmpxchg dword ptr [rdi], edx",
        ("jne","domain_stop"),"mov ecx, 0x1000000"],"remote_close.wait")
    sequence("remote_close.wait",["pause","cmp dword ptr [rdi], 0xfff",("je","remote_close.seal"),
        ("loop","remote_close.wait"),("jmp","domain_stop")],"remote_close.seal")
    sequence("remote_close.seal",["or byte ptr [rdi + 1], 0x10",("jmp","ledger_close")],"critical_end")


def check_final(l,seq,ready,done):
    abort = ("jne","remote_close.abort")
    seq("channel_close",[("jmp","ledger_close")],"clear_channel")
    seq("clear_channel",["xor eax, eax",("lea","rdi, {}",l["tx"]),"mov ecx, 4",
        bytes.fromhex("f348ab"),("mov","byte ptr {}, al",l["full"]),
        ("lea","rdi, {}",l["saved_pt"]),"mov ecx, 6",bytes.fromhex("f348ab"),
        ("jmp","terminal")],"restart")
    seq("terminal.empty",[("lea","rdi, {}",l["client_pt"]),"xor eax, eax","mov ecx, 9",
        bytes.fromhex("f348ab"),"mov rax, cr3","mov cr3, rax",("mov","byte ptr {}, 0",l["paused"]),
        "mov dword ptr [0xffffffff8000f320], 0x10031","mov dword ptr [0xffffffff8000f380], 0",
        "mov dword ptr [0xffffffff80010140], 0",("jmp","remote_close")],"finish16")
    seq("finish16",["mov al, 0x5a","out 0xe9, al",("jmp","domain_stop.halt")],"schedule")
    seq("remote_close",[("lea","rdi, {}",done),"xor eax, eax","mov edx, 1",
        "lock cmpxchg dword ptr [rdi], edx",abort,"mov ecx, 0x100000"],"remote_close.wait")
    seq("remote_close.wait",["pause","cmp dword ptr [rdi], 0xfff",("je","remote_close.complete"),
        ("loop","remote_close.wait")],"remote_close.abort")
    seq("remote_close.abort",["lock bts dword ptr [rdi], 0x1f",("jmp","domain_stop")],"remote_close.complete")
    seq("remote_close.complete",[("cmp","dword ptr {}, 0xfff",ready),abort,
        ("cmp","qword ptr {}, 0x40",l["dma_receipt"]),abort,
        ("cmp","byte ptr {}, 1",l["closed"]),abort],"remote_close.seal")
    seq("remote_close.seal",["or byte ptr [rdi + 1], 0x10",("jmp","reset_only")],"critical_end")


def check_reserve(l,sequence):
    # El tamano en los bits bajos de la base publicada debe seguir en cero.
    # No exponer el resto de la reserva al IOMMU ni al lector.
    sequence("domain_launch",[
        ("cmp","byte ptr {}, 3",l["spin_probe"]),("jne","prepare_client"),
        ("cmp","qword ptr {}, 0x10003",l["domain_handle"]),("jne","domain_stop"),
        ("cmp","qword ptr {}, 0",0xc018),("jne","domain_stop"),
        "lea rax, [r14 + 0x10000]",("mov","qword ptr {}, rax",0xc000),
        ("cmp","qword ptr {}, rax",0xc000),("jne","domain_stop")])
    pt = l["client_pt"]
    sequence("map_reader",[
        ("lea","rdi, {}",pt+24),"xor eax, eax","mov ecx, 6",bytes.fromhex("f348ab"),
        "mov rax, cr3","lea rdx, [rax + 0x31005]",("mov","qword ptr {}, rdx",pt),
        "add rdx, 0x1002","bts rdx, 0x3f",("mov","qword ptr {}, rdx",pt+16),"mov cr3, rax"])
    sequence("domain_ready",[
        ("mov","qword ptr {}, 0",pt),"lea rax, [r14 + 0xc005]",("mov","qword ptr {}, rax",pt+24),
        "lea rax, [r14 + 0xe005]",("mov","qword ptr {}, rax",pt+32),"add rax, 0x27002",
        ("cmp","byte ptr {}, 1",l["generation"]),("je","domain_ready.first"),
        "add rax, 0x3000"],"domain_ready.first")
