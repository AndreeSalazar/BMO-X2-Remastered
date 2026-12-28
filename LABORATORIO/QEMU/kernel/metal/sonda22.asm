; SONDA 22: passive loader CPU count + existing arena reservation, no device programming.
bits 64
default rel
%define PAGE 4096
%define ARENA 0x200000
%define CPU_SURVEY 1
%define ROWS 9
%define COLS 32
%define FB_WIDTH (COLS*16)
%define FB_HEIGHT (ROWS*24)
%include "entry/limine.inc"
section .limine_requests progbits alloc write align=8
    dq 0xf6b8f4b39de7d1ae, 0xfab91a6940fcb9cf
    dq 0x785c6ed015d3e316, 0x181e920a7852b9d9
base_revision:
    dq 0xf9562b2d5c95a6c8, 0x6a7b384944536bdc, 4
%macro request 3
    dq 0xc7b1dd30df4c8b88, 0x0a82e883a194f07b, %2, %3, 0
%1: dq 0
%endmacro
request framebuffer_response, 0x9d5827dcd881dd75, 0xa3148604f6fab11b
request executable_address_response, 0x71ba76863cc55f63, 0xb2644a48c516a487
request direct_response, 0x48dcf1cb8ad2b852, 0x63984e959a98244b
request memory_response, 0x67cf3d9d378a806f, 0xe304acdfc50c3c62
request module_response, 0x3e7e279702be32af, 0xca1c4f3bd1280cee
request mp_response, 0x95a67b819a1b857e, 0xa0b61b723b6a73e0
    dq 0 ; MP request flags
    dq 0xadc0e0531bb10d03, 0x9572709f31764c62
section .text
global _start
_start:
    cli
    cld
    lea rsp,[stack_top]
    cmp qword [base_revision+16],0
    jne blind
    mov rax,[framebuffer_response]
    test rax,rax
    jz blind
    cmp qword [rax+8],1
    jb blind
    mov rax,[rax+16]
    test rax,rax
    jz blind
    mov rax,[rax]
    test rax,rax
    jz blind
    cmp qword [rax+LimineFramebuffer.width],FB_WIDTH
    jb blind
    cmp qword [rax+LimineFramebuffer.height],FB_HEIGHT
    jb blind
    cmp word [rax+LimineFramebuffer.bpp],32
    jne blind
    cmp dword [rax+LimineFramebuffer.memory_model],0x08100801
    jne blind
    cmp word [rax+LimineFramebuffer.green_shift],0x0808
    jne blind
    cmp byte [rax+LimineFramebuffer.blue_shift],0
    jne blind
    mov rdx,[rax+LimineFramebuffer.pitch]
    cmp rdx,FB_WIDTH*4
    jb blind
    cmp rdx,0x100000
    ja blind
    test dl,3
    jnz blind
    mov rdi,[rax+LimineFramebuffer.address]
    test rdi,rdi
    jz blind
    imul rcx,rdx,FB_HEIGHT
    add rcx,rdi
    jc blind
    mov [fb],rdi
    mov [stride],rdx
    jmp arena_header
blind:
    mov al,'F'
halt:
    out 0xe9,al
.idle:
    hlt
    jmp .idle

arena_header:
    mov byte [stage],2
    mov rax,[module_response]
    test rax,rax
    jz finish
    cmp qword [rax+8],1
    jne finish
    mov rax,[rax+16]
    test rax,rax
    jz finish
    mov rax,[rax]
    test rax,rax
    jz finish
    cmp qword [rax+16],ARENA ; limine_file.size
    jne finish
    mov r15,[rax+8] ; limine_file.address
    test r15,r15
    jz finish
    test r15w,0xfff
    jnz finish
    mov byte [stage],3
    mov rax,[direct_response]
    test rax,rax
    jz finish
    mov rax,r15
    add rax,ARENA
    jc finish
    mov rax,[direct_response]
    mov r12,r15
    sub r12,[rax+8]
    jc finish
    test r12,r12
    jz finish
    test r12w,0xfff
    jnz finish
    mov r13,r12
    add r13,ARENA
    jc finish
    mov eax,0x80000000
    cpuid
    cmp eax,0x80000008
    jb finish
    mov eax,0x80000008
    cpuid
    movzx ecx,al
    cmp ecx,32
    jb finish
    cmp ecx,52
    ja finish
    mov r14,1
    shl r14,cl
        cmp r13,r14
    ja finish
    mov rax,[executable_address_response]
    test rax,rax
    jz finish
    lea rdx,[_start]
    cmp [rax+16],rdx
    jne finish
    mov rdx,[rax+8]
    test rdx,rdx
    jz finish
    test dx,0xfff
    jnz finish
    lea rcx,[image_end]
    lea rdi,[_start]
    sub rcx,rdi ; extent outside the arena
    add rcx,rdx
    jc finish
    cmp rcx,r14
    ja finish
    cmp r13,rdx
    jbe .separate
    cmp r12,rcx
    jb finish
.separate:
    mov [arena_base],r12
    jmp arena_map

arena_map:
    mov byte [stage],4
    mov rax,[memory_response]
    test rax,rax
    jz finish
    mov rcx,[rax+8]
    test rcx,rcx
    jz finish
    cmp rcx,4096
    ja finish
    mov rsi,[rax+16]
    test rsi,rsi
    jz finish
    xor r8d,r8d
.next:
    lodsq
    test rax,rax
    jz finish
    mov rdx,[rax] ; entry base
    mov rbx,[rax+8] ; entry length
    test rbx,rbx
    jz finish
    add rbx,rdx ; end
    jc finish
    cmp rdx,r13
    jae .skip
    cmp rbx,r12
    jbe .skip
    cmp qword [rax+16],6 ; executable and modules
    jne finish
    test dx,0xfff
    jnz finish
    test bx,0xfff
    jnz finish
    cmp rbx,r14
    ja finish
    cmp rdx,r12
    ja finish
    cmp rbx,r13
    jb finish
    inc r8d
    cmp r8d,1
    jne finish
.skip:
    loop .next
    cmp r8d,1
    jne finish
    mov dword [map_type],6
    mov dword [arena_pages],512
    jmp arena_bytes

arena_bytes:
    mov byte [stage],5
    mov rsi,r15
    mov ecx,65536
.next:
    cmp qword [rsi],1 ; V=1 TV=0, no translation granted
    jne finish
    mov rax,[rsi+8]
    or rax,[rsi+16]
    or rax,[rsi+24]
    jnz finish
    add rsi,32
    loop .next
    mov dword [arena_entries],65536
    mov byte [stage],6
    mov rax,[mp_response]
    test rax,rax
    jz finish
    mov ecx,[rax+16]
    mov [cpu_count],ecx
    cmp qword [rax+16],12
    jne finish
    mov byte [stage],9
    jmp finish
%include "metal/display.inc"
code_end:
section .data align=8
fb: dq 0
stride: dq 0
results:
stage: dd 1
profile: dd 22
arena_base: dq 0
arena_pages: dd 0
map_type: dd 0
arena_entries: dd 0
grants: dd 0
cpu_count: dd 0
cpu_expected: dd 12
panel:
    db ' BMO-X2_R / ARENA DTE           '
    db ' SONDA 22 / CPU + RESERVA       '
    db ' FASE PERFIL -------- --------  '
    db ' BASE LO HI  -------- --------  '
    db ' PAG MAPTIPO -------- --------  '
    db ' DTE GRANTS  -------- --------  '
    db ' CPU ESPERA  -------- --------  '
    db ' BMO / SIN PROGRAMACION DMA     '
    db ' PARADA / REVISAR FASE          '
complete: db ' FIN / RESERVA VERIFICADA       '
%include "metal/font.inc"
section .bss align=4096
stack: resb PAGE
stack_top:
image_end:
