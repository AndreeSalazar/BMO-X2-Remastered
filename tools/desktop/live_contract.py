"""Contrato de la imagen Q35 directa con teclado y pantalla."""
import struct
import capstone as cs

from tools.desktop.display_contract import stack_depth
from tools.platform.platform_contract import PAGE, require


def check_video(ops,l,sequence):
    apps = "service_view" in l
    bad = ("jne","video_map.bad")
    require(l["reader_fx"]==l["stack_bottom"]+512 and l["stack_bottom"]==3*PAGE,
            "FX del lector")
    sequence("video_map",[
        ("mov","rax, qword ptr {}",l["framebuffer_response"]),"test rax, rax",("je","video_map.bad"),
        "cmp qword ptr [rax + 8], 1",bad,"mov rax, qword ptr [rax + 0x10]",
        "test rax, rax",("je","video_map.bad"),"mov rax, qword ptr [rax]",
        "test rax, rax",("je","video_map.bad"),"cmp qword ptr [rax + 8], 0x320",bad,
        "cmp qword ptr [rax + 0x10], 0x258",bad,"cmp qword ptr [rax + 0x18], 0xc80",bad,
        "cmp word ptr [rax + 0x20], 0x20",bad,"cmp dword ptr [rax + 0x22], 0x8100801",bad,
        "cmp word ptr [rax + 0x26], 0x808",bad,"cmp byte ptr [rax + 0x28], 0",bad,
        "mov rax, qword ptr [rax]","sub rax, r11",("jb","video_map.bad"),"test ax, 0xfff",bad,
        "cmp rax, 0x8000000",("jb","video_map.bad"),"mov edx, 0xfea2b000","cmp rax, rdx",
        ("jbe","video_map.search")],"video_map.bad")
    sequence("video_map.bad",["mov al, 0x42","out 0xe9, al",("jmp","domain_stop")],"video_map.search")
    sequence("video_map.search",["mov rcx, r9","mov rdx, qword ptr [r10 + rcx*8 - 8]",
        "cmp qword ptr [rdx], rax",("je","video_map.found"),("loop","video_map.next"),
        ("jmp","video_map.bad")],"video_map.found")
    sequence("video_map.found",["cmp qword ptr [rdx + 0x10], 7",bad,"cmp qword ptr [rdx + 8], 0x1d4c00",
        ("jb","video_map.bad"),"bts rax, 0x3f","or al, 0x1b",("lea","rdi, {}",l["paging_pt"]+(344 if apps else 256)),
        "mov ecx, 0x1d5",bytes.fromhex("48ab"),"add rax, 0x1000",("loop","video_map.fill")]+([] if apps else [
        ("lea","rsi, {}",l["driver_fx"]),("lea","rdi, {}",l["reader_fx"]),
        "mov cl, 0x40",bytes.fromhex("f348a5")])+[("jmp","publish_domain")],"scanline" if apps else "critical_end")
    sequence("pair_gate.reader",["test rdi, rdi",("je","refuse"),
        "cmp rdi, qword ptr [rbp - 0x68]" if apps else ("cmp","rdi, qword ptr {}",l["rx"]),
        ("jne","service_gate" if apps else "scanline")])
    reject = ("jne","pair_gate.invalid")
    if apps:
        sequence("scanline",["add rcx, 4","cmp rdi, rcx",("jne","refuse"),"dec rax","sub rsi, 8",
            "or rax, rsi",("jne","scanline.bad"),"cmp rdx, 0x258",("jb","scanline.copy"),
            ("jmp","pair_gate.invalid"),"imul edi, edx, 0xc80","add rdi, -0x7ffd5000",
            "mov esi, 0x402040","mov ecx, 0x190",bytes.fromhex("f348a5"),("jmp","success")],"reader_loss")
    else:
        sequence("scanline",[("cmp","byte ptr {}, 0",l["closed"]),("jne","refuse"),
            ("mov","rcx, qword ptr {}",l["rx"]),"test rcx, rcx",("je","refuse"),"add rcx, 4",
            "cmp rdi, rcx",("jne","refuse"),"cmp rax, 1",reject,"cmp rsi, 8",reject,
            "cmp rdx, 0x258",("jae","pair_gate.invalid"),"imul edi, edx, 0xc80",
            "add rdi, -0x7ffe0000","mov esi, 0x402040","mov ecx, 0x190",bytes.fromhex("f348a5"),
            ("jmp","success")],"reader_loss")
    for start,end,origin in (("scanline","reader_loss","service_gate" if apps else "pair_gate.reader"),
                             ("video_map","scanline" if apps else "critical_end","check_windows")):
        inbound = [op for op in ops if (op.group(cs.CS_GRP_JUMP) or op.mnemonic in ("loop","call"))
                   and l[start]<=op.operands[0].imm<l[end] and not l[start]<=op.address<l[end]]
        require(len(inbound)==1 and inbound[0].operands[0].imm==l[start]
                and l[origin]<=inbound[0].address<l[origin]+512,"entrada de video")


def user_sites(blob,end):
    cpu = cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    cpu.detail = True
    ops = list(cpu.disasm(blob[:6],0x400000))+list(cpu.disasm(blob[16:end],0x400010))
    require(sum(i.size for i in ops)==end-10,"texto de escritorio")
    edges, writes = {}, []
    for i in ops:
        if i.mnemonic=="call" or i.group(cs.CS_GRP_JUMP):
            require(i.operands[0].type==cs.CS_OP_IMM,"salto indirecto")
            edges[i.address] = i.operands[0].imm
        if i.mnemonic in ("push","call") or any(a.type==cs.CS_OP_MEM and a.access & cs.CS_AC_WRITE
                                                 for a in i.operands):
            writes.append(f"{i.address:x} {i.mnemonic} {i.op_str}")
    require([i.address for i in ops if i.mnemonic=="syscall"]==[0x400003],"puerta de usuario")
    depth = stack_depth(ops,edges,live=True)
    require(depth<=0x402ff8-0x402cc0,"pila invade la fila")
    return dict(stack_bytes=depth,edges=edges,writes=writes,allowed=sorted({i.mnemonic for i in ops}))


def probes(image,l):
    def change(at,raw):
        return image[:at]+raw+image[at+len(raw):]
    # El ELF adverso pide un pitch distinto. Debe parar antes de publicar CR3.
    pitch = image.index(struct.pack("<I",3200),PAGE+l["video_map"],PAGE+l["critical_end"])
    def read(address):
        return change(10*PAGE+16,bytes.fromhex("488b0425")+struct.pack("<I",address))
    return dict(bad_pitch=change(pitch,struct.pack("<I",3204)),reader_dma=read(0x405000),
                reader_video=read(0x80020000))
