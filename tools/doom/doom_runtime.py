"""Prueba local de conversion, errores de escritura y entrega de exit."""
import tempfile
from pathlib import Path

from tools.doom.native_c import compiler
from tools.platform.platform_contract import ROOT, run


def main():
    # Compilar el mismo C sin reemplazar los nombres del CRT de Windows.
    out = Path(tempfile.mkdtemp(prefix="doom-runtime-",dir=ROOT/"build/host"))
    print(out,flush=True)
    clang=compiler()
    run(clang,"-fno-builtin","-Werror","-Wall","-Wextra","-O2",
        "-Datof=bmo_test_atof","-Dfabs=bmo_test_fabs","-Dmkdir=bmo_test_mkdir",
        "-Dremove=bmo_test_remove","-Drename=bmo_test_rename","-Dexit=bmo_test_exit",
        ROOT/"tools/doom/runtime_probe.c",ROOT/"tools/doom/boot_number.c",
        ROOT/"tools/doom/boot_storage.c","-o",out/"runtime.exe")
    run(out/"runtime.exe")
    print("GREEN host: conversiones, tres EROFS y entrega exacta del estado de exit.")


if __name__=="__main__":
    main()
