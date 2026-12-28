# LABORATORIO

El candidato integrado QEMU y los programas que aun no tienen prueba
METAL propia se separan de OFICIAL. El taller editable canonico permanece
en las rutas kernel/, ring3/ y REDZ/ hasta migrar y verificar todos sus
consumidores; no se considera oficial por vivir en esas carpetas.

- [QEMU](QEMU/README.md): reconstruccion exacta del candidato unified.
- [Matriz de candidatos](QEMU/CANDIDATOS.md): perfiles no incorporados.
- [OFICIAL](../OFICIAL/README.md): fuentes historicas con evidencia fisica.

No copiar las fuentes a carpetas compiladas en paralelo: las coincidencias
de nombre crean ambiguedad de includes, y el escaner puede contarlas dos
veces. El archivo FUENTES-TALLER.zip permite inspeccionar la estructura
del laboratorio en una copia completa versionada, sin cambiar rutas de
compilacion. La migracion definitiva se autoriza al pasar controles de
rutas, manifests, evidencias y el ensamblado completo.

## Ensayo de migracion fisica

En una copia temporal exacta de 1197 archivos, el mapa original paso con
222 modulos. Mover solo kernel/, ring3/ y REDZ/ a LABORATORIO/QEMU rompio
el import de Grafito (VERSION no disponible). Se detectaron 3383
referencias literales a kernel, 1281 a ring3 y 234 a REDZ; incluyen
contratos, herramientas y recibos historicos que no se deben reescribir.

Tras trasladar tambien tools, Reports, Doc, SQGrafo, Sistema,
Actualizaciones y third_party como un taller completo, el control de 222
modulos volvio a pasar en la copia. Falta ensayar el nuevo root de Git,
memoria externa SUPER GRAFO, compilacion ELF, build, scripts de entrada
y todos sus enlaces. La copia se retiro; el arbol real no se movio.
[Recibo del ensayo](../Reports/Mantenimiento/maintenance-migration-trial-20261228.json).
