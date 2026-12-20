/* Proveedor minimo del banco SMP: Doom real, entrada de prueba, sin pantalla. */
#include <stdint.h>
#include "doom_port.h"

static uint64_t now;
#ifdef BMO_PAIRED_DOOM_FLOW
static unsigned released;
#endif
volatile uint64_t bmo_pair_game[6];
#ifdef BMO_PAIRED_AUDIO_RESTART
volatile uint64_t bmo_pair_restart[3];
static unsigned retry_key;
static uint64_t last_query_frame;
#endif
extern volatile uint32_t bmo_doom_boot_phase;

struct reply { int64_t status; uint64_t word; };
extern struct reply bmo_pair_game_call(uint64_t,uint64_t,uint64_t,uint64_t);
__asm__(".text\n.globl bmo_pair_game_call\nbmo_pair_game_call:\n"
        "push %r12\nmov %rsp,%r12\nmov $0x402400,%esp\n"
        "mov $0x400000,%eax\ncall *%rax\nmov %r12,%rsp\npop %r12\nret\n");

uint64_t bmo_doom_time_ms(void) { return now; }
uint64_t bmo_doom_audio_stamp(void) { return now; }
void bmo_doom_wait_ms(uint32_t ms)
{
    now+=ms;
#ifdef BMO_PAIRED_DOOM_FLOW
    /* Cadencia sintetica del banco. No se interpreta como reloj del juego. */
    for (unsigned i=0;i<10000;++i) __asm__ volatile("nop");
#endif
}

int bmo_doom_present(const uint32_t *pixels)
{
    if (!pixels) return 0;
    if (bmo_doom_boot_phase==3) ++bmo_pair_game[0];
    return 1;
}

uint32_t bmo_doom_take_key(void)
{
#ifdef BMO_PAIRED_DOOM_FLOW
    if (bmo_pair_game[4]==2 && !released) { released=1; return 0xa3; }
#endif
#ifdef BMO_PAIRED_AUDIO_RESTART
    if (released && retry_key==0 && !(bmo_pair_game[0]&7) && last_query_frame!=bmo_pair_game[0]) {
        last_query_frame=bmo_pair_game[0];
        const struct reply stage=bmo_pair_game_call(0x10102,6,0,1);
        if (!stage.status && stage.word==1) { retry_key=1; return 0x1a3; }
    }
    if (retry_key==1 && bmo_pair_restart[2]) { retry_key=2; return 0xa3; }
#endif
    if (bmo_pair_game[0]<18 || bmo_pair_game[1]) return 0;
    bmo_pair_game[1]=1;
    return 0x1a3; /* Flanco Ctrl del ensayo. */
}

int bmo_doom_take_mouse(int *buttons,int *dx,int *dy)
{
    (void)buttons; (void)dx; (void)dy;
    return 0;
}

_Noreturn void bmo_doom_retire(int status)
{
    bmo_pair_game[5]=(uint32_t)status;
    __asm__ volatile("ud2" ::: "memory");
    __builtin_unreachable();
}

#ifndef BMO_PAIRED_DOOM_FLOW
_Noreturn
#endif
void bmo_doom_pair_publish(uint64_t word)
{
#ifdef BMO_PAIRED_DOOM_FLOW
    if (bmo_pair_game[4]==2) {
#ifdef BMO_PAIRED_AUDIO_RESTART
        if (retry_key!=1 || bmo_pair_restart[2]) return;
        const uint64_t half=((word>>40)&127)/2;
        word=((word^(UINT64_C(3)<<16))&~(UINT64_C(127)<<40))|(half<<40);
        bmo_pair_restart[0]=word;
        bmo_pair_restart[1]=bmo_pair_game[0];
        const struct reply again=bmo_pair_game_call(0x10102,1,word,1);
        if (again.status || again.word) bmo_doom_retire(28);
        bmo_pair_restart[2]=1;
#endif
        return;
    }
#endif
    bmo_pair_game[2]=word;
    struct reply sent=bmo_pair_game_call(0x10002,1,word,1);
    if (sent.status || sent.word) bmo_doom_retire(26);
    bmo_pair_game[3]=bmo_pair_game[0];
#ifdef BMO_PAIRED_DOOM_FLOW
    bmo_pair_game[4]=2;
#ifdef BMO_PAIRED_AUDIO_RESTART
    if (bmo_pair_game_call(0x10002,25000000,0,0).status ||
        bmo_pair_game_call(0x10002,2,0,1).status) bmo_doom_retire(27);
#endif
#else
    bmo_pair_game[4]=1;
    __asm__ volatile("1: pause\njmp 1b" ::: "memory");
    __builtin_unreachable();
#endif
}
