/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Lector de memoria: sin archivos, reloj, asignador ni API del anfitrion. */
#include <stdint.h>
#include "wad_span.h"

static uint32_t le32(const unsigned char *p)
{
    return p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

int bmo_wad_bind(struct bmo_wad_span *span, const void *bytes, size_t length)
{
    const unsigned char *p = bytes;
    if (!span)
        return 0;
    *span = (struct bmo_wad_span){0};
    if (!p || length < 12 || p[0] != 'I' || p[1] != 'W' || p[2] != 'A' || p[3] != 'D')
        return 0;
    uint32_t count = le32(p+4);
    uint32_t directory = le32(p+8);
    if (!count || directory < 12 || directory > length || count > (length-directory)/16)
        return 0;
    span->data = p;
    span->length = length;
    return 1;
}

size_t bmo_wad_read(const struct bmo_wad_span *span, size_t offset,
                    void *buffer, size_t length)
{
    unsigned char *out = buffer;
    if (!span || !span->data || !out || offset >= span->length)
        return 0;
    size_t remaining = span->length-offset;
    if (length > remaining)
        length = remaining;
    const unsigned char *src = span->data+offset;
    for (size_t i = 0; i < length; ++i)
        out[i] = src[i];
    return length;
}
