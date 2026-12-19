"""Mide dependencias de un DoomGeneric compilable antes de portar el ABI."""
import json
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from tools.doom.doom_host import LAB, PIN, find_msbuild
from tools.platform.platform_contract import LLVM, ROOT, require, sha256

MS = "{http://schemas.microsoft.com/developer/msbuild/2003}"
PORT = {"DG_Init","DG_DrawFrame","DG_SleepMs","DG_GetTicksMs","DG_GetKey","DG_SetWindowTitle"}


def core_objects(work, upstream):
    source = upstream/"doomgeneric"
    project = (source/"doomgeneric.vcxproj").read_text("utf-8-sig")
    tree = ET.fromstring(project)
    units = [x.get("Include") for x in tree.iter(MS+"ClCompile") if "Include" in x.attrib]
    require(len(units)==len(set(units)) and all(Path(n).name==n for n in units),"entradas C duplicadas")
    # El objeto Win32 y el lector stdio no pertenecen al runtime de BMO.
    removed = ("doomgeneric_win.c","w_file_stdc.c")
    added = ("bmo_wad_bridge.c","bmo_wad_span.c")
    for n in (*removed,"doomgeneric.c"):
        require(n in units,"unidad faltante "+n)
    for n in ("wad_span.h","wad_bridge.h","wad_span.c","wad_bridge.c"):
        shutil.copyfile(ROOT/"tools/doom"/n,source/("bmo_"+n if n.endswith(".c") else n))
    project = project.replace('<ClCompile Include="doomgeneric_win.c" />',"")
    project = project.replace('<ClCompile Include="w_file_stdc.c" />',
                              "\n    ".join(f'<ClCompile Include="{n}" />' for n in added))
    project = project.replace("<WholeProgramOptimization>true</WholeProgramOptimization>",
                              "<WholeProgramOptimization>false</WholeProgramOptimization>")
    path = source/"bmo_abi_audit.vcxproj"
    path.write_text(project,"utf-8",newline="\n")
    folder = work/"obj"
    cmd = [find_msbuild(),str(path),"/t:ClCompile","/nologo","/verbosity:minimal",
           "/p:Configuration=Release","/p:Platform=x64","/p:PlatformToolset=v143",
           f"/p:IntDir={folder.as_posix()}/",f"/p:OutDir={(work/'out').as_posix()}/"]
    result = subprocess.run(cmd,cwd=work,capture_output=True,text=True,errors="replace",timeout=240)
    (work/"compile.log").write_text(result.stdout+result.stderr,"utf-8")
    require(result.returncode==0,result.stdout[-3000:]+result.stderr[-1200:])
    objects = sorted(folder.glob("*.obj"))
    require({p.stem for p in objects}=={Path(n).stem for n in (*units,*added) if n not in removed},
            "unidades C incompletas")
    return objects


def symbols(objects):
    # COFF x64 solo para inventario: no se carga este objeto en el invitado.
    cmd = [LLVM/"llvm-nm.exe","--format=posix","--extern-only","--no-demangle"]
    seen = {}
    needed = {}
    for obj in objects:
        results = subprocess.check_output([*cmd,obj],text=True,timeout=20)
        for line in results.splitlines():
            symbol,kind,*_ = line.split()
            (needed if kind=="U" else seen).setdefault(symbol,[]).append(obj.stem)
    return {sym:sorted(set(users)) for sym,users in sorted(needed.items()) if sym not in seen}


def main():
    upstream = LAB/"upstream"
    git = ["git","-C",str(upstream)]
    require(subprocess.check_output(git+["rev-parse","HEAD"],text=True,timeout=15).strip()==PIN
            and not subprocess.check_output(git+["status","--porcelain","-uno"],timeout=15),
            "copia ascendente distinta")
    work = Path(tempfile.mkdtemp(prefix="doom-abi-",dir=ROOT/"build/host"))
    print(work,flush=True)
    objects = core_objects(work,upstream)
    imports = symbols(objects)
    require(PORT<=imports.keys() and not any("bmo_host" in p.stem for p in objects),
            "no se aislo el adaptador de plataforma")
    contents = dict(state="host",format="x86-64 COFF",linked=False,executed_in_bmo=False,
                    upstream=PIN,units=len(objects),platform_callbacks=sorted(PORT),
                    unresolved=imports,objects={p.name:sha256(p.read_bytes()) for p in objects})
    (work/"abi.json").write_text(json.dumps(contents,indent=2)+"\n","ascii",newline="\n")
    print("GREEN DoomGeneric ABI: ",len(objects),"unidades COFF;",len(imports),"simbolos externos.")
    print("Sin enlace ni ejecucion invitada.")


if __name__=="__main__":
    main()
