/* Prueba CPL3: memoria, texto y fallos de reserva con el mismo ABI C. */
#include <stdint.h>
#include <limits.h>
#include "heap.h"
#include "libc.h"

#define META ((volatile unsigned char *)0x42f000)
#define ARENA ((volatile unsigned char *)0x430000)
#define FRAME ((volatile uint32_t *)0x420000)

static int comparisons(void)
{
    const char s[] = "MAP01.MAP";
    const char high[] = {(char)0x80,0};
    return strlen(s)==9 && strlen("")==0 &&
        strcmp(high,"A")>0 && !strcmp(s,"MAP01.MAP") &&
        !strncmp("A","B",0) && !strncmp("M","MAP01",1) &&
        strncmp("M","MAP01",2)<0 && !strcasecmp("mAp01","MAP01") &&
        !strncasecmp("Abx","aBy",2) && strncasecmp("Abx","aby",3)<0 &&
        strchr(s,'M')==s && strrchr(s,'M')==s+6 && strchr(s,'.')==s+5 &&
        !strchr(s,'z') && strchr(s,0)==s+9 && strrchr(s,0)==s+9 &&
        strstr(s,"01.")==s+3 && strstr(s,"")==s && !strstr("x","xx") &&
        !strstr(s,"not in map") && toupper('b')=='B' && toupper(-1)==-1;
}

static int copies(void)
{
    unsigned char a[10], b[10];
    char text[7];
    memset(a,0x9a,sizeof(a));
    memset(b,0x7b,sizeof(b));
    memcpy(a+2,b+1,6);
    if (a[1]!=0x9a || a[8]!=0x9a || memcmp(a+2,b+1,6))
        return 0;
    memcpy(a,"012345678",10);
    memmove(a+2,a,7);
    if (memcmp(a,"010123456",10))
        return 0;
    memmove(a,a+2,7);
    if (memcmp(a,"012345656",10) || memcmp(a,b,0))
        return 0;
    memset(text,'!',sizeof(text));
    strncpy(text+1,"ID",5);
    if (memcmp(text,"!ID\0\0\0!",sizeof(text)))
        return 0;
    strncpy(text+1,"ABCDEF",4);
    return !memcmp(text,"!ABCD\0!",sizeof(text));
}

static int integers(void)
{
    return atoi(" \t+123z")==123 && atoi("\r-0")==0 && atoi("-")==0 &&
        atoi("-2147483648")==INT_MIN && atoi("2147483647")==INT_MAX &&
        atoi("214748364999")==INT_MAX && atoi("-214748364999")==INT_MIN &&
        atoi("-2147483647")==-2147483647 && atoi("2147483646")==2147483646 &&
        atoi("2147483648")==INT_MAX && atoi("-2147483649")==INT_MIN &&
        abs(-17)==17 && abs(INT_MIN)==INT_MIN;
}

unsigned libc_probe(unsigned step, unsigned op, unsigned mode)
{
    if (op==6 || op==7)
        return step>=475;
    if (op!=8 || step>=64)
        return 1;
    if (step)
        return 0;
    if (mode || !bmo_runtime_heap_bind((void *)ARENA,64) ||
        !comparisons() || !copies() || !integers())
        return 1;

    const char map[] = "MAP01";
    char *a = strdup(map);
    char *b = strdup("");
    if (a!=(const char *)ARENA || b!=(const char *)ARENA+16 ||
        !a || a==map || strcmp(a,map) || !b || *b)
        return 1;
    void *all = malloc(32);
    if (!all || strdup("left without room") || strcmp(a,map))
        return 1;
    free(all);
    free(a);
    free(b);
    if (bmo_runtime_heap_peak()!=64)
        return 1;
    for (size_t i=0; i<64; ++i)
        ARENA[i] = 0;
    for (size_t i=0; i<sizeof(struct bmo_heap); ++i)
        META[i] = 0;
    FRAME[0] = 0x00c01742;
    FRAME[1] = 64;
    FRAME[2] = 17;
    return 0;
}
