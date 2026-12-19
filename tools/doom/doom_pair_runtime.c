/* Proveedor minimo del banco SMP: Doom real, entrada de prueba, sin pantalla. */
#include <stdint.h>
#include "doom_port.h"

static uint64_t now;
volatile uint64_t bmo_pair_game[6];
extern volatile uint32_t bmo_doom_boot_phase;

struct reply { int64_t status; uint64_t word; };
extern struct reply bmo_pair_game_call(uint64_t,uint64_t,uint64_t,uint64_t);
__asm__(".text\n.globl bmo_pair_game_call\nbmo_pair_game_call:\n"
        "push %r12\nmov %rsp,%r12\nmov $0x402400,%esp\n"
        "mov $0x400000,%eax\ncall *%rax\nmov %r12,%rsp\npop %r12\nret\n");

uint64_t bmo_doom_time_ms(void) { return now; }
uint64_t bmo_doom_audio_stamp(void) { return now; }
void bmo_doom_wait_ms(uint32_t ms) { now+=ms; }

int bmo_doom_present(const uint32_t *pixels)
{
    if (!pixels) return 0;
    if (bmo_doom_boot_phase==3) ++bmo_pair_game[0];
    return 1;
}

uint32_t bmo_doom_take_key(void)
{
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

_Noreturn void bmo_doom_pair_publish(uint64_t word)
{
    bmo_pair_game[2]=word;
    struct reply sent=bmo_pair_game_call(0x10002,1,word,1);
    if (sent.status || sent.word) bmo_doom_retire(26);
    bmo_pair_game[3]=bmo_pair_game[0];
    bmo_pair_game[4]=1;
    __asm__ volatile("1: pause\njmp 1b" ::: "memory");
    __builtin_unreachable();
}
