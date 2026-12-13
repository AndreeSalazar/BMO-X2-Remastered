; Reserva privada. Los ocho segmentos cubren los indices de la captura,
; nunca un contrato de cobertura de todos los RID posibles de IVRS.
align 8, db 0
image_pa: dq 0
%ifndef FENCE
segment_pa: times 8 dq 0
segment_pages: db 7,23,1,1,1,1,1,1
; Orden por funcion. El bit 8 representa el puerto.
models: dd 0x14851022,0x14861022,0,0x149c1022,0x14871022
classes: dd 0x130000,0x108000,0,0x0c0330,0x040300
%endif
commands: times 9 dw 0
align 4, db 0
acs_values: times 9 dd 0
%ifndef FENCE
target_offsets: times 5 dd 0
target_rids: dw 0x41,0x2b00,0x2b01,0x2b03,0x2b04
%endif
