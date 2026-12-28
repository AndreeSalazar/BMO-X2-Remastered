/* Busqueda acotada y metadatos fuera del area entregada. */
#include <stdint.h>
#include "heap.h"

#define MASK ((size_t)BMO_HEAP_ALIGNMENT - 1)

static size_t align_up(size_t size)
{
    if (!size)
        size = 1;
    return size > SIZE_MAX - MASK ? 0 : (size + MASK) & ~MASK;
}

int bmo_heap_init(struct bmo_heap *heap, void *base, size_t bytes)
{
    uintptr_t addr = (uintptr_t)base, meta = (uintptr_t)heap;
    if (!heap || !base || ((addr | bytes) & MASK) ||
        !bytes || bytes > UINTPTR_MAX - addr || meta > UINTPTR_MAX - sizeof(*heap) ||
        (addr < meta + sizeof(*heap) && meta < addr + bytes))
        return 0;
    heap->base = base;
    heap->capacity = bytes;
    heap->current = heap->peak = heap->used = 0;
    return 1;
}

static void count_bytes(struct bmo_heap *heap, size_t old, size_t size)
{
    heap->current = heap->current - old + size;
    if (heap->current > heap->peak)
        heap->peak = heap->current;
}

void *bmo_heap_alloc(struct bmo_heap *heap, size_t size)
{
    size = align_up(size);
    if (!heap || !heap->base || !size || heap->used == BMO_HEAP_SLOTS ||
        size > heap->capacity - heap->current)
        return NULL;
    size_t offset = 0, i = 0;
    for (; i < heap->used; ++i) {
        const struct bmo_slot *s = &heap->slots[i];
        if (size <= s->offset - offset)
            break;
        offset = s->offset + s->length;
    }
    if (size > heap->capacity - offset)
        return NULL;
    for (size_t j = heap->used; j > i; --j)
        heap->slots[j] = heap->slots[j-1];
    heap->slots[i] = (struct bmo_slot){offset,size};
    ++heap->used;
    count_bytes(heap,0,size);
    return heap->base + offset;
}

static size_t find(const struct bmo_heap *heap, const void *ptr)
{
    if (!heap || !heap->base || !ptr)
        return BMO_HEAP_SLOTS;
    uintptr_t p = (uintptr_t)ptr, base = (uintptr_t)heap->base;
    if (p < base || p - base >= heap->capacity)
        return BMO_HEAP_SLOTS;
    for (size_t i = 0; i < heap->used; ++i) {
        if (heap->slots[i].offset == p - base)
            return i;
    }
    return BMO_HEAP_SLOTS;
}

int bmo_heap_release(struct bmo_heap *heap, void *ptr)
{
    if (!ptr)
        return 1;
    size_t i = find(heap,ptr);
    if (i == BMO_HEAP_SLOTS)
        return 0;
    count_bytes(heap,heap->slots[i].length,0);
    --heap->used;
    for (; i < heap->used; ++i)
        heap->slots[i] = heap->slots[i+1];
    return 1;
}

void *bmo_heap_zero(struct bmo_heap *heap, size_t count, size_t size)
{
    if (size && count > SIZE_MAX / size)
        return NULL;
    size_t bytes = count * size;
    unsigned char *out = bmo_heap_alloc(heap,bytes);
    if (out) {
        for (size_t i = 0; i < bytes; ++i)
            out[i] = 0;
    }
    return out;
}

void *bmo_heap_resize(struct bmo_heap *heap, void *ptr, size_t size)
{
    if (!ptr)
        return bmo_heap_alloc(heap,size);
    size_t i = find(heap,ptr);
    if (i == BMO_HEAP_SLOTS)
        return NULL;
    if (!size) {
        bmo_heap_release(heap,ptr);
        return NULL;
    }
    size = align_up(size);
    if (!size)
        return NULL;
    const size_t prev = heap->slots[i].length;
    const size_t edge = i + 1 < heap->used ? heap->slots[i+1].offset : heap->capacity;
    if (size <= edge - heap->slots[i].offset) {
        heap->slots[i].length = size;
        count_bytes(heap,prev,size);
        return ptr;
    }
    unsigned char *out = bmo_heap_alloc(heap,size);
    const unsigned char *old = ptr;
    if (!out)
        return NULL;
    for (size_t n = 0; n < prev; ++n)
        out[n] = old[n];
    bmo_heap_release(heap,ptr);
    return out;
}
