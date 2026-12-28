# LABORATORIO - candidato integrado de BMO-X2_R

Esta carpeta contiene la frontera de fuentes efectivas de la imagen
unified, no copias de las fuentes ni una nueva imagen instalada.

- [Ring 0](RING0.md): 25 archivos identificados por el depfile NASM y el linker.
- [Ring 3](RING3.md): 9 fuentes del driver, lector y servicios del ELF.
- [Candado de fuentes](sources.lock.json): ruta, SHA-256 y hash del ELF.
- [Candidatos separados](CANDIDATOS.md): no incorporados a este ELF.

La clausura contiene 3446 lineas de los 18151 de kernel (25/158 archivos)
y 1249 de las 17161 de ring3 (9/147 archivos). Los archivos completos
pueden incluir ramas condicionales; no son lineas ejecutadas.

El CORE tiene 8164 B RX y 69632 B de datos. El ELF tiene 87016 bytes
incluidos clientes, cabeceras y segmentos; no confundir con codigo RX.
El candidato tiene evidencia QEMU registrada y no es una entrega de METAL.

## Verificar

Desde la raiz: `python -B -m LABORATORIO.QEMU.verify` reconstruye dos veces mediante
el verificador de unified, coteja dependencias y huellas, y usa un banco
temporal. No arranca QEMU ni modifica el medio.

`python -B -m LABORATORIO.QEMU.verify --stage` deja solo un ELF y su recibo en
build/candidate-qemu/. No instala A:, no sobrescribe una imagen distinta y no
combina perfiles separados. El README y el cierre conservan la autoridad.

## Regla de admision

Excluido del perfil integrado no significa inutil. Las sondas, contratos,
pruebas y aplicaciones de laboratorio deben quedar en sus rutas fuente.
Toda promocion a OFICIAL METAL exige integracion real, prueba del mismo ELF,
presupuesto, controles negativos y actualizar este candado de forma
deliberada. La carpeta no puede promover un resultado de QEMU a METAL.
