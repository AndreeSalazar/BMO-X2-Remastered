/* Conversion local del perfil Doom sin locale ni runtime del anfitrion. */
#include <limits.h>
#include <stdint.h>

static const char *space(const char *s)
{
    while (*s==' ' || (*s>='\t' && *s<='\r'))
        ++s;
    return s;
}

static unsigned digit(unsigned char c)
{
    if (c>='0' && c<='9') return c-'0';
    c|=32;
    return (c>='a' && c<='f') ? c-'a'+10 : 99;
}

/* misc permite decimal tras fallar el intento octal de "08".
 * Retorna exito por prefijo, como las conversiones de Doom originales.
 */
int bmo_doom_parse_int(const char *text,int *out,int misc)
{
    if (!text || !out) return 0;
    const char *s=space(text);
    int neg=*s=='-';
    if (*s=='+' || *s=='-') ++s;
    unsigned base=10;
    if (*s=='0') {
        if ((s[1]|32)=='x' && digit((unsigned char)s[2])<16) {
            base=16;
            s+=2;
        } else if (!misc || digit((unsigned char)s[1])<8) {
            base=8;
        }
    }
    uint64_t limit=base==10 ? (uint64_t)INT_MAX+(unsigned)neg : UINT32_MAX;
    uint64_t number=0;
    const char *start=s;
    for (unsigned d; (d=digit((unsigned char)*s))<base; ++s) {
        if (number>(limit-d)/base) return 0;
        number=number*base+d;
    }
    if (s==start) return 0;
    uint32_t word=(uint32_t)number;
    if (neg) word=0U-word;
    *out=word<=INT_MAX ? (int)word : (int)((int64_t)word-INT64_C(4294967296));
    return 1;
}

double fabs(double x)
{
    return __builtin_fabs(x);
}

/* Decimal ASCII para opciones de Doom; no expone un strtod general.
 * Lee como maximo 256 caracteres del numero y limita el exponente.
 */
double atof(const char *text)
{
    if (!text) return 0.0;
    const char *s=space(text);
    int neg=*s=='-';
    if (*s=='+' || *s=='-') ++s;
    double value=0;
    int kept=0,scale=0,dot=0;
    unsigned count=0;
    for (; *s=='.' || digit((unsigned char)*s)<10; ++s) {
        if (++count>256) return 0.0;
        if (*s=='.') {
            if (dot) break;
            dot=1;
            continue;
        }
        unsigned d=digit((unsigned char)*s);
        if (!kept && !d) {
            if (dot) --scale;
        } else if (kept<18) {
            value=value*10+d;
            ++kept;
            if (dot) --scale;
        } else if (!dot) {
            ++scale;
        }
    }
    if ((*s|32)=='e') {
        ++s;
        int minus=*s=='-';
        if (*s=='+' || *s=='-') ++s;
        int exp=0;
        for (; digit((unsigned char)*s)<10; ++s) {
            if (++count>256) return 0.0;
            if (exp<400) {
                exp=exp*10+(int)digit((unsigned char)*s);
                if (exp>400) exp=400;
            }
        }
        scale+=minus ? -exp : exp;
    }
    if (value!=0.0) {
        while (scale>0) { value*=10.0; --scale; }
        while (scale<0) { value/=10.0; ++scale; }
    }
    return neg ? -value : value;
}
