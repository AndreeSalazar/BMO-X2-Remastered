# Avances numerados de BMO-X2_R

[Maduracion](../Mantenimiento/MADURACION.md) | [Registro](../../Reports/advances.json) | [Pruebas de aislamiento](AISLAMIENTO-02-03.md)

El numero global identifica el orden de registro en el proyecto. La
tercera cifra cuenta avances dentro de cada etapa. La version de Ring 0
sigue siendo la del [cierre](../../Reports/closure.json), 0.1 en QEMU.
Estos numeros identifican resultados de trabajo y no conceden permisos.

| Avance | Referencia | Alcance | Revision de las pruebas | Resultado |
|---|---|---|---|---|
| #001 | 0.1.0 | QEMU | 69254eb320 | Base unified y contratos |
| #002 | 0.2.1 | QEMU | 17ff062e10 | Retirada con doce hilos y cinco cambios individuales de USB B en usb16 |
| #003 | 0.3.1 | HOST | 17ff062e10 | Coste de tablas de denegacion y revision del drenaje en laboratorio |
| #004 | 0.2.2 | QEMU | 8d561d79f4 | 25 fallos de identidad o acuse en usb16 y cotejo de las doce CPU en HOST |
| #005 | 0.2.3 | QEMU | f8f6884f4e | MADT, INTx y denegacion de USB B con doce acuses por arranque |
| #006 | 0.2.4 | QEMU | 86baba79f9 | [Sonda 17](../Metal/SONDA-17.md) de lectura tras doce acuses y prueba del menu manual |
| #007 | 0.2.5 | QEMU | b611a90951 | [Sonda 18](../Metal/SONDA-18.md) con dos lecturas de la entrada y menu manual. Evidencia METAL separada de 17 |
| #008 | 0.2.6 | QEMU | 70cb665823 | [Retirada SMT](../../Reports/smt02.json) en 15 arranques usb16 y cotejo de las dos ramas de GP13 en HOST |
| #009 | 0.2.7 | QEMU | c4f95e662f | [Cuatro fallos CPU y PCI conjuntos](../../Reports/combo02.json) sin reapertura; 32 controles |
| #010 | 0.3.2 | HOST | c4f95e662f | [Arena DTE](../../Reports/dte-arena03.json) de 512 paginas; 54 controles sinteticos sin DMA fisico |
| #011 | 0.3.3 | HOST | fa80498077 | [Sonda 19](../Metal/SONDA-19.md) de reserva externa en QEMU: nueve casos y menu 11 sin programar DMA |
| #012 | 0.3.4 | HOST | e38d11e886 | [Sonda 19 en metal](../../Reports/metal-c47a325.json): 2 MiB externos, 65536 DTE, sin autoridad DMA |
| #013 | 0.2.8 | QEMU | 8c9532d0c7 | [Politica de grupo Rust](GRUPO-PCI-02.md): funcion protegida, dos arranques y rechazo de propiedad parcial |
| #014 | 0.2.9 | QEMU | 4c44490f71 | [Sonda 20](../Metal/SONDA-20.md): Rust CPL3 en AP1/AP2, doce bajas; nueve casos, menu 12 |

La base y usb16 tienen ELF distintos. Las cinco pruebas de #002, los
25 arranques de #004 y las tres capturas de #005 usan el mismo ELF de
usb16. El #006 usa un ELF separado, ryzen_route, sin driver ni permisos
de USB B. Para cerrar la 0.2 faltan la retirada con las doce CPU y el
driver activo en el candidato fisico y la propiedad del grupo PCI.
Para la 0.3 quedan la cobertura de RID y DTE y el drenaje fisico.
Estudiar tablas en HOST no autoriza a activar DMA en el Ryzen.

## Consultar sin recompilar

Desde la raiz, con Python y la biblioteca estandar.

- `python -B -m SQGrafo.progress` coteja las ultimas referencias de todas las etapas.
- `python -B -m SQGrafo.progress --stage 0.2` revisa solo sus dependencias
  y la estructura del registro. Un cambio de phase03 no invalida la 0.2.
  Un cambio de la fuente compartida por ambos cortes exige revisar ambos.
- `python -B -m SQGrafo.progress --history` coteja tambien las fuentes,
  los contratos y los informes de cada commit con Git. Requiere disponer
  de esas revisiones. Lee los objetos sin cambiar la copia de trabajo.

Se conservan las huellas del ELF y lector que declara el manifiesto,
los sitios y sus fuentes, el ABI, INVOKE, el contrato xHCI y los informes
de cada etapa. Se normaliza CRLF a LF en el texto. El cotejo rapido no
inspecciona un ELF suelto de build. Para reconstruir y verificar la
imagen enlazada se usa `python -B -m tools review_ring0`.

## Incorporar otro avance

1. Reproducir el banco afectado y revisar sus controles negativos.
   Guardar primero en Git las fuentes, el manifiesto y la evidencia.
2. Ejecutar por ejemplo `python -B -m SQGrafo.progress --draft 0.2`.
   El borrador en pantalla requiere un cambio real de referencias ya
   presente en HEAD. Repetir la misma prueba no aumenta el contador.
3. Revisar y agregar la entrada al final de `history` en el registro.
   Conservar las anteriores. Generar el siguiente borrador despues de
   agregar el primero si el mismo commit afecta a dos etapas.
4. Cotejar con `--history`, ejecutar la revision completa y guardar el
   indice en otro commit. Un cambio del alcance de laboratorio a metal
   exige revisar los criterios de cierre y el verificador de esa etapa.

## Limite con el juego

El commit permite recuperar la revision completa del arbol versionado.
El juego vive en Ring 3 y puede evolucionar por separado mientras respete
el ABI y los permisos disponibles. Si cambia un componente incrustado
en una imagen, se reconstruye y verifica esa imagen. Un cambio del ABI
exige revisar tambien los clientes afectados. El registro no guarda
la RAM en ejecucion, las partidas ni los archivos fuera de Git.
