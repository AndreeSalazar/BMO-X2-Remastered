/* Arranque freestanding del cliente. El cargador instala RSP y el IWAD R/NX. */
#include <stdint.h>
#include "diag.h"
#include "heap.h"
#include "wad_bridge.h"
#include "doom_port.h"

#ifndef BMO_DOOM_TICKS
#define BMO_DOOM_TICKS 224
#endif
enum { IWAD_BYTES=28787748, MAX_TICKS=BMO_DOOM_TICKS };
#define IWAD_ADDR UINT64_C(0x04000000)

extern unsigned char __doom_heap_start[], __doom_heap_end[];
extern void doomgeneric_Create(int argc, char **argv);
extern void doomgeneric_Tick(void);
#ifdef BMO_DOOM_LIVE
extern void bmo_doom_pump(void);
#ifdef BMO_DOOM_CLOCK
extern void bmo_doom_clock_probe(void);
#endif
#endif
_Noreturn void bmo_doom_retire(int status);

#ifdef BMO_DOOM_AUDIO
extern uint64_t bmo_doom_audio_stamp(void);
extern int bmo_doom_audio_bind(const void *,size_t,uint64_t (*)(void));
#endif
static unsigned char boot_log[BMO_LOG_LIMIT];
volatile uint32_t bmo_doom_boot_phase;
static char wad_path[]="freedoom2.wad";
static char *args[]={"doom","-iwad",wad_path,"-warp","1","-skill","1",
                     "-nomonsters",
#ifdef BMO_DOOM_AUDIO
                     "-nomusic",
#else
                     "-nosound",
#endif
                     "-config","doom.cfg",
                     "-extraconfig","doom-extra.cfg",0};

_Noreturn void bmo_doom_boot(const void *wad,size_t bytes)
{
    bmo_doom_boot_phase=1;
    const size_t heap=(uintptr_t)__doom_heap_end-(uintptr_t)__doom_heap_start;
    if ((uintptr_t)wad!=IWAD_ADDR || bytes!=IWAD_BYTES ||
        !bmo_diag_bind(boot_log,sizeof(boot_log)) ||
        !bmo_runtime_heap_bind(__doom_heap_start,heap) ||
        !bmo_lend_iwad(wad_path,wad,bytes) || !bmo_stdio_bind(wad_path,wad,bytes)) {
        bmo_doom_retire(10);
    }
#ifdef BMO_DOOM_CLOCK
    bmo_doom_clock_probe();
#endif
#ifdef BMO_DOOM_AUDIO
    if (!bmo_doom_audio_bind(wad,bytes,bmo_doom_audio_stamp)) bmo_doom_retire(22);
#endif
    bmo_doom_boot_phase=2;
    doomgeneric_Create((int)(sizeof(args)/sizeof(*args)-1),args);
    bmo_doom_boot_phase=3;
#ifdef BMO_DOOM_INTERACTIVE
    for (;;) {
#else
    for (unsigned i=0;i<MAX_TICKS;++i) {
#endif
#ifdef BMO_DOOM_LIVE
        bmo_doom_pump();
#endif
#ifndef BMO_DOOM_CLOCK
        bmo_doom_wait_ms(29);
#endif
        doomgeneric_Tick();
    }
    bmo_doom_retire(11);
}
