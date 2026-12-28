"""Arranca las dos ESP preparadas sin escribir en su carpeta ni en el firmware."""
import argparse
import json
import tempfile
from pathlib import Path

from tools.amd.master_compare import LABEL, PAYLOAD, checked_media, references
from tools.amd.master_timing import assemble, capture, inspect, machine
from tools.input.input_bench import boot
from tools.platform.platform_contract import ROOT, require, sha256

LEGEND={"spin":"RESERVA ACTIVA / SIN IRQ","rest":"REPOSO ACOTADO / SIN IRQ"}
TITLE="QEMU / SOLO CORRECCION / HEX"
FIN="FIN / SIN USB AUDIO DMA"


def read_package(folder,refs,expected):
    mode,hashes=checked_media(folder,refs)
    require(mode==expected,"medio cambiado de lugar: se esperaba "+LABEL[expected])
    root=folder.resolve()
    package={}
    for name,digest in hashes.items():
        path=(root/name).resolve()
        require(path.is_relative_to(root),"archivo fuera del medio")
        block=path.read_bytes()
        require(sha256(block)==digest,"archivo cambio mientras se leia: "+name)
        package[name]=block
    return hashes,package


def check_text(screen,font,row,label,color):
    prefix=b"P6\n800 600\n255\n"
    require(screen.startswith(prefix) and len(font)==64*5,"captura o fuente no valida")
    rgb=screen[len(prefix):]
    require(len(rgb)==800*600*3,"dimensiones de la captura")
    bg=bytes.fromhex("090f20")
    for col,c in enumerate(label.ljust(32)):
        index=ord(c)-32
        require(0<=index<64,"caracter fuera del alfabeto")
        for x,mask in enumerate(font[index*5:index*5+5],1):
            for y in range(7):
                dot=(16*col+2*x+(24*row+4+2*y)*800)*3
                pixel=color if mask&(1<<y) else bg
                require(rgb[dot:dot+6]==pixel*2,"texto VGA distinto: "+label)


def capture_package(m,case,labels,variant):
    is_rest=variant=="rest"
    run=capture(m,case,labels,"M",rest=is_rest)
    font=(case/"glyphs.bin").read_bytes()
    screen=(case/"screen.ppm").read_bytes()
    check_text(screen,font,1,TITLE,bytes.fromhex("31ebce"))
    check_text(screen,font,15 if is_rest else 12,LEGEND[variant],bytes.fromhex("ffbe61"))
    check_text(screen,font,16 if is_rest else 13,FIN,bytes.fromhex("ffbe61"))
    run["title"]=TITLE
    run["legend"]=LEGEND[variant]
    run["fin"]=FIN
    return run


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--spin",required=True,type=Path,help="raiz esp PAUSE")
    p.add_argument("--rest",required=True,type=Path,help="raiz esp REPOSO")
    args=p.parse_args()
    try:
        refs=references()
        dest=Path(tempfile.mkdtemp(prefix="master-preflight-",dir=ROOT/"build/host")).resolve()
        print(dest.relative_to(ROOT),flush=True)
        rows={}
        for mode in ("spin","rest"):
            source=getattr(args,mode)
            hashes,package=read_package(source,refs,mode)
            linked,labels=assemble(dest/(mode+"-symbols"),mode=="rest")
            require(linked==package[PAYLOAD],"ELF preparado diferente al que se vuelve a enlazar")
            bounds=inspect(linked,labels,mode=="rest")
            case=dest/mode
            run=boot(case,package[PAYLOAD],lambda m,c,p:capture_package(m,c,labels,mode),
                     local=True,survey="timing",configure_machine=machine,prepared=package)
            staged=read_package(case/"esp",refs,mode)
            original=read_package(source,refs,mode)
            require(staged==original==(hashes,package),"el arranque altero la copia o el origen")
            rows[mode]=dict(files=hashes,media_unchanged=True,copied_without_rebuilding=True,
                            bounds={k:bounds[k] for k in ("rx_bytes","data_bytes")},
                            screen_sha256=run["screen_sha256"],title=run["title"],
                            legend=run["legend"],fin=run["fin"],cpus=len(run["owners"]),
                            parked_at_end=run["parked_at_end"],rounds=bounds["rounds"])
            print("GREEN",LABEL[mode],run["legend"],run["fin"],flush=True)
        out=dict(state="qemu",scope="exact_esp_copy",physical_boot_verified=False,
                 native_mwaitx_verified=False,variants=rows)
        (dest/"report.json").write_text(json.dumps(out,indent=2)+"\n","ascii")
    except (ValueError,OSError,KeyError,TypeError) as e:
        p.error(str(e))


if __name__=="__main__":
    main()
