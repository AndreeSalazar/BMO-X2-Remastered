"""Perfil fijo Q35. Direcciones relativas al inicio del ELF cargado."""
import hashlib
import struct

PAGE = 4096
DOMAIN = 2651
DRIVER = "ring3/drivers/xhci/"
SOURCES = [DRIVER + name for name in ("main.rs", "rings.rs", "driver.ld")]
# Las rutas de PCI, bus master, EFER, DTE, permisos y retirada son indivisibles.
DOMAIN_SHA256 = "8ce873beeb8f95e0138ed1fcdd36c755fa27599b15befece1449277ef52a2213"
CR3 = {2912: "410f22dd", 3162: "410f22dd", 3346: "0f20d8", 3349: "0f22d8"}
EDGES = {(616, DOMAIN), (831, 3246), (854, 3215), (2442, 2921),
         (2916, 628), (2928, 866), (3210, 1034), (3222, 859), (3235, 2526), (3241, 859)}
WRITES = {
    16*PAGE + 40*32: "xhci_dte", 16*PAGE + 40*32 + 8: "domain_id",
    17*PAGE + 8: "io_pt_1", 8*PAGE + 96: "pt_12", 8*PAGE + 104: "pt_13",
    8*PAGE + 112: "pt_14", 14*PAGE + 8: "revoke_io_pt_1",
    12*PAGE: "devtab_base", 12*PAGE + 8: "command_base", 12*PAGE + 24: "amd_control",
    13*PAGE + 8: "command_tail", PAGE + 2344: "domain_handle",
    **{11*PAGE + 8*n: f"user_pt_{n}" for n in (0, 4, 5, 6, 7, 8)},
}


def check_domain(image, module, user, domain, probe, code):
    if (module["early_cpu"].get("domain") != DOMAIN
            or hashlib.sha256(code[DOMAIN:]).hexdigest() != DOMAIN_SHA256
            or code[616:621] != bytes.fromhex("e9ee070000")
            or code[824:831] != bytes.fromhex("803ddd0e000003")):
        raise ValueError("entrada o secuencia AMD-Vi distinta del contrato")
    off, va = user[2:4]
    if domain[2:7] != (off + 4*PAGE, va + 4*PAGE, va + 4*PAGE, 3*PAGE, 3*PAGE):
        raise ValueError("reserva DMA fuera de contrato")
    if image[domain[2]:domain[2]+3*PAGE] != struct.pack("<4Q", 1, 0, 0, 0)*128 + bytes(2*PAGE):
        raise ValueError("DTE, hoja o buffer DMA sucio")
    stack = bytearray(2*PAGE)
    if probe in (8, 9, 10):
        # Sin segundo cliente. La pagina 14 contiene las dos invalidaciones.
        struct.pack_into("<4Q", stack, PAGE, 0x2000000000000028, 0, 0x3000000100000000, 0x1000)
        stack[32] = int(probe == 9)
    if image[off+PAGE:off+3*PAGE] != stack:
        raise ValueError("pila o comando AMD-Vi no autorizado")
    blob = image[off+3*PAGE:off+4*PAGE]
    driver = module["usb_driver"]
    n = driver["bytes"]
    if (driver["sources"] != SOURCES or not 0 < n <= PAGE or any(blob[n:])
            or hashlib.sha256(blob[:n]).hexdigest() != driver["binary_sha256"]):
        raise ValueError("driver Rust fuera de contrato")


def build_driver(run, linker, folder, name):
    obj = folder / (name + "-usb.o")
    raw = obj.with_suffix(".bin")
    blob = folder / (name + "-blob.o")
    run("rustc", "--edition=2024", "--target", "x86_64-unknown-none", "--crate-type", "lib",
        "--emit=obj", "-C", "opt-level=z", "-C", "panic=abort", "-C", "relocation-model=static",
        "-C", "code-model=small", "-o", obj, SOURCES[0])
    run(linker, "--oformat=binary", "-T", SOURCES[2], "-o", raw, obj)
    run(linker, "-m", "elf_x86_64", "-r", "-b", "binary", "-o", blob, raw)
    return blob
