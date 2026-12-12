# Tiempo y reanudacion

Estado `qemu`. El cliente necesita dejar la CPU mientras otro servicio
produce una senal. WAIT usa ticks del TSC del BSP, sin conversion a tiempo
civil. CPUID comprueba TSC y cada lectura queda entre LFENCE. Se calcula
la diferencia de 64 bits desde el inicio. IF y DF quedan a cero.

| Plazo del receptor | Accion |
|---|---|
| 0 | Consulta inmediata |
| 1 a 4096 | Sondeo de hasta 65536 lecturas. Si el reloj queda detenido, parada X |
| 4097 a 1000000000 | Suspender el receptor y arrancar el emisor |
| Mayor | invalid_argument antes de suspender |

El banco prueba 4096, 1000000001 y 1000000000. A registra su espera
antes de arrancar B. B senala, guarda su propio contexto y reanuda A.
Si el intervalo ya alcanzo el plazo, prevalece timeout. En este perfil
el emisor es la unica fuente y el plazo largo se evalua al senalar.
Si B nunca coopera, falta una IRQ que garantice el vencimiento autonomo.

Cada contexto conserva 40 bytes del marco IRETQ y once registros enteros
en 88 bytes adicionales. A usa el extremo superior de la pila BSP y B
empieza 512 bytes mas abajo. RAX y RDX devuelven el resultado. RCX y R11
son volatiles. El verificador compara los registros, orden de restauracion
y direcciones de las pilas. Se recarga CR3 con el marco privado de cada
tarea antes de reanudar. Ambas usan el mismo texto RX fijo.

Fases del banco. 0 inicial, 1 receptor suspendido, 2 emisor suspendido,
3 emisor reanudado tras #PF del receptor. El monitor lee la fase, los
intervalos y las dos pilas. Los ticks varian entre corridas.
El perfil excluye SIMD, preempcion, otros nucleos y clientes arbitrarios.
