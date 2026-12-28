; Entrada tras ACS. RBX ECAM RO, R13 RID, EDX indica defecto de ACS.
; Conserva RBX, R8 y R10..15. Sin llamadas. Si falla, finish repone RSP.
; No se conceden funciones separadas aunque la mascara de ACS este completa.
record_member:
    mov edi, 8
    test r12d, r12d
    jz .slot
    mov edi, r13d
    sub edi, 0x100
%ifndef FENCE
    cmp byte [profile], 0
    je .shape
    sub edi, 0x2a00
%endif
.shape:
    cmp edi, 4
    ja leave_map
    cmp edi, 2
    je leave_map
%ifndef FENCE
    cmp byte [profile], 0
    je .virtual
    lea rsi, [models]
    mov eax, [rbx]
    cmp eax, [rsi+rdi*4]
    jne leave_map
    lea rsi, [classes]
    mov eax, [rbx+8]
    shr eax, 8
    cmp eax, [rsi+rdi*4]
    jne leave_map
    jmp .slot
%endif
.virtual:
    cmp edi, 3
    je .slot
    cmp dword [rbx], 0x00051b36
    jne leave_map
.slot:
    bts dword [seen_mask], edi
    jc leave_map
    test edx, edx
    jz .acs
    bts dword [gap_mask], edi
.acs:
    ; Se conserva el valor exacto, incluso cuando falta parte de la mascara.
    cmp ecx, 0xff8
    ja .command
    cmp word [rbx+rcx], CAP_ACS
    jne .command
    mov eax, [rbx+rcx+4]
    lea rsi, [acs_values]
    mov [rsi+rdi*4], eax
.command:
    mov ax, [rbx+4]
    lea rsi, [commands]
    mov [rsi+rdi*2], ax
    test al, 4
    jz .express
    bts dword [bme_mask], edi
.express:
    ; PCI Express Capability. Sin registro legible se registra incertidumbre.
    test word [rbx+6], 16
    jz .unknown
    movzx ecx, byte [rbx+0x34]
    mov r9d, 48
.next:
    test ecx, ecx
    jz .unknown
    cmp cl, 0x40
    jb leave_map
    test cl, 3
    jnz leave_map
    mov eax, [rbx+rcx]
    cmp al, 0x10
    je .status
    movzx ecx, ah
    dec r9d
    jnz .next
    jmp leave_map
.status:
    cmp cl, 0xf4
    ja leave_map
    test byte [rbx+rcx+10], 0x20
    jz .reset
    bts dword [pending_mask], edi
.reset:
    test dword [rbx+rcx+4], 1<<28
    jz .done
    bts dword [flr_mask], edi
.done:
    ret
.unknown:
    bts dword [unknown_mask], edi
    ret
