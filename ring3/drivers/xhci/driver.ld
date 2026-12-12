ENTRY(usb_entry)
SECTIONS {
    . = 0x403000;
    .wait : { KEEP(*(.wait)) }
    . = 0x403010;
    .text : { KEEP(*(.usb_entry)) *(.text .text.*) }
    .rodata : { *(.rodata .rodata.*) }
    /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
}
