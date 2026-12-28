/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Solo Windows/anfitrion. Copia el IWAD una vez y cierra antes del juego. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "wad_bridge.h"
#include "wad_host.h"

static unsigned char *owned;

void bmo_host_release_iwad(void)
{
    bmo_return_iwad();
    free(owned);
    owned = NULL;
}

int bmo_host_load_iwad(int argc, char **argv)
{
    const char *path = NULL;
    for (int i = 1; i < argc-1; ++i)
        if (!strcmp(argv[i],"-iwad"))
            path = argv[i+1];
    if (!path || owned)
        return 0;
    FILE *f = fopen(path,"rb");
    if (!f)
        return 0;
    long length = 0;
    if (!fseek(f,0,SEEK_END))
        length = ftell(f);
    int ok = 0;
    if (length > 0 && length <= 32L*1024*1024 && !fseek(f,0,SEEK_SET)) {
        owned = malloc((size_t)length);
        ok = owned && fread(owned,1,(size_t)length,f)==(size_t)length;
    }
    if (fclose(f) != 0)
        ok = 0;
    if (ok && bmo_lend_iwad(path,owned,(size_t)length))
        return 1;
    bmo_host_release_iwad();
    return 0;
}
