"""Coste de representar identificadores AMD-Vi. Solo memoria privada del banco."""
import hashlib
import struct


PAGE = 4096
DENIED = struct.pack("<4Q", 1, 0, 0, 0)
PER_PAGE = PAGE // len(DENIED)


def layout(rids, segments):
    # Un segmento vacio se cobra como una pagina privada sin permisos.
    # No presumir que se pueden superponer bases ni que existe DevTblSegSup.
    if segments not in (1, 2, 4, 8) or not rids or len(set(rids)) != len(rids):
        raise ValueError("segmentos o inventario invalidos")
    span = 65536 // segments
    pages = [1] * segments
    offsets = []
    for rid in sorted(rids):
        if type(rid) is not int or not 0 <= rid < 65536:
            raise ValueError("RID fuera del espacio de 16 bits")
        index, slot = divmod(rid, span)
        pages[index] = max(pages[index], 1 + slot // PER_PAGE)
        offsets.append(dict(rid=rid, segment=index, byte=slot*len(DENIED)))
    return dict(pages=pages, bytes=sum(pages)*PAGE, offsets=offsets)


def verify(plan, buffers, rids):
    count = len(buffers)
    if count not in (1, 2, 4, 8) or len(plan["pages"]) != count:
        raise ValueError("segmentos incompletos")
    total = 0
    for blob, pages in zip(buffers, plan["pages"]):
        if not 1 <= pages <= 512//count or len(blob) != pages*PAGE:
            raise ValueError("longitud DTE")
        if blob != DENIED*(pages*PER_PAGE):
            raise ValueError("permiso o dato inesperado en la tabla")
        total += len(blob)
    decoded = []
    for item in plan["offsets"]:
        index, offset = item["segment"], item["byte"]
        if not 0 <= index < count or offset % 32 or not 0 <= offset <= len(buffers[index])-32:
            raise ValueError("DTE fuera de segmento")
        rid = index*(65536//count) + offset//32
        if rid != item["rid"]:
            raise ValueError("RID truncado")
        decoded.append(rid)
    if decoded != sorted(rids) or total != plan["bytes"]:
        raise ValueError("coste o cobertura incorrectos")


def measure(rids, segments):
    plan = layout(rids, segments)
    buffers = [DENIED*(pages*PER_PAGE) for pages in plan["pages"]]
    verify(plan, buffers, rids)
    plan["sha256"] = [hashlib.sha256(blob).hexdigest() for blob in buffers]
    return plan


def coverage(devices, groups, last_bus, efr=None):
    rids = sorted(devices)
    for rid in rids:
        if any(g["alias"] == rid for g in groups):
            raise ValueError("controlador usado como destino de alias")
    models = [measure(rids, n) for n in (1, 2, 4, 8)]
    advertised = None if efr is None else 1 << ((efr >> 38) & 3)
    eligible = [m for m in models if len(m["pages"]) <= (advertised or 1)]
    best = min(eligible, key=lambda m: m["bytes"])
    return dict(entry_bytes=len(DENIED), q35_bridge_table_bytes=4*PAGE,
                firmware_efr=hex(efr) if efr is not None else None,
                advertised_segments=advertised, models=models, minimum_model_bytes=best["bytes"],
                mcfg_dense_bytes=(last_bus+1)*256*len(DENIED),
                ivrs_dense_bytes=(max(g["last"] for g in groups)//PER_PAGE+1)*PAGE,
                segment_support_verified=False, selected=None, programmed=False)


def controls():
    rids = [0, 127, 128, 8191, 8192, 65535]
    plan = measure(rids, 8)
    if plan["pages"] != [64, 1, 1, 1, 1, 1, 1, 64] or layout([128], 1)["pages"] != [2]:
        raise ValueError("frontera de pagina o segmento")
    for field in range(4):
        candidate = coverage({768: {}, 11011: {}}, [{"alias": None, "last": 65534}], 127, field << 38)
        if candidate["advertised_segments"] != 1<<field or candidate["minimum_model_bytes"] != (
                36 if field==3 else 87)*PAGE:
            raise ValueError("capacidad de segmentacion")
    one = layout([256], 1)
    data = DENIED*(3*PER_PAGE)
    for check in (lambda: layout([-1], 1), lambda: layout([65536], 8),
                  lambda: layout([1], 3), lambda: layout([1, 1], 1),
                  lambda: verify(one, [data[:-PAGE]], [256]),
                  lambda: verify(one, [data[:-1]+b"\x01"], [256]),
                  lambda: verify(one, [data], [0]),
                  lambda: coverage({165: {}}, [{"alias": 165}], 0)):
        try:
            check()
        except ValueError:
            continue
        raise ValueError("se acepto una tabla de control")
