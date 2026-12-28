# Gestion inteligente de BMO

Esta carpeta es la raiz de la administracion del proyecto. Contiene
la [jerarquia versionada](perfiles/vista-bmo.json), el verificador
[gestionar.py](gestionar.py) y sus pruebas. No contiene copias de fuentes,
capturas o binarios.

## Jerarquia logica

- **01 METAL:** [OFICIAL](../../OFICIAL/README.md), fuente historica y
  alcance fisico por sonda. Sin promocion automatica.
- **02.01 Ring 0:** [CORE, MASTER, memoria, arranque y entrada](../QEMU/kernel/README.md).
- **02.02 Ring 3:** [clientes](../QEMU/ring3/README.md), Grafito,
  Terminal, Cabina, render, audio, transporte, drivers, entrada y IPC.
- **02.03 REDZ:** [politica, control, visita y HTTP](../QEMU/REDZ/README.md).
- **02.04 HOST:** herramientas y compilador.
- **02.05 Documentacion**, **02.06 Evidencias**, **02.07 SUPER GRAFO**,
  **02.08 Sistema**, **02.09 preparacion de versiones**.

Las categorias numeradas corresponden a prefijos fisicos de mayor
especificidad. Un archivo se cuenta una sola vez. Entrar al grupo no
cambia la ruta de un archivo ni su identidad. Los documentos del
laboratorio mantienen sus enlaces y las fuentes selladas sus hashes.

## Uso

Desde la raiz de BMO:

    .\BMO.ps1 gestion
    .\BMO.ps1 gestion --json
    .\BMO.ps1 gestion --personalizar
    .\BMO.ps1 gestion --plan LABORATORIO/QEMU/kernel OFICIAL/kernel

El ultimo comando solo simula con Rust y Python, y debe denegar el
kernel comprometido. No existe una orden de aplicar ese plan en BMO.ps1.
Los movimientos reales requieren una propuesta nueva y revisada.
En SUPER GRAFO abrir la raiz de BMO y pulsar Gestion: el perfil local
queda preconfigurado. Guardarlo por segunda vez no lo reescribe.
Una personalizacion distinta existente se conserva y se reporta.

Git contabiliza incluso archivos ocultos. El indice de SUPER GRAFO
omite ocultos, ignorados y cache. Build, las exportaciones ZIP y los
respaldos no se duplican ni se reclasifican como fuentes verificadas.
Las aristas cruzadas son indicios lexicos, no prueba de rotura.

La promocion sigue la [puerta fisica](../../OFICIAL/ARRANQUE_PRINCIPAL.md)
y el [carril de maduracion](../QEMU/Doc/Mantenimiento/CARRIL-ESCRITORIO.md).
