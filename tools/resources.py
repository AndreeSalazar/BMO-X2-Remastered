"""Coste del perfil. La telemetria pertenece al anfitrion."""
import ctypes
import json
import os
import subprocess


def process_seconds(proc):
    if os.name != "nt":
        return None
    fields = [ctypes.c_uint64() for _ in range(4)]
    ok = ctypes.windll.kernel32.GetProcessTimes(ctypes.c_void_p(int(proc._handle)),
                                               *(ctypes.byref(f) for f in fields))
    if not ok:
        raise ctypes.WinError()
    return round((fields[2].value+fields[3].value)/10_000_000, 4)


def package_snapshot():
    # No instalar drivers ni atribuir el consumo del equipo a una sola tarea.
    result = {"provider": None, "cpu_package_w": None, "cpu_package_c": None}
    if os.name != "nt":
        return result
    query = """
    foreach ($ns in 'root/LibreHardwareMonitor','root/OpenHardwareMonitor') {
        try {
            $s = Get-CimInstance -Namespace $ns -ClassName Sensor -ErrorAction Stop |
                Where-Object { $_.Name -eq 'CPU Package' -and $_.SensorType -in 'Power','Temperature' }
            if ($s) {
                $s | Select-Object SensorType,Value,@{Name='Provider';Expression={$ns}} | ConvertTo-Json -Compress
                break
            }
        } catch { continue }
    }
    """
    try:
        raw = subprocess.check_output(["powershell.exe", "-NoProfile", "-Command", query], timeout=10)
        observations = json.loads(raw) if raw.strip() else []
    except (OSError, ValueError, subprocess.SubprocessError):
        return result
    for row in observations if isinstance(observations, list) else [observations]:
        key = {"Power": "cpu_package_w", "Temperature": "cpu_package_c"}[row["SensorType"]]
        result.update(provider=row["Provider"], **{key: row["Value"]})
    return result

SOURCE_TYPES = {".asm", ".inc", ".ld", ".rs", ".py", ".ps1", ".c", ".cpp", ".h", ".hpp", ".s", ".sh"}
REASONS = {
    "entry": ("Verificar entrega y tomar la pila BSP", "normal"),
    "memory": ("Aislar privilegios y dejar guardas ausentes", "stack_overflow"),
    "cpu": ("Activar GDT, TSS e IDT antes de entrar a usuario", "general_protection"),
    "fault": ("Conservar vector y contexto aun al agotar la pila", "double_fault"),
    "abi": ("Validar permisos y retornos de WAIT e INVOKE", "authority"),
    "time": ("Suspender A y reanudarlo al llegar un evento", "first_client"),
    "irq": ("Recuperar CPU aunque B no coopere", "irq_timeout"),
    "fx": ("Separar estado x87 y SSE2 entre clientes", "first_client"),
    "recovery": ("Cancelar la espera si el emisor falla", "sender_fault"),
    "sender_exception": ("Aislar #UD y #GP de B sin pisar el retorno de A", "sender_ud"),
    "device_irq": ("Dormir en WAIT y despertar por INTx en IRQ10 sin sondeo de entrada", "persistent"),
    "domain": ("Restringir xHCI a una pagina y retirar la concesion", "outside_dma"),
}


def source_lines(root):
    root = root.resolve()
    registry = root / "tools/line_exceptions.json"
    waivers = json.loads(registry.read_text("ascii")) if registry.exists() else {}
    if not isinstance(waivers, dict):
        raise ValueError("ROJO registro de excepciones invalido")
    counts = {}
    for parent, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in (".git", "build", "target", "__pycache__", ".venv")]
        for name in files:
            path = root / parent / name
            if path.suffix.lower() not in SOURCE_TYPES and name != "manifest.json":
                continue
            lines = len(path.read_text("ascii").splitlines())
            key = path.relative_to(root).as_posix()
            if lines > 1000:
                waiver = waivers.pop(key, None)
                if not isinstance(waiver, dict) or any(
                    not isinstance(waiver.get(k), str) or not waiver[k].strip()
                    for k in ("owner", "purpose", "why_indivisible", "risk", "evidence")
                ):
                    raise ValueError(f"ROJO {key} tiene {lines} lineas sin justificacion completa")
                evidence = (root / waiver["evidence"]).resolve()
                if not evidence.is_relative_to(root) or not evidence.is_file() or evidence == path:
                    raise ValueError(f"ROJO evidencia de excepcion invalida en {key}")
            counts[key] = lines
    if waivers:
        raise ValueError(f"ROJO eliminar excepciones sin uso {sorted(waivers)}")
    return dict(sorted(counts.items()))


def inventory(root, verification, transport):
    sizes = verification["layout"]["early_cpu"]["code_bytes"]
    modules = {}
    offset = 0
    if set(sizes) != set(REASONS):
        raise ValueError("ROJO falta justificar un modulo")
    for name, size in sizes.items():
        purpose, case = REASONS[name]
        count = sum(offset <= ins["offset"] < offset + size for ins in verification["instructions"])
        if count == 0 or size > (512 if name == "entry" else 2048):
            raise ValueError(f"ROJO modulo vacio o demasiado grande {name}")
        modules[name] = dict(purpose=purpose, evidence=case, rx_bytes=size, static_instructions=count)
        offset += size
    if offset != verification["bytes"] or offset > 4096:
        raise ValueError("ROJO tamano de codigo incoherente")
    modules["client"] = dict(purpose="Probar el aislamiento de A y B", evidence="first_client",
                             rx_bytes=verification["layout"]["client_bytes"])
    modules["authority_probe"] = dict(purpose="Probar permisos sin reemplazar el kernel",
                                      evidence="authority", rx_bytes=verification["authority_bytes"])
    modules["xhci"] = dict(purpose="Enumerar el perfil HID y recibir teclado y mouse en CPL3",
                           evidence="hid", rx_bytes=transport["driver"]["bytes"])
    ram = dict(kernel_rx=4096, state=4096, stacks=12288, cpu_tables=28672, device_table=4096,
               io_pt=4096, command_queue_instead_of_stack_b=4096,
               driver_rx=8192, driver_stack=4096, driver_dma=4096)
    if sum(ram.values()) != 19*4096 or verification["layout"]["data_bytes"] != 14*4096:
        raise ValueError("ROJO coste de memoria incoherente")
    live = transport["persistent"]
    return {
        "elf_file_bytes": transport["elf_file_bytes"],
        "line_exceptions": json.loads((root/"tools/line_exceptions.json").read_text("ascii")),
        "state": "qemu", "image_sha256": verification["image_sha256"],
        "green": ["contrato de bytes", "32 llamadas de autoridad", "Q35 AMD-Vi 00:05.0", "IRQ10 y WAIT", "85 eventos HID", "reconexion de ambos puertos",
                  "recuperacion tras DMA denegado", "retirada terminal"],
        "yellow": ["CPU por modulo", "USB en otras topologias", "reinicio del proceso tras fallo fatal", "potencia y temperatura atribuibles"],
        "red": ["activar este mapa fijo en hardware fisico", "reciclar el buffer sin demostrar drenaje"],
        "source_lines": source_lines(root), "modules": modules, "usb_profile_ram_bytes": ram,
        "image_ram_bytes": sum(ram.values()), "mmio_mapped_bytes": {"kernel": 8192, "driver": 12288},
        "persistent_qemu_host": {"idle": live["idle"], "active": live["active"],
                                 "irq10_total": live["irq10_total"], "events": live["events"]},
        "qemu_host": {"scope": "Proceso completo desde lanzamiento hasta inspeccion, incluye UEFI y TCG",
                      "cpu_seconds": transport["hid"]["qemu_cpu_seconds"],
                      "wall_seconds": transport["hid"]["wall_seconds"],
                      "before": transport["host_before"], "after": transport["host_after"]},
        "guest_per_module": {"cpu_seconds": None, "cpu_w": None, "cpu_temperature_c": None,
                             "reason": "Sin contadores o sensores atribuibles al modulo. null significa sin medida."},
    }
