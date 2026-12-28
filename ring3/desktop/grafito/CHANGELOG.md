# GRAFITO-BMO / versiones independientes de BMO y Grafito Linux

Cada corte documenta motivo, cambio, evidencia y alcance. No confundir
version visual con hardware, composicion acelerada ni metal.

| Version | Motivo y cambios | Evidencia |
|---|---|---|
| 0.1.0 | Portar identidad visual sin DRM/KMS: barra, nueve espacios, dock, paneles, fuentes de 16 px | d8ea7b5, QEMU CPL3, lector 6339 B |
| 0.1.1 | Refinar con macOS: aurora estatica, capas de controles y contenido, sombras, iconos individuales, cierre real | QEMU, lector 6847 B, pila 336 B, fuente 16 px y clic de cierre comprobado |
| 0.1.2 | Separar centro de control como panel flotante sobre escritorio, estados alineados y boton toggle/cierre | QEMU, lector 6887 B, pila 336 B; abrir/cerrar y conservar espacio comprobados |
| 0.1.3 | Respuesta al cursor en menu, controles y dock; menu Grafito abre Sistema; repintado en bandas | QEMU, lector 7159/7168 B, pila 352 B, hover y clic reales comprobados |

| 0.1.4 | Paleta grafito, cabecera centrada, cierre coral a la izquierda, cierre exterior, version visible; estado y tema separados del dibujo; mezcla directa del pixel | QEMU, lector 7123/7168 B, pila 328 B, clic real y capturas |

| 0.1.5 | Configuracion real de fondo y dock por clic/atajo, cuatro combinaciones de sesion; diccionario de filas tipograficas sin perdida, iconos simplificados | QEMU, lector 7102/7168 B, pila 352 B, teclado y cuatro clics con flags/pixeles cotejados |

| 0.1.6 | Banco separado de dos clientes CPL3, foco, arrastre, copia de superficie y retiro; rechazo de handle caduco y fallo controlado recuperable | QEMU, 5872/7168 B, pila 464 B, 288 filas en arrastre; A conserva estado al cerrar y recuperar B |

| 0.1.7 | Puntero propio de 20 px, contorno contextual, halo de clic finito y F8 movimiento reducido; cache RGB24 sin perdida | QEMU: shell 7156 B, ventanas 6608 B; 32 filas por pulso, dos vencimientos y reposo sin cuadros |

| 0.1.8 | Poligono propio sobremuestreado, cobertura parcial de borde y halo; cursor de cuatro direcciones durante arrastre | QEMU: shell 7132 B, ventanas 6944 B; clic, arrastre y pixel interpolado, sin modificar Ring 0 |

| 0.1.9 | Minimizar/recuperar desde un dock funcional, miniatura de superficie real en dos fases y boton amarillo; F8 sin efecto | QEMU, 7116/7168 B, misma generacion/estado; clic en espacio oculto sin entrega |

| 0.1.10 | Tercer control verde y F6: maximizar/restaurar geometria; hitbox ampliado, dock centralizado, combinacion con minimizar/recuperar | QEMU, lector 7064/7168 B; posicion, cliente y secuencia cotejados |

| 0.1.11 | Atlas vectorial propio de cuatro iconos, dock a 32 px y clientes a 16 px, efecto clicable | QEMU: shell 7136 B, ventanas 7164 B; pixeles y ajustes cotejados |

| 0.1.12 | Productor, transporte y render de ventanas separados; perfil raster CPL3 adicional con recuperacion de generacion y escena compacta | HOST 3/3, QEMU: shell 7136 B, ventanas 7104 B, raster 7052 B; misma imagen RGB tras fallo |

Referencias oficiales: [Diseno para macOS](https://developer.apple.com/design/human-interface-guidelines/designing-for-macos),
[Materiales](https://developer.apple.com/design/human-interface-guidelines/materials),
[Escritorio, barra y Dock](https://support.apple.com/guide/mac-help/desktop-menu-bar-and-dock-mchlws12345m2/mac).
Se adapta la jerarquia, no se ejecuta Liquid Glass, blur ni recursos de Apple.
La aurora se calcula por fila solo al repintar; no hay animacion o polling.

Siguiente: 0.1.x ergonomia y paneles reales; 0.2.x salida grafica
nativa de mayor resolucion, sin DRM/KMS; 0.3.x superficies y ventanas
de aplicaciones. Validar cada frontera antes de aumentar capacidad.
