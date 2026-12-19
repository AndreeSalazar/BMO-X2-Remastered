"""Reanudar la entrega PCM sin detener la partida Q35. Sink de captura, no DMA."""
import time
import wave

from tools.doom.doom_audio_stream import AudioRoute
from tools.platform.platform_contract import require, sha256


class CaptureSink:
    def __init__(self):
        self.generation = 1
        self.completed = 0
        self.sent = 0
        self.held = False
        self.data = {}

    def available(self):
        return not self.held

    def complete(self, generation, seq):
        if generation != self.generation or seq != self.completed+1 or seq > self.sent:
            return False
        self.completed = seq
        return True

    def push(self, pcm):
        require(self.available(),"envio al sink interrumpido")
        self.sent += 1
        self.data[self.sent] = pcm
        require(self.complete(self.generation,self.sent),"acuse del sink")

    def reopen(self):
        require(self.held and self.completed==self.sent,"quedo captura en vuelo")
        self.held = False
        self.generation += 1


def run_recovery(stream,case,send,key,game,health,frame_count):
    sink=CaptureSink()
    route=AudioRoute(stream,sink)

    def until(get, description, pump=False):
        limit=time.monotonic()+12
        while time.monotonic()<limit:
            if pump:
                route.pump()
            value=get()
            if value:
                return value
            time.sleep(.003)
        raise ValueError("recuperacion PCM: "+description)

    def voice(seq, done=False):
        for event in stream.events():
            if event[0]==seq and (not done or event[2]==4):
                return event
        return None

    def fire(seq,pump):
        send(key("ctrl",True))
        try:
            return until(lambda:voice(seq),"no llego el disparo",pump)
        finally:
            send(key("ctrl",False))

    def delivered(event):
        row=route.explain(event,stream.head())
        require(not row["lost"] and not row["unknown"],"perdida no programada")
        if row["returned"]==event[4]-event[3]+1:
            return row
        return None

    def received_pcm(event):
        start,end=event[3]-1,event[4]
        spans=[]
        for a,b,ticket in route.ranges:
            lo,hi=max(start,a),min(end,b)
            if lo<hi:
                require(ticket>0,"reutilizacion de un tramo perdido")
                spans.append(sink.data[ticket][(lo-a)*stream.block_bytes:(hi-a)*stream.block_bytes])
        pcm=b"".join(spans)
        head=stream.head()
        require(len(pcm)==(end-start)*stream.block_bytes and any(pcm) and
                pcm==stream.get(start,head,end-start),"captura distinta del anillo de Doom")
        return pcm

    def motion(pump):
        before=game()
        start=time.monotonic_ns()
        send(key("w",True))
        try:
            def moved():
                now=game()
                if (now["keys"]>before["keys"] and now["frames"]>before["frames"]
                        and now["pose"][:2]!=before["pose"][:2]):
                    return now
                return None
            after=until(moved,"no hubo respuesta de movimiento",pump)
            elapsed=(time.monotonic_ns()-start)//1000
        finally:
            send(key("w",False))
        require(after["frames"]>before["frames"],"no hubo cuadro despues de USB")
        return dict(before=before,after=after,qmp_to_guest_observation_us=elapsed)

    fire(1,True)
    first=until(lambda:voice(1,True),"primera mezcla incompleta",True)
    baseline=until(lambda:delivered(first),"primer disparo sin entrega completa",True)
    first_pcm=received_pcm(first)
    reference_motion=motion(True)
    reference_health=health()

    # Se detiene solo la lectura QMP. El mixer Rust, USB y video siguen vivos.
    sink.held=True
    ticket=sink.sent
    start_frame=frame_count()
    fire(2,False)
    outage_motion=motion(False)
    second=until(lambda:voice(2,True),"Doom dejo de mezclar al perder el lector")
    pending=route.explain(second,stream.head())
    second_len=second[4]-second[3]+1
    require(pending["waiting_bridge"]==second_len and pending["returned"]==0
            and sink.sent==ticket and frame_count()>start_frame,"la pausa no fue aislada")
    outage_health=health()
    until(lambda:stream.head()>=second[4]+stream.max_lag,"se detuvo el productor")

    # Crear otra generacion de transporte sin resetear ni el guest ni su anillo.
    sink.reopen()
    require(not sink.complete(1,ticket),"se acepto un acuse de la generacion vieja")
    until(lambda:route.cursor>=second[4],"el puente no se puso al dia",True)
    lost=route.explain(second,stream.head())
    require(lost["lost"]==second_len and not lost["waiting_bridge"] and
            not lost["returned"] and not lost["bridge_read"],"se reenvio la voz descartada")

    fire(3,True)
    third=until(lambda:voice(3,True),"no se mezclo un nuevo disparo",True)
    resumed=until(lambda:delivered(third),"no volvio a llegar una voz completa",True)
    pcm=received_pcm(third)
    recovery_motion=motion(True)
    recovery_health=health()
    fname="freedoom-audio-recuperado.wav"
    with wave.open(str(case/fname),"wb") as f:
        f.setparams((2,2,48000,0,"NONE","not compressed"))
        f.writeframes(pcm)
    def sink_row(row):
        # El contador del transporte es generico. No se ejecuto WinMM.
        row=dict(row)
        row["pending_capture"]=row.pop("awaiting_windows")
        row["captured"]=row.pop("returned")
        return row

    return dict(scope="qemu_guest_to_host_pcm_capture",physical_audio=False,ac97_dma=False,
                same_boot=True,transport_generations=[1,sink.generation],stale_receipt_rejected=True,
                historic_loss_not_replayed=True,baseline=sink_row(baseline),pending=sink_row(pending),lost=sink_row(lost),
                recovered=sink_row(resumed),reference_motion=reference_motion,outage_motion=outage_motion,
                recovery_motion=recovery_motion,phase_observations=dict(reference=reference_health,
                outage=outage_health,recovered=recovery_health),first_pcm_sha256=sha256(first_pcm),
                recovered_pcm_sha256=sha256(pcm),recovered_frames=len(pcm)//4,
                capture_matches_guest_bytes=True,recovered_wav=fname)
