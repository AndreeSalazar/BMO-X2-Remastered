; Solo BSP, IF=DF=0. Mapa de entrega, pila propia, sin peticion MP.
; Estado privado de un escritor. No hay CPL3, IPI, PCI, MMIO ni WRMSR.
; RAX..RDX y R8..R12 volatiles. RSI recorre la MADT ya acotada.
%include "cpu/amd/ryzen_5_5600x/topology/parked.inc"
survey:
    mov byte [stage], 3
    check_vendor
    cmp eax, 1
    jb .reject_map
    mov r12d, eax
    mov eax, 1
    cpuid
    mov [signature], eax
    mov [features], edx
    mov r11d, ecx
    shr ebx, 24
    mov [bsp_id], ebx
    cmp eax, 0x00a20f12
    jne .reject_map
    test ebx, ebx
    jnz .reject_map
    not edx
    test edx, 0x07810261
    jnz .reject_map
    mov eax, 0x80000000
    cpuid
    mov [max_leaf], eax
    cmp eax, 0x80000001
    jb .reject_map
    mov eax, 0x80000001
    cpuid
    mov [extended], edx
    mov [amd_flags], ecx
    not edx
    test edx, 0x20100800
    jnz .reject_map
    mov byte [stage], 4
    mov rsi, [madt]
    test rsi, rsi
    jz .reject_map
    mov ebp, [rsi+4]
    mov [length], ebp
    sub ebp, 44
    jbe .reject_map
    mov eax, [rsi+40]
    mov [flags], eax
    cmp eax, 1
    jne .reject_map
    mov ecx, 0x1b
    rdmsr
    mov [apic_lo], eax
    mov [apic_hi], edx
    xor eax, 0x900
    cmp eax, [rsi+36]
    jne .reject_map
    test edx, edx
    jnz .reject_map
    jmp .walk
.reject_map:
    jmp finish
.walk:
    mov byte [stage], 5
    add rsi, 44
    xor r8d, r8d
.next:
    cmp ebp, 2
    jb .reject_madt
    movzx ecx, byte [rsi+1]
    cmp ecx, 2
    jb .reject_madt
    cmp ecx, ebp
    ja .reject_madt
    mov al, [rsi]
    test al, al
    jz .cpu
    cmp al, 1
    je .io
    cmp al, 2
    je .iso
    cmp al, 4
    jne .reject_madt
    cmp ecx, 6
    jne .reject_madt
    cmp byte [rsi+5], 1
    jne .reject_madt
    jmp .advance
.io:
    cmp ecx, 12
    jne .reject_madt
    inc dword [io_count]
    jmp .advance
.iso:
    cmp ecx, 10
    jne .reject_madt
    jmp .advance
.reject_madt:
    jmp finish
.cpu:
    cmp ecx, 8
    jne .reject_madt
    cmp dword [rsi+4], 0
    jne .enabled
    inc dword [disabled]
    jmp .advance
.enabled:
    collect_lapic
    inc dword [enabled]
    mov [mask], r8d
.advance:
    add rsi, rcx
    sub ebp, ecx
    jnz .next
    cmp r8d, 0xfff
    jne .reject_madt

; TopologyExtensions es obligatoria en metal. La hoja 0Bh solo es de control.
topology:
    mov byte [stage], 6
    bt dword [amd_flags], 22
    jnc .virtual
    cmp dword [max_leaf], 0x8000001e
    jb .reject
    mov eax, 0x8000001e
    mov [origin], eax
    cpuid
    mov [topo_id], eax
    mov [topo_core], ebx
    mov [topo_node], ecx
    test eax, eax
    jnz .reject
    cmp ebx, 0x100
    jne .reject
    test ecx, 0x7ff
    jnz .reject
    shr ebx, 8
    inc ebx
    mov [smt], ebx
    jmp .done
.reject:
    jmp finish
.virtual:
    bt r11d, 31
    jnc .reject
    cmp r12d, 11
    jb .reject
    mov byte [stage], 7
    mov eax, 11
    mov [origin], eax
    xor ecx, ecx
    cpuid
    cmp eax, 1
    jne .reject
    cmp ebx, 2
    jne .reject
    mov [smt], ebx
    cmp ecx, 0x100
    jne .reject
    test edx, edx
    jnz .reject
    mov eax, 11
    mov ecx, 1
    cpuid
    cmp eax, 4
    jne .reject
    cmp ebx, 12
    jne .reject
    cmp ecx, 0x201
    jne .reject
    test edx, edx
    jnz .reject
.done:
%ifdef CPU_AP
%include "cpu/amd/ryzen_5_5600x/diagnostics/master_ap.inc"
%ifdef CPU_IPI
%include "cpu/amd/ryzen_5_5600x/ipi/memory.inc"
%include "cpu/amd/ryzen_5_5600x/ipi/local.inc"
%ifdef CPU_RETIRE
%include "cpu/amd/ryzen_5_5600x/diagnostics/retire.inc"
%else
%include "cpu/amd/ryzen_5_5600x/ipi/rounds.inc"
%endif
%endif
%else
    mov byte [stage], 9
    jmp finish
%endif
%ifdef CPU_BRANCH
%include "usb_b/observe.inc"
%endif
%ifdef CPU_ACTIVE
code_end:
section .aux
%elifdef CPU_ROUTE
; El panel solo se ejecuta en la raiz del cargador. La ventana ECAM
; temporal usa el indice 13 en la otra raiz y nunca toca este codigo.
code_end:
section .aux progbits alloc exec nowrite align=1
%endif
%include "metal/display.inc"
%ifdef CPU_ACTIVE
aux_end:
%elifdef CPU_ROUTE
aux_end:
%else
code_end:
%endif

section .data align=8
fb: dq 0
stride: dq 0
madt: dq 0
results:
stage: dd 1
origin: dd 0
signature: dd 0
bsp_id: dd 0
features: dd 0
extended: dd 0
apic_lo: dd 0
apic_hi: dd 0
length: dd 0
flags: dd 0
enabled: dd 0
disabled: dd 0
mask: dd 0
io_count: dd 0
max_leaf: dd 0
amd_flags: dd 0
%ifdef CPU_ACTIVE
entered:
%endif
topo_id: dd 0
%ifdef CPU_ACTIVE
returned:
%endif
topo_core: dd 0
topo_node: dd 0
smt: dd 0
%ifdef CPU_AP
mp_mask: dd 0
%ifdef CPU_IPI
ready: dd 0
rounds: dd 0
received: dd 0
done: dd 0
failure: dd 0
%else
rest: dd 0
target_id: dd 0
observed: dd 0
core: dd 0
ack: dd 0
%endif
%endif
%ifdef CPU_BRANCH
members: dd 0
masters: dd 0
%ifdef CPU_OWNER
pending_mask:
%endif
gaps: dd 0
%ifdef CPU_OWNER
unknown_mask:
%endif
port_acs: dd 0
scanned: dd 0
reason: dd 0x70
%endif
results_end:
%ifdef CPU_IPI
directory: times THREADS dq 0
root_pa: dq 0
%elifdef CPU_AP
selected: dq 0
receipt_id: dd 0
receipt_core: dd 0
receipt: dd 0
idle_bits: dd 0
%endif
%ifdef CPU_BRANCH
mcfg: dq 0
window_ok: dd 0
; MCFG de la placa, hoja AMD, puerto, bus y modelos en orden 0,1,2,3,4,puente.
board: dq 0, 0xf0000000, 0x7f000000
    dd 0x8000001e, 0x41, 0x2b
models: dd 0x14851022,0x14861022,0,0x149c1022,0x14871022,0x14841022
%endif
panel:
    db ' BMO-X2_R / RYZEN 5 5600X       '
%ifdef CPU_BRANCH
%ifdef CPU_ACTIVE
    db ' SONDA 10 / CPL3 / ECAM         '
%elifdef CPU_REVOKE
    db ' SONDA 09 / ECAM / HEX          '
%elifdef CPU_ROUTE
    db ' SONDA 17 / INTX / HEX          '
%elifdef CPU_OWNER
    db ' SONDA 08 / USB B / HEX         '
%else
    db ' SONDA 07 / USB B / HEX         '
%endif
%elifdef CPU_RETIRE
    db ' SONDA 06 / RETIRADA / HEX      '
%elifdef CPU_IPI
    db ' SONDA 03 / MASTER + IPI / HEX  '
%elifdef CPU_AP
    db ' SONDA 02 / MASTER + AP / HEX   '
%else
    db ' BSP / SONDA 01 / HEX           '
%endif
    db ' FASE HOJA   -------- --------  '
    db ' FIRMA BSP   -------- --------  '
    db ' EDX EXT     -------- --------  '
    db ' APIC LO HI  -------- --------  '
    db ' MADT FLAGS  -------- --------  '
    db ' ON OFF      -------- --------  '
    db ' MASK IO     -------- --------  '
    db ' MAX ECX     -------- --------  '
%ifdef CPU_ACTIVE
    db ' CPL3 EN FIN -------- --------  '
%else
    db ' ID CORE     -------- --------  '
%endif
    db ' NODE SMT    -------- --------  '
%ifdef CPU_RETIRE
    db ' MP LISTOS   -------- --------  '
    db ' FASE ACUSE  -------- --------  '
    db ' BAJA ERROR  -------- --------  '
%ifdef CPU_BRANCH
%ifdef CPU_ROUTE
    db ' GRUPO X BME -------- --------  '
%elifdef CPU_OWNER
    db ' GRUPO CMD   -------- --------  '
%else
    db ' GRUPO BME   -------- --------  '
%endif
%ifdef CPU_REVOKE
    db ' RID MODELO  -------- --------  '
%elifdef CPU_ROUTE
    db ' ACS P B ND  -------- --------  '
%elifdef CPU_OWNER
    db ' IRQP DUDA   -------- --------  '
%else
    db ' HUECO ACS   -------- --------  '
%endif
    db ' VISTOS COD  -------- --------  '
    db ' USB B DENEGADO / SIN DMA       '
%else
    db ' 12 HILOS / SIN DMA             '
%endif
%elifdef CPU_IPI
    db ' MP LISTOS   -------- --------  '
    db ' RONDAS IPI  -------- --------  '
    db ' FIN ERROR   -------- --------  '
    db ' 12 HILOS / SIN DMA            ',32
%elifdef CPU_AP
    db ' MP REPOSO   -------- --------  '
    db ' META ID     -------- --------  '
    db ' CORE ACK    -------- --------  '
    db ' SOLO AP 02 / SIN DMA           '
%else
    db ' SIN DMA / SIN INICIAR AP       '
%endif
    db ' PARADA / REVISAR FASE          '
%include "metal/font.inc"
%ifdef CPU_ACTIVE
complete: db ' FIN / 2 CPL3 / 12 BAJAS / BLOQ '
%elifdef CPU_REVOKE
complete: db ' FIN / 12 BAJAS ECAM / USB BLOQ '
%elifdef CPU_BRANCH
complete: db ' FIN / 12 BAJAS / USB B BLOQ    '
%elifdef CPU_RETIRE
complete: db ' FIN / 12 BAJAS VERIFICADAS     '
%elifdef CPU_IPI
complete: db ' FIN / 12 HILOS + 88 IPI OK     '
%elifdef CPU_AP
complete: db ' FIN / MASTER + AP 02 OK        '
%else
complete: db ' FIN / BSP VERIFICADO           '
%endif
state_end:
section .bss align=4096
%ifdef CPU_IPI
stack_top:
%ifdef CPU_RETIRE
slots: resb 6*PAGE
loan: resb PAGE
%else
    resb (THREADS-1)*PAGE
%endif
root: resb PAGE
pdpt: resb PAGE
pd: resb PAGE
pt: resb PAGE
%else
stack: resb PAGE
stack_top:
%ifdef CPU_AP
ap_stack: resb PAGE
ap_top:
%endif
%endif
