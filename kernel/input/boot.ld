ENTRY(_start)

PHDRS {
    code PT_LOAD FLAGS(5);
    data PT_LOAD FLAGS(6);
    client PT_LOAD FLAGS(4);
    domain PT_LOAD FLAGS(6);
    reader PT_LOAD FLAGS(4);
    aux PT_LOAD FLAGS(5);
}

SECTIONS {
    . = 0xffffffff80000000;
    .text : SUBALIGN(1) { *(.text) } :code
    ASSERT(SIZEOF(.text) <= 4096, "critico")
    . = ALIGN(4096);
    .limine_requests : { KEEP(*(.limine_requests)) } :data
    .early_tables ALIGN(16) : {
        early_gdt = .;
        *(.early_tables)
        SHORT(103)
        SHORT(early_tss & 0xffff)
        BYTE((early_tss >> 16) & 0xff)
        BYTE(0x89)
        BYTE(0)
        BYTE((early_tss >> 24) & 0xff)
        LONG((early_tss >> 32) & 0xffffffff)
        LONG(0)
        gdt_pointer = .;
        SHORT(gdt_pointer - early_gdt - 1)
        QUAD(early_gdt)
        idt_pointer = .;
        SHORT(64 * 16 - 1)
        QUAD(idt)
        . = ALIGN(8);
        *(.ipc)
    } :data
    . = _start + 4096 + 512;
    .fault_log ALIGN(16) : { *(.fault_log) } :data
    .early_tss ALIGN(16) : {
        early_tss = .;
        . += 4;
        /* RSP0 de #UD/#GP desde usuario, separado de A, B e IST3. */
        QUAD(_start + 4 * 4096 - 1536)
        . += 24;
        QUAD(_start + 6 * 4096)
        QUAD(_start + 8 * 4096)
        QUAD(_start + 4 * 4096 - 1024)
        . += 42;
        SHORT(104)
    } :data
    .peer_log ALIGN(8) : { *(.peer_log) } :data
    .pair ALIGN(16) : { *(.pair) } :data
    ASSERT(. <= _start + 8192, "estado")
    .bss ALIGN(4096) (NOLOAD) : { *(.bss) } :data
    .payload ALIGN(4096) : { *(.payload) } :client
    .commands ALIGN(4096) : { *(.commands) } :domain
    .domain ALIGN(4096) : { *(.domain) } :domain
    .reader ALIGN(4096) : { *(.reader) } :reader
    ASSERT(. == _start + 22 * 4096 || . == _start + 25 * 4096 || . == _start + 29 * 4096 || . == _start + 41 * 4096 || . == _start + 57 * 4096, "reserva")
    .aux ALIGN(4096) : SUBALIGN(1) { *(.aux) } :aux
    ASSERT(SIZEOF(.aux) <= 4096, "auxiliar")
    /DISCARD/ : { *(.comment) *(.note*) }
}
