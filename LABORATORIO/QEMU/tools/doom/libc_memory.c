/* Las copias se acotan al intervalo solicitado, byte por byte. */
#include <stdint.h>
#include "libc.h"

void *memcpy(void *restrict dst, const void *restrict src, size_t n)
{
    unsigned char *out = dst;
    const unsigned char *in = src;
    for (size_t i=0; i<n; ++i)
        out[i] = in[i];
    return dst;
}

void *memmove(void *dst, const void *src, size_t n)
{
    unsigned char *out = dst;
    const unsigned char *in = src;
    uintptr_t to = (uintptr_t)dst, from = (uintptr_t)src;
    if (to > from && to-from < n) {
        while (n) {
            --n;
            out[n] = in[n];
        }
    } else {
        for (size_t i=0; i<n; ++i)
            out[i] = in[i];
    }
    return dst;
}

void *memset(void *dst, int byte, size_t n)
{
    unsigned char *out = dst;
    for (size_t i=0; i<n; ++i)
        out[i] = (unsigned char)byte;
    return dst;
}

int memcmp(const void *a, const void *b, size_t n)
{
    const unsigned char *x = a, *y = b;
    for (size_t i=0; i<n; ++i) {
        if (x[i]!=y[i])
            return x[i]-y[i];
    }
    return 0;
}
