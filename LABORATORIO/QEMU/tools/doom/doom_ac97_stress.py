"""Repeticiones acotadas del banco AC97 Q35, sin cambiar el invitado."""
import argparse
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import statistics
import sys
import tempfile
import time

import tools.doom.doom_usb_live as live
from tools.platform.platform_contract import ROOT, require


FLAGS=("--audio","--clock","--compositor","--ac97-recover-test","--ac97-revoke-dma")
MAX_RUNS=8
DIGEST=re.compile(r"[0-9a-f]{64}")


def new_case(text,host,prior):
    # El banco escribe al comienzo su carpeta temporal nueva, no una ruta de un recibo viejo.
    candidates=[]
    for line in text.splitlines():
        if not re.fullmatch(r"build[/\\]host[/\\]doom-usb-live-[a-z0-9_]+",line):
            continue
        case=(ROOT/line.replace("\\","/")).resolve()
        if case.parent==host and case not in prior and case.is_dir():
            candidates.append(case)
    require(len(candidates)==1,"no se encontro exactamente un arranque nuevo")
    return candidates[0]


def digest(value):
    require(isinstance(value,str) and DIGEST.fullmatch(value),"huella de evidencia invalida")
    return value


def verify_run(report):
    require(report["state"]=="qemu" and report["same_boot"] is True and report["engine_cpl"]==3
            and report["scanout"] is True and report["real_usb_model"] is True
            and report["simulated_clock"] is False and report["game_clock"]=="hpet10ns",
            "el recibo no acredita la ejecucion Q35 solicitada")
    audio=report["result"]["ac97_queue"]
    fault=audio["audio_outage"]
    require(audio["scope"]=="revoked_queue_qemu" and audio["real_hardware"] is False
            and audio["iommu_revoked"] is True and audio["empty_in_gap_and_at_exit"] is True
            and audio["completion_acks"]==[560,1072] and audio["iommu_pages_invalidated"]==[31,31]
            and audio["old_iova"]!=audio["new_iova"] and audio["old_pcm_not_replayed"] is True
            and audio["pcm_signal_exact"] is True and audio["keyboard_and_scanout_during_dma"] is True
            and audio["device_underruns"]==0 and fault["dma_during_gap"]==0
            and fault["usb_and_video_advanced"] is True and fault["first_irq_receipts"]==0,
            "recibo incompleto de cierre, recuperacion o PCM")
    require(type(fault["deadline_10ns"]) is int and fault["deadline_10ns"]>0,
            "falta el plazo observado en HPET")
    return dict(elf_sha256=digest(report["elf_sha256"]),
                pcm_sha256=digest(audio["pcm_signal_sha256"]),
                irq_receipts=audio["irq_receipts"],
                device_underruns=audio["device_underruns"],
                loss_to_deadline_guest_ms=fault["deadline_10ns"]/100_000)


def summary(rows):
    deadlines=[x["loss_to_deadline_guest_ms"] for x in rows if x["status"]=="passed"]
    sample=dict(count=len(deadlines),minimum=None,median=None,maximum=None)
    if deadlines:
        sample.update(minimum=min(deadlines),median=statistics.median(deadlines),maximum=max(deadlines))
    # El recibo mide el plazo de deteccion. No mide la vuelta del sonido ni p99 de cuadros.
    return dict(loss_to_deadline_guest_ms=sample,
                audible_recovery_ms=None,frame_time_p99_ms=None,host_cpu_pressure=None,
                real_hardware=False)


def run_case(host,app=None):
    prior={p.resolve() for p in host.glob("doom-usb-live-*")}
    args=["doom_usb_live",*FLAGS]
    if app is not None:
        args+=["--elf",str(app)]
    captured=io.StringIO()
    started=time.perf_counter()
    original=sys.argv
    sys.argv=args
    error=None
    try:
        with redirect_stdout(captured):
            live.main()
    except (Exception,SystemExit) as exc:
        error=f"{type(exc).__name__}: {exc}"
    finally:
        sys.argv=original
    output=captured.getvalue()
    return output,error,round(time.perf_counter()-started,3),prior


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs",type=int,default=3,choices=range(1,MAX_RUNS+1),
                        help="arranques secuenciales; detiene al primer fallo")
    args=parser.parse_args()
    host=(ROOT/"build"/"host").resolve()
    host.mkdir(parents=True,exist_ok=True)
    folder=Path(tempfile.mkdtemp(prefix="doom-ac97-stress-",dir=host))
    print(folder.relative_to(ROOT),flush=True)
    app,identity=None,None
    rows=[]
    for n in range(1,args.runs+1):
        output,error,seconds,prior=run_case(host,app)
        log=folder/f"run-{n}.log"
        log.write_text(output,"utf-8",newline="\n")
        row=dict(run=n,status="failed",wall_seconds_host_including_setup=seconds,log=log.name)
        rows.append(row)
        try:
            case=new_case(output,host,prior)
            row["boot_dir"]=case.relative_to(ROOT).as_posix()
            require(error is None,error)
            raw=(case/"report.json").read_bytes()
            row.update(verify_run(json.loads(raw)))
            boot=(case/"run"/"esp"/"entry.elf").read_bytes()
            require(sha256(boot).hexdigest()==row["elf_sha256"],
                    "el archivo arrancado no coincide con el recibo")
            row["report_sha256"]=sha256(raw).hexdigest()
            if app is None:
                app=case/"app"/"doom.elf"
                require(app.is_file(),"falta el invitado ELF del primer arranque")
                identity=row["elf_sha256"],sha256(app.read_bytes()).hexdigest()
            require((row["elf_sha256"],sha256(app.read_bytes()).hexdigest())==identity,
                    "el ELF del invitado o del kernel cambio entre arranques")
            row["guest_sha256"]=identity[1]
            row["status"]="passed"
            print(f"{n}/{args.runs}: Q35, retiro y PCM exactos",flush=True)
        except (AttributeError,KeyError,OSError,TypeError,ValueError) as exc:
            row["error"]=error or str(exc)
            print(f"{n}/{args.runs}: fallo, no se repite: {row['error']}",flush=True)
            break
    result=dict(state="qemu",workload="freedoom_ac97_revoke_dma",requested=args.runs,
                passed=sum(row["status"]=="passed" for row in rows),runs=rows,metrics=summary(rows))
    (folder/"report.json").write_text(json.dumps(result,ensure_ascii=True,indent=2)+"\n","ascii",newline="\n")
    if result["passed"]!=args.runs:
        raise SystemExit(1)


if __name__=="__main__":
    main()
