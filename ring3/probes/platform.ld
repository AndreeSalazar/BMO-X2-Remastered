ENTRY(start)
SECTIONS {
    . = 0x400000;
    .text : { KEEP(*(.start)) *(.text .text.*) }
    .rodata : { *(.rodata .rodata.*) }
    . = 0x400800;
    .peer : { KEEP(*(.peer)) }
    /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
}
