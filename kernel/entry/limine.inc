; Layout de la entrega Limine v3. Direcciones virtuales del cargador.
%define LIMINE_REV_ACK 16
%define LIMINE_FB_COUNT 8
%define LIMINE_FB_ARRAY 16

struc LimineFramebuffer
    .address: resq 1
    .width: resq 1
    .height: resq 1
    .pitch: resq 1
    .bpp: resw 1
    .memory_model: resb 1
    .red_size: resb 1
    .red_shift: resb 1
    .green_size: resb 1
    .green_shift: resb 1
    .blue_size: resb 1
    .blue_shift: resb 1
endstruc

%macro limine_requests 0
section .limine_requests progbits alloc write align=8
    dq 0xf6b8f4b39de7d1ae, 0xfab91a6940fcb9cf
    dq 0x785c6ed015d3e316, 0x181e920a7852b9d9
base_revision:
    dq 0xf9562b2d5c95a6c8, 0x6a7b384944536bdc, 3
    dq 0xc7b1dd30df4c8b88, 0x0a82e883a194f07b
    dq 0x9d5827dcd881dd75, 0xa3148604f6fab11b, 0
framebuffer_response:
    dq 0
    dq 0xc7b1dd30df4c8b88, 0x0a82e883a194f07b
    dq 0x71ba76863cc55f63, 0xb2644a48c516a487, 0
executable_address_response:
    dq 0
    dq 0xadc0e0531bb10d03, 0x9572709f31764c62
%endmacro
