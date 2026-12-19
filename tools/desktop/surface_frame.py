"""Banco host: un prestamo de cuadro entero entre productor y consumidor."""
import argparse
import json
import mmap
import queue
import struct
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

from tools.desktop.surface_rows import expected
from tools.platform.platform_contract import ROOT, require, sha256

W,H=640,400
SIZE=W*H*4
EMPTY=0
OFFERED=1
PENDING=2
REUSED=b"\xab\x00\xde\x00"* (W*H)


def paint(view,seq):
    # XRGB8888 little endian. Mismo patron que el productor CPL3.
    for y in range(H):
        data=bytearray(W*4)
        for x in range(W):
            data[x*4:x*4+4]=bytes(((x^y^(seq*53))&255,(y*3+seq*17)&255,(x+seq*31)&255,0))
        view[y*W*4:(y+1)*W*4]=data


def worker(path):
    state,seq=EMPTY,0
    with path.open("r+b") as file,mmap.mmap(file.fileno(),SIZE,access=mmap.ACCESS_WRITE) as view:
        for line in sys.stdin:
            command,n=line.strip().split()
            n=int(n)
            if command=="offer" and state==EMPTY and n>seq:
                state,seq=OFFERED,n
                result="offered"
            elif command=="draw" and state==OFFERED and n==seq:
                paint(view,seq)
                state=PENDING
                result="ready"
            elif command=="reject" and state==OFFERED and n==seq:
                state=EMPTY
                result="rejected"
            elif command=="consume" and state==PENDING and n==seq:
                view[:]=REUSED
                state=EMPTY
                result="released"
            else:
                result="denied"
            print(result,n,flush=True)


def output(frame):
    rgb=bytearray()
    offsets=[4*(x*W//800) for x in range(800)]
    for y in range(600):
        start=(y*H//600)*W*4
        row=frame[start:start+W*4]
        for x in offsets:
            rgb.extend((row[x+2],row[x+1],row[x]))
    return sha256(rgb)


def compare(path):
    with path.open("wb") as file:
        file.truncate(SIZE)
    process=subprocess.Popen([sys.executable,"-B","-m","tools.desktop.surface_frame","--worker",str(path)],
        stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,encoding="ascii",cwd=ROOT)
    lines=queue.Queue()
    def read():
        for line in process.stdout:
            lines.put(line.strip())
        lines.put(None)
    threading.Thread(target=read,daemon=True).start()

    def ask(verb,n,want):
        process.stdin.write(f"{verb} {n}\n")
        process.stdin.flush()
        try:
            got=lines.get(timeout=12)
        except queue.Empty:
            raise ValueError("productor sin respuesta") from None
        require(got==f"{want} {n}",f"respuesta {verb}: {got}")

    try:
        rows=[]
        with path.open("rb") as file,mmap.mmap(file.fileno(),SIZE,access=mmap.ACCESS_READ) as view:
            last=None
            for seq in (1,2,3):
                ask("offer",seq,"offered")
                if seq==2:
                    ask("reject",seq,"rejected")
                    require(view[:]==REUSED and last is not None,"B cambio el origen o destino")
                else:
                    ask("draw",seq,"ready")
                    ask("draw",seq,"denied")
                    ask("consume",seq^2,"denied")
                    last=view[:]
                    require(output(last)==expected(seq),"no coincide con la ruta QEMU")
                    ask("consume",seq,"released")
                    ask("consume",seq,"denied")
                    require(view[:]==REUSED and output(last)==expected(seq),"reuso invalido el cuadro privado")
                rows.append(output(last))
        process.stdin.close()
        require(process.wait(timeout=5)==0,"salida del productor")
        return rows
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--worker",type=Path,help=argparse.SUPPRESS)
    args=p.parse_args()
    if args.worker is not None:
        worker(args.worker)
        return
    folder=Path(tempfile.mkdtemp(prefix="surface-frame-",dir=ROOT/"build/host"))
    rows=compare(folder/"loan.bin")
    data=dict(state="host",engine_in_guest=False,full_frame_loan_bytes=SIZE,
              loan_pages_at_4KiB=SIZE//4096,consume_ack_per_frame=1,cross_process=True,
              qemu_full_frame_loan=False,digests=rows)
    (folder/"report.json").write_text(json.dumps(data,indent=2)+"\n","ascii",newline="\n")
    print(folder)
    print("GREEN host: cuadro completo compartido, acuse unico y A/B/C iguales al oraculo QEMU.")


if __name__=="__main__":
    main()
