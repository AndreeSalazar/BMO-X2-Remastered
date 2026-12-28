; Solo variante unified Q35. IF=DF=0. EAX/EBX/ECX/EDX volatiles.
; Sin MP ni IPI. El unico LAPIC activo debe ser cero (clock_open).
; No cambiar R9..R14, pila, handles ni memoria al admitir el modelo.
%macro check_vendor 0
    xor eax, eax
    cpuid
    cmp ebx, 'Auth'
    jne .reject_map
    cmp edx, 'enti'
    jne .reject_map
    cmp ecx, 'cAMD'
    jne .reject_map
%endmacro

; Entrada MADT de 8 B ya acotada. Solo la bandera Enabled o cero.
; R8D vive durante todo el recorrido de la MADT. Ignorar solo los
; deshabilitados, que pueden repetir el identificador del BSP.
%macro collect_lapic 0
    cmp dword [rsi+4], 1
    jb .advance
    jne .reject_madt
    movzx eax, byte [rsi+3]
    cmp al, 12
    jae .reject_madt
    bts r8d, eax
    jc .reject_madt
%endmacro
