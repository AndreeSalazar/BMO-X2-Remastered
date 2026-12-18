ENTRY(_start)
PHDRS {
    code PT_LOAD FLAGS(5);
    data PT_LOAD FLAGS(6);
    client PT_LOAD FLAGS(4);
    stacks PT_LOAD FLAGS(6);
    policy PT_LOAD FLAGS(5);
    surface PT_LOAD FLAGS(6);
}
SECTIONS {
    . = 0xffffffff80000000;
    .text : SUBALIGN(1) { *(.text) } :code
    ASSERT(SIZEOF(.text) <= 4096, "critico SMP")
    . = ALIGN(4096);
    .limine_requests : { KEEP(*(.limine_requests)) } :data
    .data : { *(.data) } :data
    .bss ALIGN(4096) (NOLOAD) : { *(.bss) } :data
    ASSERT(. == _start + 24*4096, "datos SMP")
    .client : { *(.client) } :client
    ASSERT(SIZEOF(.client) <= 4096, "servicio")
    .stacks ALIGN(4096) (NOLOAD) : { *(.stacks) } :stacks
    ASSERT(. == _start + 27*4096, "pilas CPL3")
    .policy : { *(.policy) } :policy
    ASSERT(SIZEOF(.policy) <= 4096, "politica")
    .surface ALIGN(4096) (NOLOAD) : { *(.surface) } :surface
    ASSERT(. == _start + 29*4096, "pagina de usuario")
    /DISCARD/ : { *(.comment) *(.note*) }
}
