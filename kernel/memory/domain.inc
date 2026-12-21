; Sonda Q35 cerrada. BSP, IF=DF=0. R14=base PA, R13=PML4.
; El token se entrega por el banco antes de publicar la ventana de usuario.
; RAX, RCX, RDX, RDI y flags volatiles. No hay pila adicional salvo IRETQ.
%define PCI_SELECT 0xcf8
%define PCI_DATA 0xcfc
%define DMA_TOKEN 0x10003
%ifdef INPUT_PAIR
    ; El selector de la instancia se resuelve en el inventario.
    %define DEVICE 0
%else
    ; Valores exclusivos de la sonda USB aislada anterior.
    %define DEVICE 0x80002800
    %define DEVID 40
    %define AMD_BASE 0xfed80000
    %define BAR_PA 0xc000000000
%endif
%define NX (1 << 63)
%macro cfg_select 1
    mov dx, PCI_SELECT
%ifdef INPUT_PAIR
    mov eax, [pci_device]
    or al, %1
%else
    mov eax, %1
%endif
    out dx, eax
%ifdef INPUT_UNIFIED
    mov dl, 0xfc
%else
    mov dx, PCI_DATA
%endif
%endmacro

section .domain progbits alloc write align=4096
devices:
%ifdef INPUT_PROBE13
ryzen_dte:
    %assign device_slots 4608
%elifdef INPUT_BRIDGE
    %assign device_slots 512
%else
    %assign device_slots 128
%endif
%rep device_slots
    dq 1,0,0,0
%endrep
io_pt: times 512 dq 0
dma_frame: times 512 dq 0

section .text
domain_map:
%ifdef INPUT_PAIR
    ; Perfil de entrada con dos procesos. Limite de 23 o 26 marcos bajo 4 GiB.
%ifndef INPUT_UNIFIED
    mov eax, 0x100000000-INPUT_FRAMES*PAGE
    cmp r14, rax
    ja domain_stop
    mov rax, r12
    sub rax, r14
    cmp rax, INPUT_FRAMES*PAGE
    jb domain_stop
%endif
    lea rax, [r14+AUX_FRAME*PAGE+1]
    mov [paging_pt+AUX_FRAME*8], rax
%ifdef INPUT_UNIFIED
%ifdef INPUT_APPS
    lea rdi, [paging_pt+23*8]
    lea rax, [r14+23*PAGE+3]
    bts rax, 63
    mov ecx, 18
%else
    lea rdi, [paging_pt+25*8]
    lea rax, [r14+25*PAGE+3]
    bts rax, 63
    mov ecx, 4
%endif
.pool:
    stosq
    add rax, PAGE
    loop .pool
    ; Plantilla limpia y primer FX del gestor, ambos en la reserva BSP.
    lea rsi, [driver_fx]
    lea rdi, [blank_fx]
    mov ecx, 64
    rep movsq
    sub rsi, 512
    mov cl, 64
    rep movsq
%endif
    cmp qword [domain_handle], DMA_TOKEN
    jne domain_stop
    jmp inventory
%else
    cmp byte [spin_probe], 3
    jne .publish
    cmp qword [domain_handle], DMA_TOKEN
    jne domain_stop
    ; PCI Q35 fijo. Comprobar AMD-Vi, funcion y BAR antes de usar MMIO.
    cfg_select 0x80001000
    in eax, dx
    cmp eax, 0x14191022
    jne domain_stop
    cfg_select DEVICE
    in eax, dx
    cmp eax, 0x000d1b36
    jne domain_stop
    cfg_select DEVICE + 4
    mov ax, 0x402
    out dx, ax
    in ax, dx
    test ax, 4
    jnz domain_stop
    cfg_select DEVICE + 0x10
    in eax, dx
    and eax, -16
    jnz domain_stop
    cfg_select DEVICE + 0x14
    in eax, dx
    cmp eax, BAR_PA >> 32
    jne domain_stop

    ; Dominio 1. Nivel 1, unica hoja IOVA 0x1000, lectura y escritura.
    lea rax, [r14 + 17*PAGE + 0x203]
    bts rax, 61
    bts rax, 62
    mov [devices + DEVID*32], rax
    mov qword [devices + DEVID*32 + 8], 1
    add rax, PAGE - 0x202
    mov [io_pt + 8], rax
    ; Ventana AMD-Vi exclusiva de supervisor, PCD/PWT, NX.
    mov rax, NX | AMD_BASE | 0x1b
    mov [paging_pt + 12*8], rax
    add rax, 0x2000
    mov [paging_pt + 13*8], rax
    ; Alias exclusivo de supervisor para retirar la hoja en el cierre.
    lea rax, [r14 + 17*PAGE + 3]
    bts rax, 63
    mov [paging_pt + 14*8], rax

.publish:
%endif
publish_domain:
    mov cr3, r13
    jmp install_early_tables

domain_launch:
%ifndef INPUT_UNIFIED
    cmp byte [spin_probe], 3
    jne prepare_client
    cmp qword [domain_handle], DMA_TOKEN
    jne domain_stop
%endif
    cmp qword [_start + 12*PAGE + 0x18], 0
    jne domain_stop
%ifdef INPUT_BRIDGE
    ; El campo de tamano es el numero de paginas menos uno.
    lea rax, [r14 + 16*PAGE + DTE_EXTRA]
%else
    lea rax, [r14 + 16*PAGE]
%endif
    mov [_start + 12*PAGE], rax
    cmp [_start + 12*PAGE], rax
    jne domain_stop
    ; La cola de comandos es exclusiva del dominio.
%ifdef INPUT_PAIR
    lea rax, [r14 + 15*PAGE]
%else
    lea rax, [r14 + 14*PAGE]
%endif
    bts rax, 59
    mov [_start + 12*PAGE + 8], rax
    mov qword [_start + 12*PAGE + 0x18], 0x1001
%ifdef INPUT_PAIR
    mov eax, 32
; BSP IF=0, sin pila. RAX es el final del lote y su recibo unico.
; RCX y flags volatiles. Solo al cambiar dominio. Fallo terminal.
submit_dma:
    mov [_start+13*PAGE+8], rax
    mov ecx, 4096
.poll:
    cmp [dma_receipt], rax
    je .done
    pause
    loop .poll
.failed:
    ; La cola no es fiable. Parar PCI, retirar hojas y permisos sin
    ; publicar otra orden. Los marcos siguen en cuarentena hasta apagar.
    cfg_select DEVICE + 4
    mov ax, 0x400
    out dx, ax
    mov qword [_start+14*PAGE+8], 0
    mov byte [closed], 5
    mov al, 'D'
    out 0xe9, al
    jmp domain_fault.retired
.done:
    cmp [_start+13*PAGE], rax
    jne .failed
    cmp al, 96
    je dma_reopen
    cmp al, 32
    jne domain_fault.retired
%else
    mov qword [_start + 13*PAGE + 8], 16
    cmp qword [_start + 13*PAGE], 16
    jne domain_stop
%endif
    cmp qword [_start + 12*PAGE + 0x18], 0x1001
    jne domain_stop

    jmp device_setup
domain_ready:
    mov qword [client_pt], 0
    lea rax, [r14 + 12*PAGE + 5]
%ifdef INPUT_UNIFIED
    lea rdi, [client_pt+24]
    stosq
%else
    mov [client_pt + 3*8], rax
%endif
    ; Publicar solo codigo RX, DMA RW/NX y tres paginas del BAR sin MSI-X.
%ifdef INPUT_PAIR
    lea rax, [r14 + 14*PAGE + 5]
%ifdef INPUT_UNIFIED
    stosq
%else
    mov [client_pt + 4*8], rax
%endif
    add rax, (4+DTE_EXTRA)*PAGE + 2
%else
    lea rax, [r14 + 15*PAGE + 5]
%ifdef INPUT_UNIFIED
    stosq
%else
    mov [client_pt + 4*8], rax
%endif
    add rax, 3*PAGE + 2
%endif
%ifdef INPUT_PAIR
    cmp byte [generation], 1
    je .first
    add rax, 3*PAGE
.first:
%endif
    bts rax, 63
%ifdef INPUT_UNIFIED
    stosq
%else
    mov [client_pt + 5*8], rax
%endif
%ifdef INPUT_PAIR
    mov rax, [bar_pa]
    or al, 0x1f
    bts rax, 63
%else
    mov rax, NX | BAR_PA | 0x1f
%endif
%ifdef INPUT_UNIFIED
    stosq
%else
    mov [client_pt + 6*8], rax
%endif
    add rax, PAGE
%ifdef INPUT_UNIFIED
    stosq
%else
    mov [client_pt + 7*8], rax
%endif
    add rax, PAGE
%ifdef INPUT_UNIFIED
    stosq
%else
    mov [client_pt + 8*8], rax
%endif
    mov cr3, r13
    cfg_select DEVICE + 4
    mov ax, 0x006
    out dx, ax
    in ax, dx
    cmp ax, 0x006
    jne domain_fault
driver_frame:
    push 0x1b
    push 0x402ff8
    push 2
    push 0x23
    push 0x403010
    jmp clear_client

%ifndef INPUT_PAIR
domain_route:
    cmp byte [early_fault_probe], 5
    jne early_fault_stop.marker
    cmp byte [client_index], 1
    jbe route_fault
    jmp early_fault_stop.marker

%endif
domain_fault:
    mov al, 0xff
    out 0xa1, al
    out 0x21, al
    ; Retirar bus master y decodificacion MMIO antes de soltar el token.
    cfg_select DEVICE + 4
    mov ax, 0x400
    out dx, ax
    in ax, dx
    test ax, 6
    jnz domain_stop
    xor eax, eax
%ifdef INPUT_PAIR
    ; IF=0. Descartar las seis hojas del driver. RCX/RDI volatiles.
.clear_usb:
    cld
    lea rdi, [client_pt+3*8]
    mov ecx, 6
    rep stosq
%else
%ifdef INPUT_UNIFIED
    lea rdi, [client_pt+24]
    stosq
%else
    mov [client_pt + 3*8], rax
%endif
%ifdef INPUT_UNIFIED
    stosq
%else
    mov [client_pt + 4*8], rax
%endif
%ifdef INPUT_UNIFIED
    stosq
%else
    mov [client_pt + 5*8], rax
%endif
%ifdef INPUT_UNIFIED
    stosq
%else
    mov [client_pt + 6*8], rax
%endif
%ifdef INPUT_UNIFIED
    stosq
%else
    mov [client_pt + 7*8], rax
%endif
%ifdef INPUT_UNIFIED
    stosq
%else
    mov [client_pt + 8*8], rax
%endif
%endif
    ; Con el bus parado retirar la hoja e invalidar IOVA 0x1000 en dominio 1.
    mov [_start + 14*PAGE + 8], rax
%ifdef INPUT_PAIR
    ; Una baja durante el aviso al lector o reset no invalida dos veces.
    cmp qword [domain_handle], 0
    je .retired
    cmp byte [closed], 3
    je .retired
    mov eax, 64
    cmp byte [generation], 1
    je .flush
    mov eax, 128
.flush:
    jmp submit_dma
.retired:
    mov qword [domain_handle], 0
    mov rax, cr3
    mov cr3, rax
    jmp channel_close
%else
    mov qword [_start + 13*PAGE + 8], 32
    cmp qword [_start + 13*PAGE], 32
    jne domain_stop
    mov [domain_handle], rax
    mov rax, cr3
    mov cr3, rax
    mov al, 'Z'
    out 0xe9, al
    jmp domain_stop.halt
%endif
domain_stop:
    mov al, '!'
    out 0xe9, al
.halt:
    hlt
    jmp .halt

section .peer_log
domain_handle: dq 0
