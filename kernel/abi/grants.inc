; Claves opacas de 64 bits. Tres concesiones, slot local reciclable por generacion.
; Una retirada borra todos los derechos antes de reanudar al otro contexto.
%define RIGHT_WAIT   1
%define RIGHT_SIGNAL 2
%define RIGHT_REVOKE 4
%define LOCAL 1
%define PEER  2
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
    dq 0x10001
    db 0, LOCAL, RIGHT_WAIT | RIGHT_SIGNAL | RIGHT_REVOKE
    times 5 db 0
receive_grant:
    dq 0x10002
    db 0, PEER, RIGHT_WAIT
    times 5 db 0
send_grant:
    dq 0x20002
    db 1, PEER, RIGHT_SIGNAL
    times 5 db 0
grants_end:
