/* Puente de E/S limitado a un IWAD prestado. No es un sistema de archivos. */
#ifndef BMO_WAD_STDIO_H
#define BMO_WAD_STDIO_H

#include <stddef.h>

typedef struct _IO_FILE FILE;
enum { BMO_SEEK_SET = 0, BMO_SEEK_CUR = 1, BMO_SEEK_END = 2 };

int bmo_stdio_bind(const char *name, const void *data, size_t length);
int bmo_stdio_unbind(void);
int *__errno_location(void);
FILE *fopen(const char *restrict path, const char *restrict mode);
int fclose(FILE *file);
size_t fread(void *restrict dst, size_t size, size_t count, FILE *restrict file);
int fseek(FILE *file, long offset, int origin);
long ftell(FILE *file);

#endif
