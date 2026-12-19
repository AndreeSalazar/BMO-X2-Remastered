/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Adaptador de efectos Doom. El sumidero del banco conserva PCM, sin dispositivo. */
#include <stdint.h>
#include "doomtype.h"
#include "i_sound.h"
#include "../../ring3/audio/pcm.h"

enum { CAPTURE_BLOCKS=80, BLOCK_MS=5, SERVICE_LIMIT=8 };
static struct bmo_audio_mixer mixer;
static struct bmo_pcm_pipe pipe;
static const uint8_t *wad;
static size_t wad_size;
static uint32_t count,table;
static boolean prefix;
static uint64_t next_due;
static unsigned capture_armed;
volatile int16_t bmo_audio_capture[CAPTURE_BLOCKS*BMO_AUDIO_SAMPLES];
/* Disparos, bloques capturados, producidos, silencios por falta, clips,
   atraso maximo ms, alias DSPISTOL, primera voz admitida. */
volatile uint64_t bmo_audio_witness[12];

static uint32_t little32(const uint8_t *p)
{
    return (uint32_t)p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24);
}

int bmo_doom_audio_bind(const void *bytes,size_t n)
{
    if (!bytes || n<12) return 0;
    const uint8_t *p=bytes;
    uint32_t entries=little32(p+4),offset=little32(p+8);
    if (p[0]!='I' || p[1]!='W' || p[2]!='A' || p[3]!='D' ||
        offset>n || !entries || entries>65536 || entries>(n-offset)/16) return 0;
    wad=p;
    wad_size=n;
    count=entries;
    table=offset;
    return 1;
}

static boolean init(boolean use_prefix)
{
    prefix=use_prefix;
    return wad!=0 && bmo_pcm_open(&pipe,1);
}

static void stop(int i)
{
    if (i>=0) bmo_audio_stop(&mixer,(unsigned)i);
}

static void shutdown(void)
{
    for (unsigned i=0;i<BMO_AUDIO_VOICES;++i) bmo_audio_stop(&mixer,i);
}

static unsigned upper(unsigned c)
{
    return c>='a' && c<='z'?c-('a'-'A'):c;
}

static int lump(sfxinfo_t *sfx)
{
    if (sfx->link) sfx=sfx->link;
    uint8_t name[8]={0};
    unsigned pos=0;
    if (prefix) { name[0]='D'; name[1]='S'; pos=2; }
    for (unsigned j=0;j<sizeof(sfx->name) && sfx->name[j];++j) {
        if (pos==8) return -1;
        name[pos++]=(uint8_t)upper((uint8_t)sfx->name[j]);
    }
    for (uint32_t i=count;i--;) {
        const uint8_t *entry=wad+table+(size_t)i*16+8;
        unsigned j=0;
        while (j<8 && upper(entry[j])==name[j]) ++j;
        if (j==8) return (int)i;
    }
    return -1;
}

static int start(sfxinfo_t *sfx,int channel,int vol,int pan)
{
    if (sfx->lumpnum<0 || (uint32_t)sfx->lumpnum>=count || channel<0) return -1;
    const uint8_t *entry=wad+table+(size_t)sfx->lumpnum*16;
    if (!bmo_audio_play(&mixer,(unsigned)channel,wad,wad_size,little32(entry),
                        little32(entry+4),(unsigned)vol,(unsigned)pan)) return -1;
    static const uint8_t pistol[8]={'D','S','P','I','S','T','O','L'};
    unsigned j=0;
    while (j<8 && upper(entry[8+j])==pistol[j]) ++j;
    if (j==8) {
        if (!bmo_audio_witness[0]) {
            capture_armed=1;
            bmo_audio_witness[6]=(uint64_t)sfx->lumpnum;
            bmo_audio_witness[7]=(uint64_t)channel+1;
            const struct bmo_voice *v=&mixer.voices[channel];
            bmo_audio_witness[8]=v->left;
            bmo_audio_witness[9]=v->right;
            bmo_audio_witness[10]=v->count;
            bmo_audio_witness[11]=v->rate;
        }
        ++bmo_audio_witness[0];
    }
    return channel;
}

static void volume(int channel,int vol,int pan)
{
    if (channel>=0) bmo_audio_gain(&mixer,(unsigned)channel,(unsigned)vol,(unsigned)pan);
}

static boolean playing(int i)
{
    return i>=0 && i<BMO_AUDIO_VOICES && mixer.voices[i].pcm!=0;
}

static void update(void) {}
static void cache(sfxinfo_t *sfx,int n) { (void)sfx; (void)n; }
static snddevice_t devices[]={SNDDEVICE_SB};
sound_module_t bmo_sound_module={
    devices,1,init,shutdown,lump,update,volume,start,stop,playing,cache
};

void bmo_doom_audio_service(uint64_t now)
{
    if (!pipe.generation) return;
    if (!next_due) next_due=now+BLOCK_MS;
    if (now>=next_due && now-next_due>bmo_audio_witness[5])
        bmo_audio_witness[5]=now-next_due;
    for (unsigned i=0;i<SERVICE_LIMIT && now>=next_due;++i,next_due+=BLOCK_MS) {
        struct bmo_pcm_ticket write,read;
        int16_t *out=bmo_pcm_begin(&pipe,&write);
        if (out) {
            bmo_audio_mix(&mixer,out);
            if (!bmo_pcm_publish(&pipe,write)) return;
            ++bmo_audio_witness[2];
        }
        const int16_t *pcm=bmo_pcm_consume(&pipe,&read);
        if (!pcm) return;
        if (capture_armed && bmo_audio_witness[1]<CAPTURE_BLOCKS) {
            const size_t off=(size_t)bmo_audio_witness[1]*BMO_AUDIO_SAMPLES;
            for (unsigned j=0;j<BMO_AUDIO_SAMPLES;++j) bmo_audio_capture[off+j]=pcm[j];
            ++bmo_audio_witness[1];
        }
        if (read.generation && !bmo_pcm_release(&pipe,read)) return;
        bmo_audio_witness[3]=pipe.starved;
        bmo_audio_witness[4]=mixer.clipped;
    }
}
