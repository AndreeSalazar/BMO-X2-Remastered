# Sonda 12. Primera retirada del driver con doce CPU en Q35

**Q35 directo, solo laboratorio. METAL rojo.** La EFI conserva la opcion
manual 7 de la sonda 10. La 12 requiere Limine MP de confianza y la
topologia virtual del banco. No copiar el ELF a la placa.

## Que mide

El BSP ejecuta el driver USB y el lector Rust de input_pair. En vez de
dibujar la marca de arranque, solicita MP. Los once AP entran sin pila,
con IF a cero, cotejan su APIC y cargan la misma raiz que usara el BSP.
El BSP exige la mascara 0FFF antes de publicar el dominio. Los AP esperan
en supervisor. No ejecutan el driver ni acceden a sus buffers.

En la primera baja se borran seis entradas del driver y la hoja DMA.
Tras la recarga local de CR3 el BSP cambia la mascara de cero a uno.
Cada AP comprueba las seis entradas a cero, recarga CR3, publica su bit
y se detiene. Solo 0FFF permite marcar la ronda completa (1FFF) y
continuar el cierre. Los AP no vuelven a participar. Las siguientes
bajas son locales. El recibo AMD-Vi sigue siendo independiente y un
recibo ausente o caduco impide reutilizar el dominio.

El [informe](../../Reports/usb12.json) registra 33 casos. En 16 se
cotejan los once recorridos TCG hasta el acuse y el cierre del BSP.
QMP comprueba CR3 comun, parada y mascaras. Tres copias alteradas
deben terminar en KP! con Command 0400, sin hojas USB ni DMA.

| Control | Mascara final | Motivo |
| --- | --- | --- |
| lost_ack | 0001 | Los once acuses se desvian al registro de entrada |
| lost_one | 07FF | El AP 11 se detiene antes de invalidar |
| stale_ack | 0002 | El registro ya tenia un bit al iniciar la baja |

La espera con PAUSE en cada vuelta produjo KFQR prematuro en el caso
combinado de recuperacion y reinicio. La version medida usa PAUSE cada
256 vueltas y paso KQR con el reloj normal del banco. El plazo sigue
acotado por iteraciones. No se midio latencia fisica ni se probo una
traduccion de usuario previamente almacenada en cada AP. La entrega MP
no valida todos los intervalos como las sondas fisicas.

## Presupuesto y USB B

[Manifiesto](../../kernel/manifest.json) de 8171 B de codigo, 4094 B
criticos incluidos y 57344 B de datos. Quedan 21 B de codigo, 2 B en
el bloque critico y ninguna pagina de datos. La barrera usa 16 B del
hueco de estado existente. No se aplica la excepcion de input_bridge.

Para el grupo real 0041, 2B00, 2B01, 2B03 y 2B04, la tabla privada mas
pequena del modelo requiere 120 KiB con ocho segmentos hipoteticos,
mas 52 KiB de otros datos. Incluso al evaluar los buses secundarios
1 a 255 con 1, 2, 4 y 8 segmentos, el minimo teorico fue 60 KiB en el
bus 128 con dos segmentos. No se programo ningun bus. El modelo solo
cubre este grupo y no certifica soporte de segmentacion ni rutas PCI.

La rama compartida virtual completa, incompleta o ampliada se rechaza
antes de escribir PCI. El modelo host de entrega indivisible comprueba
recibos por miembro, sesion y generacion. No existe entrega equivalente
en la placa. El [registro fisico](../../Reports/metal-839d0ab.json)
muestra BME 0108 y falta acreditar aislamiento, drenaje y control de IRQ.
La 0.2 queda abierta. El siguiente paso es demostrar una distribucion
privada que cubra los RID reales dentro de cuota y obtener evidencia
de entrega de la rama completa antes de integrar el driver en METAL.

## Reproduccion

    python -B -m tools usb12
    python -B -m tools usb12 --review
    python -B -m unittest tools.input.test_usb12
    python -B -m tools metal_status --media A:/

El primer comando arranca los casos virtuales. El segundo reconstruye
dos veces y coteja contratos e informe sin ejecutar QEMU. El ultimo
solo lee el medio y devuelve 2 mientras la 0.2 siga bloqueada.
