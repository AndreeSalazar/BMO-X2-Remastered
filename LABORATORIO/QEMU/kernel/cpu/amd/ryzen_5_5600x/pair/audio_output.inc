; Q35 TCG. Un lote finito del servicio Rust, no audio de placa.
%define POUT (H+128*PAGE)
%define POUT_PT (POUT+2*PAGE)
%define POUT_CMD (POUT+3*PAGE)
%define POUT_BDL (POUT+4*PAGE)
%define POUT_ZERO (POUT+5*PAGE)
%define POUT_STATUS (POUT+6*PAGE)
%define POUT_VI (H+136*PAGE)
%define POUT_TAIL (H+138*PAGE)
%define POUT_ACCFG 0x8000d800
%define POUT_RID 0xd8
extern pair_out

pair_out_map:
    lea rax, [pair_out]
    sub rax, H
    add rax, rbx
    or ax, 3
    bts rax, 63
    lea rdi, [pt+128*8]
    mov ecx, 7
.pages:
    stosq
    add rax, PAGE
    loop .pages
    mov rax, 0x80000000fed8001b
    mov [pt+136*8], rax
    add rax, 0x2000
    mov [pt+138*8], rax
    ret

pair_out_dispatch:
    cmp rax, 1
    jne channel
%ifdef PAIR_AC97_RESTART
    cmp rsi, 6
    je pair_out_service_state
%endif
    cmp rsi, 4
    jne channel
    cmp dword [r9+TAG], 4
    jne denied
    cmp dword [r9+ACCESS], 0x01030001
    jne denied
    cmp rdi, [r9+TOKEN]
    jne denied
    test rdx, rdx
    jnz invalid
%ifdef PAIR_AC97_RESTART
    cmp byte [abs POUT_STATUS], 3
    jne .initial
    cmp rdi, 0x10204
    jne denied
    jmp .clip
.initial:
%endif
    cmp qword [abs POUT_STATUS], 0
    jne denied
.clip:
    cmp qword [stack_b], 104
    jne denied
    cmp qword [stack_b+24], 1
    jne denied
    push rbx
    push rsi
    push rdi
    push r8
    push r10
    push r12
    push r13
    push r14
    mov r12, POUT_STATUS
    mov r13, [root_pa]
    sub r13, 13*PAGE
    mov r14, POUT_VI
    call pair_out_prepare
    call pair_out_enable_vi
    call pair_out_play
    call pair_out_drop
%ifdef PAIR_AC97_RESTART
    cmp byte [r12+32], 0
    je pair_out_recreate
    mov byte [r12], 4
%else
    mov byte [r12], 3
%endif
    pop r14
    pop r13
    pop r12
    pop r10
    pop r8
    pop rdi
    pop rsi
    pop rbx
    xor edx, edx
    jmp ok

pair_out_prepare:
    ; La firma TCG y los dos PCI exactos preceden al MMIO.
    mov eax, 0x40000000
    cpuid
    cmp ebx, 0x54474354
    jne pair_out_fail
    cmp ecx, 0x43544743
    jne pair_out_fail
    cmp edx, 0x47435447
    jne pair_out_fail
    mov eax, 0x80001000
    call pair_out_cfg
    cmp eax, 0x14191022
    jne pair_out_fail
    mov eax, POUT_ACCFG
    call pair_out_cfg
    cmp eax, 0x24158086
    jne pair_out_fail
    mov eax, POUT_ACCFG+0x10
    call pair_out_cfg
    test al, 1
    jz pair_out_fail
    and eax, 0xffffff00
    sub eax, 0x1000
    cmp eax, 0xef00
    ja pair_out_fail
    lea ebx, [rax+0x1000]
    mov eax, POUT_ACCFG+0x14
    call pair_out_cfg
    test al, 1
    jz pair_out_fail
    and eax, 0xffffffc0
    sub eax, 0x1000
    cmp eax, 0xefc0
    ja pair_out_fail
    lea r8d, [rax+0x1000]
    mov [r12+8], bx
    mov [r12+10], r8w
    mov ax, 0x401
    call pair_out_command
    cmp ax, 0x401
    jne pair_out_fail
    mov byte [r12], 1
    ret

%macro out_pa 2
    lea %1, [%2]
    sub %1, H
    add %1, r13
%endmacro

pair_out_enable_vi:
%ifdef PAIR_AC97_RESTART
    cmp byte [r12+32], 0
    jne .regrant
%endif
    cmp qword [r14+0x18], 0
    jne pair_out_fail
.regrant:
    out_pa r10, pair_out
    lea rax, [r10+2*PAGE+0x203]
    bts rax, 61
    mov [abs POUT+32*POUT_RID], rax
    mov qword [abs POUT+32*POUT_RID+8], 2
    mov rdi, POUT_PT+8
%ifdef PAIR_AC97_RESTART
    cmp byte [r12+32], 0
    je .initial
    add rdi, 63*8
.initial:
%endif
    lea rax, [r10+4*PAGE+1]
    bts rax, 61
    stosq
    out_pa rax, game_pcm
    or ax, 1
    bts rax, 61
    mov ecx, 25
.pages:
    stosq
    add rax, PAGE
    loop .pages
    lea rax, [r10+5*PAGE+1]
    bts rax, 61
    stosq
%ifdef PAIR_AC97_RESTART
    cmp byte [r12+32], 0
    jne .already_running
%endif
    lea rax, [r10+1]
    mov [r14], rax
    cmp [r14], rax
    jne pair_out_fail
    lea rax, [r10+3*PAGE]
    bts rax, 59
    mov [r14+8], rax
    cmp [r14+8], rax
    jne pair_out_fail
    mov rdi, POUT_CMD
    mov rax, 0x2000000000000000|POUT_RID
    stosq
    xor eax, eax
    stosq
    mov qword [r14+0x18], 0x1001
    cmp qword [r14+0x18], 0x1001
    jne pair_out_fail
    mov ecx, 32
    jmp pair_out_ack
.already_running:
    ret

pair_out_play:
    mov rdi, POUT_BDL
    mov esi, 0x2000
%ifdef PAIR_AC97_RESTART
    cmp byte [r12+32], 0
    je .description
    mov esi, 0x41000
.description:
%endif
    mov ecx, 26
.desc:
    mov eax, esi
    stosd
    mov eax, 1920
    stosd
    add esi, 3840
    loop .desc
    mov rax, 0x000007800001b000
%ifdef PAIR_AC97_RESTART
    cmp byte [r12+32], 0
    je .padding
    add rax, 0x3f000
.padding:
%endif
    stosq
    stosq
    mov dx, [r12+10]
    add dx, 0x2c
    mov eax, 2
    out dx, eax
    mov dx, [r12+8]
    xor eax, eax
    out dx, ax
    add dx, 2
    out dx, ax
    add dx, 0x16
    out dx, ax
    mov dx, [r12+10]
    add dx, 0x1b
    mov al, 2
    out dx, al
    sub dx, 11
    mov eax, 0x1000
%ifdef PAIR_AC97_RESTART
    cmp byte [r12+32], 0
    je .address_ready
    mov eax, 0x40000
.address_ready:
%endif
    out dx, eax
    add dx, 5
    mov al, 27
    out dx, al
    mov ax, 0x405
    call pair_out_command
    cmp ax, 0x405
    jne pair_out_fail
    mov dx, [r12+10]
    add dx, 0x1b
    mov al, 1
    out dx, al
    mov byte [r12], 2
    sub dx, 5
    mov rbx, [abs REF]
    add rbx, 120000000
.wait:
    in ax, dx
    test al, 16
    jnz pair_out_stop
    and al, 5
    cmp al, 5
    je .done
    pause
    cmp [abs REF], rbx
    jb .wait
    jmp pair_out_stop
.done:
    mov word [r12+12], ax
    add dx, 5
    xor eax, eax
    out dx, al
    sub dx, 5
    in ax, dx
    test al, 1
    jz pair_out_stop
    mov ax, 0x400
    call pair_out_command
    cmp ax, 0x400
    jne pair_out_fail
    ret

pair_out_drop:
    mov rdi, POUT_PT
    xor eax, eax
    mov ecx, 512
    rep stosq
    mov rdi, POUT_CMD+32
    mov rax, 0x3000000200000000
    mov esi, 0x1000
%ifdef PAIR_AC97_RESTART
    cmp byte [r12+32], 0
    je .start
    add rdi, 448
    mov esi, 0x40000
.start:
%endif
    mov ecx, 27
.invalidate:
    stosq
    mov [rdi], rsi
    add rdi, 8
    add esi, PAGE
    loop .invalidate
    mov ecx, 480
%ifdef PAIR_AC97_RESTART
    cmp byte [r12+32], 0
    je pair_out_ack
    add ecx, 448
%endif
pair_out_ack:
    out_pa rax, pair_out
    add rax, 6*PAGE+17 ; palabra de acuse + Store, no linea PCM
    bts rax, 60
    stosq
    mov [rdi], rcx
    mov [abs POUT_TAIL+8], rcx
    mov esi, 65536
.poll:
    cmp [r12+16], rcx
    je .done
    pause
    dec esi
    jnz .poll
    jmp pair_out_fail
.done:
    cmp [abs POUT_TAIL], rcx
    jne pair_out_fail
    ret

pair_out_cfg:
    mov dx, 0xcf8
    out dx, eax
    mov dl, 0xfc
    in eax, dx
    ret
pair_out_command:
    push rax
    mov eax, POUT_ACCFG+4
    mov dx, 0xcf8
    out dx, eax
    mov dl, 0xfc
    pop rax
    out dx, ax
    in ax, dx
    ret
pair_out_stop:
    mov dx, [r12+10]
    add dx, 0x1b
    xor eax, eax
    out dx, al
    mov ax, 0x400
    call pair_out_command
pair_out_fail:
    mov al, 'W'
    out 0xe9, al
    jmp unexpected
%ifdef PAIR_AC97_RESTART
%include "cpu/amd/ryzen_5_5600x/pair/audio_output_restart.inc"
%endif
pair_out_code_end:
