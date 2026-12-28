# Memoria temprana

En [unified](../../Doc/Arquitectura/UNIFICADO.md#memoria-y-coste) el perfil de
puente crece a 30 paginas. Los marcos 25 a 28 se reservan para dos
pilas y dos prestamos de Ring 3. La RX auxiliar se mueve a 29. Las DTE
y ambos marcos DMA mantienen su posicion. Los primeros 1024 B de la
reserva de pila BSP alojan dos bloques FX fuera de los marcos activos.

En [servicios](../../Doc/Ring3/SERVICIOS.md#marcos) se reservan 17 paginas
para la imagen y cuatro del mapa de RAM util. Los prestamos son de CPU y
solo la instancia vigente puede leer el suyo. La baja retira la vista y
borra dos marcos antes de permitir el siguiente uso.

El [perfil de entrada con IPC](../../Doc/Dispositivos/ENTRADA-IPC.md) reserva 23
paginas. El driver usa los marcos 12 y 14. La cola de AMD-Vi pasa al 15
para inicializar el RID descubierto sin escribir en la carga Rust.
Los marcos adicionales
19, 20 y 21 cubren codigo del lector, pila del lector y segundo DMA.
El marco 22 es RX supervisor para el inventario, el reloj y las IRQ. Las ventanas
virtuales supervisoras H+15 y H+16 paginas apuntan a xAPIC y HPET
con UC y NX. No confundir esos alias con los marcos fisicos 15 y 16.
Solo input_bridge reserva 26 paginas bajo 4 GiB, base maxima 0xfffe6000.
Los marcos 16 a 19 contienen las 512 DTE sin vista posterior a CR3.
La PT de E/S en 20 conserva H[14]. DMA inicial 21, lector 22, pila 23,
reserva DMA 24 y auxiliar RX 25. Los marcos 0 a 15 no se desplazan.
El coste adicional es de 12288 B de datos de Ring 0, sin ampliar CPL3.
La tabla siguiente corresponde a la imagen general y USB aislado.

Estado `qemu`. Un BSP, IF=DF=0 durante la instalacion. La entrega confiable de Limine debe
reservar diecinueve paginas contiguas bajo 4 GiB desde una base fisica
alineada y distinta de cero. El kernel verifica la base virtual fija,
WP y NXE activos, y PCIDE, PGE y LA57 inactivos. Ante un perfil rechazado
emite M y para antes del cambio de CR3. El framebuffer deja de estar
mapeado tras la marca. No se reclaman marcos del cargador.

Las paginas se numeran desde la base de imagen. H = 0xffffffff80000000.
Cada indice de H representa un desplazamiento de 4096 bytes.

| Marco | Uso | Pagina virtual tras CR3 |
|---|---|---|
| 0 | NASM RX | H[0] |
| 1 | Solicitudes inactivas, GDT, IDT, TSS, diario, plazos, concesiones y estado FX RW/NX | H[1] |
| 2, 3, 4 | IST1, BSP, IST2 RW/NX | H[5], H[3], H[7] |
| 5 a 8 | PML4 y rama supervisora | Sin vista virtual |
| 9 a 11 | Rama de usuario | Solo la PT final en H[11] RW/NX supervisor |
| 12 | Cliente ABI o primera pagina del servicio, RX | 0x400000 en ABI o 0x403000 en USB |
| 13 | Pila A o del driver RW/NX | 0x402000 |
| 14 | Pila B en perfil ABI o cola de comandos AMD-Vi | 0x402000 solo en B |
| 15 | Driver Rust RX | 0x404000 solo en USB |
| 16, 17 | Tabla de dispositivos y tabla de E/S | Solo la segunda en H[14] supervisor en USB |
| 18 | Transferencias del driver RW/NX | 0x405000 e IOVA 0x1000 solo en USB |

Las guardas H[2], H[4], H[6] y 0x401000 quedan ausentes. Antes del
cambio, RDI recorre exactamente 3584 qwords desde el marco 5, con
DF limpio. En el perfil ABI, Ring 0 solo modifica la entrada 2 de la
ultima PT para sustituir la pila, con recarga de CR3 antes de IRETQ.
El BSP es el unico escritor de software. La CPU puede marcar acceso
y suciedad. El banco verifica todos los demas bits y las entradas vacias.

El limite autorizado de 32 KiB cubrio estado, tres pilas y cuatro tablas.
La rama baja suma 12 KiB hasta 44 KiB. En USB el limite sube a 56 KiB
con dos tablas nuevas y la cola sobre el marco 14. El perfil USB sustituye el codigo ABI del marco
12 antes de arrancar. La direccion 0x400000 queda ausente en CPL3. Las cinco paginas MMIO de [USB](../../Doc/Dispositivos/USB-Q35.md)
usan direcciones virtuales adicionales, sin sumar RAM de la imagen. Pendientes el inventario
general de marcos, su reciclaje y la concurrencia.
