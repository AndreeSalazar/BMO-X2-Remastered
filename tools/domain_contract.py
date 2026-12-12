"""Perfil fijo Q35. Direcciones relativas al inicio del ELF cargado."""
import hashlib
import struct

PAGE = 4096
DOMAIN = 2651
DRIVER = "ring3/drivers/xhci/"
SOURCES = [DRIVER + name for name in ("main.rs", "rings.rs", "driver.ld", "service.rs")]
# Las rutas de PCI, bus master, EFER, DTE, permisos y retirada son indivisibles.
USB_PROBES = {8: 0, 9: 1, 10: 0, 12: 2, 13: 3}
IRQ = 3385
HANDLER = 3663
RESUME = 3653
DOMAIN_SHA256 = "cc2a301ffbc8d00ab04f779cae02bccbc1ca538f01e479fafb41c09a6d4e03a4"
CR3 = {2912: "410f22dd", 3169: "410f22dd", 3366: "0f20d8", 3369: "0f22d8"}
EDGES = {(616, DOMAIN), (831, 3253), (854, 3222), (3835, 2921),
         (2916, 628), (2928, 866), (3217, 1034), (3229, 859), (3242, 2526), (3248, 859),
         (3064, IRQ), (3549, 3069), (3404, 3378), (3470, 3378), (3485, 3378),
         *((site, 3253) for site in (3571, 3584, 3597, 3606, 3619, 3632, 3675, 3687))}
WRITES = {
    PAGE + 1272: "irq_count",
    16*PAGE + 40*32: "xhci_dte", 16*PAGE + 40*32 + 8: "domain_id",
    17*PAGE + 8: "io_pt_1", 8*PAGE + 96: "pt_12", 8*PAGE + 104: "pt_13",
    8*PAGE + 112: "pt_14", 14*PAGE + 8: "revoke_io_pt_1",
    12*PAGE: "devtab_base", 12*PAGE + 8: "command_base", 12*PAGE + 24: "amd_control",
    13*PAGE + 8: "command_tail", PAGE + 2344: "domain_handle",
    **{11*PAGE + 8*n: f"user_pt_{n}" for n in (0, 3, 4, 5, 6, 7, 8)},
}


def check_domain(image, module, user, domain, probe, code):
    if (module["early_cpu"].get("domain") != DOMAIN
            or module["early_cpu"].get("device_irq") != IRQ
            or code[RESUME-2:RESUME+1] != bytes.fromhex("fbf4fa")
            or hashlib.sha256(code[DOMAIN:3723]).hexdigest() != DOMAIN_SHA256
            or code[616:621] != bytes.fromhex("e9ee070000")
            or code[824:831] != bytes.fromhex("803ddd0e000003")):
        raise ValueError("entrada o secuencia AMD-Vi distinta del contrato")
    off, va = user[2:4]
    if domain[2:7] != (off + 4*PAGE, va + 4*PAGE, va + 4*PAGE, 3*PAGE, 3*PAGE):
        raise ValueError("reserva DMA fuera de contrato")
    if image[domain[2]:domain[2]+3*PAGE] != struct.pack("<4Q", 1, 0, 0, 0)*128 + bytes(2*PAGE):
        raise ValueError("DTE, hoja o buffer DMA sucio")
    stack = bytearray(2*PAGE)
    if probe in USB_PROBES:
        # Sin segundo cliente. La pagina 14 contiene las dos invalidaciones.
        struct.pack_into("<4Q", stack, PAGE, 0x2000000000000028, 0, 0x3000000100000000, 0x1000)
        stack[32] = USB_PROBES[probe]
    if image[off+PAGE:off+3*PAGE] != stack:
        raise ValueError("pila o comando AMD-Vi no autorizado")
    blob = image[off+3*PAGE:off+4*PAGE]
    driver = module["usb_driver"]
    n = driver["bytes"]
    if (driver["sources"] != SOURCES or not PAGE < n <= 2*PAGE or any(blob[n-PAGE:])
            or hashlib.sha256(blob[:n-PAGE]).hexdigest() != driver["tail_sha256"]):
        raise ValueError("segunda pagina del driver Rust fuera de contrato")
    if probe in USB_PROBES:
        payload = image[off:off+PAGE] + blob[:n-PAGE]
        if (payload[:5] != bytes.fromhex("31c00f05c3")
                or hashlib.sha256(payload).hexdigest() != driver["binary_sha256"]):
            raise ValueError("WAIT o imagen de servicio fuera de contrato")


def build_driver(run, linker, folder, name):
    obj = folder / (name + "-usb.o")
    raw = obj.with_suffix(".bin")
    blob = folder / (name + "-blob.o")
    run("rustc", "--edition=2024", "--target", "x86_64-unknown-none", "--crate-type", "lib",
        "--emit=obj", "-C", "opt-level=z", "-C", "panic=abort", "-C", "relocation-model=static",
        "-C", "code-model=small", "-o", obj, SOURCES[0])
    run(linker, "--oformat=binary", "-T", SOURCES[2], "-o", raw, obj)
    # Perfiles excluyentes. En USB el marco 12 recibe la primera pagina
    # del servicio en lugar del cliente ABI. El 15 contiene el resto.
    tail = obj.with_suffix(".tail")
    tail.write_bytes(raw.read_bytes()[PAGE:])
    run(linker, "-m", "elf_x86_64", "-r", "-b", "binary", "-o", blob, tail)
    return blob
