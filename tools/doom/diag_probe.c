/* Test real de ABI variadica SysV, capacidad y sin escritura a otro handle. */
#include <limits.h>
#include <stdint.h>
#include "diag.h"
#include "libc.h"

#define LOG ((unsigned char *)0x430000)
#define FRAME ((volatile uint32_t *)0x420000)
#define OTHER ((FILE *)0x42e080)

static int wrapped(char *b,size_t n,const char *f,...)
{
    va_list a;
    va_start(a,f);
    int m=vsnprintf(b,n,f,a);
    va_end(a);
    return m;
}

static int written(FILE *file,const char *f,...)
{
    va_list a;
    va_start(a,f);
    int m=vfprintf(file,f,a);
    va_end(a);
    return m;
}

static int formats(void)
{
    char b[64];
    int n=wrapped(b,sizeof(b),"%05d %.3d %.3s %-4c %X %p %%",
                  -7,4,"MAP01",'!',42U,(void *)(uintptr_t)0xabc);
    if (n!=29 || strcmp(b,"-0007 004 MAP !    2A 0xabc %"))
        return 0;
    n=snprintf(b,sizeof(b),"%ld/%zu/%.0u",LONG_MIN,(size_t)42,0U);
    if (n!=24 || strcmp(b,"-9223372036854775808/42/"))
        return 0;
    b[4]='!';
    if (snprintf(b,4,"%s","Doom")!=4 || strcmp(b,"Doo") || b[4]!='!' ||
        snprintf(NULL,0,"%u",123U)!=3 || snprintf(b,sizeof(b),"%.5000s","a")!=-1 ||
        b[0] || snprintf(b,sizeof(b),"%f")!=-1 || b[0])
        return 0;
    return 1;
}

unsigned diag_probe(unsigned step,unsigned op,unsigned mode)
{
    if (op==6 || op==7)
        return step>=475;
    if (op!=8 || step>=64)
        return 1;
    if (step)
        return 0;
    LOG[24]=0x5a;
    if (mode || !formats() || fflush(stdout)!=-1 ||
        !bmo_diag_bind(LOG,24) || bmo_diag_bind(LOG,24) ||
        printf("MAP%02u",1U)!=5 || fprintf(stderr," %s","OK")!=3 ||
        written(stderr," %d",-2)!=3 || putchar('!')!='!' || puts(".") ||
        fwrite("abcd",2,2,stdout)!=2 || fflush(stderr) || fflush(NULL))
        return 1;
    size_t used=bmo_diag_used();
    if (used!=18 || memcmp(LOG,"MAP01 OK -2!.\nabcd",18) ||
        fwrite("x",1,1,OTHER) || fprintf(OTHER,"%s","x")!=-1 ||
        fflush(OTHER)!=-1 || fwrite("x",2,SIZE_MAX,stderr) ||
        fprintf(stdout,"%7d",1)!=-1 || fprintf(stdout,"%512d",1)!=-1 ||
        bmo_diag_used()!=used || LOG[18] || LOG[24]!=0x5a)
        return 1;
    bmo_diag_unbind();
    if (printf("x")!=-1 || bmo_diag_used())
        return 1;
    for (size_t i=0;i<25;++i)
        ((volatile unsigned char *)LOG)[i]=0;
    FRAME[0]=0x00c01742;
    FRAME[1]=24;
    FRAME[2]=18;
    return 0;
}
