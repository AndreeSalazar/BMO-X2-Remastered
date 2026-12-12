ENTRY(_start)
PHDRS {
    rx PT_LOAD FLAGS(5);
    rw PT_LOAD FLAGS(6);
    client PT_LOAD FLAGS(4);
    snapshot PT_LOAD FLAGS(6);
    idt PT_LOAD FLAGS(4);
    aux PT_LOAD FLAGS(5);
    arena PT_LOAD FLAGS(6);
}
SECTIONS {
    . = 0xffffffff80000000;
    .text : { *(.text) } :rx
    . = ALIGN(4096);
    .requests : { *(.requests) } :rw
    .early_tables ALIGN(16) : {
        early_gdt = .;
        *(.early_tables)
        SHORT(103)
        SHORT(early_tss & 0xffff)
        BYTE((early_tss >> 16) & 0xff)
        BYTE(0x89) BYTE(0)
        BYTE((early_tss >> 24) & 0xff)
        LONG((early_tss >> 32) & 0xffffffff) LONG(0)
        gdt_pointer = .;
        SHORT(gdt_pointer - early_gdt - 1)
        QUAD(early_gdt)
        idt_pointer = .;
        SHORT(4095)
        QUAD(_start + 15 * 4096)
    } :rw
    .tss ALIGN(16) : {
        early_tss = .;
        . += 4;
        QUAD(_start + 4*4096 - 1536)
        . += 24;
        QUAD(_start + 6*4096)
        QUAD(_start + 8*4096)
        QUAD(_start + 4*4096 - 1024)
        . += 42;
        SHORT(104)
    } :rw
    .state ALIGN(16) : { *(.state) } :rw
    .scratch ALIGN(16) (NOLOAD) : { *(.scratch) } :rw
    ASSERT(. <= _start + 8192, "estado supera una pagina")
    .bss ALIGN(4096) (NOLOAD) : { *(.bss) } :rw
    .client ALIGN(4096) : {
        *(.data)
        . = ALIGN(4096);
        . += 4096;
    } :client =0
    .snapshot (NOLOAD) : { *(.snapshot) } :snapshot
    .gates ALIGN(4096) : { *(.gates) } :idt
    .aux ALIGN(4096) : { *(.aux) } :aux
    .arena ALIGN(4096) (NOLOAD) : { *(.arena) } :arena
    /DISCARD/ : { *(.comment) *(.note*) }
    ASSERT(ADDR(.gates) == _start + 15*4096, "mapa incorrecto")
}
