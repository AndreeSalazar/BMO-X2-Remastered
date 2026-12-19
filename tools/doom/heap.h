/* BMO: asignador de un proceso, sin hilos ni llamadas al kernel. */
#ifndef BMO_HEAP_H
#define BMO_HEAP_H

#include <stddef.h>

enum { BMO_HEAP_ALIGNMENT = 16, BMO_HEAP_SLOTS = 128 };
struct bmo_slot { size_t offset, length; };
struct bmo_heap {
    unsigned char *base;
    size_t capacity, current, peak, used;
    struct bmo_slot slots[BMO_HEAP_SLOTS];
};

int bmo_heap_init(struct bmo_heap *heap, void *base, size_t bytes);
void *bmo_heap_alloc(struct bmo_heap *heap, size_t size);
void *bmo_heap_zero(struct bmo_heap *heap, size_t count, size_t size);
int bmo_heap_release(struct bmo_heap *heap, void *ptr);
void *bmo_heap_resize(struct bmo_heap *heap, void *ptr, size_t size);

int bmo_runtime_heap_bind(void *base, size_t capacity);
size_t bmo_runtime_heap_peak(void);
void *malloc(size_t size);
void *calloc(size_t count, size_t size);
void *realloc(void *ptr, size_t size);
void free(void *ptr);

#endif
