"""Presupuesto por pagina del perfil Cabina y apertura VGA separada."""
import struct

from tools.platform.platform_contract import H, PAGE, require, sha256

HEADER=struct.Struct("<16sHHIQQQIHHHHHH")
LOAD=struct.Struct("<II6Q")
DISPLAY_BYTES=800*600*4
DISPLAY_PAGES=(DISPLAY_BYTES+PAGE-1)//PAGE
IMAGE_PAGES=23
PHYS_MASK=0x000ffffffffff000


def image_pages(image):
    require(len(image)>=HEADER.size,"ELF truncado")
    ident,kind,machine,_,_,at,_,_,eh,size,count,*_=HEADER.unpack_from(image)
    require(ident[:7]==b"\x7fELF\x02\x01\x01" and kind==2 and machine==62 and
            eh==HEADER.size and size==LOAD.size and count==6 and
            HEADER.size<=at<=len(image)-count*size,"formato ELF del perfil Q35")
    by_page={}
    for i in range(count):
        type_,flags,off,va,pa,filesz,memsz,align=LOAD.unpack_from(image,at+i*size)
        require(type_==1 and flags in (4,5,6) and va==pa and align==PAGE and
                H<=va and (va-H)%PAGE==0 and 0<=filesz<=memsz and memsz>0 and
                off<=len(image)-filesz and va-H+memsz<=IMAGE_PAGES*PAGE,
                "segmento fuera de la reserva de Cabina")
        for p in range((va-H)//PAGE,(va-H+memsz+PAGE-1)//PAGE):
            require(p not in by_page,"paginas LOAD solapadas")
            by_page[p]=flags
    require(set(by_page)==set(range(IMAGE_PAGES)),"reserva Q35 no cubierta")
    return by_page


def record(image,table,base,vm_ram):
    frames=image_pages(image)
    require(len(table)==PAGE and base%PAGE==0 and PAGE<=base<=vm_ram-len(frames)*PAGE,
            "reserva fuera de RAM virtual")
    leaf=struct.unpack("<512Q",table)
    require(leaf[0]&~0x60==base|1,"el mapa activo no apunta a la imagen")
    video=leaf[32]&PHYS_MASK
    require(video>=vm_ram and video+DISPLAY_PAGES*PAGE<=0xfec00000,"VGA mezclada con RAM")
    for i in range(DISPLAY_PAGES):
        require(leaf[32+i]&~0x60==(video+i*PAGE)|0x800000000000001b,"apertura VGA no coincide")
    require(not any(leaf[32+DISPLAY_PAGES:]),"hojas fuera del limite VGA")
    return dict(source="qemu_cr3_and_elf",elf_sha256=sha256(image),elf_file_bytes=len(image),
                image_pages=len(frames),image_reserved_bytes=len(frames)*PAGE,
                image_rx_bytes=sum(f==5 for f in frames.values())*PAGE,
                image_ro_bytes=sum(f==4 for f in frames.values())*PAGE,
                image_rw_bytes=sum(f==6 for f in frames.values())*PAGE,
                vga_window_pages=DISPLAY_PAGES,vga_window_bytes=DISPLAY_PAGES*PAGE,
                framebuffer_pixels_bytes=DISPLAY_BYTES,vga_counted_as_ram=False,
                vm_configured_ram_bytes=vm_ram,firmware_ram_bytes=None,metal_ram_bytes=None,
                memory_test=False)
