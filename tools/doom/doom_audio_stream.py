"""Puente de diagnostico QMP. Lee solo el anillo PCM conocido del invitado."""
from json import JSONDecodeError
import re
import struct
import time

from tools.doom.doom_waveout import WaveOut
from tools.platform.platform_contract import PAGE, require

BLOCK_BYTES = 960
RING_BLOCKS = 128
CHUNK = 4


class Stream:
    def __init__(self, monitor, case, base, layout, plan):
        self.monitor, self.case = monitor, case
        segment = plan["segments"][2]
        data = base+layout["doom_data"]
        ends = data+segment["mem_bytes"]
        marks = plan["witnesses"]

        def addr(name, size):
            value = data+marks["bmo_audio_"+name]-segment["va"]
            require(data<=value and value+size<=ends,"testigo PCM fuera de RW")
            return value

        self.buffer = addr("stream",RING_BLOCKS*BLOCK_BYTES)
        self.published = addr("stream_head",8)
        self.trigger = addr("stream_trigger",8)

    def read(self, address, size):
        self.monitor.command("pmemsave",val=address,size=size,filename="audio-bridge.bin")
        raw = (self.case/"audio-bridge.bin").read_bytes()
        require(len(raw)==size,"captura PCM incompleta")
        return raw

    def head(self):
        return struct.unpack("<Q",self.read(self.published,8))[0]

    def get(self, start, head, count):
        require(0<count<=RING_BLOCKS-1 and 0<=start<=head-count,"ventana PCM invalida")
        if start<=head-RING_BLOCKS:
            return None
        offset = start%RING_BLOCKS
        first = min(count,RING_BLOCKS-offset)
        pcm = self.read(self.buffer+offset*BLOCK_BYTES,first*BLOCK_BYTES)
        if first!=count:
            pcm += self.read(self.buffer,(count-first)*BLOCK_BYTES)
        after = self.head()
        # La ranura de indice 'after' puede estar en escritura. No leerla
        # ni aceptar bytes que el invitado pudo sobreescribir al copiar.
        if after<head or start<=after-RING_BLOCKS:
            return None
        return pcm

    def verify_capture(self, reference):
        start, = struct.unpack("<Q",self.read(self.trigger,8))
        count = len(reference)//BLOCK_BYTES
        require(start>0 and count*BLOCK_BYTES==len(reference),"disparo fuera del puente PCM")
        found = self.get(start,self.head(),count)
        require(found==reference,"flujo PCM en vivo distinto de la captura")
        return count


def listen(monitor, case, proc, layout, plan, ram_limit):
    registers = monitor.command("human-monitor-command",**{"command-line":"info registers"})
    match = re.search(r"CR3=([0-9a-fA-F]+)",registers)
    require(match is not None,"CR3 no visible en puente PCM")
    # El lector y el driver conservan la misma raiz de tablas de este banco.
    base = int(match[1],16)-5*PAGE
    require(base%PAGE==0 and PAGE<=base<ram_limit-layout["doom_end"],
            "base fisica del puente PCM")
    stream = Stream(monitor,case,base,layout,plan)
    cursor, dropped, submitted = stream.head(), 0, 0
    with WaveOut(CHUNK*BLOCK_BYTES) as output:
        print("Audio Windows listo. WASD para moverse, Ctrl o clic para disparar.",flush=True)
        while proc.poll() is None:
            try:
                if output.available():
                    head=stream.head()
                    require(head>=cursor,"el invitado reinicio el flujo PCM")
                    if head-cursor>16:
                        dropped+=head-cursor-16
                        cursor=head-16
                    if head-cursor>=CHUNK:
                        pcm=stream.get(cursor,head,CHUNK)
                        if pcm is not None:
                            output.push(pcm)
                            submitted+=CHUNK
                            cursor+=CHUNK
            except (EOFError, ConnectionError, JSONDecodeError):
                proc.wait(timeout=3)
                break
            time.sleep(.008)
    print(f"Audio Windows: {submitted} bloques enviados, {dropped} descartados por atraso.")
