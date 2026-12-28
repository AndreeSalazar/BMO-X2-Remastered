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
- **02.02.03.01 REDZ (Ring 3):** [politica, control, visita y HTTP](../QEMU/REDZ/README.md).
- **02.04 HOST:** herramientas y compilador.
- **02.05 Documentacion**, **02.06 Evidencias**, **02.07 SUPER GRAFO**,
  **02.08 Sistema**, **02.09 preparacion de versiones**.

Las categorias numeradas corresponden a prefijos fisicos de mayor
especificidad. Un archivo se cuenta una sola vez. Entrar al grupo no
cambia la ruta de un archivo ni su identidad. Los documentos del
laboratorio mantienen sus enlaces y las fuentes selladas sus hashes.

## Vista real de Explorer (Windows)

    .\BMO.ps1 gestion --explorer

Abre el acceso `BMO - EXPLORER` que queda en la raiz de BMO. El
arbol local se genera en EXPLORER, desde el mismo perfil de SUPER GRAFO.

    EXPLORER/
      00 Gestion - Jerarquia/
      01 METAL - Evidencia fisica/
      02 Laboratorio - Direccion/
        00 Taller - Candidatos/
        01 Ring 0 - CORE/
          01 MASTER - CPU/
          02 Memoria/
          03 Arranque/
          04 Entrada y USB/
        02 Ring 3 - Clientes/
          01 Escritorio/
            01 Grafito - Iconos/
            02 Terminal/
            03 Cabina/
            04 Render/
          02 Audio/
          03 Red - Transporte/
            01 REDZ - Politica/
        04 HOST - Pruebas/
        05 Documentacion/
        06 Evidencia QEMU e historica/
        07 SUPER GRAFO - Auditoria/
        08 Entradas de sistema/
        09 Preparacion de versiones/

Cada carpeta contiene accesos directos Windows (.lnk) a los destinos
originales. No son junctions ni symlinks, ni copias del codigo.
El arbol y el acceso raiz son generados localmente e ignorados por Git:
al clonar BMO se ejecuta el comando de nuevo. Build y ZIP se enlazan
solo si existen. No se ejecuta el destino cuando se genera el acceso.

El comando normal consulta SUPER GRAFO antes de tocar los accesos, valida
los grupos y deja un estado-grafo.json local con revision, SHA del perfil,
contabilidad y numero de accesos. Un mapa parcial detiene la sincronizacion.
El hook post-commit local primero sincroniza el grafo del taller y luego
actualiza esta vista en Windows. No hay proceso residente. En una copia
nueva se puede instalar el hook revisando `post-commit.sh`; no instalarlo
sobre otro hook sin conservar sus acciones. La personalizacion local se
actualiza solo cuando coincide con la ultima version gestionada; si el
usuario la cambio manualmente se conserva.

La simulacion `explorer.ps1 -PlanOnly` no escribe. Generar dos veces
el mismo perfil conserva las fechas y no reescribe accesos existentes.
Si existe un acceso diferente o un enlace de sistema, se detiene sin
reemplazarlo. Si cambia el perfil, una advertencia conserva el inventario
anterior para revisar accesos obsoletos; no borra archivos del usuario.

Prueba del 28 de diciembre: 30 grupos y 39 accesos reales verificados.
Segunda ejecucion: 0 nuevos, 39 intactos. Fixture aislado: 36 accesos,
simulacion sin escrituras y colision denegada sin sobrescribir.

## Jerarquia fisica aplicada (no accesos)

Dentro de QEMU los documentos de candidatos y las aplicaciones del
escritorio comienzan a separarse en carpetas reales:

    LABORATORIO/QEMU/
      CANDIDATOS/                 cinco documentos, sin duplicados
      ring3/desktop/
        apps/
          terminal/              README y lector Rust reales
        grafito/                 compositor
        cabina/                  telemetria

La nueva ruta de Terminal se verifico en QEMU: mismo ELF, mismos
cuatro PNG y recibos que el corte anterior. Grafito conserva sus tres
ELF exactos mediante reconstruccion HOST; las capturas QEMU historicas
permanecen intactas. Los documentos de OFICIAL solo cambian enlaces a
candidatos, no su candado ni fuentes historicas.

El gestor reconecta un acceso generado unicamente cuando su destino
anterior coincide exactamente con el inventario. Un acceso manual o
modificado se conserva y bloquea la sustitucion.

## Ensayo de migracion y reconexion

    .\BMO.ps1 gestion --ensayar ORIGEN=DESTINO

SUPER GRAFO (commit ad0cc54) copia los archivos versionados a un
laboratorio temporal, reconecta las rutas unicas que comprende, coteja
el mapa Rust antes y despues y ejecuta el verificador de dependencias
de BMO en la copia. Admite varias parejas ORIGEN=DESTINO coordinadas.
No modifica el arbol real ni el medio de arranque.

Terminal fue el primer ensayo: 1216 archivos, dos reubicados, cuatro
referencias reconectadas, 1262 relaciones y cero ciclos dentro del taller.
El verificador de 222 herramientas quedo verde. Se conservaron dos
informes historicos sellados: la candidata debe recibir evidencia
nueva antes de que se considere una migracion fisica. El informe
distingue referencias pendientes, conflictos y pruebas fallidas.
La tabla anterior de Explorer sigue intacta.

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

## Carriles estrictos del kernel

`.\BMO.ps1 gestion --carriles` verifica las 158 fichas por ruta, motivo y huella.

[Reglas heredadas OSOO](../QEMU/Doc/Arquitectura/OSOO-REGLAS-HEREDADAS.md) y [catalogo](../QEMU/SQGrafo/carriles-ring0.json). La opcion `--freeze` se deniega hasta una futura admision real.
