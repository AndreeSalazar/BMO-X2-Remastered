"""Evidencia del recibo AMD-Vi en el perfil integrado. Sin acceso al equipo fisico."""
import re
import struct

from tools.platform.platform_contract import PAGE, require


# Valor esperado por el BSP y marca de parada. No se reintenta el lote.
BLOCKED = {"no_receipt": (32, "KDZ"), "stale_dma": (64, "KFDZ"),
           "stale_reopen": (96, "KFQDZ"), "stale_final": (128, "KFQRFDZ")}


def capture(name, result, base, page):
    # Leer por direccion fisica independiente de las etiquetas de NASM.
    queue = page(15)
    receipt = base + PAGE + 504
    actual = struct.unpack_from("<Q", page(1), 504)[0]
    failed = BLOCKED.get(name, (0, ""))[0]
    # Verificar la secuencia completa despues de leer la traza.
    require(actual in range(32, 129, 32) if not failed else actual == failed - 32,
            "recibo incorrecto en memoria")
    store = int(name != "no_receipt")
    for tail in range(32, 129, 32):
        first = (2 << 60 | result["hardware"]["rid"], 0) if tail == 32 else (3 << 60 | 1 << 32, PAGE)
        data = tail - 32 if tail == failed and store else tail
        require(struct.unpack_from("<4Q", queue, tail-32) ==
                (*first, 1 << 60 | receipt | store, data), "lote DMA alterado")
    require(not any(queue[128:]), "cola fuera de contrato")
    result["completion"] = dict(address=hex(receipt), observed=actual, stopped_at=failed)


def verify_order(trace, name, result):
    info = result["completion"]
    tail = 32 * (1 + result["invalidations"])
    require((info["stopped_at"] or info["observed"]) == tail, "ultimo lote sin confirmar")
    parts = trace.split("amdvi_mmio_write AMDVI_MMIO_COMMAND_TAIL ")
    require(len(parts) == 2 + result["invalidations"] and "amdvi_completion_wait_fail" not in trace,
            "cola incompleta o escritura fallida")
    require(not re.search(r"amdvi_(completion_wait|translation_result|page_fault|pages_inval|devtab_inval)",
                          parts[0]), "actividad antes del primer lote")
    for index, part in enumerate(parts[1:], 1):
        tail = index * 32
        value = tail - 32 if tail == info["stopped_at"] and name != "no_receipt" else tail
        require(part.startswith(f"write addr 0x2008, size 8, val {hex(tail)}, "), "orden de cola")
        events = re.findall(r"amdvi_(devtab_inval|pages_inval|completion_wait|translation_result|page_fault)", part)
        require(events[:2] == ["devtab_inval" if index == 1 else "pages_inval", "completion_wait"]
                and all(e in ("translation_result", "page_fault") for e in events[2:]), "orden AMD-Vi")
        stores = re.findall(r"amdvi_completion_wait .*?store address (0x\w+) and store data (0x\w+)", part)
        require(stores == [(info["address"], hex(value))], "destino o dato del recibo")
        if tail == info["stopped_at"] or tail in (64, 128):
            require(len(events) == 2, "actividad DMA tras retirada o parada")
