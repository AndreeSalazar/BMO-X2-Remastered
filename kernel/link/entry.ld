ENTRY(_start)

PHDRS {
    code PT_LOAD FLAGS(5);
    data PT_LOAD FLAGS(6);
}

SECTIONS {
    . = 0xffffffff80000000;
    .text : { *(.text) } :code
    . = ALIGN(4096);
    .limine_requests : { KEEP(*(.limine_requests)) } :data
    .bss (NOLOAD) : { *(.bss) } :data
    /DISCARD/ : { *(.comment) *(.note*) }
}
