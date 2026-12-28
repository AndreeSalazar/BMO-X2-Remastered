/* Salida privada de Ring 3: no concede archivos ni acceso al anfitrion. */
#ifndef BMO_DOOM_DIAG_H
#define BMO_DOOM_DIAG_H

#include <stdarg.h>
#include "wad_stdio.h"

enum { BMO_LOG_LIMIT=16384, BMO_FORMAT_LIMIT=4096 };
int bmo_diag_bind(void *buffer, size_t capacity);
size_t bmo_diag_used(void);
void bmo_diag_unbind(void);

#ifdef BMO_DIAG_FIXTURE
#define stdout ((FILE *)0x42e040)
#define stderr ((FILE *)0x42e050)
#else
extern FILE *const stdout;
extern FILE *const stderr;
#endif

size_t fwrite(const void *restrict src, size_t size, size_t count, FILE *restrict file);
int fflush(FILE *file);
int putchar(int c);
int puts(const char *s);
int vfprintf(FILE *restrict file, const char *restrict fmt, va_list args);
int fprintf(FILE *restrict file, const char *restrict fmt, ...);
int printf(const char *restrict fmt, ...);
int vsnprintf(char *restrict buf, size_t cap, const char *restrict fmt, va_list args);
int snprintf(char *restrict buf, size_t cap, const char *restrict fmt, ...);

#endif
