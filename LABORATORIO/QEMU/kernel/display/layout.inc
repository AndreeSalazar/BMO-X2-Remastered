; Contrato de la sonda de escritorio. Limites exclusivos.
%define H 0xffffffff80000000
%define PAGE 4096
%ifdef ASSET_BYTES
    %define RAM (256*1024*1024)
%else
    %define RAM (128*1024*1024)
%endif
%define PIXELS (800*600)
%define IMAGE_BYTES (PIXELS*4)
%define FRAME_PAGES ((IMAGE_BYTES+PAGE-1)/PAGE)
%define END_PAGE (20+FRAME_PAGES)
%define TURNS (475*2)
%define EXPOSE 8
%define LIMIT (TURNS+64)
%define VIEW (H+512*PAGE)
%define APIC (H+496*PAGE)
%define KSP (H+502*PAGE)
%define IST1 (H+504*PAGE)
%define IST2 (H+506*PAGE)
%define USP 0x409000
%define USER 0x400000
%define DRAW 6
%define ACCEPT 7
%if FRAME_PAGES != 469 || END_PAGE >= 496 || 32+FRAME_PAGES > 512
    %error "cuadro fuera de tablas"
%endif
%if TURNS != 950 || LIMIT != 1014 || LIMIT >= 0x10000 || (ACCEPT-DRAW) != 1
    %error "generaciones de dibujo"
%endif
%if USP != USER+9*PAGE || KSP+2*PAGE != IST1 || IST1+2*PAGE != IST2
    %error "pilas sin guarda"
%endif
; Solo los dos destinos de 469 paginas en la PT correcta.
%macro frame_list 2
    %ifidni %1,low_pt
        %if %2 != 32
            %error "destino de lector"
        %endif
    %elifidni %1,high_pt
        %if %2 != 20
            %error "destino de cierre"
        %endif
    %else
        %error "tabla de cuadro"
    %endif
    lea rdi, [%1+8*%2]
    mov ecx, FRAME_PAGES
%endmacro
