"""Puente de diagnostico QMP. Lee solo el anillo PCM conocido del invitado."""
from collections import deque
from json import JSONDecodeError
import re
import struct
import time

from tools.doom.doom_waveout import WaveOut
from tools.platform.platform_contract import PAGE, require

CABINA_CONTRACT="cabina/0.1"
VOICE_PHASES={
    1:"PEDIDO",2:"ACEPTADO",3:"MEZCLANDO",4:"MEZCLADO",5:"RECHAZADO",
    6:"FIN ANTICIPADO: MOTIVO NO REGISTRADO",7:"DETENIDA POR DOOM",
    8:"CANAL REUTILIZADO",
}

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
        self.events_addr = addr("events",80) if plan.get("audio_events_version") in (2,3) else None

    def events(self):
        require(self.events_addr is not None,"se necesita el recibo de Cabina Audio")
        return sorted((e for e in struct.iter_unpack("<5Q",self.read(self.events_addr,80)) if e[0]),
                      key=lambda e:e[0])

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


class AudioRoute:
    """Rangos por arranque. Cursor 0-based; el testigo invitado numera desde 1."""
    def __init__(self, stream, output, history=512):
        self.stream,self.output=stream,output
        self.cursor=stream.head()
        self.submitted=self.dropped=self.chunks=0
        self.ranges=deque(maxlen=history)

    def pump(self):
        space=self.output.available()
        if not space:
            return
        head=self.stream.head()
        require(head>=self.cursor,"el invitado reinicio el flujo PCM")
        if head-self.cursor>self.stream.max_lag:
            next_block=head-self.stream.max_lag
            self.ranges.append((self.cursor,next_block,0))
            self.dropped+=next_block-self.cursor
            self.cursor=next_block
        n=self.stream.chunk
        if head-self.cursor>=n:
            pcm=self.stream.get(self.cursor,head,n)
            if pcm is not None:
                self.output.push(pcm)
                self.chunks+=1
                self.ranges.append((self.cursor,self.cursor+n,self.chunks))
                self.submitted+=n
                self.cursor+=n

    def explain(self,event,head):
        seq,_,state,first,last=event
        require(seq>0 and state in VOICE_PHASES and (not first or first<=head) and
                (not last or 0<first<=last<=head) and
                (not first or state not in (4,6,7,8) or last>0),"recibo de voz incoherente")
        row=dict(voice=seq,guest=state,first=first,last=last,bridge_read=0,
                 awaiting_windows=0,returned=0,lost=0,waiting_bridge=0,unknown=0)
        if not first:
            return row
        start,end=first-1,last or head
        row["waiting_bridge"]=max(0,end-max(start,self.cursor))
        prior=max(0,min(end,self.cursor)-start)
        for a,b,ticket in self.ranges:
            n=max(0,min(end,b)-max(start,a))
            if not n:
                continue
            if ticket:
                row["bridge_read"]+=n
                row["returned" if ticket<=self.output.completed else "awaiting_windows"]+=n
            else:
                row["lost"]+=n
        row["unknown"]=prior-row["bridge_read"]-row["lost"]
        require(row["unknown"]>=0,"rango PCM duplicado")
        return row


def format_route(row):
    guest=VOICE_PHASES[row["guest"]]
    return (f"Cabina Ruta | voz {row['voice']} {guest} | "
            f"puente leyo {row['bridge_read']} | devueltos por Windows {row['returned']} | "
            f"pendientes del puente {row['waiting_bridge']} | en Windows {row['awaiting_windows']} | "
            f"perdidos {row['lost']} | sin evidencia {row['unknown']}")


def probe_route(stream,press,release,frames):
    """Mismo puente y WinMM. Solo se suspende el lector, nunca el invitado."""
    def until(get,description,step=None):
        deadline=time.monotonic()+12
        while time.monotonic()<deadline:
            if step is not None:
                step()
            value=get()
            if value:
                return value
            time.sleep(.005)
        raise ValueError("Cabina Ruta: "+description)

    with WaveOut(stream.chunk*stream.block_bytes) as output:
        route=AudioRoute(stream,output)
        def voice(seq,done=False):
            for event in stream.events():
                if event[0]==seq and (not done or event[2]==4):
                    return event
            return None

        def fire(seq,step=None):
            press()
            try:
                return until(lambda:voice(seq),"no se registro la voz",step)
            finally:
                release()

        fire(1,route.pump)
        first=until(lambda:voice(1,True),"primera mezcla incompleta",route.pump)
        def delivered():
            row=route.explain(first,stream.head())
            if row["lost"] or row["unknown"]:
                raise ValueError("Cabina Ruta: se perdieron bloques durante la referencia")
            return row if row["returned"]==first[4]-first[3]+1 else None
        normal=until(delivered,"Windows no devolvio la voz completa",route.pump)
        start=frames()
        until(lambda:frames()>=start+10,"la partida no avanzo antes del segundo disparo",route.pump)
        # No mandar ni consumir PCM mientras se produce la segunda voz.
        start=frames()
        fire(2)
        second=until(lambda:voice(2,True),"segunda mezcla incompleta con puente pausado")
        waiting=route.explain(second,stream.head())
        expected=second[4]-second[3]+1
        require(waiting["waiting_bridge"]==expected and not waiting["lost"] and
                not waiting["returned"] and frames()>start,"mezcla pendiente no demostrada")
        # Dejar intencionalmente a la voz completa fuera del presupuesto de atraso.
        until(lambda:stream.head()>=second[4]+stream.max_lag,"no avanzo el productor")
        until(lambda:route.cursor>=second[4],"no se reanudo el puente",route.pump)
        lost=route.explain(second,stream.head())
        require(lost["lost"]==expected and not lost["waiting_bridge"] and
                not lost["bridge_read"] and not lost["returned"] and
                route.explain(first,stream.head())==normal,
                "Cabina atribuyo entrega a bloques descartados")
        require([e[0] for e in stream.events()]==[1,2],"voces extra en el ensayo")
        # Una rafaga real puede terminar la voz anterior antes del final
        # de la muestra. Pedir una nueva pareja despues de la prueba de perdida.
        until(lambda:frames()>=start+40,"enfriamiento antes de rafaga",route.pump)
        fire(4,route.pump)
        interrupted=voice(3)
        require(interrupted is not None and interrupted[2] in (7,8) and
                0<interrupted[3]<=interrupted[4],"rafaga sin causa de fin anticipado")
        return dict(contract=CABINA_CONTRACT,normal=normal,waiting=waiting,lost=lost,
                    burst=dict(voice=3,reason=VOICE_PHASES[interrupted[2]],state=interrupted[2]),
                    game_kept_running=True,windows_returned_buffers=True,output_scope="winmm_not_speaker")


def format_meter(raw):
    peaks,clipped,limited=struct.unpack("<3Q",raw)
    bars=[]
    for name,peak in (("PISTOLA",peaks&0xffffffff),("EFECTOS",peaks>>32)):
        n=min(16,(peak*16+32767)//32768)
        bars.append(f"{name} [{('#'*n).ljust(16,'.')}]")
    return "  ".join(bars)+f"  RECORTES {clipped}  LIMITADOS {limited}"


def listen(monitor, case, proc, layout, plan, ram_limit, meter=False, show_route=False):
    registers = monitor.command("human-monitor-command",**{"command-line":"info registers"})
    match = re.search(r"CR3=([0-9a-fA-F]+)",registers)
    require(match is not None,"CR3 no visible en puente PCM")
    # El lector y el driver conservan la misma raiz de tablas de este banco.
    base = int(match[1],16)-5*PAGE
    require(base%PAGE==0 and PAGE<=base<ram_limit-layout["doom_end"],
            "base fisica del puente PCM")
    stream = Stream(monitor,case,base,layout,plan)
    meter_due=route_due=0.0
    last_view=()
    with WaveOut(stream.chunk*stream.block_bytes) as output:
        route=AudioRoute(stream,output)
        print("Audio Windows listo. WASD para moverse, Ctrl o clic para disparar.",flush=True)
        while proc.poll() is None:
            try:
                route.pump()
                if show_route and time.monotonic()>=route_due:
                    events=stream.events()
                    head=stream.head()
                    view=tuple(format_route(route.explain(event,head)) for event in events)
                    for line in view:
                        if line not in last_view:
                            print(("\n" if meter else "")+line,flush=True)
                    last_view=view
                    route_due=time.monotonic()+.20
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
    print(f"Audio Windows: {route.submitted} bloques enviados, {route.dropped} descartados por atraso.")
