# Sonda 21. Control negativo de acuse anterior en doce CPU

Candidato independiente del perfil 06, sin driver ni PCI/DMA. La fuente
se reconstruye mediante overlay explicito: el acuse permanece en 1 en vez
de 2, una sola diferencia de codigo respecto al ELF normal sellado. Dos
leyendas distinguen el control. No se modifica el CORE ni la Sonda 06.
No equivale a una baja de driver real, ni a una prueba de epoch persistente.

Banco: [informe](../../Reports/cpu21.json), dos enlaces iguales, caso normal
09 y dos rechazos 08, con 12 hilos y pagina retirada pero acuses anteriores.
El mismo ELF de control se verifica al elegir opcion 13 en la copia del
menu FAT32. Capturas [menu](../../Reports/cpu21-menu.png) y
[panel](../../Reports/cpu21.png). 3404 B RX criticos, 49152 B RW.

Instalada opcion 13 con autorizacion del propietario. [Recibo](../../Reports/cpu21-install.json)
con 17 huellas y respaldo de 16 archivos anteriores; entry.elf conserva SHA original.
La primera escritura concluyo pero el cierre del recibo omitio el entry
independiente; se cotejo todo y se respaldo ese archivo intacto despues.

Seleccionar manualmente **13 - SONDA 21 - CPU acuse anterior - rechazo esperado**.
Fotografiar el panel completo. Se espera fase 08, MP FFF/FFF, FASE ACUSE 1/C,
BAJA ERROR FFF/50. Un rechazo en otra fase no acredita este control. No
reiniciar dispositivos. La prueba termina intencionalmente y no recicla
la pagina de prueba. Mantener los seis bloqueos de cierre integrado.

## Resultado visual 28 dic 2026
Fase 08, 12 acuses, mascara FFF, error 50. Rechazo deliberado confirmado.
[Recibo](../../Reports/cpu21-metal-20261228.json), 17 huellas cotejadas
tras arranque. Cierre del diagnostico local, no de la integracion de drivers.

