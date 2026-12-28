/* Adaptador DoomGeneric y contratos de servicios de Ring 3. */
#ifndef BMO_DOOM_PORT_H
#define BMO_DOOM_PORT_H
#include <stdint.h>

enum { BMO_DOOM_WIDTH=640, BMO_DOOM_HEIGHT=400, BMO_DOOM_TITLE_BYTES=64 };

/* Contratos pendientes de conectar al servicio real, sin autoridad de disco.
 * Clock: ms monotono, 64 bits. Wait: ceder hasta el plazo, sin sondeo.
 * Key: cero o codigo Doom en bits 0..7, bit 8 pulsado; consumir una vez.
 * Present: XRGB8888 compacto; aceptar (1) solo tras consumir/copiar.
 * El compositor no conserva el puntero ni publica cuadros parciales.
 */
uint64_t bmo_doom_time_ms(void);
void bmo_doom_wait_ms(uint32_t ms);
uint32_t bmo_doom_take_key(void);
int bmo_doom_present(const uint32_t *pixels);

void DG_Init(void);
void DG_DrawFrame(void);
void DG_SleepMs(uint32_t ms);
uint32_t DG_GetTicksMs(void);
int DG_GetKey(int *pressed,unsigned char *key);
void DG_SetWindowTitle(const char *title);

const char *bmo_doom_title(void);
uint32_t bmo_doom_dropped_frames(void);

#ifdef BMO_DG_FIXTURE
#ifndef BMO_DG_BUFFER_ADDR
#define BMO_DG_BUFFER_ADDR 0x42e000
#endif
#define DG_ScreenBuffer (*(uint32_t **)BMO_DG_BUFFER_ADDR)
#else
extern uint32_t *DG_ScreenBuffer;
#endif

#endif
