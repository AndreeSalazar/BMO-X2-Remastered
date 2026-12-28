# Biblioteca de BMO-X2_R

[Proyecto](../README.md) | [Reglas de Ring 0](Rule-RING0.md) | [Guardianes](GUARDIANES.md) | [Semaforos](SEMAFOROS.md)

## Por donde empezar

- [Carril de maduracion Terminal, Grafito y REDZ](Mantenimiento/CARRIL-ESCRITORIO.md).

- [Referencias externas selladas](Mantenimiento/REFERENCIAS-HISTORICAS.md) tras el traslado.

- [Auditoria integral del 28 de diciembre](Mantenimiento/AUDITORIA-CARPETAS.md).
- [Catalogo de evidencias por familia](../Reports/README.md).
- [Auditoria de carpetas y artefactos](../SQGrafo/README.md#inventario-y-gobierno-de-carpetas).

- [Sistema](../Sistema/README.md) para abrir el escritorio o DOOM en QEMU.
- [Actualizaciones](../Actualizaciones/README.md) para consultar la ultima prueba fisica y los requisitos pendientes.

[Plan de maduracion, limpieza y versiones con SUPER GRAFO](Mantenimiento/MADURACION.md)

1. Revisar la [evidencia del Ryzen](Metal/SONDA-RUST.md). La foto
   corresponde a una sonda de dos sesiones, sin dispositivos.
2. Seguir el [contrato de servicios](Ring3/RESIDENTE.md) para probar
   cancelacion y reinicio en QEMU antes de entregar una superficie al escritorio.
3. Antes de modificar una puerta revisar [ABI](ABI.md) e [INVOKE](INVOKE.md).
   Conservar las dos llamadas y comprobar que recurso autoriza cada handle.

Las reglas y contratos compartidos permanecen en la raiz de Doc. Las
carpetas separan decisiones historicas, CPU, observaciones de placa,
control de dispositivos y aplicaciones. Las referencias a BMO-X y al
primer BMO-X2 son antecedentes externos al proyecto.

## Reglas y contratos

- [Linea de llegada de Ring 0 v0.1 a v1.0](Arquitectura/CIERRE-V1.md)

- [ABI inicial de Ring 3](ABI.md)
- [Guardianes de Ring 0](GUARDIANES.md)
- [Regla de admision de INVOKE](INVOKE.md)
- [Reglas de ORQUESTADOR](REGLAS.md)
- [Rule-RING0 de ORQUESTADOR](Rule-RING0.md)
- [Rule-RING3 de ORQUESTADOR](Rule-RING3.md)
- [Semaforos y coste de cada modulo](SEMAFOROS.md)

## Arquitectura y arranque

- [Despertar UEFI y primera frontera CPL3](Arquitectura/ARRANQUE-UEFI.md)
- [Estrategia para iniciar Ring 0 y HOST](Arquitectura/ESTRATEGIA-RING0-HOST.md)
- [Plataforma antes del primer IRQ fisico](Arquitectura/PLATAFORMA.md)
- [Ring 0 minimo](Arquitectura/RING0.md)
- [Entrada y servicios en una imagen Q35](Arquitectura/UNIFICADO.md)
- [Topologia 0.2 con doce CPU y USB B](Arquitectura/TOPOLOGIA-02.md)

## Procesadores y SMP

- [AMD familia 19h. Arranque experimental de doce procesadores](CPU/AMD-MP.md)
- [Cooperacion entre CPU y GPU](CPU/CPU-GPU.md)
- [MASTER y rendimiento sostenido sin overclock](CPU/MASTER-RENDIMIENTO.md)
- [MASTER y SMP en el Ryzen 5 5600X](CPU/MASTER-SMP.md)
- [Ryzen 5 5600X. Preparacion de memoria y rutas](CPU/RYZEN.md)
- [SMP local en el Ryzen 5 5600X simulado](CPU/SMP-LOCAL.md)

## Sondas e inventario

- [SONDA 08 y permisos heredados](Metal/SONDA-08.md)
- [SONDA 09 y retirada ECAM](Metal/SONDA-09.md)
- [SONDA 10 y servicios en CPL3](Metal/SONDA-10.md)
- [SONDA 11 y driver USB en Q35](Metal/SONDA-11.md)
- [SONDA 12 y acuses remotos en Q35](Metal/SONDA-12.md)
- [SONDA 13 y cuota de memoria del Ryzen](Metal/SONDA-13.md)
- [SONDA 14 y lectura de segmentos AMD-Vi](Metal/SONDA-14.md)
- [SONDA 07 y grupo USB B](Metal/SONDA-07.md)
- [SONDA 06 y retirada por CPU](Metal/SONDA-06.md)
- [SONDA 05 y lectura del panel](Metal/SONDA-05.md)

- [Inventario del perfil integrado de entrada](Metal/INVENTARIO-ACPI.md)
- [BMO-X2_R en Ryzen. Primera prueba de PCI, DMA e IRQ](Metal/PRUEBA-PCI.md)
- [SONDA 02 / MASTER + AP 02](Metal/SONDA-AP.md)
- [BMO-X2_R / Ryzen 5 5600X / BSP 01](Metal/SONDA-BSP.md)
- [SONDA 03 / MASTER + IPI](Metal/SONDA-IPI.md)
- [SONDA 04B / MASTER y dos servicios Rust](Metal/SONDA-RUST.md)
- [USB B. Medicion de la rama antes de entregar el controlador](Metal/USB-B.md)

## Entrada y aislamiento

- [USB B. Recuperacion de la rama completa en Q35](Dispositivos/CUARENTENA-PCI.md)
- [Drivers de ORQUESTADOR](Dispositivos/DRIVERS-RING3.md)
- [Entrada USB e IPC en el mismo arranque](Dispositivos/ENTRADA-IPC.md)
- [USB xHCI con AMD-Vi en Q35](Dispositivos/USB-Q35.md)

## Servicios, HOST y escritorio

- [RED MAESTRO: red y ciberseguridad por diseno (propuesta)](Ring3/RED-MAESTRO.md)
- [REDZ: lenguaje de politica de red (HOST)](../REDZ/README.md)
- [REDZ + HTTP en CPL3: banco QEMU sin NIC](Ring3/RED-QEMU.md)
- [RED TCP/IP y NIC VirtIO inventariada (QEMU)](../ring3/network/transport/README.md)
- [Brave real con Rust + REDZ por localhost (HOST)](Ring3/RED-BRAVE-HOST.md)
- [Cabina: grabadora y tablero separados](Ring3/CABINA.md)

- [Aplicaciones Rust, superficies y handles revocables](Ring3/APLICACIONES.md)
- [Hitos Desktop, presentacion y doble o triple buffer](Ring3/PRESENTACION.md)
- [Teclado USB y nueve espacios persistentes en un ELF](Ring3/ESCRITORIO-USB.md)

- [Mapa de carpetas y dependencias de Ring 3](../ring3/README.md)
- [Prestamo revocable y transferencia de 32 por 32 en Q35](Ring3/SUPERFICIE.md)
- [Prueba de juego por CPU en Ring 3](Ring3/PRIMER-JUEGO.md)
- [Contratos reutilizables de Ring 3](Ring3/CONTRATOS-REUTILIZABLES.md)
- [std-bmo: diseno del SDK nativo](Ring3/STD-BMO.md)
- [Cuadro completo en Rust CPL3 y captura de QEMU](Ring3/ESCRITORIO-QEMU.md)
- [Escritorio Rust y limites de la superficie](Ring3/ESCRITORIO.md)

- [HOST Rust y admision de aplicaciones](Ring3/HOST.md)
- [IPC entre dos servicios de Ring 3](Ring3/IPC.md)
- [MASTER y reparto de trabajo en Ring 3](Ring3/MASTER-RUST.md)
- [PROTON-X y CASA en Rust](Ring3/PROTON-X-CASA.md)
- [MASTER residente y recuperacion en QEMU](Ring3/RESIDENTE.md)
- [Servicios con memoria revocable en Q35](Ring3/SERVICIOS.md)
- [Dos servicios Rust en SMP](Ring3/SMP-RUST.md)
- [VERRANO y BMO Shader Format en BMO-X2_R](Ring3/VERRANO.md)
