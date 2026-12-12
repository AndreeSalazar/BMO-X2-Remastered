; v0: parada minima.
; Prueba de herramienta y verificador. No es imagen de arranque ni producto.
bits 64

global _start
_start:
    cli
    hlt
    jmp $
