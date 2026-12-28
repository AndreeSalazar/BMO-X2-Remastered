/* Variante Doom de QEMU. Las tablas por proceso no son parte del RX. */
ENTRY(_start)
PHDRS {
    code PT_LOAD FLAGS(5);
    data PT_LOAD FLAGS(6);
    idt PT_LOAD FLAGS(4);
    tables PT_LOAD FLAGS(6);
    payload PT_LOAD FLAGS(4);
    guest_ram PT_LOAD FLAGS(6);
    wad PT_LOAD FLAGS(4);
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
        BYTE((early_tss >> 24) & 0xff)
        BYTE(0x80)
        LONG(0xffffffff)
        LONG(0)
        gdt_pointer = .;
        SHORT(gdt_pointer-early_gdt-1)
        QUAD(early_gdt)
        idt_pointer = .;
        SHORT(4095)
        QUAD(guest_idt)
    } :data
    .tss ALIGN(16) : {
        early_tss = .;
        LONG(0)
        QUAD(_start + 4*4096)
        . += 90;
        SHORT(104)
    } :data
    .pair ALIGN(8) : { *(.pair) } :data
    ASSERT(. <= _start + 8192, "estado")
    .bss ALIGN(4096) (NOLOAD) : { *(.bss) } :data
    .gates ALIGN(4096) : { *(.gates) } :idt
    ASSERT(guest_idt == _start+12*4096, "IDT fija")
    .guest_pts ALIGN(4096) (NOLOAD) : { *(.guest_pts) } :tables
    .guest_code ALIGN(4096) : { *(.guest_code) } :payload
    .guest_const ALIGN(4096) : { *(.guest_const) } :payload
    .guest_data ALIGN(4096) : { *(.guest_data) } :guest_ram
    .guest_bss (NOLOAD) : { *(.guest_bss) } :guest_ram
    .guest_stack ALIGN(4096) (NOLOAD) : { *(.guest_stack) } :guest_ram
    .nic_state ALIGN(4096) (NOLOAD) : { *(.nic_state) } :guest_ram
    .guest_wad ALIGN(4096) : { *(.guest_wad) } :wad
    /DISCARD/ : { *(.comment) *(.note*) }
}
