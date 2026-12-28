
"""Prepara DoomGeneric como objetos ELF x86-64. No crea un proceso invitado."""
import argparse
import json
import re
import subprocess
import tarfile
import tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

from tools.doom.doom_abi import symbols
from tools.doom.doom_host import LAB, PIN
from tools.doom.native_c import DIAG, DIAG_UNITS, DOOM_PORT, DOOM_SERVICES, LIBC, PORTABLE, WAD_STDIO
from tools.doom.native_c import compile_guest, compiler
from tools.platform.platform_contract import LLVM, ROOT, require, run, sha256

MUSL = "musl-1.2.5"
MUSL_DIGEST = "a9a118bbe84d8764da0ea0d28b3ab3fae8477fc7e4085d90102b8596fc7c75e4"
ARCHIVE = ROOT/"build/host/doom-toolchain"/(MUSL+".tar.gz")
ELF = b"\x7fELF\x02\x01\x01"


PENDING_CONTRACTS = {
    "clock_and_wait": ("bmo_doom_time_ms","bmo_doom_wait_ms"),
    "input": ("bmo_doom_take_key","bmo_doom_take_mouse"),
    "video": ("bmo_doom_present",),
    "process_exit": ("bmo_doom_retire",),
    "voice_channel": ("bmo_doom_pair_publish",),
}


def classify_pending(symbols_in_elf, referenced_by):
    groups = {}
    labels = [sym for items in PENDING_CONTRACTS.values() for sym in items]
    require(len(set(labels))==len(labels),"simbolo en mas de un contrato")
    unknown = set(symbols_in_elf)-set(labels)
    require(not unknown,"importaciones sin contrato: "+", ".join(sorted(unknown)))
    for contract,items in PENDING_CONTRACTS.items():
        group = {}
        for sym in items:
            if sym in symbols_in_elf:
                require(referenced_by.get(sym),"sin objeto solicitante: "+sym)
                group[sym] = referenced_by[sym]
        if group:
            groups[contract] = group
    return groups


def headers(folder, archive):
    # Solo declaraciones de una referencia de libc, no se enlaza musl/Linux.
    require(archive.is_file() and sha256(archive.read_bytes())==MUSL_DIGEST,"cabeceras musl sin fijar")
    with tarfile.open(archive,"r:gz") as tree:
        prefixes = [(MUSL+"/include/",""),(MUSL+"/arch/generic/bits/","bits/"),
                    (MUSL+"/arch/x86_64/bits/","bits/")]
        for prefix,target in prefixes:
            for entry in tree.getmembers():
                if entry.isfile() and entry.name.startswith(prefix) and entry.name.endswith(".h"):
                    name = entry.name[len(prefix):]
                    to = folder/target/name
                    require(to.resolve().is_relative_to(folder.resolve()),"ruta de cabecera")
                    to.parent.mkdir(parents=True,exist_ok=True)
                    to.write_bytes(tree.extractfile(entry).read())
        template = []
        for name in ("/arch/x86_64/bits/alltypes.h.in","/include/alltypes.h.in"):
            template.extend(tree.extractfile(MUSL+name).read().decode("ascii").splitlines())
    # Equivalente acotado al mkalltypes.sed de esta version fijada.
    lines = []
    for ln in template:
        if ln.startswith("TYPEDEF "):
            declaration,key = ln[8:-1].rsplit(" ",1)
            definition = "typedef "+declaration+" "+key+";"
        elif ln.startswith(("STRUCT ","UNION ")):
            kind,key,body = ln.split(maxsplit=2)
            definition = f"{kind.lower()} {key} {body}"
            key = kind.lower()+"_"+key
        else:
            lines.append(ln)
            continue
        require(re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9]*",key) is not None,"alltypes")
        lines.extend((f"#if defined(__NEED_{key}) && !defined(__DEFINED_{key})",
                      definition,f"#define __DEFINED_{key}","#endif"))
    (folder/"bits/alltypes.h").write_text("\n".join(lines)+"\n","ascii",newline="\n")


def build(folder, archive,audio=0,audio_gain=100,audio_limit=False,paired=False,ac97=False,pair_flow=False):
    require(0<=audio<=5 and 0<=audio_gain<=500,"modo de audio o ganancia fuera de rango")
    upstream = LAB/"upstream"
    git = ["git","-C",str(upstream)]
    require(run(*git,"rev-parse","HEAD")==PIN and not run(*git,"status","--porcelain","-uno"),
            "DoomGeneric ascendente distinto")
    core = upstream/"doomgeneric"
    rules = (core/"Makefile").read_text("ascii")
    line, = [ln for ln in rules.splitlines() if ln.startswith("SRC_DOOM = ")]
    names = line.split()[2:]
    removed = {"doomgeneric_xlib.o","w_file_stdc.o"}
    require(removed<=set(names) and len(names)==len(set(names))
            and all(re.fullmatch(r"\w+\.o",n) for n in names),"lista de motor")
    units = [core/(Path(n).stem+".c") for n in names if n not in removed]
    # Bajo el perfil invitado los errores usan stderr; no existe shell ni
    # lanzador Zenity. Parche acotado solo en la copia de construccion.
    original = core/"i_system.c"
    native = folder/"i_system.c"
    src = original.read_text("ascii")
    memory = dict((k.lower()+"_mib",int(v))
                  for k,v in re.findall(r"^#define (DEFAULT_RAM|MIN_RAM)\s+(\d+)",src,re.M))
    require(set(memory)=={"default_ram_mib","min_ram_mib"},"zona sin presupuesto")
    guard = "#if !defined(_WIN32) && !defined(__MACOSX__) && !defined(__DJGPP__)"
    dialog = "#else\n    {\n        ZenityErrorBox(msgbuf);\n    }"
    require(src.count(guard)==1 and src.count(dialog)==1,"plataforma i_system distinta")
    src = src.replace(guard,guard+" && !defined(BMO_FREESTANDING)")
    src = src.replace(dialog,"#elif defined(BMO_FREESTANDING)\n    {\n        (void)msgbuf;\n    }\n"+dialog)
    native.write_text(src,"ascii",newline="\n")
    units[units.index(original)] = native
    for name,signature,body in (
        ("m_config.c","static int ParseIntParameter(char *strparm)",
         "int result=0; (void)bmo_doom_parse_int(strparm,&result,0); return result;"),
        ("m_misc.c","boolean M_StrToInt(const char *str, int *result)",
         "return bmo_doom_parse_int(str,result,1);"),
    ):
        original=core/name
        text=original.read_text("ascii")
        pattern=re.escape(signature)+r"\n\{[^{}]*\}"
        require(len(re.findall(pattern,text))==1,"lector numerico ascendente distinto")
        text=re.sub(pattern,"extern int bmo_doom_parse_int(const char *,int *,int);\n"+
                    signature+"\n{\n    "+body+"\n}",text)
        native=folder/name
        native.write_text(text,"ascii",newline="\n")
        units[units.index(original)]=native
    original=core/"i_input.c"
    text=original.read_text("ascii")
    marker="void I_GetEvent(void)\n{"
    tail="                */\n}\n\nvoid I_InitInput"
    require(text.count(marker)==text.count(tail)==1,"entrada Doom ascendente distinta")
    text=text.replace(marker,"extern int bmo_doom_take_mouse(int *,int *,int *);\n"+marker)
    text=text.replace(tail,"                */\n"
        "    if (bmo_doom_take_mouse(&event.data1,&event.data2,&event.data3))\n"
        "    {\n        event.type=ev_mouse;\n        D_PostEvent(&event);\n    }\n"
        "}\n\nvoid I_InitInput")
    native=folder/"i_input.c"
    native.write_text(text,"ascii",newline="\n")
    units[units.index(original)]=native
    if audio:
        original=core/"i_sound.c"
        text=original.read_text("ascii")
        module="static sound_module_t *sound_modules[]"
        selector="    #ifdef FEATURE_SOUND\n    &DG_sound_module,"
        require(text.count(module)==text.count(selector)==1,"selector de sonido distinto")
        text=text.replace(module,"extern sound_module_t bmo_sound_module;\n"+module)
        text=text.replace(selector,"    &bmo_sound_module,\n    #ifdef FEATURE_SOUND\n    &DG_sound_module,")
        native=folder/"i_sound.c"
        native.write_text(text,"ascii",newline="\n")
        units[units.index(original)]=native
        units.append(ROOT/"tools/doom/doom_audio.c")
    units.extend(ROOT/"tools/doom"/n for n in ("wad_span.c","wad_bridge.c","boot_number.c","doom_pose.c"))
    includes = folder/"headers"
    includes.mkdir()
    headers(includes,archive)
    clang = compiler()
    obj = folder/"obj"
    obj.mkdir()
    flags = ["--target=x86_64-unknown-linux-musl","-ffreestanding","-fno-builtin",
             "-fno-stack-protector","-fno-pic","-mno-red-zone","-fno-unwind-tables",
             "-fno-asynchronous-unwind-tables","-ffunction-sections","-fdata-sections",
             "-DNORMALUNIX","-D_DEFAULT_SOURCE","-DBMO_FREESTANDING","-std=gnu11","-O2",
             "-isystem",str(includes),"-I",str(core),"-Werror=implicit-function-declaration"]

    if paired:
        flags.append("-DBMO_PAIRED_DOOM")
    if pair_flow:
        flags.append("-DBMO_PAIRED_DOOM_FLOW")
    if ac97:
        flags.append("-DBMO_DOOM_AC97")
    if audio:
        flags.extend((f'-DBMO_AUDIO_GAIN={audio_gain}',f'-DBMO_AUDIO_FRAMES={audio*48}',
                      f'-DBMO_AUDIO_LIMIT={int(audio_limit)}'))

    def compile_one(src):
        file = obj/src.with_suffix(".o").name
        r = subprocess.run([clang,*flags,"-c",src,"-o",file],cwd=ROOT,capture_output=True,timeout=30)
        (obj/(src.stem+".log")).write_bytes(r.stdout+r.stderr)
        require(r.returncode==0,src.name+"\n"+(r.stdout+r.stderr)[-1700:].decode("utf-8","replace"))
        b = file.read_bytes()
        require(b.startswith(ELF) and b[16:20]==b"\x01\0\x3e\0","objeto ELF64 relocatable")
        return file

    with ThreadPoolExecutor(max_workers=4) as pool:
        objects = list(pool.map(compile_one,units))
    runtime = ("tools/doom/heap.c","tools/doom/heap_runtime.c","tools/doom/wad_stdio.c")+PORTABLE+DIAG_UNITS+("tools/doom/doom_port.c","tools/doom/boot_storage.c")
    if audio:
        runtime+=("ring3/audio/pcm.c",)
    pcm_flags=("-DBMO_AUDIO_RUST_MIX",f"-DBMO_AUDIO_FRAMES={audio*48}") if audio else ()
    objects.extend(compile_guest(obj,src,*(pcm_flags if src=="ring3/audio/pcm.c" else ()))
                   for src in runtime)
    rust_sources=[]
    if audio:
        clock_obj=obj/"audio_ring3.o"
        run("cargo","rustc","--offline","--locked","--release","--lib",
            "--manifest-path",ROOT/"ring3/Cargo.toml","--target-dir",ROOT/"build/cache/cargo-doom-audio-guest",
            "--config","build.incremental=false",
            "-p","bmo-ring3-audio","--features","doom-ffi","--target","x86_64-unknown-none",
            "--","-Dwarnings","-Cpanic=abort","-Copt-level=2","-Cno-redzone=yes",
            "-Crelocation-model=static",f"--emit=obj={clock_obj.resolve()}")
        require(clock_obj.read_bytes().startswith(ELF+b"\0"*9+b"\x01\0\x3e\0"),
                "crates audio: objeto ELF64 relocatable requerido")
        objects.append(clock_obj)
        rust_sources.append("ring3/audio/src/lib.rs")
    out = folder/"doomcore.o"
    run(LLVM/"ld.lld.exe","-m","elf_x86_64","-r",*objects,"-o",out)
    imports = symbols([out])
    pair_services={"bmo_doom_pair_publish"} if paired else set()
    require(DOOM_SERVICES|{"bmo_doom_retire"}|pair_services=={s for s in imports if s.startswith("bmo_doom_")}
            and not DOOM_PORT & imports.keys() and "doomgeneric_Create" not in imports and
            "bmo_wad_read" not in imports,"ABI incompleta o lector faltante")
    require(not ({"malloc","calloc","realloc","free"}|LIBC|WAD_STDIO|DIAG|{"stdout","stderr","atof","fabs","sscanf","mkdir","remove","rename","exit"}) & imports.keys(),"rutinas C no resueltas")
    defined = run(LLVM/"llvm-nm.exe","--defined-only",out)
    exports = {"bmo_lend_iwad","bmo_wad_read","bmo_runtime_heap_bind","bmo_stdio_bind",
               "doomgeneric_Create","doomgeneric_Tick"} | DOOM_PORT
    if audio:
        exports|={"bmo_mix_render","bmo_mix_order","bmo_mix_submit","bmo_mix_gain","bmo_mix_stop"}
        require(not any(ln.endswith(" T bmo_audio_mix") for ln in defined.splitlines()),
                "el mezclador C de referencia no debe entrar en el invitado")
    for name in sorted(exports):
        require(any(ln.endswith(" T "+name) for ln in defined.splitlines()),"simbolo "+name)
    require(all(any(ln.endswith(" "+name) for ln in defined.splitlines()) for name in ("stdout","stderr")),
            "canales locales de diagnostico no enlazados")
    require(not any(s.startswith("__imp_") or s in ("syscall","ioctl","system","popen") for s in imports),
            "importacion directa al SO anfitrion")
    groups = classify_pending(imports,symbols(objects))
    raw_sections = dict.fromkeys(("text","rodata","data","bss"),0)
    for ln in run(LLVM/"llvm-size.exe","-A",out).splitlines():
        parts=ln.split()
        if len(parts)==3 and parts[0].startswith(".") and parts[1].isdigit():
            name=parts[0].split(".")[1]
            if name in raw_sections:
                raw_sections[name]+=int(parts[1])
    require(all(raw_sections.values()),"secciones sin clasificar")
    data = dict(state="host",linked_relocatable=True,motor_in_guest=False,
                compiler=run(clang,"--version").splitlines()[0],upstream=PIN,
                format="ELF64 x86-64 (SysV)",linux_libc_linked=False,
                header_sha256=MUSL_DIGEST,units=[p.name for p in units]+[Path(p).name for p in runtime+tuple(rust_sources)],
                unresolved=sorted(imports),pending_contracts=groups,
                raw_section_bytes=raw_sections,zone=memory,
                engine_sha256=sha256(out.read_bytes()))
    (folder/"abi.json").write_text(json.dumps(data,indent=2)+"\n","ascii",newline="\n")
    print("GREEN DoomGeneric ELF:",len(objects),"unidades;",len(imports),"simbolos pendientes.")
    print("Objeto relocatable, no ejecutable ni partida en el invitado.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--headers",type=Path,default=ARCHIVE,help="musl-1.2.5.tar.gz verificado")
    args = parser.parse_args()
    folder = Path(tempfile.mkdtemp(prefix="doom-elf-",dir=ROOT/"build/host"))
    print(folder,flush=True)
    build(folder,args.headers)


if __name__=="__main__":
    main()
