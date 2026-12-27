; CPL3 only: check read-only fixture, call Rust, write a local witness.
bits 64
default rel
section .text.entry
global red_entry,red_done
extern red_guest
red_entry:
    cmp edi, 0x4c0000
    jne .bad
    cmp esi, 1
    jne .bad
    movzx edi, byte [rdi]
    call red_guest
    jmp .save
.bad:
    mov eax, 0x500
.save:
    mov [rel red_witness], rax
red_done:
    ud2
section .data
global red_witness
red_witness: dq 0
