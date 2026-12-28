ENTRY(_start)
PHDRS {
    code PT_LOAD FLAGS(5);
    data PT_LOAD FLAGS(6);
    aux PT_LOAD FLAGS(5);
    tasks PT_LOAD FLAGS(5);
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
    ASSERT(. == _start + (DEFINED(retire_probe) ? 13 : DEFINED(ipi_entry) ? 17 : (DEFINED(ap_entry) ? 4 : 3))*4096, "reserva del diagnostico")
    .aux ALIGN(4096) : { *(.aux) } :aux
    .tasks ALIGN(4096) : { *(.tasks) } :tasks
    ASSERT(. <= _start + 15*4096, "imagen de servicios")
    /DISCARD/ : { *(.comment) *(.note*) }
}
