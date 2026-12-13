; Solo banco Q35, una pagina por ejecutor. Direcciones relativas a R9.
%define SLOT_BASE 320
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
%define GDTR 296
%define IDTR 306
%define TSS 320
%define IDT 512
%define FX 1536
%define FAULT_TOP 2432
%define DOUBLE_TOP 2816
%define IRQ_TOP 3200
%define APIC (H+18*PAGE)
%define WINDOW (H+20*PAGE)
%define OBSERVE (WINDOW+SLOT_BASE+TAG)
%define STACK_ALIAS (H+32*PAGE)
%define LIMIT 512
%define PERIOD 62500
%if HISTORY+ROUNDS*8 > TAG || IDT+64*16 > FX || IRQ_TOP+512 > TOP
    %error "estado SMP solapado"
%endif
