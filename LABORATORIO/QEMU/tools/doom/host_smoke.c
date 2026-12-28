/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Banco de anfitrion. El invitado BMO-X2_R no enlaza este archivo. */
#include <stdio.h>
#include <stdint.h>
#include "doomgeneric.h"
#include "doomkeys.h"
#include "doomstat.h"
#ifdef BMO_MEMORY_WAD
#include "wad_bridge.h"
#include "wad_host.h"
#include "wad_span.h"
#endif

static uint32_t virtual_ms;
static unsigned frames, changes, sent;
static uint32_t last_digest;
static int start_tic = -1;
static fixed_t start_x, start_y;

void DG_Init(void) {}

void DG_SleepMs(uint32_t ms)
{
    virtual_ms += ms;
}

uint32_t DG_GetTicksMs(void)
{
    return virtual_ms;
}

void DG_SetWindowTitle(const char *title)
{
    (void)title;
}

int DG_GetKey(int *pressed, unsigned char *key)
{
    static const int at[] = {4, 52, 64, 82};
    if (gamestate != GS_LEVEL || start_tic < 0 || sent >= sizeof(at) / sizeof(at[0])
            || gametic - start_tic < at[sent])
        return 0;
    *pressed = (sent % 2 == 0);
    *key = sent < 2 ? KEY_UPARROW : KEY_RIGHTARROW;
    ++sent;
    return 1;
}

void DG_DrawFrame(void)
{
    uint32_t digest = 2166136261u;
    for (unsigned i = 0; i < DOOMGENERIC_RESX * DOOMGENERIC_RESY; ++i)
        digest = (digest ^ (DG_ScreenBuffer[i] & 0xffffffu)) * 16777619u;
    changes += (frames && digest != last_digest);
    last_digest = digest;
    ++frames;
}

static int write_frame(void)
{
    FILE *out = fopen("doom-frame.ppm", "wb");
    if (!out)
        return 0;
    if (fprintf(out, "P6\n%d %d\n255\n", DOOMGENERIC_RESX, DOOMGENERIC_RESY) < 0) {
        fclose(out);
        return 0;
    }
    for (unsigned i = 0; i < DOOMGENERIC_RESX * DOOMGENERIC_RESY; ++i) {
        uint32_t p = DG_ScreenBuffer[i];
        unsigned char rgb[3] = {(unsigned char)(p >> 16), (unsigned char)(p >> 8), (unsigned char)p};
        if (fwrite(rgb, 1, sizeof(rgb), out) != sizeof(rgb)) {
            fclose(out);
            return 0;
        }
    }
    return fclose(out) == 0;
}

#ifdef BMO_MEMORY_WAD
static int check_wad_bounds(void)
{
    unsigned char bytes[32] = {'I','W','A','D',1,0,0,0,12};
    struct bmo_wad_span span;
    unsigned char out[4] = {0,0x55,0x55,0x55};
    bytes[31] = 42;
    if (!bmo_wad_bind(&span,bytes,sizeof(bytes))
        || bmo_wad_read(&span,31,out,sizeof(out)) != 1 || out[0] != 42 || out[1] != 0x55
        || bmo_wad_read(&span,32,out,sizeof(out)) || bmo_wad_read(&span,SIZE_MAX,out,sizeof(out))
        || bmo_wad_read(&span,0,NULL,sizeof(out)) || bmo_wad_read(&span,0,out,0))
        return 0;
    bytes[4] = 2;
    if (bmo_wad_bind(&span,bytes,sizeof(bytes)) || bmo_wad_read(&span,0,out,1))
        return 0;
    bytes[4] = 1;
    bytes[0] = 'X';
    return !bmo_wad_bind(&span,bytes,sizeof(bytes)) && !bmo_wad_bind(&span,bytes,11);
}
#endif

int main(int argc, char **argv)
{
#ifdef BMO_MEMORY_WAD
    if (!check_wad_bounds() || !bmo_host_load_iwad(argc,argv)) {
        fprintf(stderr,"Fallo de contrato o prestamo IWAD\n");
        return 2;
    }
#endif
    doomgeneric_Create(argc, argv);
    for (unsigned i = 0; i < 512; ++i) {
        virtual_ms += 29;
        doomgeneric_Tick();
        if (gamestate != GS_LEVEL || !players[consoleplayer].mo)
            continue;
        if (start_tic < 0) {
            start_tic = gametic;
            start_x = players[consoleplayer].mo->x;
            start_y = players[consoleplayer].mo->y;
        }
        if (gametic - start_tic >= 110)
            break;
    }
    if (gamestate != GS_LEVEL || start_tic < 0 || gametic - start_tic < 110
            || sent != 4 || frames < 80 || changes < 15 || !players[consoleplayer].mo
            || (players[consoleplayer].mo->x == start_x && players[consoleplayer].mo->y == start_y)
            || !write_frame()) {
        fprintf(stderr, "Smoke fallo: tics=%d, cuadros=%u, cambios=%u, teclas=%u\n",
                gametic - start_tic, frames, changes, sent);
#ifdef BMO_MEMORY_WAD
        bmo_host_release_iwad();
#endif
        return 1;
    }
#ifdef BMO_MEMORY_WAD
    size_t reads = bmo_wad_reads(), bytes = bmo_wad_bytes_read();
    bmo_host_release_iwad();
    if (reads < 10 || bytes == 0)
        return 3;
    printf("BMO_DOOM_RAM_WAD %zu %zu\n",reads,bytes);
#endif
    printf("BMO_DOOM_SMOKE %d %u %u %u %d %d\n", gametic - start_tic, frames,
           changes, sent, DOOMGENERIC_RESX, DOOMGENERIC_RESY);
    return 0;
}
