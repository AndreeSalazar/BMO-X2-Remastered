; BSP IF=DF=0, antes de CR3. R13/R14 preservados. R9..11 del inventario.
; Resto volatil. PCI mecanismo 1, segmento cero, una DTE por RID.
; Ningun acceso de escritura al dispositivo hasta aceptar todo el perfil.
%ifdef INPUT_BRIDGE
%include "input/bridge.inc"
%else
find_usb:
%ifdef INPUT_PROBE11
    ; Solo laboratorio virtual. Exigir BSP APIC 0 antes del primer CF8.
    mov eax, 1
    cpuid
    bt ecx, 31
    jnc .bad
    shr ebx, 24
    jnz .bad
%endif
    mov ebx, 0x80000000
.scan:
%ifdef INPUT_PROBE15
    ; Puerto exclusivo del banco. Solo lectura, incluso tras la retirada.
    cmp ebx, 0x80003000
    je branch15
%endif
    mov eax, ebx
    call pci_read
    cmp ax, 0xffff
    je .next
    mov edi, eax
    ; Solo cabecera tipo 0. El bit multifuncion no altera el tipo.
    lea eax, [rbx+12]
    call pci_read
    test eax, 0x7f0000
    jnz .bad
    lea eax, [rbx+8]
    call pci_read
    shr eax, 8
    cmp eax, 0x0c0330
    je .xhci
    cmp edi, 0x000d1b36
    je .bad
.next:
    add ebx, 256
    cmp ebx, 0x80010000
    jb .scan
    mov ebx, [pci_device]
    test ebx, ebx
    jnz .route
.bad:
    mov al, 'P'
    out 0xe9, al
    jmp domain_stop
.xhci:
    cmp edi, 0x000d1b36
    jne .bad
    cmp dword [pci_device], 0
    jne .bad
    ; Una pagina de DTE solo alcanza a 128 funciones.
    cmp ebx, 0x80008000
    jae .bad
%ifdef INPUT_PROBE11
    ; Solo funcion cero. Consultar tambien los siete selectores restantes.
    test bh, 7
    jnz .bad
    mov ecx, ebx
.sibling:
    add ecx, 256
    mov eax, ecx
    call pci_read
    cmp eax, -1
    jne .bad
    mov eax, ecx
    and ah, 7
    cmp ah, 7
    jne .sibling
    lea eax, [rbx+12]
    call pci_read
    test eax, 0xff0000
    jnz .bad
%endif
    mov [pci_device], ebx
    jmp .next
%endif
.reject:
    jmp .bad
.route:
%ifdef INPUT_PROBE15
    cmp bh, 0x28
    jne .reject
    cmp dword [branch_pass], 1
    jne .reject
%endif
    lea eax, [rbx+0x3c]
    call pci_read
    cmp ah, 1
    jne .reject
    ; INTx en el PIC esclavo. Exigir la misma ruta de nivel en MADT.
    movzx ecx, al
    sub al, 9
    cmp al, 2
    ja .reject
    bt word [iso_map], cx
    jnc .reject
    mov [irq_line], cl
    sub cl, 8
    mov al, 1
    shl al, cl
    mov [irq_bit], al
    lea eax, [rbx+0x10]
    call pci_read
    mov edi, eax
    and eax, 0x3fff
    cmp eax, 4
    jne .reject
    and edi, -16384
    lea eax, [rbx+0x14]
    call pci_read
    shl rax, 32
    or rax, rdi
    mov [bar_pa], rax
%ifdef INPUT_BRIDGE
    jmp bridge_route
%else
    movzx eax, bh
    mov r12d, eax
    jmp check_ivrs
%endif
; EAX=selector completo validado. Devuelve EAX, destruye DX.
pci_read:
    mov dx, PCI_SELECT
    out dx, eax
    mov dx, PCI_DATA
    in eax, dx
    ret

; R12D=RID xHCI. Dos descripciones de una unidad. Exigir la misma
; funcion y base en 10h y 11h. Seleccion directa o puerto y rango exactos.
check_ivrs:
    mov rsi, [ivrs_pa]
    add rsi, r11
    mov ebp, [rsi+4]
    sub ebp, 48
    jb .reject
    add rsi, 48
    mov edi, 0x10
.block:
    cmp ebp, 24
    jb .reject
    movzx eax, byte [rsi]
    cmp eax, edi
    jne .reject
    movzx ecx, word [rsi+2]
    cmp ecx, ebp
    ja .reject
    sub ebp, ecx
    cmp word [rsi+16], 0
    jne .reject
    movzx eax, word [rsi+4]
    cmp eax, 256
    jae .reject
    shl eax, 8
    bts eax, 31
    movzx edx, word [rsi+6]
    test edx, 0xff03
    jnz .reject
    cmp dl, 0x40
    jb .reject
    cmp dl, 0xf4
    ja .reject
    or eax, edx
    mov rdx, [rsi+8]
    test dx, 0x3fff
    jnz .reject
    cmp edi, 0x10
    jne .again
    mov [pci_amd], eax
    mov [iommu_pa], rdx
    mov eax, 24
    jmp .records
.reject:
    jmp .bad
.again:
    cmp [pci_amd], eax
    jne .bad
    cmp [iommu_pa], rdx
    jne .bad
    mov eax, 40
.records:
    sub ecx, eax
    jb .bad
    add rsi, rax
    xor ebx, ebx
.record:
    cmp ecx, 4
    jb .bad
    cmp byte [rsi], 2
    je .select
%ifdef INPUT_PROBE15
    cmp ecx, 8
    jb .bad
    mov rax, 0x0001ff0400010003
    cmp [rsi], rax
    jne .special
    bts ebx, 1
    jc .bad
    jmp .wide
.special:
    mov rax, 0x0100a00000000048
    cmp [rsi], rax
    jne .bad
    bts ebx, 3
    jc .bad
    jmp .wide
%else
%ifdef INPUT_BRIDGE
    cmp byte [rsi], 3
    jne .special
    cmp ecx, 8
    jb .bad
    ; Un solo rango 0100h..01ffh, ambos atributos a cero.
    mov rax, 0x0001ff0400010003
    cmp [rsi], rax
    jne .bad
    bts ebx, 1
    jc .bad
    jmp .wide
.special:
%endif
    cmp byte [rsi], 0x48
    jne .bad
    cmp ecx, 8
    jb .bad
%ifdef INPUT_BRIDGE
    ; Solo el IOAPIC de Q35, nunca un alias del hijo.
    mov rax, 0x0100a00000000048
    cmp [rsi], rax
    jne .bad
%endif
%endif
.wide:
    sub ecx, 4
    add rsi, 4
    jmp .skip
.bad:
    mov al, 'I'
    out 0xe9, al
    jmp domain_stop
.select:
%ifdef INPUT_PROBE15
    cmp byte [rsi+2], 0
    jne .bad
    cmp byte [rsi+1], 0x30
    jne .direct
    cmp byte [rsi+3], 0
    jne .bad
    bts ebx, 2
    jc .bad
    jmp .skip
.direct:
%endif
%ifdef INPUT_BRIDGE
    ; Solo selectores del bus raiz. El puerto debe figurar una vez.
    cmp byte [rsi+2], 0
    jne .bad
    mov al, [bridge_selector+1]
    cmp [rsi+1], al
%else
    cmp [rsi+1], r12w
%endif
    jne .skip
    cmp byte [rsi+3], 0
    jne .bad
%ifdef INPUT_BRIDGE
    bts ebx, 0
    jc .bad
%else
%ifdef INPUT_PROBE15
    bts ebx, 0
    jc .bad
%else
    inc ebx
%endif
%endif
.skip:
    add rsi, 4
    sub ecx, 4
    jc .bad
    jnz .record
%ifdef INPUT_PROBE15
    cmp ebx, 15
%elifdef INPUT_BRIDGE
    cmp ebx, 3
%else
    cmp ebx, 1
%endif
    jne .bad
    inc edi
    cmp edi, 0x11
    je .block
    test ebp, ebp
    jnz .bad
    mov ebx, [pci_amd]
    mov eax, ebx
    xor al, al
    call pci_read
    cmp eax, 0x14191022
    jne .bad
    mov eax, ebx
    call pci_read
    cmp al, 0x0f
    jne .bad
    lea eax, [rbx+4]
    call pci_read
    and eax, -16384
    cmp [iommu_pa], eax
    jne .bad
    lea eax, [rbx+8]
    call pci_read
    cmp [iommu_pa+4], eax
    jne .bad

; Rechazar alias entre ventanas y con RAM, ACPI, framebuffer y cargador.
; Cinco bases contiguas en estado. Reservar margen de 16 KiB entre ellas.
check_windows:
    mov eax, 0x80000000
    cpuid
    cmp eax, 0x80000008
    jb .bad
    mov eax, 0x80000008
    cpuid
    cmp al, 32
    jb .bad
    cmp al, 52
    ja .bad
    mov ecx, eax
    mov r15d, 1
    shl r15, cl
    lea rsi, [lapic_pa]
    xor ebp, ebp
.window:
    mov rax, [rsi+rbp*8]
    test rax, rax
    jz .bad
    test ax, PAGE-1
    jnz .bad
    cmp rax, r15
    jae .bad
    lea r8, [rax+16384]
    cmp r8, r15
    ja .bad
    xor edi, edi
.alias:
    cmp edi, ebp
    je .ranges
    mov rdx, [rsi+rdi*8]
    cmp rdx, r8
    jae .other
    add rdx, 16384
    cmp rax, rdx
    jb .bad
.other:
    inc edi
    jmp .alias
.bad:
    mov al, 'W'
    out 0xe9, al
    jmp domain_stop
.ranges:
    xor edi, edi
.range:
    mov rdx, [r10+rdi*8]
    mov rcx, [rdx]
    cmp rcx, r8
    jae .next
    add rcx, [rdx+8]
    cmp rcx, rax
    jbe .next
    cmp qword [rdx+16], 1
    jne .bad
.next:
    inc edi
    cmp rdi, r9
    jb .range
    inc ebp
    cmp ebp, 5
    jb .window

; Construir las hojas y la orden de invalidacion a partir del mismo RID.
    cfg_select DEVICE+4
    mov ax, 0x402
    out dx, ax
    in ax, dx
    test ax, 4
    jnz .bad
    mov [commands], r12w
    ; PA del recibo = base + pagina de estado + 504. Bit 0 solicita Store.
    lea eax, [r14+PAGE+505]
    lea rdi, [commands+16]
    mov ecx, 4
.receipt:
    mov [rdi], eax
    add rdi, 32
    loop .receipt
    shl r12d, 5
    lea rdi, [devices]
    lea rax, [r14 + (17+DTE_EXTRA)*PAGE + 0x203]
    bts rax, 61
    bts rax, 62
    mov [rdi+r12], rax
    mov qword [rdi+r12+8], 1
    add rax, PAGE-0x202
    mov [io_pt+8], rax
    mov rdx, NX | 0x1b
    mov rax, [lapic_pa]
    or rax, rdx
    mov [paging_pt+15*8], rax
    mov rax, [hpet_pa]
    or rax, rdx
    mov [paging_pt+16*8], rax
    mov rax, [iommu_pa]
    or rax, rdx
    mov [paging_pt+12*8], rax
    add rax, 0x2000
    mov [paging_pt+13*8], rax
    lea rax, [r14+(17+DTE_EXTRA)*PAGE+3]
    bts rax, 63
    mov [paging_pt+14*8], rax
%ifdef INPUT_DESK
    jmp video_map
%elifdef INPUT_APPS
    jmp video_map
%else
%ifdef INPUT_PROBE12
    jmp remote_start
%else
    jmp publish_domain
%endif
%endif
