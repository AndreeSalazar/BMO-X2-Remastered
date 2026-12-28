# Sonda 20. Observador Rust en CPL3 con doce retiradas

Nueva imagen independiente. Conserva las piezas supervisoras de la
sonda 10: inventario de cinco miembros, ventana ECAM de supervisor de
solo lectura, las doce identidades y baja con recarga CR3 y fallo esperado.
El generador [active20](../../tools/amd/active20.py) reutiliza las fuentes
fijadas de 10 con overlay reproducible por perfil, sin alterar sus bytes
ni los ELF anteriores. El codigo de [politica PCI](../Arquitectura/GRUPO-PCI-02.md)
se usa por primera vez en el codigo de usuario del invitado.

Dos tareas Rust en CPL3 verifican grupo, modelo y flag de funcion
protegida 1486 y FLR no seguro de USB 149C. Los recibos no conceden
PCI. La primera tarea publica 0x10000 | BME y el bit 0x20000 al
detectar 1486. La segunda publica flag no-FLR y despues el modelo
xHCI. El BSP vuelve a comparar ambas respuestas con el inventario
antes de retirar la hoja ECAM. Cada AP usa un trozo de pila distinto
del buzon compartido; el Rust enlazado es hoja verificada sin lectura
o escritura de memoria. El stub limpia el retorno de CALL, restaura
RSP y preserva R8/R9. Las tareas comparten confianza: no se proclama
aislamiento mutuo. Se verifica INT31, marco y falta de hoja, doce
acuses de CPU unicos y parada sin reutilizacion.

## Banco

[Informe](../../Reports/active20.json) y [captura QEMU](../../Reports/active20.png):
nueve arranques. Dos normales fase 09, Rust ejecutado en AP 1 y 2 y
doce bajas; siete rechazos a fase 08: perfil de placa en Q35, grupo
faltante, extra, sustitucion, Rust que retorna 0, recibo Rust incorrecto
y acuse CPU caduco. El ultimo no puede promover aunque se observe la
mascara completa. Verificar traza Rust y recargas por CPU, cuatro
segmentos ELF y ausencia de escrituras PCI despues de entrada.
Pruebas Rust: seis del planificador, tres nuevas directas del observador
(ademas seis repetidas por el modulo incluido), Clippy sin warnings.

Bytes de supervisor y usuario se registran en el manifiesto:
4497 B NASM supervisor total, 254 B del stub y Rust, 3829 B criticos
contando conservadoramente usuario, 49152 B RW. 0 bytes al CORE integrado.
No hay driver USB activo, ni IRQ entregada, ni DMA programado.
No confundir ejecucion de un servicio Rust con concesion de hardware.

```
python -B -m tools active20 --review
python -B -m tools active20_menu --source A:/
python -B -m tools active20_menu --review
```

El menu candidato agrega opcion 12 en copia, conserva las once previas.
La prueba QEMU de seleccion manual rechaza el ELF de placa por MCFG
distinto; solo el ELF de placa puede instalarse. No escribir A: sin
autorizacion del propietario.

## Instalacion y lectura en metal, pendiente

Instalada la opcion 12 en A: con autorizacion del propietario,
[recibo](../../Reports/active20-install.json): 15 archivos anteriores
respaldados, 15 huellas del menu nuevo cotejadas. CORE y las once
opciones anteriores intactos. Sin arranque fisico aun.

Seleccionar **12 - SONDA 20 - Rust CPL3 y 12 bajas - sin DMA**. Guardar foto completa.
Esperado: fase 09, CPL3 EN FIN 6/6, MP LISTOS FFF/FFF,
FASE ACUSE 1/C, BAJA ERROR FFF/0, grupo 11B, VISTOS COD 101/0,
RID 2B03 modelo 149C1022. BME se registra, no se fuerza.
En caso de fase 08 conservar el panel. No reiniciar dispositivos.
Faltan la frontera PCI real y el driver activo en ese mismo ELF;
la prueba no cierra formalmente 0.2.

## Resultado visual 28 dic 2026
Fase 09, hoja AMD 8000001E, mascara CPL3 6/6 (AP 1 y 2), doce bajas,
error 0. BME 108 heredado, grupo denegado. [Transcripcion](../../Reports/active20-metal-20261228.json).
Foto original en mensaje del propietario, no arranque medido. Sin promocion integrada.

