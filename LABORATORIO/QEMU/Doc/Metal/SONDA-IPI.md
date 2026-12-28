# SONDA 03 / MASTER + IPI

La [foto de la SONDA 02](../../Reports/metal-dd39524.png) acredita la
respuesta del APIC 02 y diez llegadas a la ruta de reposo. La tercera
sonda comprueba la identidad local de los doce hilos y ocho ciclos de
espera y despertar por cada uno de los once secundarios.

## Arranque en la placa

Seleccionar **BMO-X2_R**. El [menu](../../kernel/boot/ryzen_ipi.conf)
muestra MASTER + IPI 03. Fotografiar todo el panel final y reiniciar
con el boton fisico. Si se detiene antes, fotografiar la ultima fase
y reiniciar pronto. Un rechazo anterior a la publicacion puede dejar
AP en espera activa dentro del cargador. No hay entrada por teclado,
registro en disco ni reinicio automatico.

La [foto original](../../Reports/metal-ff64e32.png) y el
[registro de metal](../../Reports/metal-ff64e32.json) documentan un
arranque del perfil de `ff64e32`. Tras el arranque se cotejaron los
tres archivos de la ESP con el informe de la sonda. La foto identifica
la ejecucion observada. El cotejo posterior no es arranque medido.

| Fila en hexadecimal | Observado en el Ryzen | Significado |
|---|---|---|
| FASE HOJA | 00000009 8000001E | Cierre correcto por la ruta AMD |
| MP LISTOS | 00000FFF 00000FFF | El directorio y las confirmaciones cubren los doce ID |
| RONDAS IPI | 00000008 00000058 | Ocho rondas completas y 88 acuses en decimal |
| FIN ERROR | 00000FFE 00000000 | Terminaron los ID 1 a 11. Ningun error |
| Pie | FIN / 12 HILOS + 88 IPI OK | El BSP acepto todas las condiciones de salida |

La [captura virtual](../../Reports/ryzen-ipi.png) usa la hoja 0B y un IOAPIC.
El control replay reproduce los campos AMD solo en una copia virtual.
La placa debe devolver la hoja extendida real. Un bit de LISTOS indica
que el ejecutor alcanzo su punto de espera. FIN se publica inmediatamente
antes del HLT terminal. La foto por si sola no mide el tiempo dormido.

## Si se detiene

Las [fases 02 a 07](SONDA-BSP.md) cubren inventario y CPU de arranque.
En 08 conservar las tres filas finales. ERROR es hexadecimal. La letra
n en la tabla identifica el destino de la consulta, 1 a B, o el BSP 0.
En un rechazo del recuento global puede aparecer C.

| ERROR | Punto de parada |
|---|---|
| 00 | Entrega MP incompleta, solapada, duplicada u ocupada antes de construir el mapa |
| 20 | Ventana xAPIC, direccion del ELF o raiz de entrega fuera del perfil |
| 30 | Publicacion de entradas o controles previos del BSP |
| 4n | Identidad, topologia, base APIC, PAT o control local incompatible |
| 5n | Estado LAPIC rechazado, excepcion o comprobacion de la interrupcion fallida |
| 6n | Se agoto el limite con ICR ocupado |
| 7n | Se agoto el limite del MASTER sin cambio de acuse |
| 8n | Generacion, ID, cuenta o mascara incorrecta |
| 9n | El AP informo el vencimiento de su temporizador local |

Los codigos son el primer fallo que observo el MASTER. Si el reloj y
la espera del BSP vencen muy cerca, el codigo depende del orden en que
el BSP observa las escrituras. No se inicia otra ronda tras el fallo.

## Propiedad y orden

1. La entrada comprueba el framebuffer, la MADT, la firma y la hoja del
   BSP. El [directorio](../../kernel/cpu/amd/ryzen_5_5600x/diagnostics/master_ap.inc)
   exige doce ID unicos, posiciones alineadas, separadas y acotadas en
   memoria del cargador. Se confia en la estabilidad de la entrega MP.
2. El [mapa](../../kernel/cpu/amd/ryzen_5_5600x/ipi/memory.inc) admite la base
   FEE00000 solo al coincidir MADT y MSR y no solaparse con RAM descrita.
   El BSP construye cuatro tablas y publica por CMPXCHG la misma entrada
   una vez en cada AP. Los AP comprueban RDI, firma, ID y topologia local.
   En AMD se exige EBX igual a 100h mas la parte entera del ID dividido
   por dos, ID extendido correcto y nodo cero. El BSP ya comprobo el ID 0.
3. Cada CPU comprueba WP, NX, PAT y el modo de paginacion. Comparte una
   raiz sin acceso ordinario a las tablas. El codigo es RX, los puestos
   RW/NX y la ventana local UC/NX. Cada alias de pila tiene guarda.
   El BSP vuelve al CR3 de entrega para mostrar el resultado.
4. Las [tablas locales](../../kernel/cpu/amd/ryzen_5_5600x/ipi/local.inc)
   separan GDT, TSS, 64 puertas y cuatro pilas IST por ejecutor. IST1
   recibe fallos, IST2 doble fallo, IST3 NMI e IST4 reloj e IPI.
   Tras validar el ID local, TPR y ausencia de ISR e IRR, se enmascaran
   las fuentes LVT de la prueba y se habilita el LAPIC. Un fallo cierra
   el ejecutor, sin intentar recuperar un marco dudoso.
5. Cada AP arma el respaldo de una cuenta, publica el acuse inicial 1
   y ejecuta STI HLT CLI. Una IPI pendiente al abrir IF se atiende al
   salir de HLT. El vector 50 valida IST, RIP, selectores, RSP, IF, DF,
   ISR y comando. Para el reloj, comprueba que no haya vencimiento
   pendiente, suma la IPI, emite EOI y vuelve con IF cerrado. Solo despues
   de IRETQ publica el siguiente acuse. El noveno confirma la octava
   ronda y conduce al HLT terminal. El vector 49 termina con error.
6. El [MASTER](../../kernel/cpu/amd/ryzen_5_5600x/ipi/rounds.inc) conserva
   IF a cero. Solo el BSP escribe comandos y el panel. Solo el AP escribe
   su acuse y su recuento. Hay una IPI fisica dirigida en vuelo. Antes
   de emitir, el BSP espera un ICR libre y escribe generacion y destino.
   El siguiente AP espera su turno. El BSP coteja ID, generacion y cuenta
   antes de avanzar. Cada espera usa hasta 1048576 consultas con PAUSE.
   El reloj de respaldo usa 08000000h cuentas con divisor 16, sin promesa
   de milisegundos. Ninguna ruta recicla paginas ni concede permisos DMA.

## Coste y semaforos

| Carril | Alcance |
|---|---|
| Verde en QEMU | Dos enlaces identicos, 23 mutaciones y 26 arranques. Se cotejan las pilas, cuatro tablas, 768 puertas, acuses, capturas y doce HLT al terminar. |
| Verde en metal | Un arranque con doce listos, ocho rondas, 88 acuses y cero errores. Se cotejan foto, transcripcion y huellas en review_ring0. |
| Amarillo | Pendientes repeticion sostenida, vatios, temperatura, latencia y residencia en reposo. |
| Rojo para integracion | Sin servicios CPL3, USB, DMA, HPET ni entrega de IRQ de dispositivos. La prueba es terminal y no restaura la configuracion del LAPIC para seguir ejecutando otros perfiles. |

El [manifiesto](../../kernel/manifest.json) cuenta 3791 B RX criticos.
Margen 305 B. ELF de 10120 B. Estado inicial de 1496 B en el primer
puesto. Doce paginas de 4096 B y cuatro tablas suman 64 KiB de datos.
Con la pagina RX hay 68 KiB reservados. No se cuentan dos veces los
alias, ni se cobra como RAM propia la ventana MMIO. Dos dibujos de
835584 B sobre el framebuffer prestado. El proceso de QEMU incluye
firmware y emulacion. Solo los AP duermen entre rondas. El BSP usa
espera activa acotada hasta el panel final.

Cada puesto reserva desde el byte 1600 su estado local, TSS y puertas.
Los topes IST relativos son 1664, 1856, 2048 y 2240. El tope normal
es 2496. El retorno lejano usa 16 B y los marcos de interrupcion y
excepcion hasta 48 B sin anidamiento normal. La guarda protege el
limite de pagina. La separacion dentro de la pagina se verifica por
presupuesto y lectura de memoria en el banco.

## Reproduccion

- Ejecutar `python -B -m tools survey_bench --ipi` desde la raiz.
  El [verificador](../../tools/amd/ipi_contract.py) registra los
  [sitios enlazados](../../kernel/cpu/amd/ryzen_5_5600x/contracts/ipi-sites.json).
  Los [controles](../../tools/amd/ipi_controls.py) incluyen un envio
  retenido para observar once HLT con IF abierto, perdida de IPI,
  reloj adelantado, fallo de guarda, marco invalido y generacion ajena.
- Para cotejar el [informe](../../Reports/ryzen-ipi.json) y el volumen sin
  escribir usar `python -B -m tools survey_bench --ipi --review --media A:/`.
  Solo instalar la ESP normal del banco. Conservar BOOTX64.EFI y la
  entrada BMO-X2_R. En el equipo de prueba el respaldo anterior esta
  en `build/host/respaldo-ap02-dd39524/EFI/BMO-X2`. Para volver a la 02
  restaurar entry.elf y limine.conf de esa copia y cotejar con
  `python -B -m tools survey_bench --ap --review --media A:/`.
