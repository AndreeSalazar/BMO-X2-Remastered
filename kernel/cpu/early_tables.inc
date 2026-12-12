; Solo BSP, IF=0, RSP=stack_top. La instalacion entra por salto y
; termina en la prueba controlada. Los selectores 0x28/0x30 de entrega
; conservan descriptores equivalentes. Las puertas usan nuestro CS 0x08.
extern gdt_pointer, idt_pointer

section .text
install_early_tables:
    lgdt [gdt_pointer]
    lidt [idt_pointer]
    mov ax, 0x38                     ; Descriptor TSS de 16 bytes.
    ltr ax
    jmp wake_fault

section .early_tables progbits alloc write align=16
    dq 0
    dq 0x00af9b000000ffff              ; CS 0x08, codigo largo DPL0
    dq 0x00cf93000000ffff              ; SS 0x10, datos DPL0
    dq 0x00cff3000000ffff              ; SS 0x1b, datos DPL3
    dq 0x00affb000000ffff              ; CS 0x23, codigo largo DPL3
    dq 0x00af9b000000ffff              ; CS 0x28 empleado en la entrega
    dq 0x00cf93000000ffff              ; SS 0x30 empleado en la entrega
