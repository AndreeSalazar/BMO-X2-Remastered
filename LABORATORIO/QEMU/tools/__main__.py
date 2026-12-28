"""Punto de entrada desde la raiz. python -B -m tools [nombre] [opciones]."""
import runpy
import sys

from tools.dependencies import commands, main as dependencies


def main():
    catalog = commands()
    if len(sys.argv)==1 or sys.argv[1] in ("--help","-h"):
        for name,module in sorted(catalog.items(),key=lambda pair:pair[1]):
            print(f"{name:24} {module}")
        return
    name = sys.argv.pop(1)
    if name not in catalog:
        raise SystemExit("Herramienta desconocida. Ejecutar python -B -m tools")
    if name=="dependencies":
        return dependencies()
    runpy.run_module(catalog[name],run_name="__main__",alter_sys=True)


if __name__=="__main__":
    main()
