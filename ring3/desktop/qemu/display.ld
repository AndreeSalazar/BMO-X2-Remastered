ENTRY(start)
SECTIONS {
    . = 0x400000;
    .text : { KEEP(*(.entry)) *(.text .text.*) }
    . = ALIGN(4096);
    .rodata : { *(.rodata .rodata.*) *(.data.rel.ro*) *(.got*) }
    .forbidden : { *(.bss .bss.* .data .data.*) }
    ASSERT(SIZEOF(.forbidden) == 0, "estado global de usuario")
    /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
}
