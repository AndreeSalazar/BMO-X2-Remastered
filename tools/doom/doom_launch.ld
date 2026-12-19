/* ELF fijo de Ring 3. Guardas ausentes del mapa, sin relocacion en runtime. */
ENTRY(_start)
PHDRS {
    text PT_LOAD FLAGS(5);
    constants PT_LOAD FLAGS(4);
    data PT_LOAD FLAGS(6);
    stack PT_LOAD FLAGS(6);
}
SECTIONS {
    . = 0x00400000;
    .text : { KEEP(*(.text.entry)) *(.text .text.*) } :text
    . = ALIGN(4096);
    .rodata : { *(.rodata .rodata.*) *(.eh_frame_hdr) } :constants
    . = ALIGN(4096);
    .data : { *(.data .data.*) *(.got .got.*) } :data
    .bss (NOLOAD) : { *(.bss .bss.*) *(COMMON) } :data
    . = ALIGN(4096);
    .heap (NOLOAD) : {
        __doom_heap_start = .;
        . += 16 * 1024 * 1024;
        __doom_heap_end = .;
    } :data
    . = ALIGN(4096) + 4096;
    .stack (NOLOAD) : {
        __doom_stack_start = .;
        . += 128 * 1024;
        __doom_stack_top = .;
    } :stack
    ASSERT(. < 0x04000000, "solape con el prestamo IWAD")
    /DISCARD/ : { *(.comment) *(.note*) *(.llvm_addrsig) *(.eh_frame) }
}
