; Q35 de prueba: el driver conserva su PD; Doom tiene otra PD en CPL3.
; Todavia se usa el CR3 de Limine. R13/R14 y los grants USB no cambian.
extern doom_end, doom_pd_delta
section .text
doom_map:
%ifdef DOOM_REAL_CLOCK
    extern doom_end_delta, doom_pts_delta
    lea rax, [r14+doom_end_delta]
%else
    lea rax, [doom_end]
    sub rax, H
    add rax, r14
%endif
    cmp rax, 256*1024*1024
    ja domain_stop
    mov rcx, cr3
    cmp rax, rcx
    ja domain_stop
    lea rax, [r14+9*PAGE+3]
    bts rax, 63
    mov [paging_pt+23*8], rax
    lea rax, [r14+11*PAGE+7]
    mov [doom_pd+2*8], rax
    lea rsi, [doom_desc]
    lea r8, [doom_pts]
%ifdef DOOM_REAL_CLOCK
    lea r9, [r14+doom_pts_delta]
%else
    mov r9, r8
    sub r9, H
    add r9, r14
%endif
    lea r10, [doom_pd]
    mov r11d, 6
.segment:
    lodsq
    mov rdi, rax
    lodsq
%ifdef DOOM_REAL_CLOCK
    lea rdx, [r14+rax]
%else
    sub rax, H
    add rax, r14
    mov rdx, rax
%endif
    lodsq
    mov rcx, rax
    lodsq
    or rdx, rax
.page:
    mov rax, rdi
    shr rax, 9
    cmp eax, 49
    jae domain_stop
    mov rbx, rax
    shl rbx, 12
    lea rbx, [rbx+r9+7]
    mov [r10+rax*8], rbx
    cmp qword [r8+rdi*8], 0
    jne domain_stop
    mov [r8+rdi*8], rdx
    add rdx, PAGE
    inc rdi
    loop .page
    dec r11d
    jnz .segment
    lea rsi, [driver_fx]
    lea rdi, [reader_fx]
    mov ecx, 64
    rep movsq
    jmp publish_domain

section .aux
doom_validate_ip:
    sub rax, DOOM_ENTRY_LO
    cmp rax, DOOM_ENTRY_BYTES
    jae schedule.bad
    bt dword [abs 0x06000000], eax
    jnc schedule.bad
    jmp schedule.doom_ip_ok
