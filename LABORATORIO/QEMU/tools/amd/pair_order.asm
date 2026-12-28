; Solo imagenes de control de QEMU. No se enlaza con el perfil publicable.
; IF=0. EDI conserva el presupuesto de rendezvous. RAX volatil, pila 24 B.
bits 64
org STUB
again:
    cmp dword [rel milestone], 0
    jne near service
    call pulse
    dec edi
    jnz again
    jmp near stop
milestone equ $$+(FIELD-STUB)
service equ $$+(SERVICE-STUB)
pulse equ $$+(SLEEP-STUB)
stop equ $$+(STOP-STUB)
