; Guardianes del banco amd_dispatch residente. Sin instrucciones de arranque.
%ifndef AMD_DISPATCH
    %error "requiere los dos dominios de MASTER"
%endif
%ifdef AMD_BOARD
    %ifndef AMD_RECOVERY
        %error "perfil fisico sin autorizacion de SONDA 05"
    %endif
    %if SLOT_BASE != 480 || RETRIES != 84
        %error "prefijo o contador IPI fuera de contrato"
    %endif
%endif
%define CALL_LIMIT 800
%define CANCEL_CODE 64
%ifdef AMD_SURFACE
    %ifdef AMD_BOARD
        %error "superficie solo Q35"
    %endif
    %if MESSAGES != 2 || SURFACE_KEY != 84 || SURFACE_SEAL != 84 || SURFACE_ALIAS != H+30*PAGE || SURFACE_PTE != 8224
        %error "superficie fuera de contrato"
    %endif
%elif MESSAGES != 256
    %error "cuota de generaciones"
%endif
%if 3*MESSAGES+3 > CALL_LIMIT || CALL_LIMIT > 800
    %error "cuota de servicio incoherente"
%endif
%if SECOND != 0x40000 || (0x10000+(MESSAGES-1)*256+4) >= 0x20000
    %error "colision de handles"
%endif
%if THREADS != 12 || PAGE != 4096 || (THREADS+11)*PAGE != 94208
    %error "reserva de CPU o tablas excedida"
%endif
%if EVENT % 4 || MAIL % 16 || MAIL+32 != IDT || FX % 16 || FX+512 != FX_B
    %error "alineacion o solapamiento del estado"
%endif
%if HISTORY_A < IRQ_TOP || HISTORY_B != HISTORY_A+128 || HISTORY_B+128+96 > TOP
    %error "historia sobre pila"
%endif
; Solo el BSP tras doce acuses. Destino y ancho cerrados. Fuente cero.
%macro clear_worker 2
    %if %1 < 0 || %1+%2 > GDT || (%1 % 4)
        %error "fuera del estado escalar"
    %endif
    %if %2 = 8 && (%1 = EVENT || %1 = WAIT_END || %1 = ENTERED || %1 = EXITED || %1 = WAIT_TICKS || %1 = WAIT_START || %1 = USER_IP || %1 = USER_SP || %1 = CR2_LOG)
        mov [rbx+%1], rax
    %elif %2 = 4 && (%1 = ACK || %1 = IPIS || %1 = SENT)
        mov [rbx+%1], eax
    %else
        %ifdef AMD_RECOVERY
            %if %1 = RETRIES && %2 = 4
                mov [rbx+RETRIES], eax
            %else
                %error "escritura de limpieza sin contrato"
            %endif
        %else
            %error "escritura de limpieza sin contrato"
        %endif
    %endif
%endmacro
; Solo el intervalo de estado agotado. RELOADED pertenece a la barrera.
%macro clear_lease 2
    %if %1 != 112 || %2 != 156 || (%2-%1) % 4
        %error "borrado de concesion fuera del tramo"
    %endif
    lea rdi, [rbx+%1]
    mov ecx, (%2-%1)/4
    rep stosd
%endmacro

; Tres tramos exactos. No admitir destinos en registros ni conteos libres.
%macro wipe_owned 2
    %ifidni %1,stack_a
        %if %2 != 1024
            %error "solo dos pilas de usuario"
        %endif
        lea rdi, [stack_a]
    %elifidni %1,mail_a
        %if %2 != 4
            %error "solo las dos celdas de A"
        %endif
        lea rdi, [slots+2*PAGE+MAIL]
    %elifidni %1,mail_b
        %if %2 != 4
            %error "solo las dos celdas de B"
        %endif
        lea rdi, [slots+4*PAGE+MAIL]
    %else
        %error "no pertenece al BSP"
    %endif
    mov ecx, %2
    rep stosq
%endmacro
