ENTRY(start)
SECTIONS {
    . = 0x400000;
    .text : { KEEP(*(.start)) *(.text .text.*) }
    .rodata : { *(.rodata .rodata.*) }
    . = 0x400800;
    .peer : { KEEP(*(.peer)) }
    . = 0x400880;
    .work : { KEEP(*(.work)) }
    . = 0x400900;
    .worker : { KEEP(*(.worker)) }
    /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
}
