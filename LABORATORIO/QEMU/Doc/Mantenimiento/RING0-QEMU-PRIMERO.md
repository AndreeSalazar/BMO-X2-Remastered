# Campaña Ring 0: QEMU primero, METAL por candidato

**Decisión del autor, 28 de diciembre de 2026.** Partir de la primera edición
de la [Ley de Ingeniería Maestra](../../../../LEY-DE-INGENIERIA-MAESTRA.md)
(commit c78d67c). Terminar primero las verificaciones virtuales de las ocho
responsabilidades y después probar cada candidato físico sin mezclar sus
recibos. La edición congelada del libro no se modifica. El candado del CORE
integrado, el manifiesto y sus seis bloqueos METAL tampoco se alteran.

Esta campaña no reemplaza el [criterio de cierre](../Arquitectura/CIERRE-V1.md).
El banco de QEMU solo demuestra el perfil que ejecuta. En particular, Q35
tiene un dispositivo directo y una rama simulada; no reproduce automáticamente
la topología Ryzen, y el modelo de reserva de 2 MiB no programa AMD-Vi.

| Carril | Bancos QEMU | Prueba exigida en el entorno virtual | Pendiente en METAL |
| --- | --- | --- | --- |
| SONDA20 | active20 | Repetir observación Rust CPL3, arranques idénticos y siete rechazos | Recibo físico de la sonda exacta |
| CPU12 | usb16, cpu02, smt02 | 12 identificadores, retirada, pérdida de cada identidad, acuse anterior y parejas SMT | Admisión y retirada de traducciones de los doce hilos reales |
| PCI | group02, usb16 | Inventario y rechazo de cada cambio del grupo; no conceder rama sin dueño | Dominio exclusivo/acreditado del grupo físico |
| RID/DTE | arena19, usb13 | 65.536 entradas denegadas y rechazo de módulo erróneo; Q35 publica solo tabla autorizada | Integrar reserva, programación y cobertura real de IVRS |
| DMA | usb13 | Transferencia al buffer permitido, rechazos fuera del dominio y controles de escritura | Transferencia y denegación del dispositivo físico |
| Retirada | core_retire, usb16 | Acuses, revocación, invalidación, cierre, reapertura y rechazo de recibos anteriores | Drenaje/invalidación real, propiedad y silencio tras baja |
| IRQ/WAIT | route02, gsi18, unified_bench | Distinguir rutas, acuse y espera del perfil virtual; GSI18 no entrega | Fuente, entrega, acuse, máscara, silencio y retorno a WAIT físicos |
| Integración | unified_bench, usb16, cold02 | Repetir casos de arranque, entrada y retirada; dos VM frías del mismo ELF usb16 y rechazo de acuse previo | Mismo ELF integrado, dispositivos y reinicios en Ryzen |

Una fila verde virtual significa **bancos de ese carril verificados dentro de
sus alcances separados**. No significa que el ELF unified admita doce CPU
activas, que la arena completa esté programada ni que la rama USB B esté
aislada. El banco cold02 no demuestra que una generación de handle se distinga entre reinicios físicos; sí comprueba el estado inicial limpio y el rechazo de un acuse previo en una VM nueva. Si falta integrar un mecanismo virtual, registrar una nueva variante
experimental y sus pruebas, sin sobrescribir el candado del candidato anterior.

## Comandos

Desde la raíz del repositorio:

- `.\BMO.ps1 gestion --qemu-ring0 --plan`: listar carriles y bancos pendientes.
- `.\BMO.ps1 gestion --qemu-ring0 --self-test`: comprobar los controles HOST
  del coordinador, incluyendo promoción prohibida y recibos incompletos.
- `.\BMO.ps1 gestion --qemu-ring0 --run`: ejecutar todos los bancos en QEMU,
  secuencialmente, sin abrir pantallas ni instalar; conserva informes históricos
  sin activar el modo --record de los bancos originales.
- `.\BMO.ps1 gestion --qemu-ring0 --run active20 usb16`: ejecutar un subconjunto.
- `.\BMO.ps1 gestion --qemu-ring0 --review RUTA_CAMPAÑA`: validar huellas y
  dependencias vigentes de los recibos guardados; no equivale a otro arranque.
- `.\BMO.ps1 gestion --qemu-ring0 --campaign RUTA_CAMPAÑA --run cpu02 smt02`:
  completar una campaña sin repetir recibos existentes.

El coordinador usa una carpeta nueva en Reports/Mantenimiento. Cada banco
ejecutado por el coordinador guarda la salida íntegra del proceso, informe de
casos, SHA-256 de texto normalizado a LF (los ELF conservan hashes de bytes), perfil y referencia histórica. Los recibos adoptados desde una
corrida previa se distinguen explícitamente de un proceso lanzado por el
coordinador. El índice mantiene pendientes los carriles incompletos y los seis
bloqueos METAL; no acepta permisos físicos, una identidad diferente ni una
referencia sellada alterada. Un fallo local queda registrado y se continúa con
los bancos independientes.

## Orden después de QEMU

1. Revisar todos los recibos y las diferencias de perfil; no declarar un
   resultado de integración a partir de pruebas que usan ELF diferentes.
2. Preparar una lista de candidatos físicos exactos, hashes y condiciones
   de rechazo y recuperación, sin instalarlos.
3. Con autorización posterior del autor, probar cada candidato en METAL y
   registrar foto/recibo, identidad y propiedad concreta. Por último, probar
   la misma imagen integrada. Un fracaso físico vuelve al banco causal.
4. Hasta que el verificador de cierre pueda acreditar esos seis requisitos,
   la versión integrada continúa siendo 0.1, no un Ring 0 congelado.

No cambiar ni borrar imágenes previamente admitidas. No probar discos, PCI
o dispositivos físicos durante este ciclo.


## Resultado de la campaña del 28 de diciembre de 2026

[Recibo maestro reproducible](../../Reports/Mantenimiento/ring0-qemu-nsjbo65c/campaign.json).
Los doce bancos registrados cubren **198 casos, cinco rechazos adicionales y
dos capturas de unified** (203 casos en los bancos admitidos, sin contar
reintentos fallidos ni capturas como casos). Los ocho carriles tienen bancos
QEMU aprobados en sus perfiles respectivos. Esto todavía **no** congela Ring 0.

El primer intento de unified encontró una contradicción del verificador HOST
en no-IVRS: se retiraba el AMD-Vi y aun así se exigía una traza de ese aparato.
El invitado respondió KA! y la traza estaba vacía. La corrección preservó el
criterio estricto de reinicio AMD-Vi para los demás casos; en no-IVRS exige
inventario QMP independiente (IOMMU ausente, USB presente), denegación KA!
y traza vacía. [Recibo](../../Reports/Mantenimiento/no-ivrs-control-20261228.json).
16 pruebas HOST y la nueva ejecución de los 73 casos de unified pasaron, con
dos capturas y el mismo ELF sellado.

El banco nuevo cold02 produjo KZ, KZ y, en su primera corrida, KC! antes de
ejercer el control negativo. El [fallo de reloj](../../Reports/Mantenimiento/cold02-failed-clock-20261228.json)
registra cero escrituras de dominio AMD-Vi y conserva su log. No se deduce qué
predicado exacto de calibración falló ni se rebajan las condiciones del reloj.
La segunda corrida completa produjo KZ, KZ y K!: mismo ELF usb16, 12 vCPU,
dos arranques fríos y rechazo de acuse previo, cero permisos finales.
[Recibo](../../Reports/Mantenimiento/ring0-qemu-nsjbo65c/cold02.json).
No prueba un epoch persistente de handles entre reinicios ni estabilidad física
o ausencia de fallos intermitentes.

**Siguiente fase**, solo tras autorización del autor para hacer pruebas físicas:
SONDA20 primero; CPU/SMT; inventario/aislamiento PCI; RID/DTE; DMA; drenaje y
retirada; IRQ/WAIT; cierre del mismo ELF integrado. Conservar los seis
bloqueos METAL hasta sus propios recibos. No sumar resultados de ELF distintos
para declarar un único candidato integrado. Todos los bytes del kernel y
la primera edición de la Ley permanecieron intactos durante esta campaña.
