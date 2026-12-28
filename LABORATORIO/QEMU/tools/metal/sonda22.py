"""Independent passive CPU-count and loader-reservation probe; QEMU only."""
import hashlib
import json
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path
from tools.core.qmp import Monitor
from tools.metal import arena19
from tools.platform.platform_contract import H, LLVM, ROOT, require, run

ASM = "kernel/metal/sonda22.asm"
LD = "kernel/metal/arena19.ld"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def build(folder):
    folder.mkdir()
    obj = folder / "sonda22.o"
    run("nasm", "-Wall", "-Werror", "-w-reloc-rel-dword", "-w-reloc-abs-dword",
        "-f", "elf64", "-I", "kernel/", "-o", obj, ASM)
    args = ["-T", LD, "-z", "max-page-size=4096", "--build-id=none", obj]
    run(LLVM / "ld.lld.exe", *args, "-o", folder / "symbols.elf")
    run(LLVM / "ld.lld.exe", *args, "--strip-all", "-o", folder / "sonda22.elf")
    labels = {name: int(addr, 16)-H for addr, kind, name in
              (line.split() for line in run(LLVM/"llvm-nm.exe", "-n", folder/"symbols.elf").splitlines())
              if int(addr, 16) >= H}
    return (folder/"sonda22.elf").read_bytes(), labels


def exercise(folder, image, labels, cpu_count):
    folder.mkdir()
    esp = folder/"esp"
    (esp/"EFI/BOOT").mkdir(parents=True)
    shutil.copyfile(arena19.EFI, esp/"EFI/BOOT/BOOTX64.EFI")
    (esp/"arena.elf").write_bytes(image)
    (esp/"arena.bin").write_bytes(arena19.PAYLOAD)
    (esp/"limine.conf").write_text(arena19.CONFIG.replace(
        "Reserva externa 2 MiB", "SONDA 22 CPU + Reserva")+arena19.MODULE, encoding="ascii")
    q = LLVM.parent.parent/"qemu/qemu-system-x86_64.exe"
    for name, src in [("code", "edk2-x86_64-code.fd"), ("vars", "edk2-i386-vars.fd")]:
        shutil.copyfile(q.parent/"share"/src, folder/(name+".fd"))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    args = [q, "-machine", "q35,accel=tcg", "-cpu", "qemu64", "-m", "256M",
            "-smp", str(cpu_count), "-nodefaults", "-device", "VGA", "-nic", "none",
            "-display", "none", "-no-reboot", "-no-shutdown", "-debugcon", "file:debug.log",
            "-drive", "if=pflash,format=raw,readonly=on,file=code.fd",
            "-drive", "if=pflash,format=raw,file=vars.fd",
            "-drive", "if=none,id=esp,format=raw,file=fat:rw:esp",
            "-device", "ide-hd,drive=esp,bootindex=1",
            "-qmp", f"tcp:127.0.0.1:{port},server=on,wait=off"]
    expected = 9 if cpu_count == 12 else 6
    with subprocess.Popen(args, cwd=folder, creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)
                          | getattr(subprocess,"BELOW_NORMAL_PRIORITY_CLASS",0)) as proc:
        try:
            deadline = time.monotonic()+60
            while True:
                try:
                    conn = socket.create_connection(("127.0.0.1",port),timeout=2)
                    break
                except ConnectionRefusedError:
                    require(time.monotonic()<deadline and proc.poll() is None,"QMP unavailable")
                    time.sleep(.1)
            with conn, conn.makefile("rwb") as stream:
                m=Monitor(stream)
                log=folder/"debug.log"
                while not log.exists() or not log.stat().st_size:
                    require(time.monotonic()<deadline and proc.poll() is None,"No probe result")
                    time.sleep(.1)
                time.sleep(.2)
                require(log.read_text("ascii")==str(expected),"Unexpected probe phase")
                fields = {name: m.memory(H+labels[name],"w") for name in
                          ("stage","profile","arena_pages","arena_entries","grants","cpu_count","cpu_expected")}
                require(fields == {"stage":expected,"profile":22,"arena_pages":512,
                    "arena_entries":65536,"grants":0,"cpu_count":cpu_count,"cpu_expected":12},
                    "Probe evidence differs")
                m.command("screendump",filename="screen.ppm")
                m.command("quit")
            proc.wait(timeout=5)
        finally:
            if proc.poll() is None:
                proc.terminate()
    return {"fields":fields,"elf_sha256":sha((esp/"arena.elf").read_bytes()),
            "screen_sha256":sha((folder/"screen.ppm").read_bytes())}


def main():
    root=Path(tempfile.mkdtemp(prefix="sonda22-",dir=ROOT/"build/host"))
    image, labels=build(root/"candidate")
    require((image,labels)==build(root/"repeat"),"Reproducibility")
    pin,_=arena19.analyze(image,labels)
    results={str(count):exercise(root/f"cpu-{count}",image,labels,count) for count in (12,2)}
    require(all(x["elf_sha256"]==sha(image) for x in results.values()),"ELF identity")
    report={"profile":"sonda22_passive","state":"qemu","physical_verified":False,
            "run":root.name,"scope":"Loader CPU count and external arena reservation only",
            "permissions":[],"device_programming":False,"elf_sha256":sha(image),
            "critical_bytes":pin["critical_bytes"],"data_bytes":pin["data_bytes"],
            "source_sha256":sha((ROOT/ASM).read_bytes()),"cases":results}
    print(json.dumps(report,indent=2))


if __name__ == "__main__":
    main()