ENTRY(_start)
PHDRS {
    code PT_LOAD FLAGS(5);
    data PT_LOAD FLAGS(6);
    aux PT_LOAD FLAGS(5);
    tasks PT_LOAD FLAGS(5);
}
SECTIONS {
    . = 0xffffffff80000000;
    .text : SUBALIGN(1) { kernel.o(.text) } :code
    ASSERT(SIZEOF(.text) <= 4096, "codigo critico")
    . = ALIGN(4096);
    .limine_requests : { KEEP(*(.limine_requests)) } :data
    .data : { kernel.o(.data) } :data
    ASSERT(. <= _start + 8192, "estado")
    .bss ALIGN(4096) (NOLOAD) : { kernel.o(.bss) } :data
    ASSERT(. == _start + 13*4096, "reserva del diagnostico")
    .aux ALIGN(4096) : { kernel.o(.aux) } :aux
    .tasks ALIGN(4096) : {
        kernel.o(.tasks)
        rust.o(.text .text.*)
        *(.text .text.*)
        tasks_end = .;
    } :tasks
    ASSERT(. <= _start + 15*4096, "servicio CPL3")
    /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) *(.llvm_addrsig*) }
}
