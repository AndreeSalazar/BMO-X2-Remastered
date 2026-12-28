ENTRY(authority_entry)
SECTIONS {
    . = 0x400000;
    .authority : { KEEP(*(.authority)) }
    .rodata : { *(.rodata .rodata.*) }
    /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
}
