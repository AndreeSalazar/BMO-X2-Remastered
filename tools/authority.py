"""Contrato independiente del despacho fijo y del banco de autoridad CPL3."""
import hashlib
import struct

SOURCES = ["ring3/probes/authority.rs", "ring3/probes/authority.ld"]
PROBE = 14
SIZE = 1088
RETURN = 0x40002e
TRAP = 0x40003e

# Bloques contiguos desde el selector hasta la publicacion de la nueva
# generacion. Los destinos incluyen las dos validaciones de contexto PEER.
BLOCKS = {
    "selector": (1291, "4883f8010f87fc000000488d0d940d0000483b79f8744585c0751e"),
    "receive": (1318, "483b790875364881ff02000100752d48817910000201007523e9e4000000"),
    "send": (1348, "483b791875184881ff02000200750f48817920010202007505e99a010000e9a1000000"),
    "local": (1383, "803dac0c00000075f24881ff0100010074184881ff0100020075e0"
                    "4881390001010075d785c075d3eb094881390001070075c8"),
    "arguments": (1434, "4885d2756085c074374883fe0174284883fe027550"),
    "rotate": (1455, "c605fc0c000000c6055e0c00000048c705e00c000001000200c605e30c000001eb1c"),
    "receiver_context": (1576, "803deb0b00000075d74885c075d24885d275c44881fe00ca9a3b77bb4885f674ad803dcd0b00000075b6"),
    "sender_context": (1788, "803d170b0000010f85fffeffff803d0d0b0000010f85f2feffff"
                             "4883f8010f85e8feffff4883fe010f85d5feffff4885d20f85ccfeffff"),
}


def check_policy(code):
    for name, (offset, encoded) in BLOCKS.items():
        expected = bytes.fromhex(encoded)
        if code[offset:offset+len(expected)] != expected:
            raise ValueError(f"autoridad fuera de contrato en {name}")


def build_probe(run, linker, path, name):
    obj = path / f"{name}-authority.o"
    run("rustc", "--edition=2024", "--target", "x86_64-unknown-none", "--crate-type", "lib",
        "--emit=obj", "-C", "opt-level=s", "-C", "panic=abort", "-o", obj, SOURCES[0])
    run(linker, "--oformat=binary", "-T", SOURCES[1], "-o", obj.with_suffix(".bin"), obj)


def check_client(page, module, code):
    client = module["authority"]
    if (client["bytes"] != SIZE or any(page[SIZE:])
            or hashlib.sha256(page[:SIZE]).hexdigest() != client["binary_sha256"]
            or page[44:46] != bytes.fromhex("0f05") or page[62:64] != bytes.fromhex("0f0b")
            or code[1110:1117] != bytes.fromhex("4881f9") + struct.pack("<I", RETURN)):
        raise ValueError("sonda de autoridad o retorno fuera de contrato")


def variant(image, client, data_offset):
    if len(client) != SIZE:
        raise ValueError("longitud de sonda invalida")
    result = bytearray(image)
    user = struct.unpack_from("<Q", image, 184)[0]
    result[user:user+4096] = client.ljust(4096, b"\0")
    result[data_offset+537] = 5
    return bytes(result)


# Resultado por llamada, independiente de la tabla de entradas de Rust.
CASES = [
    ("initial_pending", -4), ("zero", -2), ("wildcard", -2), ("no_generation", -2),
    ("high_token", -2), ("future_generation", -2), ("receive_signal", -2),
    ("foreign_sender", -2), ("usb_token", -2), ("high_selector", -1), ("third_call", -1),
    ("op_zero", -3), ("high_signal", -3), ("high_revoke", -3), ("signal_argument", -3),
    ("revoke_argument", -3), ("wait_argument", -3), ("still_pending", -4),
    ("signal", 0), ("revoke_high_argument", -3), ("receive_revoke", -2), ("still_ready", 0),
    ("revoke", 0), ("retired_signal", -2), ("retired_revoke", -2), ("retired_wait", -2),
    ("wait_only_signal", -2), ("wait_only_revoke", -2), ("high_new_token", -2),
    ("high_retired_token", -2), ("new_wait_argument", -3), ("new_pending", -4),
]


def observe(monitor, case, paging):
    base = int(paging["image_base"], 16)

    def page(index):
        name = f"authority-{index}.bin"
        monitor.command("pmemsave", val=base+index*4096, size=4096, filename=name)
        return (case/name).read_bytes()

    meta, stack = page(1), page(13)
    actual = list(struct.iter_unpack("<qQ", stack[0x100:0x300]))
    if len(actual) != len(CASES):
        raise ValueError("matriz de autoridad incompleta")
    results = {}
    for (name, expected), pair in zip(CASES, actual):
        if pair != (expected, int(name == "still_ready")):
            raise ValueError(f"respuesta de autoridad invalida en {name} {pair}")
        results[name] = pair
    final = [(0x20001, 0, 1, 1), (0x10002, 0, 2, 1), (0x20002, 1, 2, 2)]
    if (meta[680:728] != b"".join(struct.pack("<QBBB5x", *grant) for grant in final)
            or any(meta[538:542]) or any(meta[656:680]) or any(meta[2344:2352])):
        raise ValueError("cambio no autorizado en concesiones, evento, reloj o fase")
    return {"cpl": 3, "rax_rdx": results, "final_grants": final, "event_ready": meta[539]}
