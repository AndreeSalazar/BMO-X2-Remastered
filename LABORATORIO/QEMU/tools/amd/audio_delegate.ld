ENTRY(_start)
PHDRS {
    code PT_LOAD FLAGS(5);
    control PT_LOAD FLAGS(6);
    pcm PT_LOAD FLAGS(4);
    state PT_LOAD FLAGS(6);
}
SECTIONS {
    . = 0xffffffff80000000;
    .text : { *(.text) } :code
    ASSERT(SIZEOF(.text) <= 512, "entrada fixture AC97")
    .text.device : { *(.text.device) } :code
    ASSERT(SIZEOF(.text.device) <= 512, "acceso AC97")
    .text.irq : { *(.text.irq) } :code
    ASSERT(SIZEOF(.text.irq) <= 512, "aviso de dispositivo")
    .text.rtc : { *(.text.rtc) } :code
    ASSERT(SIZEOF(.text.rtc) <= 512, "alarma RTC")
    .text.reopen : { *(.text.reopen) } :code
    ASSERT(SIZEOF(.text.reopen) <= 512, "reapertura AC97")
    .limine_requests ALIGN(4096) : { KEEP(*(.limine_requests)) } :control
    .pcm ALIGN(4096) : { *(.pcm) } :pcm
    .bss ALIGN(4096) (NOLOAD) : { *(.bss) } :state
    ASSERT(SIZEOF(.bss) <= 4096, "estado fixture AC97")
    /DISCARD/ : { *(.comment) *(.note*) }
}
