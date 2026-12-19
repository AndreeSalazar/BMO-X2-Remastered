"""Entrega finita de PCM publicado por el mezclador aislado de QEMU."""
import time
from contextlib import nullcontext

from tools.amd import audio_pair_game as game
from tools.doom.doom_waveout import WaveOut
from tools.platform.platform_contract import H, PAGE, require, sha256

CHUNK=4  # 20 ms a bloques del invitado de 5 ms.
BLOCK_BYTES=game.PCM_BYTES//game.PCM_BLOCKS
assert game.PCM_BLOCKS%CHUNK==0


def forward(read_head, read_chunk, output, now=time.monotonic, sleep=time.sleep):
    """Lee solo el prefijo publicado; no vuelve a leer bytes ya enviados."""
    cursor=last=first_head=0
    collected=bytearray()
    until=now()+10
    while cursor<game.PCM_BLOCKS:
        require(now()<until,"plazo de flujo PCM aislado")
        head=read_head()
        require(last<=head<=game.PCM_BLOCKS,"cabecera PCM aislado fuera de contrato")
        last=head
        if head-cursor<CHUNK or (output is not None and not output.available()):
            sleep(.004)
            continue
        pcm=read_chunk(cursor,CHUNK)
        require(len(pcm)==CHUNK*BLOCK_BYTES,"captura parcial del flujo PCM")
        if output is not None:
            output.push(pcm)
        if not cursor:
            first_head=read_head()
            require(head<=first_head<=game.PCM_BLOCKS,"primer recibo PCM invalido")
            last=first_head
        collected.extend(pcm)
        cursor+=CHUNK
    return bytes(collected),first_head


def drain(output):
    if output is None:
        return
    until=time.monotonic()+3
    while output.available()!=output.max_buffers:
        require(time.monotonic()<until,"Windows no devolvio todos los buffers PCM")
        time.sleep(.004)


def capture(m,case,labels,listen):
    root=m.memory(H+labels["root_pa"])
    base=root-13*PAGE
    require(base%PAGE==0 and PAGE<=base<game.RAM-labels["game_end"],"raiz del flujo aislado")
    pcm_base=base+labels["game_pcm"]

    def read_chunk(start,count):
        require(0<=start<=game.PCM_BLOCKS-count and count==CHUNK,"ventana PCM aislada")
        name="smp-audio-chunk.bin"
        m.command("pmemsave",val=pcm_base+start*BLOCK_BYTES,size=count*BLOCK_BYTES,filename=name)
        return (case/name).read_bytes()

    with (WaveOut(CHUNK*BLOCK_BYTES) if listen else nullcontext()) as output:
        if listen:
            print("Audio aislado listo: se reproducira un disparo de prueba (sin ventana).",flush=True)
        pcm,first=forward(lambda:m.memory(H+labels["stack_b"]),read_chunk,output)
        drain(output)
    require(CHUNK<=first<game.PCM_BLOCKS,"el lector no alcanzo al mezclador durante la produccion")
    return pcm,dict(source="smp_pcm_live",pcm_sha256=sha256(pcm),blocks=game.PCM_BLOCKS,
                    chunks=game.PCM_BLOCKS//CHUNK,chunk_ms=20,first_published_blocks=first,
                    windows_waveout=listen,windows_drained=listen)
