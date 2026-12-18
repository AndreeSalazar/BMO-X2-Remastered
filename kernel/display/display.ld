ENTRY(_start)
PHDRS {
    kernel PT_LOAD FLAGS(5);
    data PT_LOAD FLAGS(6);
    user PT_LOAD FLAGS(4);
    buffers PT_LOAD FLAGS(6);
}
SECTIONS {
    . = 0xffffffff80000000;
    .text : { *(.text) } :kernel
    ASSERT(SIZEOF(.text)<=4096, "critico")
    . = ALIGN(4096);
    .limine_requests : { KEEP(*(.limine_requests)) } :data
    .data : { *(.data) } :data
    .bss ALIGN(4096) (NOLOAD) : { *(.bss) } :data
    ASSERT(.==_start+14*4096, "datos")
    .client : { *(.client) } :user
    ASSERT(SIZEOF(.client)>12288 && SIZEOF(.client)<=16384, "Rust")
    .buffers ALIGN(4096) (NOLOAD) : { *(.buffers) } :buffers
    ASSERT(.==_start+489*4096, "cuadro")
    /DISCARD/ : { *(.comment) *(.note*) }
}
