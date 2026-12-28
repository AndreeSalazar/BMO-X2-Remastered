; Restaurado CR3 de entrega. Abandonar marcos de error sin RET parcial.
; Quince pares hex, 32 columnas. Orden DWORD bajo seguido del alto.
finish:
    lea rsp, [stack_top]
    cmp byte [stage], 9
    jne .numbers
    lea rdi, [panel+(ROWS-1)*COLS]
    lea rsi, [complete]
    mov ecx, COLS
    rep movsb
%ifndef CPU_SURVEY
    cmp dword [branch_a], 2
    ja .shared
    cmp dword [branch_b], 2
    jbe .numbers
.shared:
    sub rdi, COLS
    lea rsi, [shared]
    mov ecx, COLS
    rep movsb
%endif
.numbers:
    lea rsi, [results]
    lea rdi, [panel+2*COLS+13]
    mov ebp, ROWS-4
.row:
    mov edx, 2
.item:
    lodsd
    mov ecx, 8
.digit:
    rol eax, 4
    mov ebx, eax
    and ebx, 15
    cmp bl, 10
    jb .number
    add bl, 'A'-'0'-10
.number:
    add bl, '0'
    mov [rdi], bl
    inc rdi
    loop .digit
    inc rdi
    dec edx
    jnz .item
    add rdi, COLS-18
    dec ebp
    jnz .row
    call draw
%ifndef CPU_SURVEY
    ; Cerrado el prestamo, sin hojas de pantalla ni UC en la parada.
    mov rax, [closed_root]
    test rax, rax
    jz .stop
    mov cr3, rax
.stop:
%endif
    mov al, [stage]
    add al, '0'
    jmp halt

; Una llamada desde entrada o cierre. Destruye GPR salvo RSP y deja DF=0.
; 512x384, 16x24 por celda, glifo de 5x7 a escala 2. Sin subllamadas.
draw:
    lea r12, [panel]
    lea r13, [glyphs]
    mov rdi, [fb]
    mov r14, [stride]
    xor r15d, r15d
.y:
    mov ebp, 0xabb9d4
    cmp r15d, 2*24
    jae .body
    mov ebp, 0x31ebce
.body:
    cmp r15d, 3*24
    jae .footer
    cmp r15d, 2*24
    jb .line
    mov ebp, 0xff7869
    cmp byte [stage], 9
    jne .line
    mov ebp, 0x31ebce
.footer:
    cmp r15d, (ROWS-2)*24
    jb .line
    mov ebp, 0xffbe61
.line:
    mov eax, r15d
    xor edx, edx
    mov ecx, 24
    div ecx
    shl eax, 5
    lea rsi, [r12+rax]
    shr edx, 1
    sub edx, 2
    mov r10d, COLS
.cell:
    movzx eax, byte [rsi]
    inc rsi
    sub eax, 32
    cmp eax, 63
    ja blind
    imul eax, 5
    lea rbx, [r13+rax]
    xor ecx, ecx
.pixel:
    mov eax, 0x090f20
    lea r8d, [rcx-1]
    cmp r8d, 5
    jae .store
    cmp edx, 7
    jae .store
    movzx r9d, byte [rbx+r8]
    bt r9d, edx
    cmovc eax, ebp
.store:
    stosd
    stosd
    inc ecx
    cmp ecx, 8
    jb .pixel
    dec r10d
    jnz .cell
    sub rdi, FB_WIDTH*4
    add rdi, r14
    inc r15d
    cmp r15d, FB_HEIGHT
    jb .y
    ret
