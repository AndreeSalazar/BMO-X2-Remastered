; Canal de una palabra. BSP IF=DF=0. Sin pila ni cambio de contexto.
; Desde pair_gate con tx, selector y argumentos validados. RAX y flags
; volatiles. RDX es la palabra. Solo cobrar tras comprobar buzon libre.
enqueue:
    cmp byte [credits], 0
    je .quota
    dec byte [credits]
    mov [hot(mail)], rdx
    mov byte [hot(full)], 1
    inc qword [hot(sent)]
    jmp success
.quota:
    inc qword [quota_denied]
    status -7
    jmp empty_result

; RSI=0 consulta, 1 espera. Un slot de tx por emisor. Sin punteros CPL3.
wait_space:
    cmp byte [hot(full)], 0
    jne .busy
    test rsi, rsi
    jz success
    cmp byte [hot(paused)], 2
    je to_reader
    jmp success
.busy:
    test rsi, rsi
    jz would_block
    cmp qword [space_due], 0
    jne domain_stop
    mov rax, [abs HPET+0xf0]
    add rax, DEADLINE
    jc domain_stop
    mov [space_due], rax
    inc qword [space_waits]
    jz domain_stop
    cmp byte [hot(waiting)], 1
    jne to_reader
    inc qword [overlap]
    jmp to_reader

; Instante de consumo. Una espera tardia no revoca la palabra aceptada.
; RAX y flags temporales. El marco de TX recibe su resultado al volver.
resolve_space:
    cmp qword [space_due], 0
    je take_word
    mov rax, [abs HPET+0xf0]
.compare:
    cmp rax, [space_due]
    jae .late
    inc qword [space_ok]
    jmp .clear
.late:
    inc qword [space_late]
    mov byte [space_reply], 1
.clear:
    mov qword [space_due], 0
    jmp take_word

; IRQ desde lector. RAX ya guardado, no tocar otros registros ni RSP.
; Si el lector no consume, devolver el turno al emisor al vencer.
check_space_tick:
    cmp qword [space_due], 0
    je schedule.same
    mov rax, [abs HPET+0xf0]
    cmp rax, [space_due]
    jb schedule.same
    inc qword [space_late]
    mov qword [space_due], 0
    mov byte [space_reply], 1
    jmp schedule.yield_reader
space_timeout:
    mov byte [space_reply], 0
    status -5
    jmp empty_result

; Retirada bajo IF=0. Contar una sola baja por palabra o espera activa.
ledger_close:
    cmp qword [space_due], 0
    je .word
    mov qword [space_due], 0
    inc qword [space_cancel]
.word:
    cmp byte [full], 0
    je .done
    inc qword [discarded]
.done:
    mov byte [space_reply], 0
    mov byte [credits], 0
    mov byte [late_reply], 0
    jmp clear_channel
