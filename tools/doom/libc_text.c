/* ASCII del motor. Sin locale global ni consultas al sistema. */
#include <limits.h>
#include <stdint.h>
#include "heap.h"
#include "libc.h"

size_t strlen(const char *s)
{
    size_t n = 0;
    while (s[n])
        ++n;
    return n;
}

int strncmp(const char *a, const char *b, size_t n)
{
    for (size_t i=0; i<n; ++i) {
        unsigned x = (unsigned char)a[i], y = (unsigned char)b[i];
        if (x!=y || !x)
            return (int)x-(int)y;
    }
    return 0;
}

int strcmp(const char *a, const char *b)
{
    return strncmp(a,b,SIZE_MAX);
}

int toupper(int c)
{
    return c>='a' && c<='z' ? c-('a'-'A') : c;
}

int strncasecmp(const char *a, const char *b, size_t n)
{
    for (size_t i=0; i<n; ++i) {
        int x = toupper((unsigned char)a[i]);
        int y = toupper((unsigned char)b[i]);
        if (x!=y || !x)
            return x-y;
    }
    return 0;
}

int strcasecmp(const char *a, const char *b)
{
    return strncasecmp(a,b,SIZE_MAX);
}

char *strchr(const char *s, int c)
{
    unsigned char want = (unsigned char)c;
    for (;; ++s) {
        if ((unsigned char)*s==want)
            return (char *)s;
        if (!*s)
            return NULL;
    }
}

char *strrchr(const char *s, int c)
{
    unsigned char want = (unsigned char)c;
    const char *last = NULL;
    do {
        if ((unsigned char)*s==want)
            last = s;
    } while (*s++);
    return (char *)last;
}

char *strstr(const char *text, const char *part)
{
    size_t len = strlen(part);
    if (!len)
        return (char *)text;
    for (; *text; ++text) {
        if (*text==*part && !strncmp(text,part,len))
            return (char *)text;
    }
    return NULL;
}

char *strncpy(char *restrict dst, const char *restrict src, size_t n)
{
    size_t i = 0;
    for (; i<n && src[i]; ++i)
        dst[i] = src[i];
    for (; i<n; ++i)
        dst[i] = 0;
    return dst;
}

char *strdup(const char *s)
{
    size_t len = strlen(s);
    if (len==SIZE_MAX)
        return NULL;
    char *dst = malloc(len+1);
    if (dst)
        memcpy(dst,s,len+1);
    return dst;
}

int abs(int n)
{
    /* El caso no representable se deja definido para este cliente. */
    return n<0 && n!=INT_MIN ? -n : n;
}

int atoi(const char *s)
{
    while (*s==' ' || (*s>='\t' && *s<='\r'))
        ++s;
    int neg = *s=='-';
    if (*s=='-' || *s=='+')
        ++s;
    /* Acumular en negativo admite INT_MIN sin desbordar. */
    int low = neg ? INT_MIN : -INT_MAX;
    int n = 0;
    while (*s>='0' && *s<='9') {
        int digit = *s++-'0';
        if (n<(low+digit)/10)
            return neg ? INT_MIN : INT_MAX;
        n = n*10-digit;
    }
    return neg ? n : -n;
}
