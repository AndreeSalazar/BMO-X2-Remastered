section .data align=16
physical: dq 0
video: dq 0
token: dq 0
serial: dd 0
scroll: dd 0
reason: db 0
align 8, db 0
gdt:
    dq 0, 0x00af9b000000ffff, 0x00cf93000000ffff
    dq 0x00cff3000000ffff, 0x00affb000000ffff
descriptor:
    dq 0x0000890000000067, 0xffffffff
gdtr: dw 55
    dq gdt
idtr: dw PAGE-1
    dq idt
tss:
    dd 0
    dq KSP,0,0,0,IST1,IST2
    times 102-($-tss) db 0
    dw 104
state_end:
section .bss align=4096
idt: resb PAGE
boot_stack: resb PAGE
boot_top:
fault_stack: resb PAGE
df_stack: resb PAGE
root: resb PAGE
high_l3: resb PAGE
high_l2: resb PAGE
high_pt: resb PAGE
low_l3: resb PAGE
low_l2: resb PAGE
low_pt: resb PAGE
video_pt: resb PAGE

section .client progbits alloc noexec nowrite align=4096
client: incbin "user.bin"
client_end:
section .buffers nobits alloc noexec write align=4096
user_stack: resb PAGE
tile_page: resb PAGE
frame: resb FRAME_PAGES*PAGE
end_image:
