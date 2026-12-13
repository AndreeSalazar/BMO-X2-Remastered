"""Variantes exclusivas del banco. Ninguna se incluye en el paquete."""
import struct
from tools.platform.platform_contract import PAGE, require


def test_prt(original, labels, bad):
    # Solo la prueba de paquetes del parser de Ryzen. Conservar la maquina Q35,
    # su mapa real y sus dispositivos. No simular una concesion ni una IRQ.
    data = bytearray(original)
    off = lambda key: PAGE+labels[key]
    choose = off("inventory.choose")+7
    require(data[choose]==0x75,"salto de perfil")
    data[choose] = 0x74
    pos = off("match_prt")
    data[pos:pos+12] = (b"\x48\x8d\x35"+struct.pack("<i",off("zen_tables")-pos-7)
                         +b"\xe9"+struct.pack("<i",off("match_prt.packages")-pos-12))
    for n,(suffix,pins) in enumerate(((b"03",[32,33,34,35]),(b"14",[37,38,39,36]))):
        descriptor = off("prt_a")+16*n
        struct.pack_into("<I",data,descriptor,64*n)
        struct.pack_into("<I",data,descriptor+8,128+64*n)
        device = (b"\x5b\x82"+bytes(7)+b"_ADR\x0c"+data[descriptor+4:descriptor+8]+bytes(16)
                  +b"\x14\x16_PRT\0\xa0\x0aPICM\xa4AR"+suffix+b"\xa4PD"+suffix)
        package = bytearray(b"\x08AR"+suffix+b"\x12\x2c\x04")
        for pin,gsi in enumerate(pins):
            tag = bytes([pin]) if pin<2 else bytes([10,pin])
            package += bytes([18,8+len(tag),4,11,255,255])+tag+bytes([0,10,gsi])
        if n and bad:
            package[-1] = 99
        start = off("zen_tables")+64*n
        data[start:start+len(device)] = device
        data[start+128:start+128+len(package)] = package
    return bytes(data)


def variants(image, labels):
    def patch(name,delta,blob):
        pos = PAGE+labels[name]+delta
        require(image[pos:pos+len(blob)]!=blob,"variante sin efecto")
        return image[:pos]+blob+image[pos+len(blob):]
    # Cargar la guarda no presente tras instalar IDT y cambiar CR3.
    fault = b"\x48\x8b\x05"+struct.pack("<i",labels["guard"]-labels["devices"]-7)
    # Intentar escribir el ultimo byte de la pagina de puertas en una pagina RO.
    # Nunca se apunta a hardware ni a una tabla DMA.
    readonly = b"\xc6\x05"+struct.pack("<i",labels["gates"]+PAGE-1-labels["devices"]-7)+b"\x00"
    return {
        "normal": (image,"9"), "shared_group": (image,"9"),
        "dual": (image,"3"), "no_ivrs": (image,"3"),
        "no_fb": (patch("framebuffer_response",-24,b"\0"),"F"),
        "bad_ivrs": (patch("q35_tables",2,b"\0"),"3"),
        "wrong_efr": (patch("devices.compare",3,struct.pack("<i",labels["q35_tables"]+107-labels["devices.compare"]-7)),"5"),
        "readonly": (patch("devices",0,readonly),"0"),
        "guard": (patch("devices",0,fault),"0"),
        "bad_index": (patch("read_routes.bound",0,b"\x83\xf8\x00"),"7"),
        "two_prt": (test_prt(image,labels,False),"9"),
        "bad_pin": (test_prt(image,labels,True),"3"),
    }
