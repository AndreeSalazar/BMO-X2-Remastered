/* Fixture C. El cuadro privado sirve de arena solo en el primer EXPOSE. */
#include <stdint.h>
#include "heap.h"

enum { CAPACITY = 1024*1024 };
#define META ((struct bmo_heap *)0x42f000)
#define ARENA ((unsigned char *)0x430000)
#define FRAME ((volatile uint32_t *)0x420000)

static int contents(const unsigned char *p, size_t n, unsigned char x)
{
    for (size_t i=0; i<n; ++i) {
        if (p[i]!=x)
            return 0;
    }
    return 1;
}

unsigned heap_probe(unsigned step, unsigned op, unsigned mode)
{
    if (op == 6 || op == 7)
        return step >= 475;
    if (op != 8 || step >= 64)
        return 1;
    if (step)
        return 0;

    if (malloc(1) || bmo_runtime_heap_bind((void *)META,4096) ||
        !bmo_runtime_heap_bind(ARENA,mode ? 256 : CAPACITY) ||
        bmo_runtime_heap_bind(ARENA,CAPACITY))
        return mode ? 0 : 1;
    if (mode) {
        /* El mismo binario con una cuota menor: no se publica ningun cuadro. */
        return malloc(CAPACITY)==NULL ? 1 : 0;
    }

    unsigned char *a = malloc(33);
    unsigned char *stop = malloc(16);
    if (a != ARENA || stop != ARENA+48)
        return 1;
    for (size_t i=0; i<33; ++i)
        a[i] = 0x5a;
    stop[0] = 0x6b;
    if (bmo_heap_release(META,a+1) || bmo_heap_release(META,(void *)FRAME))
        return 1;

    unsigned char *moved = realloc(a,80);
    if (moved != ARENA+64 || !contents(moved,33,0x5a) || stop[0]!=0x6b ||
        bmo_heap_release(META,a) || realloc(moved,SIZE_MAX) ||
        realloc(moved,CAPACITY) || !contents(moved,33,0x5a))
        return 1;
    free(stop);
    unsigned char *zero = calloc(16,4);
    if (zero != ARENA || !contents(zero,64,0) || calloc(SIZE_MAX,2) || malloc(SIZE_MAX))
        return 1;

    if (realloc(moved,32) != moved || !bmo_heap_release(META,zero) ||
        bmo_heap_release(META,zero) || realloc(moved,0) || META->used || META->current)
        return 1;
    void *all = malloc(CAPACITY);
    if (all != ARENA || malloc(1))
        return 1;
    free(all);

    for (size_t i=0; i<BMO_HEAP_SLOTS; ++i) {
        if (malloc(1) != ARENA+(i*BMO_HEAP_ALIGNMENT))
            return 1;
    }
    if (malloc(1) || META->used!=BMO_HEAP_SLOTS || bmo_runtime_heap_peak()!=CAPACITY)
        return 1;
    for (size_t i=0; i<BMO_HEAP_SLOTS; ++i)
        free(ARENA+i*BMO_HEAP_ALIGNMENT);
    if (META->used || META->current)
        return 1;

    /* El recibo solo usa RGB. Retirar lo usado antes de publicar el cuadro. */
    volatile unsigned char *arena = ARENA;
    volatile unsigned char *meta = (volatile unsigned char *)META;
    for (size_t i=0; i<BMO_HEAP_SLOTS*BMO_HEAP_ALIGNMENT; ++i)
        arena[i] = 0;
    for (size_t i=0; i<sizeof(*META); ++i)
        meta[i] = 0;
    FRAME[0] = 0x00b01280;
    FRAME[1] = CAPACITY;
    FRAME[2] = BMO_HEAP_SLOTS;
    return 0;
}
