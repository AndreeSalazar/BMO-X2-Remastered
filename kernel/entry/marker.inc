; Entrada RAX: descriptor ofrecido por Limine. DF=0 desde _start.
; Escribe un rectangulo dentro de las primeras 40 filas de la region prestada.
; Clobbers: RAX, RCX, RDX, RSI, RDI y flags. Sin llamadas ni cesion de punteros.
%define MARKER_X 16
%define MARKER_Y 16
%define MARKER_WIDTH 48
%define MARKER_HEIGHT 24
%define PIXEL_BYTES 4
%define MARKER_COLOR 0x0024e8ce

    cmp qword [rax + LimineFramebuffer.width], MARKER_X + MARKER_WIDTH
    jb .no_framebuffer
    cmp qword [rax + LimineFramebuffer.height], MARKER_Y + MARKER_HEIGHT
    jb .no_framebuffer
    cmp word [rax + LimineFramebuffer.bpp], 32
    jne .no_framebuffer
    cmp dword [rax + LimineFramebuffer.memory_model], 0x08100801
    jne .no_framebuffer
    cmp word [rax + LimineFramebuffer.green_shift], 0x0808
    jne .no_framebuffer
    cmp byte [rax + LimineFramebuffer.blue_shift], 0
    jne .no_framebuffer
    mov rdx, [rax + LimineFramebuffer.pitch]
    cmp rdx, (MARKER_X + MARKER_WIDTH) * PIXEL_BYTES
    jb .no_framebuffer
    cmp rdx, 0x100000
    ja .no_framebuffer
    mov rdi, [rax + LimineFramebuffer.address]
    test rdi, rdi
    jz .no_framebuffer
    imul rsi, rdx, MARKER_Y
    add rdi, rsi
    jc .no_framebuffer
    add rdi, MARKER_X * PIXEL_BYTES
    jc .no_framebuffer
    imul rsi, rdx, MARKER_HEIGHT - 1
    add rsi, MARKER_WIDTH * PIXEL_BYTES
    add rsi, rdi
    jc .no_framebuffer
    mov eax, MARKER_COLOR
    mov esi, MARKER_HEIGHT
    sub rdx, MARKER_WIDTH * PIXEL_BYTES
.row:
    mov ecx, MARKER_WIDTH
    rep stosd
    dec esi
    jz .drawn
    add rdi, rdx
    jmp .row
.drawn:
