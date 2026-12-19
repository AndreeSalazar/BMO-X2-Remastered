/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Proveedor WAD del motor: un prestamo a la vez, sin puntero escribible. */
#include <limits.h>
#include <string.h>
#include "w_file.h"
#include "wad_bridge.h"
#include "wad_span.h"

static struct bmo_wad_span loan;
static const char *allowed_path;
static wad_file_t file;
static size_t reads, delivered;
static int open_now;

extern wad_file_class_t stdc_wad_file;

int bmo_lend_iwad(const char *path, const void *data, size_t length)
{
    if (allowed_path || !path || !*path || length > UINT_MAX)
        return 0;
    if (!bmo_wad_bind(&loan,data,length))
        return 0;
    allowed_path = path;
    reads = delivered = 0;
    return 1;
}

size_t bmo_wad_reads(void) { return reads; }
size_t bmo_wad_bytes_read(void) { return delivered; }

void bmo_return_iwad(void)
{
    open_now = 0;
    allowed_path = NULL;
    loan = (struct bmo_wad_span){0};
    file = (wad_file_t){0};
}

static wad_file_t *open_iwad(char *path)
{
    if (open_now || !path || !allowed_path || strcmp(path,allowed_path))
        return NULL;
    file = (wad_file_t){&stdc_wad_file,NULL,(unsigned int)loan.length};
    open_now = 1;
    return &file;
}

static void close_iwad(wad_file_t *wad)
{
    if (wad == &file)
        open_now = 0;
}

static size_t read_iwad(wad_file_t *wad, unsigned int offset, void *buffer, size_t length)
{
    if (!open_now || wad != &file)
        return 0;
    size_t n = bmo_wad_read(&loan,offset,buffer,length);
    if (n) {
        ++reads;
        delivered += n;
    }
    return n;
}

/* Nombre que espera el selector del DoomGeneric de referencia. */
wad_file_class_t stdc_wad_file = {open_iwad,close_iwad,read_iwad};
