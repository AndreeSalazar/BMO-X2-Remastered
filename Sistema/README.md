# Usar BMO-X2_R

Desde PowerShell, en la raiz de este repositorio con el entorno de
[desarrollo](../Doc/README.md) preparado, elige una sesion de QEMU Q35.
El lanzador usa las herramientas existentes. No instala nada en el USB.

## Escritorio

    .\Sistema\Iniciar.ps1 Escritorio

[Arranque_Principal](../kernel/boot/arranque_principal.conf) abre
[Guion](../Doc/Ring3/GUION.md) y [Barras](../Doc/Ring3/VENTANAS.md).
Usa el teclado y el [puntero](../Doc/Ring3/PUNTERO.md) virtuales.
Prueba el cambio de foco y la edicion. No dependas de que el texto
sobreviva al cierre de QEMU. La terminal no esta acreditada en este perfil.

## DOOM

    .\Sistema\Iniciar.ps1 Doom

El [juego](../Doc/Ring3/PRIMER-JUEGO.md) arranca por separado en Ring 3.
Usa teclado y raton virtuales. Dispara con Ctrl o el boton izquierdo.
La [salida de audio](../Doc/Ring3/AUDIO.md) de este modo usa Windows.
El [ensayo AC97](../Reports/doom-ac97-live.json) es independiente.

## Comprobacion automatica

    .\Sistema\Iniciar.ps1 Comprobar

Ejecuta en orden el escritorio y el juego sin abrir ventanas. Comprueba
las aplicaciones, entrada USB virtual, imagen y audio PCM. Si falla una
prueba, se detiene. No comprueba los altavoces ni el USB de la placa.

## Hardware real

La [SONDA 14](../Doc/Metal/SONDA-14.md) del menu manual mide AMD-Vi.
No abre el escritorio. Consulta [Actualizaciones](../Actualizaciones/README.md)
antes de elegir una prueba fisica. Conserva tu sistema habitual para trabajar.
