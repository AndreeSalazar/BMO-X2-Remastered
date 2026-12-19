"""Compila clientes C x86-64 ELF; Ring 0 sigue siendo NASM."""
import os
from pathlib import Path

from tools.platform.platform_contract import LLVM,require,run

LIBC = {"memcpy","memmove","memset","memcmp","strlen","strcmp","strncmp","strcasecmp","strncasecmp",
        "strchr","strrchr","strstr","strncpy","strdup","toupper","abs","atoi"}
PORTABLE = ("tools/doom/libc_memory.c","tools/doom/libc_text.c")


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
