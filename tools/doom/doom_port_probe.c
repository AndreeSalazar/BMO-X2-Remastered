/* Servicios de prueba reproducibles, no reloj ni teclado fisicos. */
#include "doom_port.h"

enum { PIXELS=BMO_DOOM_WIDTH*BMO_DOOM_HEIGHT };
#define SURFACE ((uint32_t *)0x430000)
#define FRAME ((volatile uint32_t *)0x420000)
#define STATE (*(struct fixture *)0x42e100)

struct fixture {
    uint64_t clock;
    uint32_t waits, key_index, frames, accept;
};

uint64_t bmo_doom_time_ms(void) { return STATE.clock; }

void bmo_doom_wait_ms(uint32_t ms)
{
    ++STATE.waits;
    STATE.clock+=ms;
}

uint32_t bmo_doom_take_key(void)
{
    static const uint32_t events[]={0x1ad,0xad,0x400,0x100,0};
    unsigned i=STATE.key_index;
    return i<sizeof(events)/sizeof(*events) ? events[STATE.key_index++] : 0;
}

int bmo_doom_present(const uint32_t *pixels)
{
    if (!STATE.accept || pixels!=SURFACE)
        return 0;
    for (unsigned i=0;i<PIXELS;++i)
        if (pixels[i]!=(i^0x00abcdefU))
            return 0;
    ++STATE.frames;
    return 1;
}

static int clock_test(void)
{
    STATE.clock=UINT32_MAX-2U;
    DG_Init();
    if (DG_GetTicksMs()!=UINT32_MAX-2U)
        return 0;
    DG_SleepMs(0);
    DG_SleepMs(10);
    if (DG_GetTicksMs()!=7 || STATE.waits!=1)
        return 0;
    --STATE.clock;
    if (DG_GetTicksMs()!=7)
        return 0;
    STATE.clock+=5;
    return DG_GetTicksMs()==11;
}

static int key_test(void)
{
    int pressed=-1;
    unsigned char key=0;
    if (DG_GetKey(0,&key) || DG_GetKey(&pressed,0) || STATE.key_index ||
        !DG_GetKey(&pressed,&key) || pressed!=1 || key!=0xad ||
        !DG_GetKey(&pressed,&key) || pressed!=0 || key!=0xad)
        return 0;
    return !DG_GetKey(&pressed,&key) && !DG_GetKey(&pressed,&key) &&
        !DG_GetKey(&pressed,&key) && pressed==0 && key==0xad && STATE.key_index==5;
}

static int panel_test(void)
{
    const char *title=bmo_doom_title();
    if (*title)
        return 0;
    DG_SetWindowTitle("Free\ndoom");
    if (title[0]!='F' || title[4]!='?' || title[8]!='m' || title[9])
        return 0;
    char long_title[70];
    for (unsigned i=0;i<sizeof(long_title)-1;++i)
        long_title[i]='Z';
    long_title[sizeof(long_title)-1]=0;
    DG_SetWindowTitle(long_title);
    if (title[62]!='Z' || title[63])
        return 0;
    DG_SetWindowTitle(0);
    if (*title || title[62])
        return 0;

    DG_DrawFrame();
    DG_ScreenBuffer=SURFACE;
    for (unsigned i=0;i<PIXELS;++i)
        SURFACE[i]=i^0x00abcdefU;
    DG_DrawFrame(); /* Compositor ocupado. */
    STATE.accept=1;
    DG_DrawFrame(); /* Se revisan todos los pixeles. */
    SURFACE[PIXELS-1]^=1U;
    DG_DrawFrame(); /* Una diferencia al final no es publicable. */
    return STATE.frames==1 && bmo_doom_dropped_frames()==3;
}

unsigned doom_port_probe(unsigned step,unsigned op,unsigned mode)
{
    if (op==6 || op==7)
        return step>=475;
    if (op!=8 || step>=64)
        return 1;
    if (step)
        return 0;
    if (mode || !clock_test() || !key_test() || !panel_test())
        return 1;

    volatile uint32_t *clear=SURFACE;
    for (unsigned i=0;i<PIXELS;++i)
        clear[i]=0;
    unsigned frames=STATE.frames, dropped=bmo_doom_dropped_frames();
    /* El banco toma la pagina de estado de la superficie prestada.
     * No se publica ese estado junto al recibo.
     */
    volatile uint32_t *scratch=(volatile uint32_t *)0x42e000;
    for (unsigned i=0;i<2048;++i)
        scratch[i]=0;
    FRAME[0]=0x003f80c0;
    FRAME[1]=frames;
    FRAME[2]=dropped;
    return 0;
}
