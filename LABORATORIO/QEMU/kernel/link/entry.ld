ENTRY(_start)

PHDRS {
    code PT_LOAD FLAGS(5);
    data PT_LOAD FLAGS(6);
    client PT_LOAD FLAGS(4);
    domain PT_LOAD FLAGS(6);
}

SECTIONS {
    . = 0xffffffff80000000;
    .text : SUBALIGN(1) { *(.text) } :code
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
        SHORT(early_idt_end - early_idt - 1)
        QUAD(early_idt)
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
    .clock ALIGN(16) : { *(.clock) } :data
    .grants ALIGN(8) : { *(.grants) } :data
    . = _start + 4096 + 1264;
    .irq_state ALIGN(16) : { *(.irq_state) } :data
    .fx ALIGN(16) : { *(.fx) } :data
    .peer_log ALIGN(8) : { *(.peer_log) } :data
    .early_idt ALIGN(16) : {
        early_idt = .;
        SHORT(early_de_handler & 0xffff)
        SHORT(0x08)
        BYTE(0)
        BYTE(0x8e)
        SHORT((early_de_handler >> 16) & 0xffff)
        LONG((early_de_handler >> 32) & 0xffffffff)
        LONG(0)
        . += 5 * 16;
        SHORT(early_ud_handler & 0xffff)
        SHORT(0x08)
        BYTE(0)
        BYTE(0x8e)
        SHORT((early_ud_handler >> 16) & 0xffff)
        LONG((early_ud_handler >> 32) & 0xffffffff)
        LONG(0)
        . += 16;
        SHORT(early_df_handler & 0xffff)
        SHORT(0x08)
        BYTE(2)
        BYTE(0x8e)
        SHORT((early_df_handler >> 16) & 0xffff)
        LONG((early_df_handler >> 32) & 0xffffffff)
        LONG(0)
        . += 3 * 16;
        SHORT(early_ss_handler & 0xffff)
        SHORT(0x08)
        BYTE(0)
        BYTE(0x8e)
        SHORT((early_ss_handler >> 16) & 0xffff)
        LONG((early_ss_handler >> 32) & 0xffffffff)
        LONG(0)
        SHORT(early_gp_handler & 0xffff)
        SHORT(0x08)
        BYTE(0)
        BYTE(0x8e)
        SHORT((early_gp_handler >> 16) & 0xffff)
        LONG((early_gp_handler >> 32) & 0xffffffff)
        LONG(0)
        SHORT(early_pf_handler & 0xffff)
        SHORT(0x08)
        BYTE(1)
        BYTE(0x8e)
        SHORT((early_pf_handler >> 16) & 0xffff)
        LONG((early_pf_handler >> 32) & 0xffffffff)
        LONG(0)
        . += 16;
        SHORT(early_mf_handler & 0xffff)
        SHORT(0x08)
        BYTE(0)
        BYTE(0x8e)
        SHORT((early_mf_handler >> 16) & 0xffff)
        LONG((early_mf_handler >> 32) & 0xffffffff)
        LONG(0)
        SHORT(early_ac_handler & 0xffff)
        SHORT(0x08)
        BYTE(0)
        BYTE(0x8e)
        SHORT((early_ac_handler >> 16) & 0xffff)
        LONG((early_ac_handler >> 32) & 0xffffffff)
        LONG(0)
        . += 16;
        SHORT(early_xm_handler & 0xffff)
        SHORT(0x08)
        BYTE(0)
        BYTE(0x8e)
        SHORT((early_xm_handler >> 16) & 0xffff)
        LONG((early_xm_handler >> 32) & 0xffffffff)
        LONG(0)
        . += 12 * 16;
        SHORT(timer_irq & 0xffff)
        SHORT(0x08)
        BYTE(3)
        BYTE(0x8e)
        SHORT((timer_irq >> 16) & 0xffff)
        LONG((timer_irq >> 32) & 0xffffffff)
        LONG(0)
        . += 9 * 16;
        SHORT(device_irq & 0xffff)
        SHORT(0x08)
        BYTE(3)
        BYTE(0x8e)
        SHORT((device_irq >> 16) & 0xffff)
        LONG((device_irq >> 32) & 0xffffffff)
        LONG(0)
        early_idt_end = .;
    } :data
    .bss ALIGN(4096) (NOLOAD) : { *(.bss) } :data
    .client ALIGN(4096) : {
        KEEP(*(.client))
        . = ALIGN(16);
        KEEP(*(.spin))
        *(.text.*)
        *(.rodata .rodata.*)
        . = ALIGN(4096);
        . += 8192;
        KEEP(*(.data))
        . = ALIGN(4096);
    } :client =0
    .domain ALIGN(4096) : { KEEP(*(.domain)) } :domain
    /DISCARD/ : { *(.comment) *(.note*) }
}
