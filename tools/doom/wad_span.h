/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef BMO_WAD_SPAN_H
#define BMO_WAD_SPAN_H

#include <stddef.h>

struct bmo_wad_span {
    const unsigned char *data;
    size_t length;
};

int bmo_wad_bind(struct bmo_wad_span *span, const void *bytes, size_t length);
size_t bmo_wad_read(const struct bmo_wad_span *span, size_t offset,
                    void *buffer, size_t length);

#endif
