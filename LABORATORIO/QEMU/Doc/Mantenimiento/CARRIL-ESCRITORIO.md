# Carril de maduracion del escritorio BMO

Corte de laboratorio 2026-12-28. Conservar la identidad visual grafito,
tipografia nitida, iconos propios, puntero y movimiento acotado. El
criterio estetico del propietario no sustituye la evidencia METAL.

| Componente | Candidato comprobado | Siguiente responsabilidad |
| --- | --- | --- |
| Terminal | QEMU; ocho comandos, cuatro capturas, mismo ELF y 38 dependencias | Integrar terminal como cliente real del escritorio; conservar salida, foco, seleccion, permisos y revocacion |
| Grafito-BMO 0.1.12 | QEMU; shell, ventanas y raster, 31 capturas comprobadas en perfiles separados | Unir ventana, dock, espacios, ajustes y gestor; separar el servicio raster y medir filas utiles |
| Iconos y puntero | Atlas derivable; 4 iconos y 2 siluetas | Mantener contraste, estados y respuesta sin trabajo permanente |
| REDZ 0.5.1 | HOST; 129 pruebas, 8 crates, Clippy y control no_std | 0.5.2: canal entre contextos CPL3, visita temporal, identidad y revocacion |
| REDZ control y visita | QEMU; 3 arranques de cada perfil registrados | Integrar IPC real, no aceptar identidad declarada por el solicitante |

## Reglas verificables

1. Mantener Ring 0 y su ABI sin cambios para mejoras visuales.
2. No fingir estado, conexion, aplicacion ni permiso. El terminal expone
   el limite efectivo. Un permiso pendiente no equivale a conexion.
3. Separar tema, iconos, entrada, ventana, compositor y red.
4. Mismo ELF reconstruido dos veces, fuentes y capturas con huella y
   prueba negativa. El raster guarda huella RGB; los otros bancos
   citados guardan SHA-256 del PNG.
5. No sobrescribir resultados historicos. Las pruebas nuevas nacen en
   build/host; los recibos que se admiten se registran deliberadamente.
6. Estado verde de laboratorio significa evidencia vigente de ese perfil,
   no que el escritorio entero este integrado ni listo para instalar.
7. OFICIAL solo acepta la clausura exacta del mismo ELF probado en METAL,
   alcance, evidencia positiva y negativa y autorizacion de promocion.
   No copiar perfiles separados como si fueran un unico sistema.

## Verificar

Desde LABORATORIO/QEMU:

    python -B -m SQGrafo.component_gate
    python -B -m SQGrafo.component_gate --test-redz
    python -B -m tools.desktop.terminal_live
    python -B -m tools.desktop.icon_shape
    python -B -m tools.desktop.cursor_shape

El primer comando es de solo lectura: si cambia una huella, ese carril
pasa a REVIEW y la admision permanece falsa. Los otros generan evidencia
nueva en build o cotejan atlas. Los recibos historicos permanecen intactos.

- [Terminal migrado](../../Reports/Mantenimiento/terminal-migrated-20261228.json).
  [Recibo anterior](../../Reports/Mantenimiento/terminal-candidate-20261228.json).
  Repite la imagen y las cuatro capturas del banco anterior exactamente.
- [Suite REDZ](../../Reports/Mantenimiento/redz-suite-20261228.json).
  Ocho crates comprobados offline, 73 archivos fijados.
- [Shell](../../Reports/grafito-bmo-shell.json),
  [ventanas](../../Reports/grafito-windows.json) y
  [servicio raster](../../Reports/grafito-render-service.json).
- [Puerta METAL](../../../../OFICIAL/ARRANQUE_PRINCIPAL.md).

Primera iteracion de integracion: reutilizar las concesiones de ventana
y el protocolo de superficie sin cambiar el CORE. No declarar un
terminal general ni un transporte real hasta que el banco los demuestre.

[Reconstruccion exacta Grafito](../../Reports/Mantenimiento/grafito-rebind-20261228.json): el cambio de ruta de Terminal no modifica los tres ELF Grafito; no es una nueva prueba QEMU.

## Segundo traslado fisico: Cabina

Cabina vive en `ring3/desktop/apps/cabina/`. SUPER GRAFO reconecto 13 referencias; el catalogo de herramientas mantiene su topologia.
- [Cabina](../../Reports/Mantenimiento/cabina-migrated-20261228.json) y [pestanas](../../Reports/Mantenimiento/cabina-tabs-migrated-20261228.json): dos pruebas QEMU nuevas.
- [Terminal](../../Reports/Mantenimiento/terminal-cabina-migrated-20261228.json): mismo ELF y capturas, nueva ejecucion QEMU.
- [Grafito](../../Reports/Mantenimiento/grafito-cabina-rebind-20261228.json): tres ELF identicos por reconstruccion HOST, no nuevo arranque QEMU.
