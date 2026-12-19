/* Fixture: usa las funciones C que Doom invocara, dentro de Ring 3. */
#include <limits.h>
#include <stdint.h>
#include "wad_stdio.h"

#define LIVE (*(FILE **)0x42e000)
static const char path[]="freedoom2.wad";

int bmo_stdio_probe_begin(const void *data,size_t len)
{
    unsigned char buf[8]={0,0,0,0,0x55,0x55,0x55,0x55};
    if (fopen(path,"rb") || !bmo_stdio_bind(path,data,len))
        return 0;
    if (fopen("other.wad","rb") || fopen("../freedoom2.wad","rb") ||
        fopen(path,"wb") || *__errno_location()!=30 || fopen(path,"r+") ||
        fread(buf,1,1,NULL))
        return 0;
    FILE *f=fopen(path,"rb");
    if (!f || fopen(path,"r") || bmo_stdio_bind(path,data,len) ||
        bmo_stdio_unbind() || ftell(f)!=0)
        return 0;
    if (fread(buf,2,2,f)!=2 || buf[0]!='I' || buf[1]!='W' ||
        buf[2]!='A' || buf[3]!='D' || buf[4]!=0x55 || ftell(f)!=4)
        return 0;
    if (fseek(f,LONG_MIN,BMO_SEEK_CUR)==0 || ftell(f)!=4 ||
        fseek(f,LONG_MAX,BMO_SEEK_SET)==0 || ftell(f)!=4 ||
        fread(buf,SIZE_MAX,2,f)!=0 || ftell(f)!=4)
        return 0;
    // Un objeto de dos bytes leido a medias no cuenta como objeto completo.
    if (fseek(f,-1,BMO_SEEK_END)!=0 || fread(buf,2,2,f)!=0 ||
        buf[0]!=((const unsigned char *)data)[len-1] || buf[1]!='W' ||
        ftell(f)!=(long)len || fread(buf,1,1,f)!=0)
        return 0;
    if (fclose(f)!=0 || fclose(f)==0 || ftell(f)!=-1 || fread(buf,1,1,f))
        return 0;
    LIVE=fopen(path,"r");
    return LIVE && ftell(LIVE)==0;
}

int bmo_stdio_probe_word(size_t at,void *out)
{
    return at<=LONG_MAX && fseek(LIVE,(long)at,BMO_SEEK_SET)==0 &&
           fread(out,4,1,LIVE)==1;
}

int bmo_stdio_probe_end(void)
{
    if (fclose(LIVE)!=0 || !bmo_stdio_unbind())
        return 0;
    LIVE=NULL;
    return 1;
}
