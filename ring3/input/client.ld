ENTRY(start)
SECTIONS {
    . = base;
    .call : { KEEP(*(.call)) }
    . = base + 8;
    .exit : { KEEP(*(.exit)) }
    . = base + 16;
    .text : { KEEP(*(.entry)) *(.text .text.*) }
    .rodata : { *(.rodata .rodata.*) }
    /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
}
