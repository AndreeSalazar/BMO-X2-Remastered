ENTRY(usb_entry)
SECTIONS {
    . = 0x404000;
    .text : { KEEP(*(.usb_entry)) *(.text .text.*) }
    .rodata : { *(.rodata .rodata.*) }
    /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
}
