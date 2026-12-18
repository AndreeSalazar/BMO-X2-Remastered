; Solo BSP, mapa de entrega. R9/R10 mapa Limine validado. Sin pila.
survey:
    mov byte [stage], 3
    mov rsi, [madt]
    test rsi, rsi
    jz .bad
    cmp dword [rsi+36], 0xfee00000
    jne .bad
    cmp dword [rsi+40], 1
    jne .bad
    mov ebp, [rsi+4]
    sub ebp, 44
    jbe .bad
    add rsi, 44
    xor r8d, r8d
.next:
    cmp ebp, 2
    jb .bad
    movzx ecx, byte [rsi+1]
    cmp ecx, 2
    jb .bad
    cmp ecx, ebp
    ja .bad
    mov al, [rsi]
    test al, al
    jz .cpu
    cmp al, 1
    je .io
    cmp al, 2
    je .iso
    cmp al, 4
    jne .bad
    cmp ecx, 6
    jne .bad
    cmp byte [rsi+5], 1
    jne .bad
    jmp .advance
.io:
    cmp ecx, 12
    jne .bad
    jmp .advance
.iso:
    cmp ecx, 10
    je .advance
.bad:
    jmp finish
.cpu:
    cmp ecx, 8
    jne .bad
    cmp dword [rsi+4], 1
    jb .advance
    jne .bad
    movzx eax, byte [rsi+3]
    cmp al, THREADS
    jae .bad
    bts r8d, eax
    jc .bad
.advance:
    add rsi, rcx
    sub ebp, ecx
    jnz .next
    mov [mask], r8d
    cmp r8d, 0xfff
    jne .bad
    mov byte [stage], 4
    mov rsi, [hpet_table]
    test rsi, rsi
    jz .bad
    cmp dword [rsi+4], 56
    jne .bad
    mov eax, [rsi+36]
    mov [acpi_id], eax
    cmp byte [rsi+40], 0
    jne .bad
    cmp word [rsi+42], 0
    jne .bad
    mov eax, 0xfed00000
    cmp [rsi+44], rax
    jne .bad
    ; Ninguna ventana UC puede coincidir con RAM prestada.
.window:
    xor edi, edi
    lea rbx, [rax+PAGE]
.range:
    mov rsi, [r10+rdi*8]
    cmp [rsi], rbx
    jae .done
    mov rdx, [rsi]
    add rdx, [rsi+8]
    cmp rdx, rax
    jbe .more
    cmp qword [rsi+16], 1
    jne .bad
.more:
    inc edi
    cmp rdi, r9
    jb .range
.done:
    add eax, 0x100000
    cmp eax, 0xfee00000
    je .window
    mov byte [stage], 5
    ; Comprobar que el ELF completo pertenece a una reserva de tipo 6.
    mov rsi, [exec_response]
    test rsi, rsi
    jz .reject
    mov rax, [rsi+8]
    mov rdx, [old_root]
    sub rdx, rax
    cmp rdx, 28*PAGE
    jb .reject
    mov rdx, rax
    add rdx, 28*PAGE
    jc .reject
    xor edi, edi
.kernel:
    mov rsi, [r10+rdi*8]
    cmp rax, [rsi]
    jb .reject
    mov rcx, [rsi]
    add rcx, [rsi+8]
    cmp rdx, rcx
    jbe .found
    inc edi
    cmp rdi, r9
    jb .kernel
.reject:
    jmp finish
.found:
    cmp qword [rsi+16], 6
    jne .reject
    jmp master_ap

; IF=0, CR3 del cargador. Solo el BSP publica. Para verde se exigen
; doce acuses y los cuatro resultados de los dos dominios revocados.
report:
    movzx eax, byte [status]
    mov [status_copy], eax
    lea rsi, [slots]
    xor ecx, ecx
.loop:
    cmp byte [rsi+LAUNCH], 0
    je .next
    bts [ready_bits], ecx
    cmp byte [rsi+RELOADED], 2
    jne .next
    bts [final_bits], ecx
.next:
    add rsi, PAGE
    inc ecx
    cmp ecx, THREADS
    jb .loop
    lea rsi, [slots+2*PAGE]
    lea rdi, [slots+HISTORY_A]
    xor ecx, ecx
%ifdef AMD_RECOVERY
%include "cpu/amd/ryzen_5_5600x/services/recovery.inc"
%else
    mov r8, 0x185c06080
    mov r9d, 0xc4c06080
    lea rbx, [first_a]
.pair:
    mov rax, [rdi+PROOF-EVENT]
    mov [rbx], eax
    mov rdx, [rsi+PROOF]
    mov [rbx+8], edx
    mov eax, [rsi+COST]
    mov [rbx+16], eax
    mov eax, [rsi+TICKS]
    mov [rbx+24], eax
    mov eax, [rsi+RETRIES]
    mov [rbx+32], eax
    cmp [rdi+PROOF-EVENT], r8
    jne .failed
    cmp rdx, r9
    jne .failed
    cmp dword [rsi+COST], 193
    jne .failed
    cmp dword [rdi+COST-EVENT], 193
    jne .failed
    cmp dword [rsi+GENERATION], 64
    jne .failed
    cmp dword [rsi+PHASE], 3
    je .more
.failed:
    inc ecx
.more:
    add rsi, 2*PAGE
    add rdi, 128
    add rbx, 4
    bts r9, 32
    btr r8, 32
    lea rax, [last_a]
    cmp rbx, rax
    jne .pair
    test ecx, ecx
    jnz .end
%endif
    cmp byte [status], 'R'
    jne .end
    cmp dword [ready_bits], 0xfff
    jne .end
    cmp dword [final_bits], 0xfff
    jne .end
    cmp dword [slots+4*PAGE+RETRIES], 0
    je .end
    cmp dword [slots+HISTORY_B+RETRIES-EVENT], 0
    je .end
    mov byte [stage], 9
.end:
    jmp finish
