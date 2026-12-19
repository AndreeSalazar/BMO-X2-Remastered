/* Solo banco: reloj simulado, sin teclas, captura del primer cuadro. */
#include <stdint.h>
#include "doom_port.h"

static uint64_t now;
extern volatile uint32_t bmo_doom_boot_phase;
volatile uint32_t bmo_doom_frames_after_create;
volatile uint32_t bmo_doom_frame_probe[BMO_DOOM_WIDTH*BMO_DOOM_HEIGHT];
volatile uint32_t bmo_doom_frame_ready;
volatile int bmo_doom_exit_probe;

uint64_t bmo_doom_time_ms(void) { return now; }
void bmo_doom_wait_ms(uint32_t ms) { now+=ms; }
uint32_t bmo_doom_take_key(void) { return 0; }

_Noreturn void bmo_doom_retire(int status)
{
    bmo_doom_exit_probe=status;
    // Marca terminal para un futuro banco QEMU, no una syscall de salida.
    __asm__ volatile("ud2" ::: "memory");
    __builtin_unreachable();
}

int bmo_doom_present(const uint32_t *pixels)
{
    if (!pixels) return 0;
    // No inmortalizar la transicion inicial de pantalla de D_DoomMain.
    if (bmo_doom_boot_phase!=3 || ++bmo_doom_frames_after_create<64) return 1;
    for (unsigned i=0;i<BMO_DOOM_WIDTH*BMO_DOOM_HEIGHT;++i)
        bmo_doom_frame_probe[i]=pixels[i]&0x00ffffff;
    bmo_doom_frame_ready=1;
    bmo_doom_retire(0);
}
