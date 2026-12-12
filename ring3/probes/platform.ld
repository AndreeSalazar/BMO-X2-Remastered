ENTRY(start)
SECTIONS {
    . = 0x400000;
    .text : { KEEP(*(.start)) *(.text .text.*) }
    .rodata : { *(.rodata .rodata.*) }
    /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
}
