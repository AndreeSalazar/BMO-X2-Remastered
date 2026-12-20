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
    .text.wait_setup : { *(.text.wait_setup) } :code
    .text.wait_enter : { *(.text.wait_enter) } :code
    ASSERT(SIZEOF(.text.wait_enter) <= 512, "entrada CPL3 AC97")
    .text.wait_gate : { *(.text.wait_gate) } :code
    .text.wait_tables : { *(.text.wait_tables) } :code
    ASSERT(SIZEOF(.text.wait_tables) <= 512, "descriptores de espera AC97")
    ASSERT(SIZEOF(.text.wait_setup) <= 512, "mapa de espera AC97")
    ASSERT(SIZEOF(.text.wait_gate) <= 512, "puerta de espera AC97")
    .text.iommu_setup : { *(.text.iommu_setup) } :code
    .text.iommu_retire : { *(.text.iommu_retire) } :code
    ASSERT(SIZEOF(.text.iommu_setup) <= 512, "mapa DMA de prueba")
    ASSERT(SIZEOF(.text.iommu_retire) <= 512, "retiro DMA de prueba")
    .text.handoff : { *(.text.handoff) } :code
    .text.handoff_peer : { *(.text.handoff_peer) } :code
    ASSERT(SIZEOF(.text.handoff_peer) <= 512, "recibo del segundo servicio")
    ASSERT(SIZEOF(.text.handoff) <= 512, "traspaso AC97")
    .limine_requests ALIGN(4096) : { __audio_control = .; KEEP(*(.limine_requests)) *(.wait_meta) } :control
    .pcm ALIGN(4096) : { __audio_bank = .; *(.pcm) } :pcm
    .user_audio ALIGN(4096) : { *(.user_audio) } :pcm
    .bss ALIGN(4096) (NOLOAD) : { __audio_state = .; *(.bss) } :state
    .wait_state ALIGN(4096) (NOLOAD) : { *(.wait_state) } :state
    .audio_iommu_state ALIGN(4096) (NOLOAD) : { *(.audio_iommu_state) } :state
    .handoff_state ALIGN(4096) (NOLOAD) : { *(.handoff_state) } :state
    handoff_pcm_pte = ADDR(.wait_state) + 3*4096 + (ADDR(.pcm) - _start) / 512;
    __audio_image_end = .;
    ASSERT(SIZEOF(.bss) <= 4096, "estado fixture AC97")
    /DISCARD/ : { *(.comment) *(.note*) }
}
