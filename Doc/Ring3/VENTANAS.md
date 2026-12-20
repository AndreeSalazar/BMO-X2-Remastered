# Ventanas de BMO en Ring 3

## Texto: primer marco nativo

`python -B -m tools text_live --show` abre el banco Q35. F4 entrega el
teclado a Texto y Esc lo retira sin cerrar ni borrar la edicion.
El marco cian indica foco real; sin foco baja a morado. Barra y contenido
se pintan aparte. Una edicion actualiza 32 filas; cambiar el foco
actualiza el marco entero (94 filas). No hay codigo ni arte de COSMIC.

`python -B -m tools text_live` verifica los colores del marco, el titulo,
la seleccion, el rechazo de escritura sin foco y los flancos USB.
Se verifica que el supervisor solo cambia el inmediato del limite RX
existente, sin modificar el controlador, las paginas ni las llamadas.

## Integracion con Escritorio

1. Reutilizar el compositor y la ruta de superficies de aplicaciones.
   El compositor decide marco, orden y foco; Texto conserva su contenido.
   No agrandar el lector directo para meter el escritorio y las apps.
2. Validar dos apps en el mismo arranque: cambiar con Super + teclado
   numerico, escribir en la otra y volver a Texto con su seleccion intacta.
   Arrastrar el marco o perder foco no debe producir escritura.
3. Con ese contrato, integrar CABINA y el espacio de juego; despues
   añadir ajuste a bordes y atajos. Mantener el cursor Menta como base;
   BreezeX debe seguir siendo una opcion externa, sin incrustar sus
   recursos en la imagen oficial.

Referencias de diseno: [COSMIC](https://system76.com/cosmic) para marco
y acentos; [Orbital](https://github.com/redox-os/orbital) para separar
cliente y compositor; [i3](https://i3wm.org/screenshots/) para espacios.
