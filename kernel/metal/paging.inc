; R9/R10 conservan mapa. Solo se admiten ventanas sin solape con RAM,
; framebuffer o tablas. R12=CR3 de entrega, R14=PA del ELF.
paging:
    mov byte [stage], 4
    mov eax, [ecam]
    mov ecx, 0x2c00000
    call aperture
    mov eax, [unit]
    mov ecx, 0x4000
    call aperture
    mov eax, 0xfec00000
    mov ecx, 0x2000
    call aperture
    mov eax, 1
    cpuid
    not edx
    test edx, (1<<5)|(1<<6)|(1<<16)
    jnz finish
    mov eax, 0x80000001
    cpuid
    bt edx, 20
    jnc finish
    mov rax, cr4
    test eax, (1<<17)|(1<<12)|(1<<7)
    jnz finish
    mov rax, cr0
    bt eax, 16
    jnc finish
    mov ecx, 0xc0000080
    rdmsr
    bt eax, 11
    jnc finish
    mov ecx, 0x277
    rdmsr
    shr eax, 24
    jnz finish
    mov r12, cr3
    mov [old_root], r12
    mov rsi, [executable_address_response]
    test rsi, rsi
    jz finish
    lea rax, [_start]
    cmp [rsi+16], rax
    jne finish
    mov r14, [rsi+8]
    mov eax, 0x100000000-FRAMES*PAGE
    cmp r14, rax
    ja finish
    cmp r14, 0x100000
    jb finish
    test r14w, PAGE-1
    jnz finish
    mov rax, r12
    sub rax, r14
    cmp rax, FRAMES*PAGE
    jb finish
    ; 32 excepciones terminales sobre la pila local. Cero retornos.
    lea rdi, [gates]
    mov ecx, 32
    lea rax, [trap]
    movzx eax, ax
    or eax, 8<<16
    mov edx, 0x80008e00
    shl rdx, 32
    or rax, rdx
.gate:
    stosq
    mov qword [rdi], -1
    mov dword [rdi+4], 0
    add rdi, 8
    loop .gate
    lea rax, [r14+6*PAGE+3]
    mov [root+511*8], rax
    add rax, PAGE
    mov [pdpt+510*8], rax
    add rax, PAGE
    mov [pd], rax
    lea rax, [r14+1]
    mov [pt], rax
    bts rax, 63
    add rax, 2
    lea rdi, [pt+8]
%ifdef USB_B
    mov [image_pa], r14
    lea rdx, [r14+(FRAMES-1)*PAGE+1]
    mov [pt+(FRAMES-1)*8], rdx
    mov ecx, FRAMES-2
%else
    mov ecx, 8
%endif
.page:
    add rax, PAGE
    stosq
    loop .page
    mov qword [pt+3*8], 0
    and byte [pt+2*8], 0xfd
    lgdt [gdtr]
    lidt [idtr]
    lea rax, [r14+5*PAGE]
    mov cr3, rax
    jmp devices

; [RAX,RAX+RCX) disjunto del mapa salvo reservado tipo 1.
aperture:
    add rcx, rax
    xor edi, edi
.next:
    mov rsi, [r10+rdi*8]
    cmp [rsi], rcx
    jae .ok
    mov rdx, [rsi]
    add rdx, [rsi+8]
    cmp rdx, rax
    jbe .advance
    cmp qword [rsi+16], 1
    jne finish
.advance:
    inc edi
    cmp rdi, r9
    jb .next
.ok:
    ret

; EAX es PA alineada bajo 4 GiB. RBX apunta al unico hueco UC.
; Sin anidar. RW para IOREGSEL y, solo en el banco FENCE, PCI.
map_read:
    or eax, 0x19
map_page:
    bts rax, 63
    mov [pt+FRAMES*8], rax
    invlpg [rbx]
    ret
leave_map:
%ifdef USB_B
%ifndef FENCE
    ; Tras preparar, incluso en fallo, las DTE solo admiten lectura.
    lea rdi, [pt+9*8]
    mov ecx, 36
.seal:
    and byte [rdi], 0xfd
    add rdi, 8
    loop .seal
%endif
%endif
    mov qword [pt+FRAMES*8], 0
    mov rdx, cr3
    mov [closed_root], rdx
    mov rax, [old_root]
    mov cr3, rax
    jmp finish
trap:
    cli
    cld
    cmp byte [stage], 0
    je .stop
    mov byte [stage], 0
    jmp leave_map
.stop:
    mov al, 'X'
    jmp halt
