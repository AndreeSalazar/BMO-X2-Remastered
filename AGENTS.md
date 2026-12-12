# Trabajo en BMO-X2 Remastered

- Este arbol es un reinicio de Ring 0. BMO-X2 queda como referencia y evidencia;
  no se copia su codigo ni se heredan sus nodos.
- Ring 0 usa CASM como emisor del producto: fuente, IR, verificador y manifiesto.
  ASM x86-64 solo en el nucleo congelado: entrada, GDT/IDT, CR/MSR, SYSCALL y
  cambio de contexto, con limite de 4096 bytes, hash y caso negativo.
- CASM aun no emite el perfil K0. Mientras madura, un prototipo ASM puede probar
  un mecanismo, pero no se declara producto CASM.
- No C ni Rust dentro de Ring 0. LLVM no compila Ring 0; solo puede enlazar el
  ELF si hace falta.
- Ring 0 es minimo: entrada, CPU, memoria, excepciones, ABI y tiempo. Un modulo
  entra solo cuando un servicio de Ring 3 lo exige y hay evidencia.
- Drivers, archivos, red, audio y UI viven en Ring 3.
- Presupuesto: codigo <= 8192 bytes y datos <= 16384 bytes. Un modulo <= 2048
  bytes salvo la entrada, <= 512. Crecer exige decision del propietario y medida.
- NASM 3.02 ensambla. Python y Capstone verifican el binario. El verificador no
  confia en la fuente: lee los bytes y rechaza instrucciones fuera del contrato.
- Cada modulo declara fuente, binario, hash, bytes, instrucciones permitidas,
  evidencia y caso negativo en kernel/manifest.json.
- Estados: diseno < host < qemu < metal < congelado. Solo metal o congelado
  cuentan como funciona; QEMU nunca se llama metal.
- Fuentes ASCII. Prosa en castellano sin acentos. Identificadores en ingles.
- No se publica un byte sin verificador, manifiesto y evidencia reproducible.
