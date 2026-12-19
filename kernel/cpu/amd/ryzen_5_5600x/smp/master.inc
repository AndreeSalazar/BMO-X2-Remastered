%ifdef AMD_IDLE
%undef JOBS
%define JOBS (2*PRIMARY*ALL_AP)
%define IDLE_WIDTH (ALL_AP-1)
%define IDLE_MASK 96
%if JOBS % IDLE_WIDTH || JOBS % ALL_AP || TOTAL > 0x7fffffff
    %error "reparto de reposo fuera de limites"
%endif
%endif
%ifndef AMD_LOCAL
%define SMT_AP (ALL_AP-1)
%undef JOBS
%define JOBS (2*PRIMARY*ALL_AP)
; Rondas 1..8: 5,10,11,5,10,11,10,11. Bit indexado por generacion.
%define PRIMARY_ROUNDS 0x12
%define SMT_ROUNDS 0xa4
%if JOBS % PRIMARY || JOBS % SMT_AP || JOBS % ALL_AP
    %error "repartos con carga desigual"
%endif
; La macro destruye solo el registro destino y los flags.
%macro master_width 2
%ifdef AMD_TIMING
    lea r11, [timed_widths]
    movzx %1, byte [r11+r12-1]
%2:
%else
    mov %1, PRIMARY_ROUNDS
    bt %1, r12d
    jc %%primary
    mov %1, SMT_ROUNDS
    bt %1, r12d
    jnc %%all
%2:
    mov %1, SMT_AP
    jmp %%done
%%all:
    mov %1, ALL_AP
    jmp %%done
%%primary:
    mov %1, PRIMARY
%%done:
%endif
%endmacro
%if TOTAL > 0x7fffffff
    %error "suma fuera de limites"
%endif
%endif

; BSP 0. R9 pagina propia. Solo AMD_LOCAL usa CALL tras instalar tablas. GPR volatiles.
; Publicacion unica por AP. El directorio de Limine queda prestado.
release:
    mov [r9+STACK_PTR], rsp
    lea rdx, [directory]
    lea rax, [ap_entry]
    mov ecx, 1
.next:
    mov rdi, [rdx+rcx*8]
.send:
    mov [rdi+16], rax
.skip:
    inc ecx
    cmp ecx, THREADS
    jb .next
%ifdef AMD_LOCAL
    jmp local_tables
master_ready:
%endif
    xor r12d, r12d
    mov r13d, READY
    jmp collect

; R12D generacion, R13D acuse esperado. Un emisor por buzon.
; MASTER QEMU alterna 5/10/11; AMD_LOCAL mantiene su politica de turnos.
dispatch:
    inc r12d
%ifdef AMD_REST_MODEL
    cmp r12d, 2
    jne .model_ready
    mov ecx, POLLS
.model_wait:
    cmp dword [slots+PAGE+REST_ARMED], 1
    je .model_ready
    pause
    loop .model_wait
    mov al, 'R'
    jmp publish
.model_ready:
%endif
%ifdef AMD_TIMING
    call timing_stamp
    cmp rax, [timed_ended]
    jbe timing_bad
    mov [timed_started], rax
%endif
%ifdef AMD_LOCAL
    call replace_window
%else
    master_width ebp, .width_ten
%endif
    mov r13d, r12d
    lea rsi, [slots+PAGE]
    mov edi, 1
.next:
    mov eax, edi
%ifndef AMD_LOCAL
.base_rank:
%endif
    dec eax
%ifdef AMD_LOCAL
    mov ah, ALL_AP
    test r12b, 1
    jz .pack
%ifdef AMD_IDLE
    mov ah, IDLE_WIDTH
    test al, al
    jz .idle_standby
    dec al
    jmp .pack
.idle_standby:
%else
    mov ah, PRIMARY
    shr al, 1
    jc .pack
%endif
%else
    mov edx, ebp
    mov ah, dl
    cmp ebp, ALL_AP
    je .pack
    cmp ebp, SMT_AP
    je .smt_without_master
    shr al, 1
    jc .pack
    jmp .standby
.smt_without_master:
    cmp edi, 1
    je .standby
    dec al
    jmp .pack
.standby:
%endif
    mov al, 0xff
.pack:
    mov edx, r12d
    shl edx, 16
    or eax, edx
.issue:
    mov [rsi+COMMAND], eax
    add rsi, PAGE
    inc edi
    cmp edi, THREADS
    jb .next
%ifdef AMD_TIMING
    call timing_stamp
    cmp rax, [timed_started]
    jbe timing_bad
    mov [timed_issued], rax
%endif

; Esperar READY antes de la primera ronda. Leer datos solo tras el acuse.
; Comprobar por AP la suma de cada progresion con la formula cerrada.
collect:
    lea rsi, [slots+PAGE]
    mov ecx, ALL_AP
%ifdef AMD_LOCAL
    mov edi, LIMIT
%else
    mov edi, POLLS
%endif
    xor r14d, r14d
    xor r15d, r15d
.wait:
    mov eax, [rsi+ACK]
    cmp eax, r13d
    je .ack
    cmp eax, FAILED
    je .invalid
%ifdef AMD_LOCAL
    call sleep_once
%else
    pause
%endif
    dec edi
    jnz .wait
    mov al, 'T'
    jmp publish
.ack:
    test r12d, r12d
    jz .advance
    movzx eax, byte [rsi+COMMAND]
    xor edx, edx
    xor ebx, ebx
    cmp al, 0xff
    je .check
    movzx ebp, byte [rsi+COMMAND+1]
%ifdef AMD_LOCAL
%ifdef AMD_IDLE
    mov ebx, JOBS/ALL_AP
%else
    mov ebx, PRIMARY
%endif
    cmp ebp, ALL_AP
    je .formula
    mov ebx, ALL_AP
%else
    mov ebx, JOBS/ALL_AP
    cmp ebp, ALL_AP
    je .formula
    mov ebx, JOBS/SMT_AP
    cmp ebp, SMT_AP
    je .formula
    mov ebx, JOBS/PRIMARY
%endif
.formula:
    ; n * (32640 + 32768 * (2*rank + (n-1)*step)).
%ifdef AMD_LOCAL
    lea edx, [rbx-1]
    imul edx, ebp
    lea edx, [rdx+rax*2]
%else
    ; n*step = JOBS. (n-1)*step = JOBS-step para los tres repartos.
.sum_terms:
    lea edx, [rax+rax+JOBS]
    sub edx, ebp
%endif
    shl edx, 15
    add edx, 32640
    imul edx, ebx
.check:
    cmp edx, [rsi+SUM]
    jne .error
    cmp ebx, [rsi+COUNT]
    jne .error
    add r14d, edx
    add r15d, ebx
.advance:
    add rsi, PAGE
    dec ecx
    jnz .wait
    test r12d, r12d
    jz dispatch
    cmp r14d, TOTAL
    jne .error
    cmp r15d, JOBS
    jne .error
    mov [r9+r12*8+HISTORY-8], r14d
    mov [r9+r12*8+HISTORY-4], r15d
    mov [r9+ACK], r12d
%ifdef AMD_TIMING
    call timing_stamp
    call timing_record
%endif
    cmp r12d, ROUNDS
    jb dispatch
%ifdef AMD_LOCAL
    jmp revoke
%elifdef AMD_TIMING
    jmp timing_finish
%else
    mov al, 'M'
    jmp publish
%endif
.invalid:
    mov al, 'D'
    jmp publish
.error:
    mov al, 'E'
publish:
    mov [status], al
    out 0xe9, al
park:
    hlt
    jmp park
