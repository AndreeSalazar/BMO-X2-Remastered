"""Referencia manual de unified 0.1. --record no cambia esta referencia."""
import struct

from tools.platform.platform_contract import PAGE, require, run, sha256

RX = "bb6b56bb418a67ae3df9037df98c01f50d5aa84eb8fb8fde2e5d8e563223cb39"
# RIP inicial, longitud, byte del estado PCI. El desplazamiento empieza en +2.
PCI = ((120878,7,0), (120936,7,0), (120945,6,0), (120986,6,4),
       (121376,6,1), (122770,6,4), (122807,6,0))


def verify(image, labels):
    # analyze ya ha reconstruido los limites RX y el mapa de reanudacion.
    require(labels["reader_limit"]==7548 and labels["bridge_selector"]==labels["resume_end"]
            and labels["bridge_window"]==labels["resume_end"]+4,"layout PCI 0.1")
    end, = struct.unpack_from("<I",image,PAGE+7548)
    selector = 7552+((end+63)//64)*8
    require(16<end<=PAGE and selector==labels["bridge_selector"],"mapa RX 0.1")
    for page in (3,13):
        require(image[page*PAGE:page*PAGE+6]==bytes.fromhex("4889c80f05c3"),"SYSCALL 0.1")
    # Validar antes de normalizar. No enmascarar bytes arbitrarios.
    core = bytearray(image[PAGE:PAGE+4090])
    aux = bytearray(image[20*PAGE:20*PAGE+4074])
    require(struct.unpack_from("<I",core,3422)==(end,),"fin de lector")
    struct.pack_into("<I",core,3422,2094)
    for ip,size,field in PCI:
        offset = ip-29*PAGE+2
        disp, = struct.unpack_from("<i",aux,offset)
        require(ip+size+disp==selector+field,"destino PCI de 0.1")
        struct.pack_into("<i",aux,offset,7816+field-ip-size)
    require(sha256(core+aux)==RX,"cambio de NASM frente a unified 0.1")


def enforce(folder, image, labels):
    verify(image, labels)
    # Las dos puertas de usuario, entrada, despacho, limite y cada destino PCI.
    probes = [3*PAGE,13*PAGE,PAGE,PAGE+1329,PAGE+3422,PAGE+3600]
    probes.extend(ip-9*PAGE+2 for ip,_,_ in PCI)
    for pos in probes:
        changed = bytearray(image)
        changed[pos] ^= 1
        try:
            verify(changed, labels)
        except ValueError:
            continue
        raise ValueError("mutacion de ABI aceptada")
    run("rustc","--edition=2024","-Dwarnings","tools/services/abi_v01.rs","-o",folder/"abi.exe")
    run(folder/"abi.exe")
    return dict(version="0.1",scope="unified-q35",rx_sha256=RX,checked_bytes=8164,
                checked_operands=8,mutations=len(probes),driver_calls=7,syscalls=["WAIT","INVOKE"])
