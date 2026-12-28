/* Una concesion y un cursor privados del proceso, sin acceso al disco. */
#include <limits.h>
#include <stdint.h>
#include "wad_span.h"
#include "wad_stdio.h"

enum { NO_FILE=2, BAD_FILE=9, BUSY=16, BAD_ARG=22, READ_ONLY=30, TOO_BIG=75 };

struct _IO_FILE { size_t pos; unsigned open; };

struct state {
    struct bmo_wad_span span;
    const char *name;
    struct _IO_FILE file;
    int error;
};

#ifdef BMO_STDIO_FIXTURE
#define io_state (*(struct state *)0x42f000)
_Static_assert(sizeof(struct state)<=4096,"estado de la sonda");
#else
static struct state io_state;
#endif

int *__errno_location(void) { return &io_state.error; }

static int equal(const char *a,const char *b)
{
    while (*a && *a==*b) { ++a; ++b; }
    return *a==*b;
}

int bmo_stdio_bind(const char *name,const void *data,size_t length)
{
    if (io_state.name) {
        io_state.error=BUSY;
        return 0;
    }
    if (!name || !*name || length>LONG_MAX || !bmo_wad_bind(&io_state.span,data,length)) {
        io_state.error=BAD_ARG;
        return 0;
    }
    // La ruta y la vista son de solo lectura durante toda la concesion.
    io_state.name=name;
    io_state.error=0;
    return 1;
}

int bmo_stdio_unbind(void)
{
    if (io_state.file.open) {
        io_state.error=BUSY;
        return 0;
    }
    volatile unsigned char *p=(volatile unsigned char *)&io_state;
    for (size_t i=0; i<sizeof(io_state); ++i)
        p[i]=0;
    return 1;
}

static int valid(FILE *file)
{
    if (file==&io_state.file && io_state.file.open)
        return 1;
    io_state.error=BAD_FILE;
    return 0;
}

FILE *fopen(const char *restrict path,const char *restrict mode)
{
    if (!path || !mode) {
        io_state.error=BAD_ARG;
        return NULL;
    }
    if (!equal(mode,"r") && !equal(mode,"rb")) {
        io_state.error=READ_ONLY;
        return NULL;
    }
    if (!io_state.name || !equal(path,io_state.name)) {
        io_state.error=NO_FILE;
        return NULL;
    }
    if (io_state.file.open) {
        io_state.error=BUSY;
        return NULL;
    }
    io_state.file.pos=0;
    io_state.file.open=1;
    return &io_state.file;
}

int fclose(FILE *file)
{
    if (!valid(file))
        return -1;
    io_state.file.pos=0;
    io_state.file.open=0;
    return 0;
}

size_t fread(void *restrict dst,size_t size,size_t count,FILE *restrict file)
{
    if (!valid(file) || !size || !count)
        return 0;
    if (!dst) {
        io_state.error=BAD_ARG;
        return 0;
    }
    if (count>SIZE_MAX/size) {
        io_state.error=TOO_BIG;
        return 0;
    }
    size_t n=bmo_wad_read(&io_state.span,io_state.file.pos,dst,size*count);
    io_state.file.pos+=n;
    return n/size;
}

int fseek(FILE *file,long offset,int origin)
{
    if (!valid(file))
        return -1;
    size_t base;
    if (origin==BMO_SEEK_SET)
        base=0;
    else if (origin==BMO_SEEK_CUR)
        base=io_state.file.pos;
    else if (origin==BMO_SEEK_END)
        base=io_state.span.length;
    else {
        io_state.error=BAD_ARG;
        return -1;
    }
    if (offset<0) {
        // Obtener la magnitud incluso con LONG_MIN, sin overflow firmado.
        size_t back=(size_t)(-(offset+1))+1;
        if (back<=base) {
            io_state.file.pos=base-back;
            return 0;
        }
    } else if ((size_t)offset<=io_state.span.length-base) {
        io_state.file.pos=base+(size_t)offset;
        return 0;
    }
    // A diferencia de stdio de proposito general, no se pasa del EOF.
    io_state.error=BAD_ARG;
    return -1;
}

long ftell(FILE *file)
{
    return valid(file) ? (long)io_state.file.pos : -1;
}
