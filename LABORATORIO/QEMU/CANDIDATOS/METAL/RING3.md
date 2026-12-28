# Ring 3: usuarios y escritorio

- [Clausura unified](../RING3.md): nueve fuentes, entrada y driver.
- [Archivos fuente](../../ring3/README.md), [escritorio](../../ring3/desktop/README.md).
- Terminal y Cabina viven en desktop/apps; Grafito y render se mantienen separados.
- [Puerta de componentes](../../SQGrafo/component_gate.py): Terminal, Grafito, REDZ por perfiles.
- No sumar coberturas de distintos ELF como si fueran un arranque integrado.
- Primero contrato de IPC con identidad local y reloj monotono, despues servicios de red/applicaciones.
