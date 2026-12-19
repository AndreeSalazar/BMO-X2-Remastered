"""Puente de diagnostico QMP. Lee solo el anillo PCM conocido del invitado."""
from json import JSONDecodeError
import re
import struct
import time

from tools.doom.doom_waveout import WaveOut
from tools.platform.platform_contract import PAGE, require

def stream_geometry(ms):
    require(type(ms) is int and 1<=ms<=5,"periodo del flujo PCM")
    return 192*ms, 640//ms, (20+ms-1)//ms


class Stream:
    def __init__(self, monitor, case, base, layout, plan):
        self.monitor, self.case = monitor, case
        self.block_bytes,self.ring_blocks,self.chunk=stream_geometry(plan["audio_block_ms"])
        self.max_lag=80//plan["audio_block_ms"]
        segment = plan["segments"][2]
        data = base+layout["doom_data"]
        ends = data+segment["mem_bytes"]
        marks = plan["witnesses"]

        def addr(name, size):
            value = data+marks["bmo_audio_"+name]-segment["va"]
            require(data<=value and value+size<=ends,"testigo PCM fuera de RW")
            return value

        self.buffer = addr("stream",self.ring_blocks*self.block_bytes)
        self.published = addr("stream_head",8)
        self.trigger = addr("stream_trigger",8)
        self.meter_addr = addr("meter",24)

    def read(self, address, size):
        self.monitor.command("pmemsave",val=address,size=size,filename="audio-bridge.bin")
        raw = (self.case/"audio-bridge.bin").read_bytes()
        require(len(raw)==size,"captura PCM incompleta")
        return raw

    def head(self):
        return struct.unpack("<Q",self.read(self.published,8))[0]

    def get(self, start, head, count):
        require(0<count<self.ring_blocks and 0<=start<=head-count,"ventana PCM invalida")
        if start<=head-self.ring_blocks:
            return None
        offset = start%self.ring_blocks
        first = min(count,self.ring_blocks-offset)
        pcm = self.read(self.buffer+offset*self.block_bytes,first*self.block_bytes)
        if first!=count:
            pcm += self.read(self.buffer,(count-first)*self.block_bytes)
        after = self.head()
        # La ranura de indice 'after' puede estar en escritura. No leerla
        # ni aceptar bytes que el invitado pudo sobreescribir al copiar.
        if after<head or start<=after-self.ring_blocks:
            return None
        return pcm

    def verify_capture(self, reference):
        start, = struct.unpack("<Q",self.read(self.trigger,8))
        count = len(reference)//self.block_bytes
        require(start>0 and count*self.block_bytes==len(reference),"disparo fuera del puente PCM")
        found = self.get(start,self.head(),count)
        require(found==reference,"flujo PCM en vivo distinto de la captura")
        return count


def format_meter(raw):
    peaks,clipped,limited=struct.unpack("<3Q",raw)
    bars=[]
    for name,peak in (("PISTOLA",peaks&0xffffffff),("EFECTOS",peaks>>32)):
        n=min(16,(peak*16+32767)//32768)
        bars.append(f"{name} [{('#'*n).ljust(16,'.')}]")
    return "  ".join(bars)+f"  RECORTES {clipped}  LIMITADOS {limited}"


def listen(monitor, case, proc, layout, plan, ram_limit, meter=False):
    registers = monitor.command("human-monitor-command",**{"command-line":"info registers"})
    match = re.search(r"CR3=([0-9a-fA-F]+)",registers)
    require(match is not None,"CR3 no visible en puente PCM")
    # El lector y el driver conservan la misma raiz de tablas de este banco.
    base = int(match[1],16)-5*PAGE
    require(base%PAGE==0 and PAGE<=base<ram_limit-layout["doom_end"],
            "base fisica del puente PCM")
    stream = Stream(monitor,case,base,layout,plan)
    cursor, dropped, submitted = stream.head(), 0, 0
    chunk=stream.chunk
    meter_due=0.0
    with WaveOut(chunk*stream.block_bytes) as output:
        print("Audio Windows listo. WASD para moverse, Ctrl o clic para disparar.",flush=True)
        while proc.poll() is None:
            try:
                if output.available():
                    head=stream.head()
                    require(head>=cursor,"el invitado reinicio el flujo PCM")
                    if head-cursor>stream.max_lag:
                        dropped+=head-cursor-stream.max_lag
                        cursor=head-stream.max_lag
                    if head-cursor>=chunk:
                        pcm=stream.get(cursor,head,chunk)
                        if pcm is not None:
                            output.push(pcm)
                            submitted+=chunk
                            cursor+=chunk
                if meter and time.monotonic()>=meter_due:
                    print("\r"+format_meter(stream.read(stream.meter_addr,24)).ljust(108),
                          end="",flush=True)
                    meter_due=time.monotonic()+.15
            except (EOFError, ConnectionError, JSONDecodeError):
                proc.wait(timeout=3)
                break
            time.sleep(.008)
    if meter:
        print()
    print(f"Audio Windows: {submitted} bloques enviados, {dropped} descartados por atraso.")
