; Solo banco Q35, una pagina por ejecutor. Direcciones relativas a R9.
%ifdef AMD_BOARD
%define SLOT_BASE 480
%else
%define SLOT_BASE 320
%endif
%define TOP (PAGE-SLOT_BASE)
%define TAG 192
%define SEEN 196
%define TICKS 200
%define ERRORS 204
%define RETIRED 208
%define ARMED 212
%define CR2_LOG 216
%define CPU_FLAGS 224
%define OLD_ID 228
%define GUARD_LOG 232
%define GDT 256
%ifdef AMD_PAIR
%define GDTR 456
%define IDTR 466
%else
%define GDTR 296
%define IDTR 306
%endif
%define TSS 320
%define IDT 512
%define FX 1536
%define FX_B 2048
%define FAULT_TOP 2736
%define DOUBLE_TOP 2896
%define NMI_TOP 3024
%define IRQ_TOP 3248
%define CTX_A IRQ_TOP
%define CTX_B (CTX_A+160)
%define B_GAP 112
%define QUANTUM 36
%define START 40
%define ELAPSED 48
%define COUNTS 52
%define WATCH 56
%define RESCUE 60
%define TURN 68
%define CLAIM 72
%define FORCED 76
%define NMI_SENT 80
%define RETRIES 84
%define SAMPLED 88
%define TARGET 92
%define HPET (H+19*PAGE)
%define REF (HPET+0xf0)
%ifdef AMD_PAIR
%undef HPET
%define HPET (H+29*PAGE)
%define APIC (H+28*PAGE)
%define TOKEN 96
%define FINISH 104
%define PAYLOAD 112
%define PHASE 120
%define SLICES 124
%define PROOF 128
%define REJECTS 136
%define TRAP 140
%define UNTIL 144
%define COST 152
%define RELOADED 156
%define ENTERED 160
%define EXITED 168
%define LAUNCH 176
%define FLUSH 180
%define ACTIVE 184
%define ACCESS 188
%define USER_IP 240
%define USER_SP 248
%else
%define APIC (H+18*PAGE)
%endif
%define WINDOW (H+20*PAGE)
%define OBSERVE (WINDOW+SLOT_BASE+TAG)
%define STACK_ALIAS (H+32*PAGE)
%define LIMIT 512
%define BACKUP 6250000
%ifdef AMD_BOARD
    ; Solo CTX_A. El BSP guarda dos registros de 128 B en su lugar.
    %if CTX_A+256+96 > TOP || IRQ_TOP-NMI_TOP < 176 || IDT+64*16 > FX
        %error "historial o IST sin margen"
    %endif
%elif HISTORY+ROUNDS*8 > TAG || IDT+64*16 > FX || CTX_B+160+2*96 > TOP || IRQ_TOP-NMI_TOP < 176
    %error "estado SMP solapado"
%endif
