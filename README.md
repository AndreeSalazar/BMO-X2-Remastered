<p align="center"><img src="LABORATORIO/QEMU/Doc/Assets/bmo-avatar.png" width="210" alt="BMO"></p>

# BMO-X2_R | Bare Metal Orquestador

Sistema operativo independiente x86-64 para AMD Ryzen. Dos carriles
fisicamente separados: ningun resultado QEMU se presenta como METAL.

| Carril | Estado | Entrada |
| --- | --- | --- |
| **OFICIAL** | 14 sondas METAL con alcance individual | [Catalogo](OFICIAL/README.md) |
| **LABORATORIO/QEMU** | Taller editable, Ring 0, Ring 3, REDZ, HOST y Grafito | [Documentacion completa](LABORATORIO/QEMU/README.md) |
| **ARRANQUE PRINCIPAL** | Pendiente de integracion fisica | [Puerta de admision](OFICIAL/ARRANQUE_PRINCIPAL.md) |

La arquitectura, evidencia y hoja de ruta originales estan en el
[README del taller](LABORATORIO/QEMU/README.md) y la [referencia en castellano](LABORATORIO/QEMU/REFERENCE.es.md).
No existen kernel/ ni ring3/ en la raiz. Los fuentes del laboratorio se
mantienen juntos para conservar sus dependencias. OFICIAL conserva las
revisiones exactas probadas, no una mezcla de sondas.

## Gestion de carpetas

[LABORATORIO/GESTION](LABORATORIO/GESTION/README.md) contiene la jerarquia
virtual de SUPER GRAFO. Ejecutar `.\BMO.ps1 gestion` para ver los grupos
y cruces, o `.\BMO.ps1 gestion --personalizar` para cargar el perfil local.
Para Explorer ejecutar `.\BMO.ps1 gestion --explorer` y abrir el acceso
local BMO - EXPLORER en la raiz. Las fuentes conservan sus rutas.

## Verificar desde la raiz

- `python -B -m OFICIAL.verify --export`: cotejar las fuentes METAL.
- `.\BMO.ps1 dependencies`: verificar el mapa del laboratorio.
- `.\BMO.ps1 closure`: reconstruir el cierre QEMU registrado.
- `cd LABORATORIO/QEMU`: ejecutar las herramientas y scripts existentes
  desde su nueva raiz, incluida `.\Sistema\Iniciar.ps1`.

Ninguno de los verificadores instala un sistema en A:. La licencia original
[Apache 2.0](LICENSE) y [NOTICE](NOTICE) permanecen en la raiz.
