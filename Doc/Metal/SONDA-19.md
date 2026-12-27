# Sonda 19. Arena externa de 2 MiB sin DMA

Perfil independiente NASM, solo BSP, sin cliente Ring 3, sin cambios de
CR/MSR, PCI, AMD-Vi, DMA o IRQ. Aprobacion del propietario del 27 de
diciembre de 2026: 512 paginas de datos fuera de CORE (0.0122% de 16 GiB).

El cargador Limine 12.11.3 carga un modulo externo de 2097152 B con
65536 DTE de 32 B. No se escribe a ninguna entrada; se verifica V=1,
TV=0 y todos los otros bits a cero. IV=0 no prueba bloqueo IRQ.
El ejecutable tiene dos PT_LOAD, 1158 B RX y 8192 B RW, sin tabla
DTE embebida. La sonda verifica HHDM, SPA por CPUID, alineacion,
longitud, no solape con el ELF, exactamente una entrada de mapa
tipo 6 que cubre toda la arena y ningun otro intervalo que la toque.
El tipo 6 acredita reserva del cargador, no propiedad de DMA ni
aislamiento del futuro asignador. El mapa y los punteros son del
cargador confiado; la sonda no crea raiz de pagina privada.

Nueve arranques QEMU: normal (fase 09, perfil 01, 512 paginas,
65536 entradas, cero permisos); modulo faltante, truncado y duplicado
(fase 02); dos variantes de inyeccion de frontera SPA y solape (fase 03);
una variante que exige tipo de mapa incompatible (fase 04); corrupcion
primera y ultima entrada (fase 05). Se vuelcan 2 MiB de RAM fisica virtual
en los casos de contenido y se cotejan todos los bytes.
Las tres variantes de inyeccion son ELF separados solo para QEMU,
nunca para la placa.

- `python -B -m tools arena19 --review`: reconstruccion y cotejo de
  [informe](../../Reports/arena19.json), manifiesto, sitios RX y de escritura.
- `python -B -m tools arena19_menu --source A:/`: copia de menu 18,
  prepara opcion 11 en laboratorio, no modifica A:.
- `python -B -m tools arena19_menu --media A:/`: cotejo en placa, solo lectura.
- `python -B -m tools arena19_menu --review`: cotejo de las 14 huellas
  del [menu candidato](../../Reports/arena19-menu.json).

La [captura](../../Reports/arena19.png) es QEMU, no hardware Ryzen.
El propietario autorizo la instalacion el 27 de diciembre.
El [recibo](../../Reports/arena19-install.json) registra respaldo local de
13 archivos (incluido entry.elf ajeno al menu), 14 huellas posteriores
y las diez opciones conservadas. No se modifica EFI de ULTRA ni el
firmware. Seleccionar **11 - SONDA 19 - Arena DTE 2 MiB - sin DMA**
y fotografiar el panel completo, aun si falla. Debe mostrar 09 01, base alineada no nula,
PAG MAPTIPO 00000200 00000006, DTE GRANTS 00010000 00000000.
Ninguna fase concede DMA ni certifica drenaje. El CORE 0.1 y la opcion
10 existente se conservan. 0.3 integrada sigue HOST.

## Resultado en Ryzen, 27 de diciembre

[Foto original](../../Reports/metal-c47a325.jpg) y
[registro](../../Reports/metal-c47a325.json): fase 09 perfil 01,
base B18BD000 (alineada; no fijarla a otro arranque), 00000200 paginas,
tipo 6, 00010000 DTE, cero grants. Cotejadas las catorce huellas del
medio despues del arranque. `python -B -m tools metal19 --media A:/`
revisa esta identidad y las condiciones de alcance. El resultado prueba
la reserva del cargador y el contenido en la sonda separada, no una
raiz IOMMU activa ni aislamiento de PCI, transferencia o drenaje.
