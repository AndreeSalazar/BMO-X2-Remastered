# SQGrafo para BMO-X2_R

Desde la raiz del repositorio, ejecutar `python -B SQGrafo/sync.py`.
Lee la memoria, actualiza el analisis y muestra las marcas y eventos recientes.
Para sustituir el paso activo, usar por ejemplo

```powershell
python -B SQGrafo/sync.py --next "Revisar las identidades APIC del candidato" --path Doc/Arquitectura/CIERRE-V1.md
```

SUPER GRAFO exige memoria fuera de la carpeta analizada. El programa usa
el ejecutable release o portable de la carpeta hermana SUPER GRAFO.
Guarda en la carpeta hermana SQGrafo/BMO-X2_R la base SQLite (memoria),
el indice reutilizable (cache) y estado.json con la revision, el estado de
Git, las alertas y el cierre registrado. Las consultas directas sin estas
variables de entorno usan otra memoria. No guardar secretos ni codigo en marcas.

En esta copia, .git/hooks/post-commit ejecuta la sincronizacion con --quiet.
Se puede probar con `git hook run post-commit`. Es local a este repositorio.
No hay proceso residente. Los cambios sin commit se recogen al sincronizar.
Si falta el programa o el indice esta incompleto, se conserva el ultimo
estado.json. Comprobar la fecha y el commit antes de usarlo. El historial
lo mantiene SUPER GRAFO. Una marca pendiente no acredita una prueba.

## Plan de versiones

`python -B SQGrafo/plan.py` muestra los bloqueos por corte y comprueba
enlaces relativos en linea de los Markdown del arbol de trabajo. Omite
URL, anclas y referencias fuera del repositorio. Un enlace roto local
produce un codigo de salida distinto de cero. Cada sincronizacion guarda
el plan del cierre registrado en estado.json. No promueve versiones.

El comando tambien muestra los margenes critico y auxiliar de unified,
parked, usb12, usb13, usb15 y usb16. [El control de coste](budget.py) cruza los informes
Q35 con el manifiesto, las cuotas y los intervalos de los modulos.
Una discrepancia detiene el plan. Para reconstruir los ELF y revisar una
posible ampliacion, seguir el [presupuesto de la 0.2](../Doc/Arquitectura/PRESUPUESTO-02.md).

[Decisiones y criterios de maduracion](../Doc/Arquitectura/MADURACION.md)

## Verificacion

- `python -B -m SQGrafo.progress --history` coteja los [avances por etapa](../Doc/Arquitectura/AVANCES.md)
  con las revisiones locales de Git. La sincronizacion solo coteja la copia
  de trabajo y guarda las referencias vigentes o el error en el plan.
- `python -B -m unittest discover -s SQGrafo` prueba el guardado en un directorio temporal.
- `python -B -m SQGrafo.check_link` prueba el ultimo byte permitido y el primero rechazado en cada carga RX de usb13.
- `python -B -m tools closure --self-test` revisa alcance y negativos de inventario.
- `python -B -m tools closure` reconstruye el candidato y compara la evidencia.
- `python -B -m tools apps_bench --primary` prueba el escritorio Q35.

El coste de la sincronizacion es de tres consultas locales mas una si se
actualiza la marca. No cambia bytes de Ring 0, permisos ni estados de metal.
La ruta de cierre se mantiene en [CIERRE-V1](../Doc/Arquitectura/CIERRE-V1.md).
