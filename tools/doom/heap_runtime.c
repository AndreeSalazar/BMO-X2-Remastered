/* La instancia se enlaza en Ring 3; el cargador presta la arena. */
#include "heap.h"

#ifdef BMO_HEAP_FIXTURE
/* Hoja BSS artificial dentro del cuadro privado de la sonda display. */
#define runtime (*(struct bmo_heap *)0x42f000)
_Static_assert(sizeof(struct bmo_heap) <= 4096, "metadatos de la sonda");
#else
static struct bmo_heap runtime;
#endif

int bmo_runtime_heap_bind(void *base, size_t capacity)
{
    if (runtime.base)
        return 0;
    return bmo_heap_init(&runtime,base,capacity);
}

size_t bmo_runtime_heap_peak(void) { return runtime.peak; }
void *malloc(size_t size) { return bmo_heap_alloc(&runtime,size); }
void *calloc(size_t count, size_t size) { return bmo_heap_zero(&runtime,count,size); }
void *realloc(void *ptr, size_t size) { return bmo_heap_resize(&runtime,ptr,size); }
void free(void *ptr) { (void)bmo_heap_release(&runtime,ptr); }
