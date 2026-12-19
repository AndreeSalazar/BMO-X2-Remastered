"""Compila clientes C x86-64 ELF; Ring 0 sigue siendo NASM."""
import os
from pathlib import Path

from tools.platform.platform_contract import LLVM,ROOT,require,run

LIBC = {"memcpy","memmove","memset","memcmp","strlen","strcmp","strncmp","strcasecmp","strncasecmp",
        "strchr","strrchr","strstr","strncpy","strdup","toupper","abs","atoi"}
PORTABLE = ("tools/doom/libc_memory.c","tools/doom/libc_text.c")


DIAG = {"fwrite","fflush","putchar","puts","vfprintf","fprintf","printf","vsnprintf","snprintf"}
DIAG_UNITS = ("tools/doom/diag_format.c","tools/doom/diag.c")
DOOM_PORT = {"DG_Init","DG_DrawFrame","DG_SleepMs","DG_GetTicksMs","DG_GetKey","DG_SetWindowTitle"}
DOOM_SERVICES = {"bmo_doom_time_ms","bmo_doom_wait_ms","bmo_doom_take_key","bmo_doom_take_mouse","bmo_doom_present"}
WAD_STDIO = {"fopen","fread","fseek","ftell","fclose","__errno_location"}


def display_client_script(folder):
    script = folder/"client.ld"
    layout = (ROOT/"ring3/desktop/qemu/display.ld").read_text("ascii")
    needle = "    . = ALIGN(4096);"
    require(layout.count(needle)==1,"layout de display distinto")
    script.write_text(layout.replace(needle,"    . = 0x403000;"),"ascii",newline="\n")
    return script


def compiler():
    clang = Path(os.environ.get("BMO_CLANG",LLVM/"clang.exe")).resolve()
    require(clang.is_file(),"falta clang.exe; ver Doc/Ring3/PRIMER-JUEGO.md")
    info = run(clang,"--version").splitlines()[0]
    require(info.lower().startswith("clang version "),"compilador C no reconocido")
    return clang


def compile_guest(folder, source, *extra):
    obj = folder/Path(source).with_suffix(".o").name
    run(compiler(),"--target=x86_64-unknown-none-elf","-std=c11","-Os",
        "-ffreestanding","-fno-builtin","-fno-stack-protector","-fno-unwind-tables",
        "-fno-asynchronous-unwind-tables","-mno-red-zone","-mno-sse","-mno-sse2","-mno-mmx",
        "-fno-pic","-Wall","-Wextra","-Werror",*extra,"-c",source,"-o",obj)
    return obj


def compile_wad(folder):
    return compile_guest(folder,"tools/doom/wad_span.c")
