/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef BMO_WAD_BRIDGE_H
#define BMO_WAD_BRIDGE_H

#include <stddef.h>

int bmo_lend_iwad(const char *path, const void *data, size_t length);
size_t bmo_wad_reads(void);
size_t bmo_wad_bytes_read(void);
void bmo_return_iwad(void);

#endif
