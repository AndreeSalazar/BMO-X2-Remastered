# Trabajo en ORQUESTADOR

- Este arbol es un reinicio de Ring 0. BMO-X2 queda como referencia y evidencia;
  no se copia su codigo ni se heredan sus nodos.
- ORQUESTADOR es la secuela independiente de BMO-X. NASM x86-64 ensambla todo
  Ring 0. La imagen de destino arranca desde UEFI y tiene ABI propio.
- Aplicar [Rule-RING0](Doc/Rule-RING0.md). Verificar dependencias, escrituras,
  sitios especiales, destinos y limites sobre la imagen enlazada.
- El subconjunto critico de entrada, GDT/IDT, CR/MSR, SYSCALL y cambio de
  contexto tiene hasta 4096 bytes dentro del presupuesto de codigo global.
- No C ni Rust dentro de Ring 0. LLVM no compila Ring 0; solo puede enlazar el
  ELF si hace falta.
- Ring 0 es minimo: entrada, CPU, memoria, excepciones, ABI y tiempo. Un modulo
  entra solo cuando un servicio de Ring 3 lo exige y hay evidencia.
- Drivers, archivos, red, audio y UI viven en Ring 3.
- Toda autoridad de Ring 3 sobre recursos pasa por handles acotados y
  revocables. El ABI carece de root, permiso global y bypass por identidad.
- Presupuesto: codigo <= 8192 bytes y datos <= 57344 bytes. Un modulo <= 2048
  bytes salvo la entrada, <= 512. Crecer exige decision del propietario y medida.
  input_bridge en Q35 admite 69632 bytes por las tres paginas DTE adicionales.
  Solo usb13 admite 200704 bytes de datos por las 35 paginas DTE adicionales
  del inventario Ryzen 5 5600X. Ver Doc/Metal/SONDA-13.md. La excepcion no
  habilita DMA fisico. input_pair, usb11 y usb12 conservan 57344 bytes.
- NASM 3.02 ensambla. Python y Capstone verifican el binario. El verificador no
  confia en la fuente: lee los bytes y rechaza instrucciones fuera del contrato.
- Cada modulo declara fuente, binario, hash, bytes, instrucciones permitidas,
  evidencia y caso negativo en kernel/manifest.json.
- Estados: diseno < host < qemu < metal < congelado. Solo metal o congelado
  cuentan como funciona; QEMU nunca se llama metal.
- Fuentes ASCII. Prosa en castellano sin acentos. Identificadores en ingles.
- 1000 lineas por defecto. Solo una justificacion individual registrada
  permite superar el umbral sin tope fijo. Separar responsabilidades,
  declarar utilidad, coste y caso negativo. Ver Doc/SEMAFOROS.md.
- Verde exige evidencia del perfil. Amarillo declara incertidumbre y
  rojo bloquea el uso afectado. No deducir vatios ni grados de CPU o TDP.
- No se publica un byte sin verificador, manifiesto y evidencia reproducible.

## Continuidad con SUPER GRAFO

- Al iniciar y al terminar, ejecutar `python -B SQGrafo/sync.py` desde la raiz del taller (LABORATORIO/QEMU).
  Revisar las marcas con vigencia revisar o ausente contra las fuentes.
- Al cambiar el siguiente paso, usar `python -B SQGrafo/sync.py --next "paso verificable" --path ruta`.
  Guardar solo contexto tecnico. El gancho post-commit local actualiza el estado.
- Ver SQGrafo/README.md. Si falta SUPER GRAFO, seguir con Git y Reports.
  Una alerta del grafo es una pista. La evidencia de cada perfil manda.
