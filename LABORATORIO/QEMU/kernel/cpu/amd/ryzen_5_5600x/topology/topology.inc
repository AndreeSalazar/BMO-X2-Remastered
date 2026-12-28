; RDI descriptor de Limine. Validar indice y puntero antes de elegir pila.
; R8D LAPIC, R9 pagina propia. RAX..RDX, R10 y flags volatiles. Sin CALL.
ap_entry:
    cli
    cld
sample:
    mov r8d, [rdi+4]
    cmp r8d, THREADS
    jae park
    lea rdx, [directory]
    cmp [rdx+r8*8], rdi
    jne park
    mov r9d, r8d
    shl r9d, 12
    lea rax, [slots]
    add r9, rax
%ifdef AMD_LOCAL
    lea rsp, [r9+TOP]
%else
    lea rsp, [r9+PAGE]
%endif
    xor eax, eax
    cpuid
    cmp eax, 0xb
    jb .bad
    cmp ebx, 'Auth'
    jne .bad
    cmp edx, 'enti'
    jne .bad
    cmp ecx, 'cAMD'
    jne .bad
    mov eax, 1
    cpuid
    mov [r9+4], eax
    mov r10d, ecx
%ifdef AMD_LOCAL
    not edx
    test edx, 0x07810261
    jnz .bad
%endif
%ifdef AMD_MASTER
    cmp eax, SIGNATURE
%else
    ; Perfil especifico familia 19h, modelo 21h, sin fijar stepping.
    and eax, 0xfffffff0
    cmp eax, 0xa20f10
%endif
    jne .bad
    shr ebx, 24
    cmp ebx, r8d
    jne .bad
    mov eax, 0x80000000
    cpuid
    cmp eax, 0x8000001e
    jb .bad
    mov eax, 0x80000001
    cpuid
%ifdef AMD_LOCAL
%ifdef AMD_PAIR
    bt edx, 11
    jnc .bad
%endif
    bt edx, 20
    jnc .bad
%endif
%ifdef AMD_TIMING
    bt edx, 27
    jnc .bad
    mov r11d, ecx
    bt r10d, 31
    jc .timed_clock
    mov eax, 0x80000007
    cpuid
    bt edx, 8
    jnc .bad
.timed_clock:
    mov ecx, r11d
%endif
%ifdef AMD_REST
    ; El bit describe la instruccion. El banco no la usa bajo hipervisor.
    cmp r8d, [leader]
    je .rest_checked
    bt r10d, 31
    jc .rest_virtual
    bt ecx, 29
    jnc .rest_checked
    mov dword [r9+REST_MODE], 1
    jmp .rest_checked
.rest_virtual:
%ifdef AMD_REST_MODEL
    cmp r8d, 1
    jne .rest_checked
    mov dword [r9+REST_MODE], 2
%endif
.rest_checked:
%endif
    bt ecx, 22
    jnc .virtual
    mov eax, 0x8000001e
    cpuid
    mov [r9+8], eax
    mov [r9+12], ebx
    mov [r9+16], ecx
    cmp eax, r8d
    jne .bad
    test ecx, 0x7ff
    jnz .bad
    shr eax, 1
    or eax, 0x100
    cmp eax, ebx
    jne .bad
    jmp .ready
.virtual:
    ; TCG sin TopologyExtensions. Solo si hay hipervisor y dos niveles
    ; explicitos con el mismo APIC. Mantener el origen en el registro.
    bt r10d, 31
    jnc .bad
    mov eax, 0xb
    xor ecx, ecx
    cpuid
    cmp eax, 1
    jne .bad
    cmp ebx, 2
    jne .bad
    cmp ecx, 0x100
    jne .bad
    cmp edx, r8d
    jne .bad
    mov eax, 0xb
    mov ecx, 1
    cpuid
    cmp eax, 4
    jne .bad
    cmp ebx, THREADS
    jne .bad
    cmp ecx, 0x201
    jne .bad
    cmp edx, r8d
    jne .bad
    mov [r9+8], edx
    shr edx, 1
    or edx, 0x100
    mov [r9+12], edx
    mov dword [r9+16], 0xb0000
.ready:
%ifdef AMD_LOCAL
    jmp check_local
%else
    cmp r8d, [leader]
    jne partition
    jmp release
%endif
.bad:
    cmp r8d, [leader]
    jne park
    mov al, 'C'
    jmp publish
