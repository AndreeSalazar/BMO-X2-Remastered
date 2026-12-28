"""Sondas de B. Validar el marco real y el resultado de A por separado."""
import re
import struct
from typing import NamedTuple


class Trap(NamedTuple):
    name: str
    vector: int
    error: int | None
    rip_offset: int
    encoding: str


# ECX=0 al entrar. Para #SS solo la variante 18 ofrece el descriptor
# 0x33 de datos de usuario con P=0. UD2 tras cada prueba detecta caidas
# por falta de emulacion. No acreditar ese #UD como el vector buscado.
CASES = {
    15: Trap("sender_ud", 6, None, 0, "0f0b"),
    16: Trap("sender_gp", 13, 0, 0, "f490"),
    17: Trap("sender_de", 0, None, 0, "f7f1 0f0b"),  # div ecx
    18: Trap("sender_ss", 12, 0x30, 4, "66b83300 8ed0 0f0b"),  # mov ss, ax
    # fldcw, fldz, fldz, fdivp, fwait, ud2, FCW sin mascara de operacion invalida.
    19: Trap("sender_mf", 16, None, 12, "d92d09000000 d9ee d9ee def9 9b 0f0b 7e03"),
    # ldmxcsr, xorps, divss, ud2, MXCSR sin mascara de operacion invalida.
    20: Trap("sender_xm", 19, None, 10, "0fae1509000000 0f57c0 f30f5ec0 0f0b 001f0000"),
    # push, popfq con AC, lectura de 32 bits no alineada, ud2.
    21: Trap("sender_ac", 17, 0, 6, "6802020400 9d 8b4424f9 0f0b"),
}
BY_NAME = {trap.name: trap for trap in CASES.values()}
HANDLERS = {0: 3840, 12: 3872, 16: 3847, 17: 3879, 19: 3854}
ORIGINAL = bytes.fromhex("554157415641554154534881ec98000000488d9c24900000")
START = 0x210
EMPTY = 0xff
SS_TEST = 0x00cf73000000ffff


def variant(image, probe, layout):
    guest = bytearray(image)
    offset = layout["data_file_offset"]
    selector = offset + layout["early_cpu"]["probe_data_offset"]
    guest[selector] = 5
    guest[selector + 3] = 1
    if probe == 18:
        struct.pack_into("<Q", guest, offset + 176 + 6 * 8, SS_TEST)
    start = struct.unpack_from("<Q", image, 184)[0] + START
    patch = bytes.fromhex(CASES[probe].encoding)
    guest[start:start+len(patch)] = patch
    return bytes(guest)


def check_client(client, probe):
    patch = bytes.fromhex(CASES[probe].encoding)
    end = START + len(patch)
    if len(patch) > len(ORIGINAL) or client[START:end] != patch:
        raise ValueError("trampa del emisor distinta del contrato")
    return client[:START] + ORIGINAL[:len(patch)] + client[end:]


def check_stack(name, stack):
    expected = bytearray(4096)
    if name == "sender_ac":
        struct.pack_into("<Q", expected, 0xff0, 0x40202)
    if stack != expected:
        raise ValueError("escritura inesperada en la pila del emisor fallido")


def observe(monitor, name, journal, stack_top, registers):
    trap = BY_NAME.get(name)
    vector = monitor.memory(journal + 30, "b")
    if not trap:
        if vector != EMPTY:
            raise ValueError("vector residual en el diario del emisor")
        return None
    top = stack_top - 1536
    frame = [monitor.memory(top - n) for n in (40, 32, 24, 16, 8)]
    rip = 0x400000 + START + trap.rip_offset
    error = monitor.memory(top-48) if trap.error is not None else None
    controls = {key: int(re.search(rf"\b{key}=([0-9a-fA-F]+)", registers)[1], 16)
                for key in ("CR0", "CR4")}
    if controls["CR0"] & 0x4002c != 0x40020 or controls["CR4"] & 0x40600 != 0x600:
        raise ValueError(f"perfil numerico de CPU inesperado {controls}")
    # En TCG, si no se dispara #AC o #XM, exigir el RIP exacto del
    # control UD2 siguiente. El objetivo sigue pendiente en el informe.
    fallback = {"sender_xm": 0x40021e, "sender_ac": 0x40021a}.get(name)
    pending = vector == 6 and fallback is not None and frame[0] == fallback
    if pending:
        rip, error = fallback, None
    if ((not pending and vector != trap.vector) or frame[:2] != [rip, 0x23] or not frame[2] & 0x200
            or frame[3:] != [0x402ff8, 0x1b] or error != (None if pending else trap.error)
            or bool(frame[2] & 0x40000) != (name == "sender_ac")):
        raise ValueError(f"{name}: vector={vector}, marco={frame}, error={error}")
    return dict(vector=vector, frame=frame, rsp0=hex(top), error=error, controls=controls,
                expected_vector=trap.vector, observed=not pending)
