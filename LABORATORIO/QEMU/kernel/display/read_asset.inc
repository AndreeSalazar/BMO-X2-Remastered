; Prestamo opcional del perfil aislado Q35. Nunca se mapea MMIO ni W.
%define ASSET_PAGES ((ASSET_BYTES+PAGE-1)/PAGE)
%define ASSET_TABLES ((ASSET_PAGES+511)/512)
%define ASSET_SLOT 4
%if ASSET_BYTES < 12 || ASSET_BYTES > 32*1024*1024 || ASSET_SLOT+ASSET_TABLES>=512
    %error "activo fuera de cuota"
%endif

map_read_asset:
    ; La imagen ELF contiene tablas vacias y datos en segmentos separados.
    ; Limine conserva el desplazamiento fisico de todos los PT_LOAD.
    lea rax,[asset_end]
    lea rdx,[_start]
    sub rax,rdx
    lea rcx,[r14+rax]
    cmp rcx,RAM
    ja reject
    mov rdx,cr3
    sub rdx,r14
    cmp rdx,rax
    jb reject

    lea rax,[asset_pt]
    lea rdx,[_start]
    sub rax,rdx
    lea rax,[r14+rax+7]
    bts rax,63
    lea rdi,[low_l2+ASSET_SLOT*8]
    mov ecx,ASSET_TABLES
.tables:
    stosq
    add rax,PAGE
    loop .tables
    lea rax,[asset_start]
    sub rax,rdx
    lea rax,[r14+rax+5]
    bts rax,63
    lea rdi,[asset_pt]
    mov ecx,ASSET_PAGES
.leaves:
    stosq
    add rax,PAGE
    loop .leaves
    jmp tables

section .asset_tables nobits alloc noexec write align=4096
asset_pt: resb ASSET_TABLES*PAGE
section .asset progbits alloc noexec nowrite align=4096
asset_start: incbin "asset.bin"
asset_bytes_end:
%if asset_bytes_end-asset_start != ASSET_BYTES
    %error "longitud de activo"
%endif
align PAGE,db 0
asset_end:
section .text
