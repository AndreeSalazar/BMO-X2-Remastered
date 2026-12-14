; Solo BSP, IF=0. EBP ronda, EDI ID, RSI puesto. Un envio pendiente.
dispatch:
    mov dword [ready], 1
    xor ebp, ebp
.round:
    mov edi, 1
    lea rsi, [r9+PAGE]
.next:
    test ebp, ebp
    jz .wait
    mov edx, 0x60
    mov ecx, POLLS
.busy:
    test dword [r10+0x300], 0x1000
    jz .send
    pause
    loop .busy
    jmp abort
.send:
    mov [rsi+CMD], ebp
    mov eax, edi
    shl eax, 24
    mov [r10+0x310], eax
    mov dword [r10+0x300], 0x4032
.wait:
    mov edx, 0x70
    mov ecx, POLLS
.poll:
    mov eax, [rsi+ACK]
    cmp eax, ebp
    jne .seen
    pause
    loop .poll
    jmp abort
.seen:
    mov edx, 0x40
    cmp eax, -1
    je abort
    mov dl, 0x50
    cmp eax, -2
    je abort
    mov dl, 0x90
    cmp eax, -3
    je abort
    mov dl, 0x80
    dec eax
    cmp eax, ebp
    jne abort
    cmp [rsi+ID], edi
    jne abort
    cmp [rsi+COUNT], ebp
    jne abort
    bts [ready], edi
    test ebp, ebp
    jz .advance
    inc dword [received]
    cmp ebp, LIMIT
    jne .advance
    bts [done], edi
.advance:
    add rsi, PAGE
    inc edi
    cmp edi, THREADS
    jb .next
    cmp dword [ready], 0xfff
    jne abort
    mov [rounds], ebp
    inc ebp
    cmp ebp, LIMIT
    jbe .round
    cmp dword [received], LIMIT*(THREADS-1)
    jne abort
    cmp dword [done], 0xffe
    jne abort
    mov byte [failure], 0
    mov byte [stage], 9
    jmp close_map
abort:
    add edx, edi
    mov [failure], edx
close_map:
    mov cr3, r15
    jmp finish
