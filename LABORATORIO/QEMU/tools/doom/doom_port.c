/* Seis callbacks del cliente, sin syscalls ni sondeo en este adaptador. */
#include "doom_port.h"

struct port_state {
    uint64_t last_ms;
    uint32_t dropped;
    char title[BMO_DOOM_TITLE_BYTES];
};

#ifdef BMO_DG_FIXTURE
#ifndef BMO_DG_STATE_ADDR
#define BMO_DG_STATE_ADDR 0x42f000
#endif
#define port (*(struct port_state *)BMO_DG_STATE_ADDR)
#else
static struct port_state port;
#endif

void DG_Init(void)
{
    port.last_ms=bmo_doom_time_ms();
    port.dropped=0;
    for (unsigned i=0;i<BMO_DOOM_TITLE_BYTES;++i)
        port.title[i]=0;
}

uint32_t DG_GetTicksMs(void)
{
    uint64_t now=bmo_doom_time_ms();
    if (now>port.last_ms)
        port.last_ms=now;
    return (uint32_t)port.last_ms;
}

void DG_SleepMs(uint32_t ms)
{
    if (ms)
        bmo_doom_wait_ms(ms);
}

int DG_GetKey(int *pressed,unsigned char *key)
{
    if (!pressed || !key)
        return 0;
    uint32_t event=bmo_doom_take_key();
    if (event>0x1ff || !(unsigned char)event)
        return 0;
    *pressed=(int)(event>>8);
    *key=(unsigned char)event;
    return 1;
}

void DG_DrawFrame(void)
{
    if (!DG_ScreenBuffer || bmo_doom_present(DG_ScreenBuffer)!=1) {
        if (port.dropped!=UINT32_MAX)
            ++port.dropped;
    }
}

uint32_t bmo_doom_dropped_frames(void) { return port.dropped; }

void DG_SetWindowTitle(const char *title)
{
    unsigned i=0;
    if (title)
        for (;i<BMO_DOOM_TITLE_BYTES-1 && title[i];++i) {
            unsigned char c=(unsigned char)title[i];
            port.title[i]=(c>=' ' && c<='~') ? (char)c : '?';
        }
    for (;i<BMO_DOOM_TITLE_BYTES;++i)
        port.title[i]=0;
}

const char *bmo_doom_title(void) { return port.title; }
