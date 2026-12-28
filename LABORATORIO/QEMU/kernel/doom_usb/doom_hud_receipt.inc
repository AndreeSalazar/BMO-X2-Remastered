; Solo la ultima fila admitida devuelve la marca despues de la copia.
; clock_open ya admitio HPET de 10 ns por tick; no se agrega una puerta.
section .text
doom_hud_receipt:
    xor eax, eax
    mov rdx, [abs HPET+0xf0]
    jmp return_pair
section .aux
