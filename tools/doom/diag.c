/* Un registro local con capacidad fija y publicaciones completas. */
#include <stdint.h>
#include "diag.h"

struct diag_state { unsigned char *buffer; size_t capacity, used; };

#ifdef BMO_DIAG_FIXTURE
#define log_state (*(struct diag_state *)0x42f000)
#else
struct _IO_FILE { unsigned char tag; };
static struct _IO_FILE out_token, err_token;
FILE *const stdout=&out_token;
FILE *const stderr=&err_token;
static struct diag_state log_state;
#endif

int bmo_diag_bind(void *buffer,size_t capacity)
{
    if (log_state.buffer || !buffer || !capacity || capacity>BMO_LOG_LIMIT)
        return 0;
    log_state=(struct diag_state){buffer,capacity,0};
    return 1;
}

size_t bmo_diag_used(void) { return log_state.used; }

void bmo_diag_unbind(void)
{
    log_state=(struct diag_state){0};
}

static int stream(FILE *file)
{
    return file==stdout || file==stderr;
}

static int append(const void *source,size_t n,int newline)
{
    const unsigned char *p=source;
    size_t remaining=log_state.capacity-log_state.used;
    if (!log_state.buffer || !p || n>remaining || (newline && n==remaining))
        return 0;
    unsigned char *out=log_state.buffer+log_state.used;
    for (size_t i=0;i<n;++i)
        out[i]=p[i];
    if (newline)
        out[n++]='\n';
    log_state.used+=n;
    return 1;
}

size_t fwrite(const void *restrict src,size_t size,size_t count,FILE *restrict file)
{
    if (!stream(file) || !size || !count || count>SIZE_MAX/size)
        return 0;
    return append(src,size*count,0) ? count : 0;
}

int fflush(FILE *file)
{
    return ((!file || stream(file)) && log_state.buffer) ? 0 : -1;
}

int putchar(int c)
{
    unsigned char byte=(unsigned char)c;
    return append(&byte,1,0) ? byte : -1;
}

int puts(const char *s)
{
    if (!s || !log_state.buffer)
        return -1;
    size_t n=0,room=log_state.capacity-log_state.used;
    while (n<room && s[n])
        ++n;
    return n<room && append(s,n,1) ? 0 : -1;
}

int vfprintf(FILE *restrict file,const char *restrict fmt,va_list args)
{
    char message[512];
    if (!stream(file) || !log_state.buffer)
        return -1;
    int n=vsnprintf(message,sizeof(message),fmt,args);
    return n>=0 && (size_t)n<sizeof(message) && append(message,(size_t)n,0) ? n : -1;
}

int fprintf(FILE *restrict file,const char *restrict fmt,...)
{
    va_list args;
    va_start(args,fmt);
    int n=vfprintf(file,fmt,args);
    va_end(args);
    return n;
}

int printf(const char *restrict fmt,...)
{
    va_list args;
    va_start(args,fmt);
    int n=vfprintf(stdout,fmt,args);
    va_end(args);
    return n;
}
