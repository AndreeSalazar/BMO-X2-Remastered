"""Captura el PCM de Doom desde el invitado y verifica la primera trama."""
import shutil
import struct
import wave

from tools.doom.doom_iwad import WAD
from tools.platform.platform_contract import require, sha256

FRAMES=20160
ORACLE_FRAMES=240
BYTES=FRAMES*4


def trunc(a,b):
    return (-1 if a<0 else 1)*(abs(a)//b)


def verify(raw,words,case,block_ms,gain=100,limiter=False):
    shots,blocks,produced,underflow,clipped,late,index,channel,left,right,n,rate,over,gap,elapsed,limited_frames,trigger,mixed=words
    block_frames=48*block_ms
    require(0<trigger<=mixed,"marcas del disparo fuera de orden")
    require(shots>=1 and blocks*block_frames==FRAMES and produced>=blocks and underflow==0
            and len(raw)==BYTES and channel and 0<left+right<=256,
            f"recibos de audio {words}")
    wad=WAD.read_bytes()
    count,table=struct.unpack_from("<2I",wad,4)
    require(index<count,"indice de sonido fuera del WAD")
    offset,size,name=struct.unpack_from("<II8s",wad,table+index*16)
    require(name==b"DSPISTOL" and size>=8,"no es el disparo de Freedoom")
    fmt,hz,declared=struct.unpack_from("<HHI",wad,offset)
    require(fmt==3 and rate==hz and n==declared-32 and 48<declared<=size-8,
            "cabecera DMX y testigo distintos")
    data=wad[offset+24:offset+8+declared-16]
    require(len(data)==n,"extension de las muestras")
    wanted=[]
    for i in range(ORACLE_FRAMES):
        sample,frac=divmod(i*rate,48000)
        if sample>=n:
            wanted.extend((0,0))
            continue
        a=data[sample]-128
        b=data[min(sample+1,n-1)]-128
        value=a*256+trunc((b-a)*frac*2,375)
        wanted.extend((trunc(value*left,256),trunc(value*right,256)))
    boosted=[trunc(s*gain,100) for s in wanted]
    if limiter:
        gain_q=65536
        limited=[]
        for l,r in zip(boosted[::2],boosted[1::2]):
            peak=max(abs(l),abs(r))
            cap=32760*65536//peak if peak>32760 else 65536
            gain_q=min(cap,gain_q+64)
            limited.extend((trunc(l*gain_q,65536),trunc(r*gain_q,65536)))
        boosted=limited
    expected=tuple(max(-32768,min(32767,s)) for s in boosted)
    require(expected==struct.unpack_from("<480h",raw),"PCM distinto del oraculo Freedoom")
    require(clipped>=sum(a!=b for a,b in zip(boosted,expected)),"faltan picos saturados")
    if limiter:
        require(max(map(abs,struct.unpack(f"<{BYTES//2}h",raw)))<=32760 and clipped==0,
                "el limitador supero su techo")
    samples=struct.unpack(f"<{BYTES//2}h",raw)
    peak=max(map(abs,samples))
    if gain>=20:
        require(peak>500 and len(set(samples))>25,"captura sin forma de onda")
    if gain==0:
        require(peak==0,"ganancia cero no silenciada")
    with wave.open(str(case/"freedoom-disparo-ring3.wav"),"wb") as output:
        output.setnchannels(2)
        output.setsampwidth(2)
        output.setframerate(48000)
        output.writeframes(raw)
    shutil.copyfile(WAD.with_name("COPYING.txt"),case/"Freedoom-COPYING.txt")
    return dict(sound="DSPISTOL",shots=shots,rate=48000,source_rate=rate,frames=FRAMES,block_frames=block_frames,block_ms=block_ms,
                blocks=blocks,peak=peak,starved=underflow,clipped=clipped,master_gain=gain,
                limiter=limiter,limited_frames=limited_frames,
                max_service_late_ms=late/100000,catchup_limit_calls=over,
                max_service_gap_ms=gap/100000,capture_elapsed_ms=elapsed/100000,
                accepted_to_mix_ms=(mixed-trigger)/100000,
                clock='rust',mixer='rust',oracle_frames=ORACLE_FRAMES,pcm_sha256=sha256(raw),
                device=False,license="Freedoom COPYING.txt")
