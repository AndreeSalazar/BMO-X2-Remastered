; Perfil fijo. Solo para AMD_MASTER bajo Limine MP y memoria WB.
%define SIGNATURE 0x00a20f12
%define PRIMARY 5
%define ALL_AP (THREADS-1)
%define ROUNDS 8
%define JOBS (PRIMARY*ALL_AP)
%define WORDS 256
%define TOTAL (JOBS*WORDS*(JOBS*WORDS-1)/2)
%define READY -1
%define FAILED -2
%define POLLS 0x100000
; Directorio por LAPIC. La primera linea solo pertenece a la CPU local.
%define ACK 0
%define SUM 20
%define STACK_PTR 24
%define COUNT 32
%define COMMAND 64
%define HISTORY 128
%if THREADS != 12 || ROUNDS > 255 || HISTORY+8*ROUNDS > PAGE || TOTAL > 0x7fffffff
    %error "perfil fuera de limites"
%endif
