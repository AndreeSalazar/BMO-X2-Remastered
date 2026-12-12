; Claves opacas de 64 bits. Tres concesiones, slot local reciclable por generacion.
; Una retirada borra todos los derechos antes de reanudar al otro contexto.
%define RIGHT_WAIT   1
%define RIGHT_SIGNAL 2
%define RIGHT_REVOKE 4
%define LOCAL 1
%define PEER  2
%define TOKEN_LOCAL 0x10001
%define TOKEN_LOCAL_WAIT (TOKEN_LOCAL + 0x10000)
%if TOKEN_LOCAL_WAIT <= TOKEN_LOCAL || TOKEN_LOCAL_WAIT > 0x7fffffff
    %error "generacion fuera del perfil positivo imm32"
%endif
%define TOKEN_RECEIVE 0x10002
%define TOKEN_SEND 0x20002
%define LOCAL_RIGHTS (RIGHT_WAIT | RIGHT_SIGNAL | RIGHT_REVOKE)
%define METADATA(owner, object, rights) ((owner) | ((object) << 8) | ((rights) << 16))
%define META_LOCAL METADATA(0, LOCAL, LOCAL_RIGHTS)
%define META_LOCAL_WAIT METADATA(0, LOCAL, RIGHT_WAIT)
%define META_RECEIVE METADATA(0, PEER, RIGHT_WAIT)
%define META_SEND METADATA(1, PEER, RIGHT_SIGNAL)
struc Grant
    .token: resq 1
    .owner: resb 1
    .object: resb 1
    .rights: resb 1
    .reserved: resb 5
endstruc

section .grants progbits alloc write align=8
grants:
local_grant:
    dq TOKEN_LOCAL
    db 0, LOCAL, LOCAL_RIGHTS
    times 5 db 0
receive_grant:
    dq TOKEN_RECEIVE
    db 0, PEER, RIGHT_WAIT
    times 5 db 0
send_grant:
    dq TOKEN_SEND
    db 1, PEER, RIGHT_SIGNAL
    times 5 db 0
grants_end:
