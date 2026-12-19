section .doom_tables nobits alloc write align=4096
global doom_pd, doom_pts
doom_pd: resb 4096
doom_pts: resb 49*4096
section .doom_code progbits alloc noexec align=4096
doom_code: incbin "doom_code.bin"
section .doom_const progbits alloc noexec align=4096
%include "doom_desc.inc"
align 4096, db 0
doom_const: incbin "doom_const.bin"
section .doom_bits progbits alloc noexec align=4096
doom_bits: incbin "doom_bits.bin"
section .doom_data progbits alloc write noexec align=4096
doom_data: incbin "doom_data.bin"
section .doom_bss nobits alloc write align=1
resb DOOM_DATA_BSS
section .doom_stack nobits alloc write align=4096
doom_stack: resb DOOM_STACK_BYTES
section .doom_wad progbits alloc noexec align=4096
doom_wad: incbin "doom_wad.bin"
times ((4096-($-$$)) & 4095) db 0
