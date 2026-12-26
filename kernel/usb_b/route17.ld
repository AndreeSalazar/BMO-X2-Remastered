ENTRY(_start)
PHDRS {
    code PT_LOAD FLAGS(5);
    data PT_LOAD FLAGS(6);
    panel PT_LOAD FLAGS(5);
}
SECTIONS {
    . = 0xffffffff80000000;
    .text : SUBALIGN(1) { *(.text) } :code
    ASSERT(SIZEOF(.text) <= 4096, "codigo critico")
    . = ALIGN(4096);
    .limine_requests : { KEEP(*(.limine_requests)) } :data
    .data : { *(.data) } :data
    ASSERT(. <= _start + 8192, "estado")
    .bss ALIGN(4096) (NOLOAD) : { *(.bss) } :data
    ASSERT(. == _start + 13*4096, "reserva del diagnostico")
    . = _start + 14*4096;
    .aux : { *(.aux) } :panel
    ASSERT(SIZEOF(.aux) <= 2048, "panel")
    /DISCARD/ : { *(.comment) *(.note*) }
}
