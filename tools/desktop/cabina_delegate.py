"""Recibo importado de delegacion AC97; no presume telemetria en vivo."""
import json
import re

from tools.amd.audio_delegate import EXPECTED, FRAMES, PERIODS, PERIOD_BYTES, WORK
from tools.platform.platform_contract import require, sha256


def panel_receipt(path):
    raw=path.read_bytes()
    r=json.loads(raw)
    require((r["state"],r["device"],r["board"])==("qemu","AC97","Q35 TCG") and
            all(r[k] is False for k in ("real_hardware","production_driver","ring3_wait",
                                      "window_audio_bridge")),"procedencia distinta de la sonda AC97")
    require((r["pcm_reference_frames"],r["reference_mixer_block_ms"],r["dma_period_ms"],
             r["descriptors"])==(FRAMES,5,20,PERIODS),"geometria PCM distinta")
    require(set(r["cases"])=={"run","held"},"falta el control sin RUN")
    run,held=(r["cases"][key] for key in ("run","held"))
    keys=("position_before_words","position_after_work_words","position_final_words")
    for c in (run,held):
        require(all(type(c[k]) is int and c[k]>=0 for k in (*keys,"device_status","wav_frames")),
                "testigos de posicion invalidos")
        require(c["cpu_iterations"]==WORK and c["cpu_sum"]==WORK*(WORK+1)//2 and
                re.fullmatch("[a-f0-9]{64}",c["elf_sha256"]),"lote CPU o ELF distinto")
    require(run["elf_sha256"]!=held["elf_sha256"],"control usa la misma imagen")
    a,b,c=(run[k] for k in keys)
    require(0<=a<b<=c==PERIOD_BYTES*PERIODS//2 and (b-a)%2==0 and
            run["device_status"]&5==5 and not run["device_status"]&16,"avance del dispositivo no probado")
    require(run["pcm_exact"] is True and run["pcm_sha256"]==EXPECTED and
            type(run["pcm_offset_frames"]) is int and run["pcm_offset_frames"]>=0 and
            run["wav_frames"]>=run["pcm_offset_frames"]+FRAMES,"PCM sin evidencia valida")
    require(len({held[k] for k in keys})==1 and held["device_status"]&1 and
            held["wav_frames"]==0 and held["pcm_exact"] is False,"control sin RUN no valido")
    advanced=(b-a)//2
    lines=(f"01 LISTO / {PERIODS} PERIODOS 20 MS / 02 AC97",
           f"03 CPU {WORK} ITER / DMA {advanced} MARCOS",
           f"04 FIN / {FRAMES} MARCOS PCM OK")
    return dict(origin="imported_qemu_bench",live=False,report_sha256=sha256(raw),
                elf_sha256=run["elf_sha256"],cpu_iterations=WORK,dma_frames_during_work=advanced,
                pcm_frames=FRAMES,control_silent=True,
                unmeasured=["queue_time","cpu_wait","irq","physical_latency"],lines=lines)
