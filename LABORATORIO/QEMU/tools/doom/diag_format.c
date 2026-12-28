/* Formatos acotados del arranque de DoomGeneric. No es printf completo. */
#include <stdint.h>
#include "diag.h"

struct output { char *buf; size_t cap, n; };

static int emit(struct output *o,char c)
{
    if (o->n==BMO_FORMAT_LIMIT)
        return 0;
    if (o->cap && o->n<o->cap-1)
        o->buf[o->n]=c;
    ++o->n;
    return 1;
}

static int repeat(struct output *o,char c,int n)
{
    while (n-->0)
        if (!emit(o,c))
            return 0;
    return 1;
}

static int digits(const char **s)
{
    int n=0;
    while (**s>='0' && **s<='9') {
        n=n*10+*(*s)++-'0';
        if (n>BMO_FORMAT_LIMIT)
            return -1;
    }
    return n;
}

static int field(struct output *o,const char **s,va_list *a)
{
    char prefix[2], rev[32], ch;
    const char *body=rev;
    int np=0,n=0,left=0,zero=0,reverse=0;
    while (**s=='-' || **s=='0') {
        left |= **s=='-';
        zero |= *(*s)++=='0';
    }
    int width=digits(s),prec=-1,len=0;
    if (width<0)
        return 0;
    if (**s=='.') {
        ++*s;
        prec=digits(s);
        if (prec<0)
            return 0;
    }
    if (**s=='l' || **s=='z')
        len=*(*s)++;
    char spec=**s;
    if (!spec)
        return 0;
    ++*s;
    if (spec=='s' && !len) {
        body=va_arg(*a,const char *);
        if (!body)
            body="(null)";
        int limit=prec<0 ? BMO_FORMAT_LIMIT : prec;
        while (n<limit && body[n])
            ++n;
        if (prec<0 && n==limit)
            return 0;
        zero=0;
    } else if ((spec=='c' || spec=='%') && !len && prec<0) {
        ch=spec=='%' ? '%' : (char)va_arg(*a,int);
        body=&ch;
        n=1;
        zero=0;
    } else {
        unsigned long value;
        unsigned base=10;
        if (spec=='d' || spec=='i') {
            long v=len=='l' ? va_arg(*a,long) :
                len=='z' ? va_arg(*a,ptrdiff_t) : va_arg(*a,int);
            value=(unsigned long)v;
            if (v<0) {
                prefix[np++]='-';
                value=0UL-value;
            }
        } else if (spec=='u' || spec=='x' || spec=='X') {
            value=len=='l' ? va_arg(*a,unsigned long) :
                len=='z' ? va_arg(*a,size_t) : va_arg(*a,unsigned int);
            base=spec=='u' ? 10U : 16U;
        } else if (spec=='p' && !len && prec<0) {
            value=(uintptr_t)va_arg(*a,void *);
            prefix[np++]='0';
            prefix[np++]='x';
            base=16;
        } else {
            return 0;
        }
        const char *alphabet=spec=='X' ? "0123456789ABCDEF" : "0123456789abcdef";
        if (value || prec!=0) {
            do {
                rev[n++]=alphabet[value%base];
                value/=base;
            } while (value);
        }
        reverse=1;
    }
    int nz=reverse && prec>n ? prec-n : 0;
    int pad=width-n-np-nz;
    if (pad<0)
        pad=0;
    if (!left && (!zero || prec>=0) && !repeat(o,' ',pad))
        return 0;
    for (int i=0;i<np;++i)
        if (!emit(o,prefix[i]))
            return 0;
    if (!left && zero && prec<0)
        nz+=pad;
    if (!repeat(o,'0',nz))
        return 0;
    for (int i=0;i<n;++i)
        if (!emit(o,body[reverse ? n-1-i : i]))
            return 0;
    return !left || repeat(o,' ',pad);
}

int vsnprintf(char *restrict buf,size_t cap,const char *restrict fmt,va_list args)
{
    if (cap && !buf)
        return -1;
    struct output o={buf,cap,0};
    va_list copy;
    va_copy(copy,args);
    int ok=fmt!=NULL;
    for (const char *s=fmt;ok && *s;) {
        if (*s=='%') {
            ++s;
            ok=field(&o,&s,&copy);
        } else {
            ok=emit(&o,*s++);
        }
    }
    va_end(copy);
    if (cap)
        buf[!ok ? 0 : (o.n<cap ? o.n : cap-1)]=0;
    return ok ? (int)o.n : -1;
}

int snprintf(char *restrict buf,size_t cap,const char *restrict fmt,...)
{
    va_list args;
    va_start(args,fmt);
    int n=vsnprintf(buf,cap,fmt,args);
    va_end(args);
    return n;
}
