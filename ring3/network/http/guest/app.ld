/* Isolated RED guest app, not a supervisor or physical boot. */
ENTRY(red_entry)
PHDRS {
  text PT_LOAD FLAGS(5);
  ro PT_LOAD FLAGS(4);
  data PT_LOAD FLAGS(6);
}
SECTIONS {
  . = 0x400000;
  .text : { KEEP(*(.text.entry)) *(.text .text.*) } :text
  ASSERT(. <= 0x440000, "red text")
  . = 0x440000;
  .rodata : { *(.rodata .rodata.*) *(.data.rel.ro .data.rel.ro.*) } :ro
  ASSERT(. <= 0x480000, "red ro")
  . = 0x480000;
  .data : { *(.data .data.*) *(.got .got.*) } :data
  .bss : { *(.bss .bss.*) *(COMMON) } :data
  ASSERT(. <= 0x4a0000, "red data")
  /DISCARD/ : { *(.eh_frame*) *(.note*) *(.comment) }
}
