; Limine base 4. El RSDP es virtual. Los enlaces de XSDT son fisicos.
section .limine_requests progbits alloc write align=8
    dq 0xf6b8f4b39de7d1ae, 0xfab91a6940fcb9cf
    dq 0x785c6ed015d3e316, 0x181e920a7852b9d9
base_revision:
    dq 0xf9562b2d5c95a6c8, 0x6a7b384944536bdc, 4
%macro request 3
    dq 0xc7b1dd30df4c8b88, 0x0a82e883a194f07b
    dq %2, %3, 0
%1: dq 0
%endmacro
%ifndef INPUT_PROBE12
request framebuffer_response, 0x9d5827dcd881dd75, 0xa3148604f6fab11b
%else
%define CPU_AP 1
%endif
request executable_address_response, 0x71ba76863cc55f63, 0xb2644a48c516a487
request direct_response, 0x48dcf1cb8ad2b852, 0x63984e959a98244b
request memory_response, 0x67cf3d9d378a806f, 0xe304acdfc50c3c62
request rsdp_response, 0xc5e77b6b397e7b43, 0x27637845accdcf3c
%ifdef CPU_AP
request mp_response, 0x95a67b819a1b857e, 0xa0b61b723b6a73e0
    dq 0 ; xAPIC
%endif
    dq 0xadc0e0531bb10d03, 0x9572709f31764c62
