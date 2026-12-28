"""Reproduce REDZ temporary navigation and an idle HOST terminal expiry."""
import hashlib
import json
import queue
import subprocess
import threading
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
CRATE=ROOT/"REDZ/navigation"
MANIFEST=CRATE/"Cargo.toml"
def cargo(action,*extra):
    result=subprocess.run(["cargo",action,"--manifest-path",str(MANIFEST),"--locked","--offline",*extra],cwd=ROOT,capture_output=True,text=True,check=True)
    print(result.stdout,result.stderr,flush=True)
    return result.stdout
def main():
    test=cargo("test")
    if "6 passed; 0 failed" not in test:raise ValueError("test count")
    cargo("clippy","--all-targets","--","-D","warnings")
    cargo("build","--lib","--target","x86_64-unknown-none","--release")
    cargo("build")
    exe=CRATE/"target/debug/bmo-redz-navigation.exe"
    proc=subprocess.Popen([str(exe)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,bufsize=1,cwd=ROOT)
    q=queue.Queue()
    lines=[]
    def reader():
        for line in proc.stdout:
            lines.append(line)
            q.put(line)
    reader_thread=threading.Thread(target=reader,daemon=True)
    reader_thread.start()
    def send(s):
        proc.stdin.write(s+"\n")
        proc.stdin.flush()
    def wait(marker):
        end=time.monotonic()+5
        while time.monotonic()<end:
            line=q.get(timeout=max(.01,end-time.monotonic()))
            if marker in line:return line
        raise ValueError(marker)
    try:
        wait("redz entrar")
        send("redz entrar youtube 100")
        first=wait("PERMISO TEMPORAL")
        start=time.monotonic()
        expired=wait("CADUCADO:")
        elapsed=time.monotonic()-start
        # No input between the approved visit and its expiry.
        send("redz estado")
        wait("ESTADO: BLOQUEADO")
        send("redz entrar youtube 1000")
        second=wait("PERMISO TEMPORAL")
        send("redz cerrar-pestana")
        wait("PESTANA: Ok")
        wait("ESTADO: BLOQUEADO")
        send("salir")
        proc.wait(timeout=5)
        reader_thread.join(1)
        if proc.returncode or "visita=1" not in first or "visita=2" not in second or "SALIDA: permisos temporales retirados" not in "".join(lines):
            raise ValueError("visit lifecycle")
        print(first.strip(),expired.strip(),second.strip(),f"idle={elapsed:.3f}s",sep="\n")
        paths=[x for x in CRATE.rglob("*") if x.is_file() and "target" not in x.relative_to(CRATE).parts]
        paths += [ROOT/"REDZ/profiles/src/lib.rs",ROOT/"REDZ/src/bridge.rs",Path(__file__),ROOT/"REDZ/VERSION",ROOT/"REDZ/CHANGELOG.md"]
        evidence=dict(suite_version="0.5.1",state="host",network=False,metal=False,tests=6,clippy="pass",bare_metal_compile="pass",idle_expiration=True,timeout_ms=100,measured_idle_wait_s=elapsed,transcript="".join(lines),ring0_integrated_bytes_added=0,source_hashes={x.relative_to(ROOT).as_posix():hashlib.sha256(x.read_bytes().replace(b"\r\n",b"\n")).hexdigest() for x in paths})
        (ROOT/"Reports/redz-navigation-host.json").write_text(json.dumps(evidence,indent=2)+"\n","ascii")
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=5)
if __name__=="__main__":
    main()
