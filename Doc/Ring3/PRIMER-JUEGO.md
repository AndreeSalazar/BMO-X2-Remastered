# Primer juego por CPU en Ring 3

Estado de diseno. El ensayo propuesto usa un motor compatible con DOOM
y datos de [Freedoom](https://freedoom.github.io/) o un IWAD aportado por
su propietario. Revisar licencias antes de distribuir motor y datos.
No se incluyen ejecutables ni recursos de juego en esta revision.

## Orden para QEMU

1. **Superficie persistente.** El [escritorio](ESCRITORIO-QEMU.md)
   termina en HLT. Primero aceptar sucesivos cuadros desde un cliente
   con cuota, confirmacion, cancelacion y recuperacion. Empezar con
   patrones de prueba y comparar los pixeles fuera del invitado.
2. **Entrada y foco.** Entregar pulsaciones y liberaciones del
   [gestor](../Arquitectura/UNIFICADO.md) por IPC. Al cambiar de espacio
   con Super y teclado numerico consumir el atajo en el escritorio,
   liberar teclas del juego y recuperar foco sin teclas atascadas.
   Probar tambien desconexion. Entrada USB y escritorio siguen separados.
3. **Tiempo.** Exponer un reloj monotono al proceso y una espera con
   plazo. Un pulso de dispositivo no representa el tiempo del juego.
   No sondear en bucle ni bloquear al compositor al pausar.
4. **Carga nativa.** Medir un motor C freestanding y su adaptador Rust,
   pila, heap acotado, biblioteca C e importaciones reales. Resolver
   lectura y posicion en un IWAD de solo lectura en RAM. Ningun acceso
   directo a disco, IRQ, BAR ni DMA desde el juego.
5. **Primera partida.** El contrato de [DoomGeneric](https://github.com/ozkl/doomgeneric)
   sirve de referencia para inicializar, entregar cuadros, leer teclas,
   consultar milisegundos y dormir. Arrancar con teclado y dibujo por CPU.
   Dejar sonido, guardado y aceleracion para perfiles posteriores.

Un ejemplo de presupuesto es un cuadro XRGB de 320 por 200, 256000 B
sin alineacion. Dos cuadros separados a paginas de 4096 B ocupan
126 paginas (504 KiB). Esta cuenta no incluye contenido, motor ni
escalado. Medir antes de reservar. No ampliar Ring 0 para financiarlo.

Aceptar la prueba al entrar en una partida, moverse, pausar, cambiar de
espacio, volver y salir sin perder el escritorio ni conservar concesiones.
Medir tiempo de cuadro, latencia de entrada y memoria maxima en QEMU.
Ningun resultado de este juego concede permisos fisicos ni congela la ABI.
