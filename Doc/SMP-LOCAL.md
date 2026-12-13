# SMP local en el Ryzen 5 5600X simulado

Estado **qemu**. El [ensayo](../kernel/cpu/amd/ryzen_5_5600x/local)
responde una pregunta del futuro planificador de servicios Rust. El banco comprueba
si MASTER puede confirmar que cada hilo dejo de ver la traduccion
anterior antes de reutilizar una pagina. Se mide una ventana de prueba en CPL0. Todos comparten
raiz y confianza. Los marcos siguen reservados al terminar.

## De la entrada a la parada

1. Limine entrega doce descriptores y las bases del ejecutable. BSP 0
   contrasta firma, topologia, hipervisor, NX, PAT y xAPIC. Q35 TCG usa
   CPUID 0Bh. QEMU advierte sobre SMT en el modelo sintetico. El banco
   contrasta los seis pares con QMP y la identidad guardada por cada CPU.
2. El BSP construye las tablas, enmascara el PIC y publica las entradas
   AP. Cada CPU cambia CR3, toma su alias de pila e instala GDT, TSS y
   64 puertas de IDT. R8 identifica el LAPIC y R9 su registro. R10
   apunta al xAPIC una vez instaladas las tablas. El banco conserva los
   prestamos al cargador. No hay liberacion ni segunda entrega.
3. Cada CPU salva FX, altera XMM0 y restaura su testigo. UD2 provoca
   #UD. El selector 38h provoca #GP. La lectura bajo la pagina de pila
   provoca #PF. Solo se reanuda la instruccion sucesora prevista tras
   comprobar RIP, RSP, CS, SS, IF, DF, marco IST, error y CR2 segun
   corresponda. El doble fallo usa IST2 y detiene el ensayo.
4. El temporizador xAPIC local dispara el vector 48 en IST3. Divisor
   16 y cuenta 62500, sin equivalencia temporal asumida. Solo se abre IF
   con `STI HLT CLI`. El manejador verifica marco, armado e ISR, enmascara,
   detiene la cuenta, emite EOI y suma un tick. Hay un disparo inicial
   obligatorio. Las esperas de buzon duermen entre lecturas.
5. El BSP usa XCHG sobre una PTE alineada antes de publicar cada orden
   de [MASTER](MASTER-SMP.md). La ventana RO NX apunta inicialmente
   a la etiqueta 0 y luego a las paginas 1 a 8. Los doce ejecutores,
   incluidos los de reserva, hacen INVLPG y registran el valor leido
   antes de acusar. Los buzones y acuses alineados de un escritor
   usan memoria WB y el orden de cargas y escrituras de x86.
6. Tras ocho barreras el BSP borra la PTE y publica 9. Cada hilo invalida
   de nuevo y exige #PF por lectura no presente en la direccion exacta.
   La suma de comprobacion de fallos pasa de 7 a 11. El BSP publica L
   solo con doce retiradas. Hay hasta 512 esperas por barrera en el BSP
   y 1024 por espera de orden en los AP. Si el reloj deja de interrumpir,
   queda el plazo externo del banco. Un timeout nunca autoriza reciclaje.

## Coste comprobado

| Parte | Bytes RX | Motivo |
|---|---:|---|
| Entrada y topologia | 218 + 363 | Directorio, identidad y seleccion de pila |
| Mapa y tablas locales | 347 + 416 | Raiz comun y estructuras por CPU |
| Excepciones y FX | 344 | Verificar marco y retorno |
| Reloj | 390 | Reposo con interrupcion local |
| Ventana | 241 | Publicacion, invalidacion y retirada |
| Alta, reparto, barrera y particion | 54 + 68 + 208 + 201 | Trabajo de control |

Los 2850 B cuentan como criticos. Quedan 1246 B en este ensayo.
El ELF mide 8944 B. Una pagina RX y 16 paginas de datos ocupan 68 KiB.
Frente a MASTER son 1774 B mas de codigo y dos paginas mas de datos.
Los 64 KiB autorizados se reparten entre doce paginas de CPU y cuatro
tablas. El BSP aloja la cabecera en los primeros 320 B de su pagina.
Las vistas de pila y la ventana usan alias sin marcos adicionales.
El cargador, el firmware y el MMIO quedan fuera de esta reserva.

En cada pagina hay 3776 B desde R9. Los primeros 2048 contienen
buzones, historial, tablas locales y FX. Siguen tres areas IST de 384 B
y 576 B para la pila ordinaria. CALL consume 8 B y el cambio de CS
usa 16 B. Los marcos previstos consumen 40 o 48 B. El hueco bajo
el alias protege el borde de la pagina. Dentro de la pagina no hay
guardas entre regiones. No se admite anidamiento arbitrario.

## Reproduccion y semaforos

```powershell
python -B -m tools local_bench
python -B -m tools local_bench --review
```

El [verificador](../tools/amd/local_contract.py) contrasta dos enlaces,
permisos, dependencias, modulos, sitios especiales, escrituras y destinos
con el [manifiesto](../kernel/manifest.json). El [banco](../tools/amd/local_bench.py)
inyecta 21 mutaciones de contrato y ejecuta 25 arranques. La opcion
`--review` recompila y coteja el [registro](../Reports/amd-local.json)
sin arrancar QEMU. Solo `--record` sustituye la evidencia.

- Verde en QEMU para dos recorridos de 440 bloques, 96 etiquetas por
  recorrido, 12 retiradas y 12 paradas. Se contrastan las 2048 entradas
  de paginacion, 768 puertas y los registros por CPU. Los controles
  rechazan topologia, encargos y sumas incorrectas, fallo del AP 11,
  FX sin restaurar, #DF, reloj mal armado, pagina incorrecta, acceso
  residual y retirada incompleta.
- Amarillo para calibracion, perdida del reloj, ruta CPUID nativa,
  consumo y rendimiento. El tiempo de proceso incluye firmware y TCG.
  Los dos arranques validos acumularon 5.0781 y 5.1719 s de CPU de QEMU
  y entre 15 y 17 IRQ por ejecutor. No hay medidas de vatios ni
  temperatura fisica.
- Rojo para transferir este ELF al Ryzen, ejecutar servicios SMP,
  conceder DMA o IRQ de dispositivos y congelar. Falta medir y validar
  un reloj independiente, el contexto extendido por tarea, la preempcion
  y la retirada forzada en CPU que no llegan a la barrera. Despues
  corresponde probar revocacion de handles y memoria de CPL3 con
  servicios reales bajo los limites del perfil integrado.
