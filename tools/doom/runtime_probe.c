/* Mismo codigo del runtime compilado para un banco Windows independiente. */
#include <limits.h>
#include <stdlib.h>
#include <stdint.h>

int bmo_doom_parse_int(const char *, int *, int);
double bmo_test_atof(const char *);
double bmo_test_fabs(double);
int bmo_test_mkdir(const char *,unsigned);
int bmo_test_remove(const char *);
int bmo_test_rename(const char *,const char *);
_Noreturn void bmo_test_exit(int);

static int err;

int *__errno_location(void) { return &err; }

_Noreturn void bmo_doom_retire(int code)
{
    _Exit(code==17 ? 0 : 6);
}

int main(void)
{
    int out=11;
    if (!bmo_doom_parse_int("\t-2147483648",&out,0) || out!=INT_MIN ||
        bmo_doom_parse_int("2147483648",&out,0) || out!=INT_MIN ||
        !bmo_doom_parse_int(" 0xfFfFfFff",&out,0) || out!=-1 ||
        !bmo_doom_parse_int("077",&out,0) || out!=63 ||
        !bmo_doom_parse_int("08",&out,1) || out!=8 ||
        bmo_doom_parse_int("basura",&out,0) || out!=8)
        return 1;
    if (bmo_test_atof(" \t-0.125")!=-0.125 || bmo_test_atof("12.5e-1")!=1.25 ||
        bmo_test_atof("2.5e2")!=250 || bmo_test_atof("0e400")!=0 ||
        bmo_test_atof("garbage")!=0 || bmo_test_fabs(-2.25)!=2.25)
        return 2;
    if (bmo_test_mkdir("save",0755)!=-1 || err!=30) return 3;
    err=0;
    if (bmo_test_remove("freedoom2.wad")!=-1 || err!=30) return 4;
    err=0;
    if (bmo_test_rename("temp","save")!=-1 || err!=30) return 5;
    bmo_test_exit(17);
}
