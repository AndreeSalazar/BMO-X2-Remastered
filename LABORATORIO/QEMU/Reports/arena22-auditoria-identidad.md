# Arena 22 — auditoría de identidad y alcance

Fecha: 2026-12-28. Base Git: 6ebcd2b. Alcance: cotejo de evidencia existente, sin ejecutar QEMU, sin instalar y sin acceso a unidades físicas.

## Identidad reproducible del candidato QEMU

- Captura original: `arena22-runtime.json`, SHA-256 `d0c0d4b8dae539df826db36934a7c48f1bbfcb05e7498b925ec1b2790c5e2989`.
- ELF experimental: `9f77e1f6811a1794acae4b0b5bb6290a3f51e5543b5fb306d1ae515fa4a6dce5`; tamaño 58 384 bytes.
- El candidato, la repetición y los ocho ELF de casos del banco tienen esa huella. Los otros ELF auxiliares no se suman como evidencia del candidato.
- Presupuesto RX registrado: 8 093/8 192 bytes; arena externa: 2 MiB. Estas cifras describen exclusivamente el perfil experimental Q35.
- `arena22-super-grafo.json`: 11 fuentes cotejadas. Diez coinciden byte a byte; una coincide después de normalizar finales de línea a LF. Este último cotejo no implica igualdad de bytes crudos en el disco Windows. El grafo léxico tampoco demuestra por sí mismo los bytes emitidos por el compilador.

## Puerta de salida a 1.0

La evidencia QEMU apoya la integración virtual, no acredita el perfil físico. El registro `closure.json` y los seis criterios de `Doc/Arquitectura/CIERRE-V1.md` siguen siendo la referencia de cierre. Las sondas físicas de CPU y de reserva aislada no suplen la prueba integrada. Se requiere evidencia de la misma imagen física para CPU, alcance PCI, reserva y aislamiento de memoria, retirada de DMA, IRQ y casos integrados. No se ha dado autorización a hardware, ni se modifica la marca oficial de cierre.

## Integridad del repositorio

La carpeta OFICIAL no presenta diferencias de trabajo respecto a HEAD. El entorno de lectura inicialmente mostró borrados aparentes de informes históricos por falta de acceso. Una segunda consulta con permisos de lectura adecuados confirmó que no existen esos borrados. Quedan una modificación de SQGrafo y fuentes/informes experimentales aún no registrados; no se mezclan con esta auditoría. El presente documento registra solo los cotejos de identidad realizados en lectura.
## Dependencias observadas durante la compilación

Se conservaron dos archivos `asm.d` generados por NASM durante el banco. Presentan 27 entradas; el texto de dependencias coincide íntegramente tras sustituir únicamente los nombres de los directorios temporales de overlay (`candidate` y `repeat`). Incluye dependencias generadas y clientes binarios, además de las fuentes compartidas. Huellas crudas: candidato `af21a5bcde411a3ce34abdef7beb369a81e8811a8fccf7f229dd8c671f172ab3`; repetición `dbdc01e7fe8e85d3a66b819d94f2d4f37dfa1e3da7b1a060ff1f62d91fa23971`. No se observó un archivo de dependencias separado del enlazador; no atribuir a NASM cobertura del enlazado o del generador. Este cotejo complementa al grafo léxico y no modifica ni amplía el perfil.