"""Prueba reproducible de DoomGeneric en Windows, no en BMO-X2_R."""
import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path

from tools.platform.platform_contract import ROOT, require, sha256

LAB = ROOT/"build/host/doomgeneric-lab"
PIN = "e257a09527062bfb986b6e5e0780839b6cbd5b71"
IWAD = "a8772e088847032510d97ba2312406a6998f21cbab44d4ff10696faa9c0ecd4b"


def find_msbuild():
    direct = shutil.which("msbuild")
    if direct:
        return direct
    vswhere = Path(os.environ.get("ProgramFiles(x86)","C:/Program Files (x86)"))/"Microsoft Visual Studio/Installer/vswhere.exe"
    require(vswhere.is_file(),"falta Visual Studio con C++")
    result = subprocess.check_output([str(vswhere),"-latest","-products","*","-requires",
        "Microsoft.VisualStudio.Component.VC.Tools.x86.x64","-find","MSBuild/Current/Bin/MSBuild.exe"],
        text=True,timeout=15).splitlines()
    require(len(result)==1 and Path(result[0]).is_file(),"no hay MSBuild x64")
    return result[0]


def build(upstream,smoke,memory=False):
    source = upstream/"doomgeneric"
    official = source/"doomgeneric.vcxproj"
    mode = "ram-wad" if memory else ("smoke" if smoke else "win64")
    out = LAB/mode
    obj = LAB/("obj-"+mode)
    project = official
    if smoke:
        adapter = ROOT/"tools/doom/host_smoke.c"
        text = official.read_text(encoding="utf-8-sig")
        entry = '<ClCompile Include="doomgeneric_win.c" />'
        require(text.count(entry)==1,"proyecto DoomGeneric distinto")
        shutil.copyfile(adapter,source/"bmo_host_smoke.c")
        text = text.replace(entry,'<ClCompile Include="bmo_host_smoke.c" />',1)
        if memory:
            reader = '<ClCompile Include="w_file_stdc.c" />'
            require(text.count(reader)==1,"proveedor WAD distinto")
            for name in ("wad_span.c","wad_span.h","wad_bridge.c","wad_bridge.h","wad_host.c","wad_host.h"):
                shutil.copyfile(ROOT/"tools/doom"/name,source/("bmo_"+name if name.endswith(".c") else name))
            sources = ("bmo_wad_span.c","bmo_wad_bridge.c","bmo_wad_host.c")
            text = text.replace(reader,"\n    ".join(f'<ClCompile Include="{n}" />' for n in sources),1)
            text = text.replace("%(PreprocessorDefinitions)","BMO_MEMORY_WAD;%(PreprocessorDefinitions)")
        project = source/("bmo_"+mode+".vcxproj")
        project.write_text(text,encoding="utf-8",newline="\n")
    args = [find_msbuild(),str(project),"/nologo","/verbosity:minimal","/p:Configuration=Release",
            "/p:Platform=x64","/p:PlatformToolset=v143","/p:TargetName=doomgeneric",
            f"/p:OutDir={out.as_posix()}/",f"/p:IntDir={obj.as_posix()}/"]
    result = subprocess.run(args,cwd=LAB,capture_output=True,text=True,errors="replace",timeout=240)
    (LAB/(mode+"-build.log")).write_text(result.stdout+result.stderr,encoding="utf-8")
    require(result.returncode==0,result.stdout[-3500:]+result.stderr[-1000:])
    exe = out/"doomgeneric.exe"
    require(exe.is_file() and exe.stat().st_size>0,"falta doomgeneric.exe")
    return exe


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--play",action="store_true",help="abrir el port oficial de Windows")
    mode.add_argument("--memory-wad",action="store_true",help="leer un IWAD prestado en RAM")
    args = parser.parse_args()
    require(os.name=="nt","el laboratorio usa Visual Studio en Windows")
    upstream = LAB/"upstream"
    wad = LAB/"freedoom-0.13.0/freedoom-0.13.0/freedoom2.wad"
    require(upstream.is_dir() and wad.is_file(),"preparar el laboratorio: Doc/Ring3/PRIMER-JUEGO.md")
    fetch = ["git","-C",str(upstream)]
    commit = subprocess.check_output(fetch+["rev-parse","HEAD"],text=True,timeout=15).strip()
    require(commit==PIN and not subprocess.check_output(fetch+["status","--porcelain","-uno"],timeout=15),
            "copia ascendente distinta o modificada")
    require(sha256(wad.read_bytes())==IWAD,"IWAD fuera de la referencia")
    exe = build(upstream,not args.play,args.memory_wad)
    room = LAB/("ram-wad-output" if args.memory_wad else ("play-output" if args.play else "smoke-output"))
    room.mkdir(exist_ok=True)
    cmd = [str(exe),"-iwad",str(wad),"-warp","1","-skill","1","-nomonsters","-nosound",
           "-config","doom.cfg","-extraconfig","doom-extra.cfg"]
    if args.play:
        subprocess.run(cmd,cwd=room,check=True)
        return
    run = subprocess.run(cmd,cwd=room,capture_output=True,text=True,errors="replace",timeout=45)
    (room/"console.log").write_text(run.stdout+run.stderr,encoding="utf-8")
    marks = [line.split()[1:] for line in run.stdout.splitlines() if line.startswith("BMO_DOOM_SMOKE ")]
    require(run.returncode==0 and len(marks)==1,run.stdout[-1800:]+run.stderr[-1000:])
    tics,frames,changes,keys,width,height = map(int,marks[0])
    require(tics>=110 and frames>=80 and changes>=15 and keys==4,"partida incompleta")
    frame = (room/"doom-frame.ppm").read_bytes()
    header = f"P6\n{width} {height}\n255\n".encode("ascii")
    require(frame.startswith(header) and len(frame)==len(header)+width*height*3,"PPM incompleto")
    report = dict(state="host",platform="Windows x64",upstream=commit,iwad_sha256=IWAD,
                  tics=tics,frames=frames,changes=changes,keys=keys,width=width,height=height,
                  executed_in_bmo=False,cpu_scaling_measured=False,frame_sha256=sha256(frame))
    if args.memory_wad:
        records = [ln.split()[1:] for ln in run.stdout.splitlines() if ln.startswith("BMO_DOOM_RAM_WAD ")]
        require(len(records)==1,"falta evidencia del proveedor WAD en RAM")
        reads,delivered = map(int,records[0])
        require(reads>=10 and delivered>0,"proveedor WAD no utilizado")
        report.update(wad_source="read_only_memory",wad_reads=reads,wad_bytes=delivered)
        print("IWAD en RAM:",reads,"lecturas,",delivered,"bytes.")
    target = room/"report.json"
    target.write_text(json.dumps(report,indent=2)+"\n","ascii",newline="\n")
    print("GREEN DoomGeneric host:",tics,"tics,",frames,"cuadros,",keys,"eventos.")
    print(target)


if __name__=="__main__":
    main()
