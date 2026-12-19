"""Explica una corrida verificada de audio aislado; Cabina del anfitrion."""
import argparse
import json
import struct
import wave
from pathlib import Path

from tools.amd import audio_pair_game as game
from tools.amd.audio_pair_stream import validate_middle
from tools.platform.platform_contract import require, sha256

WAV="run/freedoom-disparo-aislado.wav"


def describe(path):
    row=json.loads(path.read_bytes())
    facts={
        "same_boot":True, "game":True, "engine_stalled":True,
        "scripted_input":True, "game_order_replayed":False, "display":False,
        "audio_device":False, "separate_cr3":True, "doom_memory_in_audio":False,
        "audio_pcm_in_doom":False, "pcm_guest_capture":True, "pcm_matches_oracle":True,
        "pcm_unmapped":True,
    }
    require(row["state"]=="qemu" and all(row.get(key) is val for key,val in facts.items()),
            "no es una corrida verificada de audio aislado en QEMU")
    require((row["producer_calls"],row["pcm_frames"],row["pcm_blocks"],row["pcm_block_ms"],
             row["pcm_rate"],row["pcm_pages"],row["pcm_wav"])==
            (1,game.PCM_FRAMES,game.PCM_BLOCKS,5,48000,game.PCM_PAGES,WAV),
            "recibos del banco incompatibles")
    require(type(row["motor_frames"]) is int and row["motor_frames"]>=18 and
            len(bytes.fromhex(row["voice_order"]))==8,"testigo de orden")
    with wave.open(str(path.parent/WAV),"rb") as source:
        require(source.getparams()[:4]==(2,2,48000,game.PCM_FRAMES),"formato WAV incompatible")
        pcm=source.readframes(game.PCM_FRAMES)
    require(len(pcm)==game.PCM_BYTES and sha256(pcm)==row["pcm_sha256"],
            "el WAV ya no coincide con el reporte")
    summary=[
        "Doom envio una orden real de disparo por INVOKE y el ensayo detuvo su avance.",
        f"El mezclador en otro espacio de memoria completo {game.PCM_BLOCKS} bloques "
        f"({game.PCM_FRAMES} cuadros stereo).",
        "El host exporto el PCM del invitado, cotejado byte a byte. La ventana PCM fue retirada.",
    ]
    detail=dict(motor_frames=row["motor_frames"],voice_order=row["voice_order"],
                elf_sha256=row["elf_sha256"],pcm_sha256=row["pcm_sha256"],wav=WAV)
    delivery=row.get("delivery")
    if delivery is not None:
        windows=delivery["windows_waveout"]
        first=delivery["first_published_blocks"]
        require(delivery["source"]=="smp_pcm_live" and delivery["pcm_sha256"]==row["pcm_sha256"] and
                (delivery["blocks"],delivery["chunks"],delivery["chunk_ms"])==(104,26,20) and
                type(first) is int and 4<=first<game.PCM_BLOCKS and
                type(windows) is bool and delivery["windows_drained"] is windows,
                "evidencia de entrega PCM incoherente")
        detail["delivery"]=delivery
        if "while_mixing" in delivery:
            motor=(path.parent/"run/doom-while-mixing.bin").read_bytes()
            mixer=(path.parent/"run/mixer-while-mixing.bin").read_bytes()
            middle=validate_middle(motor,mixer,row["voice_order"],first)
            require(middle==delivery["while_mixing"] and middle["motor_frames"]==row["motor_frames"],
                    "testigos intermedios distintos del reporte")
            summary=[
                f"Orden {row['voice_order']}: Doom la envio y Rust la acepto por el canal.",
                f"Doom seguia en el cuadro {middle['motor_frames']} con "
                f"{middle['pcm_blocks']} de {game.PCM_BLOCKS} bloques publicados.",
                f"Rust termino los {game.PCM_BLOCKS} bloques con Doom aun detenido.",
                "PCM cotejado byte a byte; la ventana de salida fue retirada.",
            ]
        summary.append("Windows devolvio los 26 buffers de audio." if windows else
                       "El puente leyo las 26 tandas durante el ensayo, sin abrir los altavoces.")
    return dict(resumen=summary, detalle=detail,
        alcance="Banco QEMU sin ventana ni dispositivo BMO; entrada y atasco de prueba.",
        limites="Explicacion de testigos verificados, no una traza continua ni una medicion del altavoz.")


def panel_receipt(path):
    """Entrega solo lineas tipadas de un banco con testigo intermedio verificable."""
    result=describe(path)["detalle"]
    delivery=result.get("delivery",{})
    middle=delivery.get("while_mixing")
    require(middle is not None,"falta el testigo durante la mezcla")
    frame=result["motor_frames"]
    require(0<frame<10**8,"cuadro fuera de rango para Cabina")
    blocks=middle["pcm_blocks"]
    # No pasar texto del JSON al visor; solo numeros comprobados.
    lines=(f"DOOM DETENIDO / CUADRO {frame}",
           f"RUST / {blocks} DE {game.PCM_BLOCKS} BLOQUES / COMPLETADO {game.PCM_BLOCKS}")
    return dict(lines=lines,frame=frame,first_blocks=blocks,final_blocks=game.PCM_BLOCKS,
                elf_sha256=result["elf_sha256"],pcm_sha256=result["pcm_sha256"],
                source="previous_qemu_run",live=False)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("report",type=Path,help="report.json de audio_pair --live-game")
    p.add_argument("--json",action="store_true",help="Incluir los testigos y huellas")
    args=p.parse_args()
    try:
        result=describe(args.report)
    except (OSError, ValueError, TypeError, KeyError, EOFError, struct.error, wave.Error) as e:
        raise SystemExit(f"CABINA: {e}") from e
    if args.json:
        print(json.dumps(result,indent=2))
    else:
        print("CABINA / AUDIO AISLADO / QEMU")
        for line in result["resumen"]:
            print("- "+line)
        print(result["alcance"])
        print(result["limites"])


if __name__=="__main__":
    main()
