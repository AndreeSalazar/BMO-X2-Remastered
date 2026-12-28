# USB B. Recuperacion de la rama completa en Q35

## Decision para el Ryzen

La [segunda foto](../../Reports/metal-e007276.png) corresponde al panel
de usb_b de e007276. La [transcripcion](../../Reports/metal-e007276.json)
conserva las huellas leidas despues de la prueba. Solo acredita la
lectura y la preparacion privada. El ELF de esa sonda sigue intacto.

| Lectura hexadecimal | Consecuencia |
|---|---|
| Fase 09, perfil 01, 24 y 1200 | Se completaron 36 paginas privadas con 4608 DTE sin derechos. CTRL bit 0 seguia a cero |
| BME 108 | Puente 00:08.1 y xHCI 2b:00.3 con bus maestro heredado |
| Mapa 11B y huecos ACS 11B | Cinco miembros presentes. Ninguno satisface el filtro completo del proyecto |
| ACS del puerto 00000003 | Capacidad 0003 y control 0000. El puerto no anuncia la redireccion de solicitudes y respuestas entre pares exigida |
| Pendientes 0 y desconocidos 0 | Una muestra legible en los cinco miembros. El drenaje permanece sin demostrar |
| FLR 1B | Las cuatro funciones anuncian reset individual. No se ejecuto FLR |

Los dos xHCI del [inventario](../../Reports/ryzen-host.json) se encuentran
en ramas compartidas de nueve y cinco miembros. Cambiar de conector en
esa placa no demuestra separacion. La [topologia PCI](https://docs.kernel.org/driver-api/vfio.html)
puede permitir trafico entre pares que no llega a la IOMMU. La unidad
de custodia de BMO es por ahora toda la rama B. Esta decision conservadora
no pretende enumerar un grupo IOMMU certificado por el fabricante.

**Rojo para entregar la funcion o reiniciar esa rama en la placa.** Un
reset del bus afectaria ademas a 2b:00.0, 2b:00.1 y 2b:00.4, incluido el
audio. El filtro deniega tambien la rama A. Para usar USB con autoridad
individual se necesita acreditar una ruta exclusiva o documentar y
probar el aislamiento interno del silicio, incluidos alias. Si se
mantiene el grupo unido, primero hace falta un responsable de confianza
para cada miembro, retirar sus permisos y drenar todos los usuarios.
El driver USB nunca recibe los otros dispositivos por compartir puerto.

## Experimento reproducible

Ejecutar `python -B -m tools quarantine_bench` para reconstruir y probar.
`--review` revisa el ELF y las evidencias. `--record` renueva la
[captura](../../Reports/quarantine.png) y el [informe](../../Reports/quarantine.json).
Usar exclusivamente la maquina desechable del banco, sin dispositivos
fisicos, paso directo, discos del usuario ni hotplug. El banco crea su
propia ESP en build/host. Nunca distribuir esta imagen como sonda.

![Cuarentena en Q35](../../Reports/quarantine.png)

El perfil de compilacion FENCE comparte el inventario NASM y descarta
la reserva DTE. Requiere firmware cotejado de Q35, hipervisor, CPUID
sintetico BMOX2Q35LAB1, puerto 00:05.0 y bus secundario 01. La marca
de CPU evita errores de seleccion en el banco, sin otorgar confianza a
un hipervisor. Los tres pci-testdev en 0, 1 y 4 carecen de capacidad
PCIe y se identifican expresamente. El xHCI de 01:00.3 carece de MSI
y MSI-X en este ensayo. BME inicial 11B y N/D 13 difieren del Ryzen.

### Secuencia

1. Confirmar las cinco identidades, la ruta enmascarada, el estado de
   la unidad y la ausencia de pendientes observables. Releer el puente
   y los 256 RID del bus. Rechazar ausencias, extras y ventanas distintas.
2. Retirar primero del puente y luego de cada hijo bus maestro, memoria,
   E/S e INTx. La escritura de 16 bits en Command deja 0400h. Comprobar
   inmediatamente y repetir el recorrido completo en solo lectura.
3. Consumir el unico intento. En Bridge Control, escribir 0040h, leer,
   retirar el pulso y verificar ambas lecturas. El
   [puente de QEMU](https://github.com/qemu/qemu/blob/master/hw/pci/pci_bridge.c)
   reinicia el bus secundario en el flanco ascendente. Es un reset
   conjunto del emulador, sin simular el plazo ni un FLR del Ryzen.
4. Exigir puente cerrado, Command limpio en cada hijo y direccion BAR0
   de xHCI retirada. Cerrar INTx en los cuatro hijos. Verificar todo
   otra vez en solo lectura. Publicar 11Bh y un intento solo al terminar.

Fase 07 indica rechazo previo. Fase 08 indica transicion incompleta y
puede dejar cierre parcial. Parar incluso si el intento se consumio.
No restaurar los permisos de firmware ni reciclar memoria. Fase 09
indica cuarentena verificada. No se reinicia el servicio ni se presta
ningun BAR en este ELF. La recuperacion con un driver Rust pertenece
a los [controles de un puerto exclusivo](../Metal/USB-B.md).

### Contrato y coste

BSP unico, IF y DF a cero, sin retorno a usuario. Ambas rutinas entran
por salto directo. RBX conserva la ventana UC, RSP la pila privada.
RAX, RDI, R12..R14 y flags son temporales. Una llamada a map_read o
map_page usa 8 B de pila, sin anidar. El recorrido de cinco vueltas
tiene como maximo 1285 lecturas de identificacion mas la revalidacion
del puente para el reset. Se habilita escritura solo al retirar permisos
o pulsar el reset. La hoja temporal se retira antes de la parada.

| Recurso | Medida | Responsabilidad |
|---|---:|---|
| RX critico | 3789 B | Entrada, inventario, mapa, excepciones y panel |
| record_member | 242 B | Identificar permisos y capacidad de cada miembro |
| quarantine | 526 B | Comprobar grupo y retirar permisos |
| recover_group | 141 B | Presupuesto de reset y cierre final |
| NASM total | 4698 B | Margen critico 307 B y global 3494 B |
| Datos | 32 KiB | Incluye estado de 2632 B en una pagina, IDT, guarda, pila y tablas CPU |
| Reserva total | 40 KiB | Ocho paginas de datos y dos RX. ELF de 13696 B |

Verde en QEMU para el cierre y el unico reset del modelo exacto. QMP
lee ECAM, BAR0, mapa final, pila y pantalla. Las trazas deben contener
las nueve escrituras Command y el pulso completo con un evento de reset
xHCI en medio. Cero escrituras AMD-Vi y cero traducciones. Se prueban
tambien errores de lectura de Command, presupuesto, identidad, pendientes,
confirmacion, BAR y resultado final, ademas de topologias incompletas.
Los controles de lectura modifican la condicion de comparacion del ELF
de prueba. No inyectan averias electricas.

Amarillo para tiempo de CPU del kernel, potencia y calor. cpu_seconds en
el informe mide el proceso QEMU con firmware hasta la captura. El caso
principal registro 3.0938 s. No hay
medicion atribuible de vatios o grados. El nucleo unificado conserva sus
8164 B y su limite de datos. Su rechazo del grupo precede a la entrega
de recursos al driver.
