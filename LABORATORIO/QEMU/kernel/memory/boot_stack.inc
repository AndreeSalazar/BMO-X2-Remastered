; Marcos del ELF desde la pagina 2. La pila BSP conserva su VA.
section .bss nobits alloc write align=4096
ist1_frame: resb 4096
stack_bottom: resb 4096
stack_top:
ist2_frame: resb 4096
paging_root: resb 4096
paging_pdpt: resb 4096
paging_pd: resb 4096
paging_pt: resb 4096
client_pdpt: resb 4096
client_pd: resb 4096
client_pt: resb 4096
