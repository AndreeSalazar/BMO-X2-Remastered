# Sonda 09. Retirada ECAM

El servicio de entrada de Ring 3 necesita que una ventana prestada deje
de ser accesible antes del reciclaje. Diagnostico de supervisor, sin
reciclar ni conceder permisos. Limites RX 4096 y RW 57344. Rechazar
modelo ajeno, hoja presente, acuse ausente o viejo. USB B sigue denegado.

## Resultado en metal

[Foto](../../Reports/metal-182a99e.png) y [registro](../../Reports/metal-182a99e.json)
del arranque 182a99e. Los ocho archivos del menu se cotejaron tras el
arranque. Coinciden las filas de CPU, el grupo 11B y la identidad
2B03 / 149C1022. Hubo 257 consultas, doce acuses y cero errores.
La mascara BME 108 marca el puente y xHCI. No indica trafico medido.

Siguiente prueba de 0.2 en el candidato integrado. Exigir el cierre de
la ventana con los doce hilos y el servicio de entrada activo. Si falta
un acuse, impedir la reutilizacion. Verificar por separado la entrega
exclusiva o el aislamiento del grupo completo antes de habilitarlo.

## Ensayo en el Ryzen 5 5600X

Seleccionar manualmente la opcion 6 del menu BMO. Fotografiar el panel
completo, incluidos el titulo y el final. La imagen de referencia debe
mostrar estos valores en hexadecimal para aceptar la retirada.

| Campo | Primero | Segundo |
| --- | --- | --- |
| FASE HOJA | 00000009 | 8000001E |
| MP LISTOS | 00000FFF | 00000FFF |
| FASE ACUSE | 00000001 | 0000000C |
| BAJA ERROR | 00000FFF | 00000000 |
| GRUPO BME | 0000011B | observar y registrar |
| RID MODELO | 00002B03 | 149C1022 |
| VISTOS COD | 00000101 | 00000000 |

El final esperado es `FIN / 12 BAJAS ECAM / USB BLOQ`. El aviso
`USB B DENEGADO / SIN DMA` indica que BMO no concede DMA. Puede haber
BME heredado. Registrar la mascara aunque sea cero. No inferir drenaje,
propiedad ni control de interrupciones. No usar la fila de la 08 como
si fuera una medida del mismo arranque.

Con fase 8 no hay exito. COD 70 indica ventana o plataforma rechazada,
71 puente y 72 inventario de funciones. COD 00 solo significa que el
grupo paso. ERROR 50 indica fallo de validacion y 60 espera agotada.
En caso de fallo conservar la foto incluso si hay acuses parciales.

## Alcance y coste

Tras validar MCFG, el BSP recorre una vez el puente y las 256 funciones
del bus. Verifica miembros, modelos y clase xHCI. Conserva la entrada
de 2B:00.3 con atributos de supervisor, solo lectura, NX y UC. Cierra
la ventana 13 antes de publicar esa entrada en la hoja 8. El BSP y los
once AP invalidan la direccion local y exigen el mismo ID de 32 bits.
Tras doce lecturas el BSP retira la hoja con XCHG. Cada hilo recarga
CR3 y debe recibir un fallo de pagina de lectura no presente en la
direccion e instruccion previstas. Se cotejan marco, hoja, doce puestos,
contador y mascaras. Se cierran ambas ventanas antes de volver a la raiz
del cargador. Los AP quedan detenidos. No hay servicio activo ni prueba
sobre otros mapas. No se escribe PCI ni se reinicia la rama.

Coste del ELF separado de diagnostico, 3981 B RX criticos y 49152 B RW.
Margen de 115 B criticos y 8192 B RW. No se modifica unified. Siguen
pendientes la entrega exclusiva o aislamiento de los cinco miembros y
la retirada con servicios activos del candidato 0.2.

## Reproduccion

    python -B -m tools branch_bench --revoke --review
    python -B -m tools branch_bench --revoke
    python -B -m tools retire_menu --revoke
    python -B -m tools retire_menu --revoke --media A:/

[Banco](../../Reports/ryzen-revoke.json), [pantalla de laboratorio](../../Reports/ryzen-revoke.png)
y [menu](../../Reports/ryzen-revoke-menu.json). En Q35 el ELF fisico debe
rechazar el MCFG antes del prestamo. La copia positiva adapta solo la
tabla de placa. El negativo kept inhibe tanto XCHG como el borrado de
emergencia de la hoja 8 para impedir acuses tardios durante el cierre.
Se exige que quede exactamente la pagina ECAM del laboratorio, cero
acuses y error 50. Ninguna copia de control pertenece al menu.

Tras el arranque cotejar los ocho archivos del menu con el ultimo
comando. Para volver a cinco opciones restaurar solo el limine.conf
anterior del respaldo de EFI/BMO-X2 y cotejar con
`python -B -m tools retire_menu --owner --media A:/`. El ELF 09 quedara
fuera del selector.
