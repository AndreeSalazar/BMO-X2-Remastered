# Prestamo de una pagina para dibujo

**Verde en QEMU Q35 TCG para una pagina.** Dos procesos Rust con raices
separadas dibujan y verifican el icono de la barra. La pagina es RAM de
usuario. La salida de video, los servicios USB y el Ryzen quedan fuera
de esta imagen. El [informe](../../Reports/desktop-surface.json) identifica
el ELF, la version de las herramientas y los 16 arranques.

## De escritor a lector

El [cliente](../../ring3/desktop/surface.rs) recibe la sesion del MASTER.
Cada proceso tiene un handle de superficie distinto del canal y del cierre.
El identificador se obtiene sumando 0x10000 al cierre. El nucleo coteja los
64 bits con su concesion privada de 32 bits extendida con ceros, el estado
activo, la apertura y el papel asignado. Calcular el numero no concede acceso.
Los dos papeles cambian de CPU al reabrir.

| Paso | Condicion y efecto en este perfil |
|---|---|
| INVOKE 5 con el handle de escritura | Generacion 0. Mapear una vez la pagina en 0x404000 con RW, usuario y NX. El escritor comprueba ceros antes de escribir cada pixel. |
| INVOKE 6 del escritor | Quitar la hoja local, recargar CR3, retirar el handle y solo entonces marcar la pagina terminada. |
| Primer intercambio IPC | Ambos procesos usan su canal normal con INVOKE y WAIT. La generacion avanza a 1. |
| INVOKE 7 del lector | Exigir el sello, la generacion y el papel correctos. Mapear en otra raiz, solo lectura y NX. |
| Segundo intercambio y cierre | El lector comprueba 1024 colores y ambos cotejan la suma de control. La retirada corta la hoja y los handles antes del acuse local. |

Las operaciones 5 a 7 pertenecen a la clase de superficie de este ensayo.
El selector de syscall sigue siendo WAIT 0 o INVOKE 1. Se exige dato cero
en la operacion de superficie. El cliente no elige direccion, longitud, CPU
ni PTE. El [modulo NASM](../../kernel/cpu/amd/ryzen_5_5600x/pair/surface.inc)
gestiona permisos. Solo Rust conoce coordenadas, formato y colores.

Cada dominio ejecuta un solo servicio en una CPU fija. Ninguna otra CPU
ejecuta CPL3 en esa raiz. Sin PCID ni hojas globales, la recarga local corta
al escritor antes de abrir la lectura. Antes de reciclar se esperan los doce
acuses de recarga y se verifica la ausencia de ambas hojas. El BSP limpia
512 palabras de 64 bits mediante un alias supervisor fijo. Si se interrumpe
la barrera se detiene el ensayo sin nueva concesion. La pagina puede
contener residuos en ese punto. No reutilizar este protocolo con migracion
o varios escritores sin invalidacion de todas las CPU implicadas.

## Que se comprobo

- En el arranque normal el escritor de la primera apertura cancela al llegar
  al pixel 512. El par descarta el resultado. La segunda apertura rechaza
  los handles antiguos y completa el cuadro. Se repite y tambien se prueban
  dos aperturas completas sin cancelar.
- Una escritura tras sellar, otra desde el lector, una lectura mas alla
  de la pagina y un salto a sus datos producen #PF en la direccion esperada.
  El servicio afectado se retira y el otro cancela. No se acepta una suma.
- Dos controles de barrera fuerzan la parada sin limpiar. QMP examina los
  4096 bytes retenidos y coteja SHA-256 con el recorte del PNG desde (18,8).
  La primera parada conserva media imagen y ceros. La segunda conserva
  la imagen completa. En un cierre normal QMP exige ceros y las hojas ausentes.
- Tambien se prueban marco de pila, apertura, sello IPC, identidad de CPU,
  referencia temporal y topologia incorrectos. El
  [verificador](../../tools/desktop/surface_guard.py) examina instrucciones,
  destinos, ventanas de acceso y orden de retirada. El banco rechaza once
  mutaciones del ELF antes de arrancar. Tambien exige 15 rechazos de
  NASM, cinco de ellos para la cuota, clave, sello, alias y hoja del dibujo.

## Presupuesto independiente

| Concepto | Coste |
|---|---|
| Ring 0 | 5965 B de NASM, 3970 B criticos. Quedan 2227 B totales y 126 B criticos. Datos 94208 B. |
| Cambio respecto de desktop_tile | 352 B de codigo, incluidos 31 B criticos. Sin agregar tablas ni pilas supervisoras. |
| Ring 3 | 1077 B de Rust en una pagina RX compartida. Dos pilas privadas con marco maximo de 96 B y una pagina de dibujo. 16384 B unicos en total. |
| Trabajo en segunda apertura | Dos intercambios por bloque. 13 llamadas del escritor y 11 del lector, incluidos los controles de rechazo. |
| CPU del proceso QEMU | 107.7811 segundos acumulados en 16 arranques con firmware y controles negativos. No es latencia de cuadro. |

**Amarillo** para tiempos de cuadro, SMT fisico, potencia y temperatura.
QEMU avisa que el modelo de CPU no representa fielmente SMT. Sin medidas
de sensores. **Rojo** para prestar memoria GOP, GPU, DMA o trasladar el
perfil al Ryzen.

## Siguiente prueba

El [compositor](../../ring3/desktop/region.rs) ya puede dibujar una region
por pagina en el anfitrion. Son 25 columnas por 19 filas. Las ultimas
25 paginas usan 24 filas visibles y ocho de ceros. Se cotejan 2375 bloques
con los cinco cuadros completos. El siguiente paso es reutilizar la pagina
entre bloques con generacion nueva, medir las copias y las esperas y admitir
el compositor completo en CPL3. Un cuadro incompleto no debe publicarse.

Desde la raiz, ejecutar `python -B -m tools desktop_preview`, seguido de
`python -B -m tools surface_bench`. La opcion `--review` de surface_bench
coteja el informe sin arrancar QEMU. Reservar `--record` para evidencia
revisada. Los archivos del banco se crean en build/host.
