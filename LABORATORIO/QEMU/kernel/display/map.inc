; Ocho tablas propias. BSP, IF=DF=0, sin llamadas. R14 = base fisica.
build_map:
    mov rax, cr3
    sub rax, r14
    cmp rax, END_PAGE*PAGE
    jb reject
    lea rdi, [root]
    xor eax, eax
    mov ecx, 8*512
    rep stosq
    lea rax, [r14+7*PAGE+3]
    mov [root+511*8], rax
    add rax, PAGE
    mov [high_l3+510*8], rax
    add rax, PAGE
    mov [high_l2], rax
    add rax, PAGE+4
    mov [root], rax
    add rax, PAGE
    mov [low_l3], rax
    add rax, PAGE
    mov [low_l2+16], rax

    lea rax, [r14+1]
    mov [high_pt], rax
    bts rax, 63
    add rax, PAGE+2
    mov [high_pt+8], rax
    add rax, PAGE-2
    mov [high_pt+16], rax
    ; Pilas del supervisor, excepciones y #DF con guardas a ambos lados.
    add rax, PAGE+2
    mov [high_pt+501*8], rax
    add rax, PAGE
    mov [high_pt+503*8], rax
    add rax, PAGE
    mov [high_pt+505*8], rax
    lea rdi, [high_pt+6*8]
    mov ecx, 8
.tables:
    add rax, PAGE
    stosq
    loop .tables
    add rax, 5*PAGE
    mov [high_pt+18*8], rax
    add rax, PAGE
    mov [high_pt+19*8], rax
    mov rax, 0x80000000fee0001b
    mov [high_pt+496*8], rax
    ; Codigo RX y constantes R NX, sin hoja global ni PCID.
    lea rax, [r14+14*PAGE+5]
    mov [low_pt], rax
    add rax, PAGE
    mov [low_pt+8], rax
    add rax, PAGE
    mov [low_pt+16], rax
    add rax, PAGE
    bts rax, 63
    mov [low_pt+24], rax
    add rax, PAGE+2
    mov [low_pt+8*8], rax
%ifdef ASSET_BYTES
    jmp map_read_asset
%else
    jmp tables
%endif
