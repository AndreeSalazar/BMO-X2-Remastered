"""Herramientas de los bancos de servicios."""
from tools.platform.platform_contract import LLVM, run


def versions():
    return dict(nasm=run("nasm","-v"),rust=run("rustc","-V"),
                qemu=run(LLVM.parent.parent/"qemu/qemu-system-x86_64.exe","--version").splitlines()[0])
