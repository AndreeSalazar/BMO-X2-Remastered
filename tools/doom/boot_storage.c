/* Perfil inicial: IWAD de solo lectura; no simular guardado. */
#include "wad_stdio.h"

static int read_only(void)
{
    *__errno_location()=30;
    return -1;
}

int mkdir(const char *path,unsigned mode)
{
    (void)path;
    (void)mode;
    return read_only();
}

int remove(const char *path)
{
    (void)path;
    return read_only();
}

int rename(const char *from,const char *to)
{
    (void)from;
    (void)to;
    return read_only();
}

_Noreturn void bmo_doom_retire(int status);

_Noreturn void exit(int status)
{
    bmo_doom_retire(status);
}
