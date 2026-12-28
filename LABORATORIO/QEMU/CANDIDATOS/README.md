# Carriles no incorporados a OFICIAL

| Area | Estado comprobado | Motivo de exclusion |
| --- | --- | --- |
| [MASTER CPU / sondas 0.2](../Doc/Arquitectura/CIERRE-V1.md) | 0.2.9 QEMU | SONDA20 pendiente METAL; propiedad del grupo no demostrada |
| [DTE 0.3](../Doc/Arquitectura/ARENA-DTE-03.md) | 0.3.4 HOST; reserva fisica separada | No programar DMA integrado ni declarar drenaje |
| [Escritorio Grafito-BMO](../Reports/grafito-bmo-shell.json) | 0.1.12 QEMU | Raster nativo separado, no escritorio completo de unified |
| [REDZ](../REDZ/README.md) | 0.5.1; HOST y QEMU por bancos | Politica y transporte separados, sin red integrada en este ELF |
| [DOOM](../Doc/Ring3/PRIMER-JUEGO.md) | QEMU por perfil | No incluido en unified |
| [Audio](../Doc/Ring3/AUDIO.md) | Bancos HOST/QEMU | No integrado en este ELF |
| [Otras sondas e historico](../Reports/README.md) | Segun informe | Se conservan fuentes, datos y evidencia para reproducibilidad |

El perfil unified es una clausura de compilacion, no un borrado. Ring 0
contiene 133 fuentes de otros perfiles fuera de esta clausura; Ring 3
contiene otros componentes que no se enlazan aqui. No desactivar el banco
ni mover esos archivos hasta que el verificador de su perfil lo permita.

[Preparacion METAL por anillos y REDZ](METAL/README.md).
