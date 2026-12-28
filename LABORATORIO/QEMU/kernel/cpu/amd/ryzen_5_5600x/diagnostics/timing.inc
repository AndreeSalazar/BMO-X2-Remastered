; Sonda separada. IF=0, sin IRQ, DMA, cambios de reloj ni MSR.
%ifdef AMD_REST
    %define ROWS 17
%else
    %define ROWS 14
%endif
%define COLS 32
%define FB_WIDTH (COLS*16)
%define FB_HEIGHT (ROWS*24)
%define CPU_SURVEY 1
%define NSAMPLES (ROUNDS/3)

timing_display:
    mov rax, [timed_framebuffer]
    test rax, rax
    jz blind
    cmp qword [rax+LIMINE_FB_COUNT], 0
    je blind
    mov rax, [rax+LIMINE_FB_ARRAY]
    test rax, rax
    jz blind
    mov rax, [rax]
    test rax, rax
    jz blind
    cmp qword [rax+LimineFramebuffer.width], FB_WIDTH
    jb blind
    cmp qword [rax+LimineFramebuffer.height], FB_HEIGHT
    jb blind
    cmp word [rax+LimineFramebuffer.bpp], 32
    jne blind
    cmp dword [rax+LimineFramebuffer.memory_model], 0x08100801
    jne blind
    cmp word [rax+LimineFramebuffer.green_shift], 0x0808
    jne blind
    cmp byte [rax+LimineFramebuffer.blue_shift], 0
    jne blind
    mov rdx, [rax+LimineFramebuffer.pitch]
    cmp rdx, FB_WIDTH*4
    jb blind
    cmp rdx, 0x100000
    ja blind
    test dl, 3
    jnz blind
    mov rdi, [rax+LimineFramebuffer.address]
    test rdi, rdi
    jns blind
    imul rcx, rdx, FB_HEIGHT
    add rcx, rdi
    jc blind
    mov [fb], rdi
    mov [stride], rdx
    ret
blind:
    mov al, 'F'
    jmp publish

; RAX ticks. RDX y RCX volatiles. RDTSCP solo en el BSP admitido.
timing_stamp:
    mfence
    rdtscp
    lfence
    shl rdx, 32
    or rax, rdx
    ret

timing_record:
    cmp rax, [timed_issued]
    jbe timing_bad
    mov [timed_ended], rax
    mov rdx, rax
    sub rax, [timed_started]
    sub rdx, [timed_issued]
    mov ecx, eax
    cmp rcx, rax
    jne timing_bad
    lea r10, [timed_bank]
    mov [r10+r12*8-8], eax
    mov [r10+r12*8-4], edx
    ret
timing_bad:
    mov al, 'V'
    jmp publish

timing_finish:
    mov eax, [leader]
    mov [results], eax
    mov dword [results+4], 0xfff
    mov eax, [slots+4]
    mov [results+8], eax
    mov eax, [slots+16]
    mov [results+12], eax
    test eax, eax
    jz .measure
    lea rdi, [panel+COLS]
    lea rsi, [virtual_title]
    mov ecx, COLS
    rep movsb
.measure:
    lea r14, [printed_widths]
    lea r15, [results+24]
    xor ebp, ebp
    xor r13d, r13d
.next:
    movzx r8d, byte [r14+rbp]
    call timing_quantiles
    mov [r15+rbp*8], eax
    mov [r15+rbp*8+4], edx
    add r15, 24
    mov r13d, 4
    call timing_quantiles
.after_wait_quantiles:
    mov [r15+rbp*8], eax
    mov [r15+rbp*8+4], edx
    sub r15, 24
    xor r13d, r13d
    inc ebp
    cmp ebp, 3
    jb .next
%ifdef AMD_REST
    lea rsi, [slots+PAGE]
    mov ecx, 1
.rest_counts:
    mov eax, [rsi+REST_MODE]
    cmp eax, 1
    jne .rest_model
    bts dword [rest_results], ecx
.rest_model:
    cmp eax, 2
    jne .rest_add
    bts dword [rest_results+20], ecx
.rest_add:
    mov eax, [rsi+REST_ENTERED]
    add [rest_results+4], eax
    mov eax, [rsi+REST_RACES]
    add [rest_results+8], eax
    mov eax, [rsi+REST_EMPTY]
    add [rest_results+12], eax
    mov eax, [rsi+REST_FALLBACK]
    add [rest_results+16], eax
    add rsi, PAGE
    inc ecx
    cmp ecx, THREADS
    jb .rest_counts
%endif
    mov byte [stage], 9
    jmp finish

; r8d modo; r13=0 ronda completa, 4 desde fin de despacho. Solo BSP.
; Ordenar 108 valores de 32 bits, sin tocar los registros de cada AP.
timing_quantiles:
    lea rsi, [timed_bank]
    lea rdi, [timed_widths]
    lea r11, [timed_sorted]
    xor r10d, r10d
    mov ecx, ROUNDS
.scan:
    cmp byte [rdi], r8b
    jne .advance
    mov eax, [rsi+r13]
    mov edx, r10d
    cmp edx, NSAMPLES
    jae timing_bad
.shift:
    test edx, edx
    jz .insert
    mov r9d, [r11+rdx*4-4]
    cmp r9d, eax
    jbe .insert
    mov [r11+rdx*4], r9d
    dec edx
    jmp .shift
.insert:
    mov [r11+rdx*4], eax
    inc r10d
.advance:
    add rsi, 8
    inc rdi
    loop .scan
    cmp r10d, NSAMPLES
    jne timing_bad
    mov eax, [r11+4*((NSAMPLES-1)/2)]
    mov edx, [r11+4*((NSAMPLES*99+99)/100-1)]
    ret

halt:
    mov al, 'M'
    jmp publish
%include "metal/display.inc"
