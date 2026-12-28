; Sonda 02. BSP unico escritor del panel. IF=DF=0, mapa WB de entrega.
; Solo LAPIC 2 recibe ap_entry. Los otros diez reciben solo idle_entry.
%define TARGET 2
%define THREADS 12
%define CPU_ID 4
%define GOTO 16
%define INFO_SIZE 32
%define POLLS 0x100000
%define REST_MASK (0xfff ^ 1 ^ (1 << TARGET))
master_ap:
    mov byte [stage], 8
    mov rax, [direct_response]
    mov r11, [rax+8]
    mov rax, [memory_response]
    mov r9, [rax+8]
    mov r10, [rax+16]
    mov rsi, [mp_response]
    mov ecx, 32
    call mp_span
    cmp qword [rsi], 0
    jne .reject
    cmp qword [rsi+8], 0            ; flags y BSP ID
    jne .reject
    cmp qword [rsi+16], THREADS
    jne .reject
    mov r12, [rsi+24]
    mov rsi, r12
    mov ecx, THREADS*8
    call mp_span
    lea rax, [r12+THREADS*8-1]
    sub rax, [mp_response]
    cmp rax, THREADS*8+31-1
    jbe finish
    xor ebp, ebp
    xor r13d, r13d
.next:
    mov rsi, [r12+rbp*8]
    mov ecx, INFO_SIZE
    call mp_span
    ; Separar cada descriptor de la cabecera, el vector y todos los anteriores.
    lea rax, [rsi+INFO_SIZE-1]
    sub rax, [mp_response]
    cmp rax, 2*INFO_SIZE-2
    jbe .reject
    lea rax, [rsi+INFO_SIZE-1]
    sub rax, r12
    cmp rax, THREADS*8+INFO_SIZE-2
    jbe .reject
    mov ecx, ebp
    test ecx, ecx
    jz .id
.other:
    lea rax, [rsi+INFO_SIZE-1]
    sub rax, [r12+rcx*8-8]
    cmp rax, 2*INFO_SIZE-2
    jbe .reject
    loop .other
.id:
    mov eax, [rsi+CPU_ID]
    cmp eax, THREADS
    jae .reject
.unique:
    bts r13d, eax
    jc .reject
%ifdef CPU_IPI
    lea rdx, [directory]
    mov [rdx+rax*8], rsi
%endif
    test eax, eax
    jz .advance
    cmp qword [rsi+GOTO], 0
    jne .reject
%ifndef CPU_IPI
    cmp eax, TARGET
    jne .advance
    mov [selected], rsi
%endif
.advance:
    inc ebp
    cmp ebp, THREADS
    jb .next
    cmp r13d, [mask]
    jne .reject
    mov [mp_mask], r13d
%ifdef CPU_IPI
    jmp prepare_map
.reject:
    jmp finish
%else
    jmp .park
.reject:
    jmp finish
.park:
    dec ebp
    mov rdi, [r12+rbp*8]
    mov eax, [rdi+CPU_ID]
    test eax, eax
    jz .skip
    cmp eax, TARGET
    je .skip
    xor eax, eax
    lea rdx, [idle_entry]
.idle_send:
    lock cmpxchg [rdi+GOTO], rdx
    jne .reject
.skip:
    test ebp, ebp
    jnz .park
    mov rdi, [selected]
    cmp dword [rdi+CPU_ID], TARGET
    jne .reject
    xor eax, eax
    lea rdx, [ap_entry]
.send:
    lock cmpxchg [rdi+GOTO], rdx
    jne .reject
    mov dword [target_id], TARGET
    mov ecx, POLLS
.wait:
    cmp dword [receipt], 0
    je .retry
    cmp dword [idle_bits], REST_MASK
    je .snapshot
.retry:
    pause
    loop .wait
    mov eax, [idle_bits]
    mov [rest], eax
    jmp finish
.snapshot:
    ; Adquirir el recibo publicado al final. Nunca releer tras agotar POLLS.
    mov dword [rest], REST_MASK
    mov eax, [receipt]
    mov [ack], eax
    mov edx, [receipt_id]
    mov [observed], edx
    mov ebx, [receipt_core]
    mov [core], ebx
    cmp eax, 1
    jne finish
    cmp edx, TARGET
    jne finish
    cmp ebx, 1
    jne finish
    mov byte [stage], 9
    jmp finish
%endif

; RSI virtual, ECX longitud fija. Solo memoria del cargador de tipo 5.
; Mapa ya ordenado y sin desborde por inventory. Destruye RAX,RDX,RDI,R8.
mp_span:
    test sil, 7
    jnz finish
    mov rax, rsi
    add rax, rcx
    jc finish
    mov rax, rsi
    sub rax, r11
    jc finish
    lea r8, [rax+rcx]
    xor edi, edi
.next:
    mov rdx, [r10+rdi*8]
    cmp rax, [rdx]
    jb finish
    mov rcx, [rdx]
    add rcx, [rdx+8]
    cmp r8, rcx
    jbe .found
    inc edi
    cmp rdi, r9
    jb .next
    jmp finish
.found:
    cmp qword [rdx+16], 5
    jne finish
    ret

%ifndef CPU_IPI
; Sin pila ni retorno. El bit solo acredita llegada a la puerta de reposo.
idle_entry:
    cli
    cld
    mov eax, [rdi+CPU_ID]
    cmp eax, THREADS
    jae ap_park
    lock bts [idle_bits], eax
    jmp ap_park

; Entrada sin retorno. RDI debe coincidir antes de tomar la pila privada.
; Un solo productor. La ultima escritura publica ACK 1 o FF antes de HLT.
global ap_entry
ap_entry:
    cli
    cld
    cmp rdi, [selected]
    jne ap_park
    lea rsp, [ap_top]
    call identify
    mov [receipt], eax
ap_park:
    hlt
    jmp ap_park

; Solo GPR volatiles y una direccion de retorno. APIC y nucleo independientes.
identify:
    check_vendor
    cmp eax, 1
    jb .reject_map
    mov r8d, eax
    mov eax, 1
    cpuid
    shr ebx, 24
    mov [receipt_id], ebx
    cmp ebx, TARGET
    jne .reject_map
    cmp eax, [signature]
    jne .reject_map
    cmp dword [origin], 11
    je .virtual
    mov eax, 0x80000000
    cpuid
    cmp eax, 0x8000001e
    jb .reject_map
    mov eax, 0x80000001
    cpuid
    bt ecx, 22
    jnc .reject_map
    mov eax, 0x8000001e
.amd:
    cpuid
    cmp eax, TARGET
    jne .reject_map
    cmp ebx, 0x101
    jne .reject_map
    test ecx, 0x7ff
    jnz .reject_map
    movzx eax, bl
    jmp .ok
.reject_map:
    mov eax, 0xff
    ret
.virtual:
    bt ecx, 31
    jnc .reject_map
    cmp r8d, 11
    jb .reject_map
    mov eax, 11
    xor ecx, ecx
    cpuid
    cmp edx, TARGET
    jne .reject_map
    cmp eax, 1
    jne .reject_map
    cmp ebx, 2
    jne .reject_map
    cmp ecx, 0x100
    jne .reject_map
    mov eax, edx
    shr eax, 1
.ok:
    mov [receipt_core], eax
    mov eax, 1
    ret
%endif
