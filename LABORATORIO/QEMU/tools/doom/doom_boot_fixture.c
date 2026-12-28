/* Solo banco: reloj simulado, eventos reproducidos y captura XRGB. */
#ifndef BMO_REPLAY_WALK
#define BMO_REPLAY_WALK 0x1011a
#define BMO_REPLAY_BLURRED 0x30032
#define BMO_REPLAY_TURN 0x3001b
#endif
#include <stdint.h>
#include "doom_port.h"
#include "doom_input.h"

static uint64_t now;
extern volatile uint32_t bmo_doom_boot_phase;
volatile uint32_t bmo_doom_frames_after_create;
volatile uint32_t bmo_doom_frame_probe[BMO_DOOM_WIDTH*BMO_DOOM_HEIGHT];
volatile uint32_t bmo_doom_frame_ready;
volatile int bmo_doom_exit_probe;

uint64_t bmo_doom_time_ms(void) { return now; }
void bmo_doom_wait_ms(uint32_t ms) { now+=ms; }
static struct bmo_doom_input input;
volatile uint32_t bmo_doom_input_events[2];
volatile uint32_t bmo_doom_input_pose[15];
extern int bmo_doom_pose(int32_t *,int32_t *,uint32_t *);

uint32_t bmo_doom_take_key(void)
{
    uint32_t word=bmo_input_key(&input);
    if (word) ++bmo_doom_input_events[0];
    return word;
}

int bmo_doom_take_mouse(int *buttons,int *dx,int *dy)
{
    int have=bmo_input_mouse(&input,buttons,dx,dy);
    if (have) ++bmo_doom_input_events[1];
    return have;
}

_Noreturn void bmo_doom_retire(int status)
{
    bmo_doom_exit_probe=status;
    // Marca terminal para un futuro banco QEMU, no una syscall de salida.
    __asm__ volatile("ud2" ::: "memory");
    __builtin_unreachable();
}

static void pose(unsigned index)
{
    int32_t x,y;
    uint32_t angle;
    if (!bmo_doom_pose(&x,&y,&angle)) bmo_doom_retire(12);
    bmo_doom_input_pose[index*3]=(uint32_t)x;
    bmo_doom_input_pose[index*3+1]=(uint32_t)y;
    bmo_doom_input_pose[index*3+2]=angle;
}

int bmo_doom_present(const uint32_t *pixels)
{
    if (!pixels) return 0;
    // No inmortalizar la transicion inicial de pantalla de D_DoomMain.
    if (bmo_doom_boot_phase!=3) return 1;
    unsigned frame=++bmo_doom_frames_after_create;
    if (frame==64) {
        pose(0);
        bmo_input_focus(&input,1);
        bmo_input_word(&input,BMO_REPLAY_WALK);
        bmo_input_word(&input,BMO_REPLAY_WALK);
    } else if (frame==81) {
        pose(1);
        bmo_input_focus(&input,0); /* W aun presionada: exige soltarla. */
        bmo_input_word(&input,BMO_REPLAY_BLURRED);
    } else if (frame==130) {
        pose(2);
    } else if (frame==140) {
        pose(3);
        bmo_input_focus(&input,1);
        bmo_input_word(&input,BMO_REPLAY_TURN);
    } else if (frame==150) {
        pose(4);
    }
    if (frame<150) return 1;
    for (unsigned i=0;i<BMO_DOOM_WIDTH*BMO_DOOM_HEIGHT;++i)
        bmo_doom_frame_probe[i]=pixels[i]&0x00ffffff;
    bmo_doom_frame_ready=1;
    bmo_doom_retire(0);
}
