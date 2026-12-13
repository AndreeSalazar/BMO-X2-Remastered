ENTRY(_start)
PHDRS {
    code PT_LOAD FLAGS(5);
    data PT_LOAD FLAGS(6);
}
SECTIONS {
    . = 0xffffffff80000000;
    .text : SUBALIGN(1) { *(.text) } :code
    ASSERT(SIZEOF(.text) <= 4096, "RX")
    . = ALIGN(4096);
    .limine_requests : { KEEP(*(.limine_requests)) } :data
    .data : { *(.data) } :data
    ASSERT(. <= _start + 6144, "estado")
    . = _start + 8192;
    stack_top = .;
    .bss (NOLOAD) : { *(.bss) } :data
    ASSERT(. == _start + 38*4096, "reserva Ryzen")
    /DISCARD/ : { *(.comment) *(.note*) }
}
