# OFICIAL - solo METAL

Aqui se admiten revisiones historicas comprobadas en el Ryzen por foto,
ELF observado y clausura de fuentes con SHA-256. Los archivos originales
se conservan en su revision Git; no se promueve una revision distinta.

- [METAL](METAL.md): catalogo de 14 sondas admitidas, alcance y limites.
- [Candado](metal.lock.json): exactamente 210 referencias de fuente por
  perfil, 118 versiones unicas. 52 coinciden con el arbol actual;
  66 son revisiones anteriores, no se sustituyen por codigo nuevo.
- FUENTES-METAL.zip: exportacion reproducible de las fuentes historicas
  por perfil, 241197 bytes; no contiene ELF ni ejecutables.
- [ARRANQUE PRINCIPAL](ARRANQUE_PRINCIPAL.md): puerta unica de producto,
  todavia pendiente de prueba fisica integrada.
- [LABORATORIO QEMU](../LABORATORIO/QEMU/README.md): unified, escritorio,
  red y demas candidatos fuera de OFICIAL.

Desde la raiz, ejecutar python -B -m OFICIAL.verify --export.
El verificador lee las fotos y las revisiones Git locales, verifica el
ELF observado y cada fuente; no toca el disco de arranque ni QEMU.
No interpreta la presencia de 14 sondas como un unico sistema integrado.
