/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Adaptador de efectos Doom. El sumidero del banco conserva PCM, sin dispositivo. */
#include <stdint.h>
#include "doomtype.h"
#include "i_sound.h"
#include "../../ring3/audio/mixer_ffi.h"
static struct bmo_rust_mixer mixer;
#ifndef BMO_PAIRED_DOOM
#include "../../ring3/telemetry/cabina_doom_audio.h"
volatile struct bmo_audio_event bmo_audio_events[2];
uint64_t bmo_audio_event_revision;
static uint64_t audio_event_id,last_mixed[2];

static void event_state(volatile struct bmo_audio_event *event,unsigned state)
{
    event->state=state;
    ++bmo_audio_event_revision;
}

static void event_stop(unsigned channel,unsigned reason)
{
    for (unsigned i=0;i<2;++i) {
        volatile struct bmo_audio_event *e=&bmo_audio_events[i];
        if ((e->state==CABINA_VOICE || e->state==CABINA_PCM) &&
            ((e->order>>32)&255)==channel) {
            e->last_block=e->first_block?last_mixed[i]:0;
            event_state(e,reason);
        }
    }
}

static inline void event_published(uint64_t block)
{
    for (unsigned i=0;i<2;++i) {
        volatile struct bmo_audio_event *e=&bmo_audio_events[i];
        if (e->state!=CABINA_VOICE && e->state!=CABINA_PCM) continue;
        last_mixed[i]=block;
        if (!e->first_block) {
            e->first_block=block;
            event_state(e,CABINA_PCM);
        }
        if (!mixer.voices[(e->order>>32)&255].count) {
            e->last_block=block;
            event_state(e,CABINA_FIN);
        }
    }
}
#endif

#ifndef BMO_AUDIO_GAIN
#define BMO_AUDIO_GAIN 100
#endif
#ifndef BMO_AUDIO_LIMIT
#define BMO_AUDIO_LIMIT 0
#endif
enum { BLOCK_MS=BMO_AUDIO_FRAMES/48, CAPTURE_BLOCKS=420/BLOCK_MS,
       STREAM_BLOCKS=640/BLOCK_MS };
_Static_assert(BMO_AUDIO_FRAMES>=48 && BMO_AUDIO_FRAMES<=240 &&
               BMO_AUDIO_FRAMES%48==0 && 420%BLOCK_MS==0,"periodo PCM");
struct bmo_audio_clock { uint64_t next,max_late_ticks,over_budget_calls,period; };
extern uint32_t bmo_audio_clock_due(struct bmo_audio_clock *,uint64_t,uint32_t);
static struct bmo_audio_clock audio_clock;
static struct bmo_pcm_pipe pipe;
static const uint8_t *wad;
static size_t wad_size;
static uint64_t (*audio_stamp)(void);
static uint32_t count,table;
static boolean prefix;
static unsigned capture_armed;
static uint64_t last_service;
#ifdef BMO_DOOM_AC97
/* Prestamo de lectura dedicado. La cola termina a 420 ms; el resto es cero. */
_Static_assert(CAPTURE_BLOCKS*BMO_AUDIO_SAMPLES*2==80640,"geometria AC97");
_Alignas(4096) volatile int16_t bmo_audio_capture[22*4096/2];
#else
volatile int16_t bmo_audio_capture[CAPTURE_BLOCKS*BMO_AUDIO_SAMPLES];
#endif
/* Disparos, bloques capturados, producidos, silencios por falta, clips,
   atraso maximo en ticks HPET, alias DSPISTOL, primera voz admitida. */
volatile uint64_t bmo_audio_witness[18];
volatile uint64_t bmo_audio_first_order;
/* Picos locales sostenidos. El puente opcional no necesita leer cada bloque. */
volatile uint64_t bmo_audio_meter[3];
static uint64_t meter_started,meter_previous,meter_current;

static uint64_t peaks_max(uint64_t a,uint64_t b)
{
    const uint32_t x=(uint32_t)a>(uint32_t)b?(uint32_t)a:(uint32_t)b;
    return ((a>>32)>(b>>32)?a&UINT64_C(0xffffffff00000000):b&UINT64_C(0xffffffff00000000))|x;
}

static void meter(uint64_t now,uint64_t peaks)
{
    const uint64_t window=25000000; /* HPET: 250 ms. */
    if (!meter_started) meter_started=now;
    if (now-meter_started>=window) {
        meter_previous=now-meter_started<2*window?meter_current:0;
        meter_current=0;
        meter_started=now;
    }
    meter_current=peaks_max(meter_current,peaks);
    bmo_audio_meter[0]=peaks_max(meter_current,meter_previous);
    bmo_audio_meter[1]=mixer.clipped;
    bmo_audio_meter[2]=mixer.limited_frames;
}
volatile uint32_t bmo_audio_track_controls;

void bmo_doom_audio_toggle(unsigned track)
{
    if (track>=2 || !pipe.generation) return;
    bmo_audio_track_controls^=1u<<track;
    bmo_mix_track_gain(&mixer,track,bmo_audio_track_controls&(1u<<track)?0:256);
}
volatile int16_t bmo_audio_stream[STREAM_BLOCKS][BMO_AUDIO_SAMPLES];
volatile uint64_t bmo_audio_stream_head,bmo_audio_stream_trigger;

static uint32_t little32(const uint8_t *p)
{
    return (uint32_t)p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24);
}

int bmo_doom_audio_bind(const void *bytes,size_t n,uint64_t (*stamp)(void))
{
    if (!bytes || n<12 || !stamp) return 0;
    const uint8_t *p=bytes;
    uint32_t entries=little32(p+4),offset=little32(p+8);
    if (p[0]!='I' || p[1]!='W' || p[2]!='A' || p[3]!='D' ||
        offset>n || !entries || entries>65536 || entries>(n-offset)/16) return 0;
    wad=p;
    audio_stamp=stamp;
    wad_size=n;
    count=entries;
    table=offset;
    return 1;
}

static boolean init(boolean use_prefix)
{
    prefix=use_prefix;
    bmo_mix_open(&mixer,BMO_AUDIO_GAIN,BMO_AUDIO_LIMIT);
    return wad!=0 && bmo_pcm_open(&pipe,1);
}

static void stop(int i)
{
    if (i<0) return;
#ifndef BMO_PAIRED_DOOM
    event_stop((unsigned)i,CABINA_DOOM_STOP);
#endif
    bmo_mix_stop(&mixer,(unsigned)i);
}

static void shutdown(void)
{
    for (unsigned i=0;i<BMO_AUDIO_VOICES;++i) stop((int)i);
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

#ifdef BMO_PAIRED_DOOM
#ifndef BMO_PAIRED_DOOM_FLOW
_Noreturn
#endif
extern void bmo_doom_pair_publish(uint64_t);
#endif

static int start(sfxinfo_t *sfx,int channel,int vol,int pan)
{
    if (sfx->lumpnum<0 || (uint32_t)sfx->lumpnum>=count || channel<0) return -1;
    const uint8_t *entry=wad+table+(size_t)sfx->lumpnum*16;
    static const uint8_t pistol[8]={'D','S','P','I','S','T','O','L'};
    unsigned j=0;
    while (j<8 && upper(entry[8+j])==pistol[j]) ++j;
    const uint64_t order=bmo_mix_order((unsigned)sfx->lumpnum,(unsigned)channel,
                                       (unsigned)vol,(unsigned)pan,j==8?0:1);
#ifdef BMO_PAIRED_DOOM
    if (j==8 && order) bmo_doom_pair_publish(order);
    return -1;
#else
    if (!order) return -1;
    uint64_t id=0;
    if (j==8 && audio_event_id<UINT64_MAX) id=++audio_event_id;
    /* Registrar la solicitud antes de someterla. Un nuevo pedido no cancela
       la voz anterior si Rust lo rechaza. */
    volatile struct bmo_audio_event *event=id ? &bmo_audio_events[(id-1)&1] : 0;
    if (event) {
        event->id=0;
        event->order=order;
        event->state=CABINA_REQUEST;
        event->first_block=0;
        event->last_block=0;
        event->id=id;
        ++bmo_audio_event_revision;
    }
    if (!bmo_mix_submit(&mixer,wad,wad_size,order)) {
        if (event) event_state(event,CABINA_REJECT);
        return -1;
    }
    event_stop((unsigned)channel,CABINA_REUSED);
    if (event) event_state(event,CABINA_VOICE);
    if (j==8) {
        if (!bmo_audio_witness[0]) {
            bmo_audio_first_order=order;
            capture_armed=1;
            bmo_audio_witness[16]=audio_stamp();
            bmo_audio_stream_trigger=bmo_audio_stream_head;
            bmo_audio_witness[6]=(uint64_t)sfx->lumpnum;
            bmo_audio_witness[7]=(uint64_t)channel+1;
            const struct bmo_rust_voice *v=&mixer.voices[channel];
            bmo_audio_witness[8]=v->left;
            bmo_audio_witness[9]=v->right;
            bmo_audio_witness[10]=v->count;
            bmo_audio_witness[11]=v->rate;
        }
        ++bmo_audio_witness[0];
    }
    return channel;
#endif
}

static void volume(int channel,int vol,int pan)
{
    if (channel>=0) bmo_mix_gain(&mixer,(unsigned)channel,(unsigned)vol,(unsigned)pan);
}

static boolean playing(int i)
{
    return i>=0 && i<BMO_AUDIO_VOICES && mixer.voices[i].count!=0;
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
    if (last_service && now-last_service>bmo_audio_witness[13])
        bmo_audio_witness[13]=now-last_service;
    last_service=now;
    const unsigned batch=bmo_audio_clock_due(&audio_clock,now,BMO_AUDIO_FRAMES);
    bmo_audio_witness[5]=audio_clock.max_late_ticks;
    bmo_audio_witness[12]=audio_clock.over_budget_calls;
    for (unsigned i=0;i<batch;++i) {
        struct bmo_pcm_ticket write,read;
        int16_t *out=bmo_pcm_begin(&pipe,&write);
        if (out) {
            bmo_mix_render(&mixer,wad,wad_size,out,BMO_AUDIO_SAMPLES);
            meter(now,bmo_mix_peaks(&mixer));
            if (!bmo_pcm_publish(&pipe,write)) return;
            ++bmo_audio_witness[2];
        }
        const int16_t *pcm=bmo_pcm_consume(&pipe,&read);
        if (!pcm) return;
        if (bmo_audio_stream_head==UINT64_MAX) return;
        volatile int16_t *slot=bmo_audio_stream[bmo_audio_stream_head%STREAM_BLOCKS];
        for (unsigned j=0;j<BMO_AUDIO_SAMPLES;++j) slot[j]=pcm[j];
        ++bmo_audio_stream_head;
#ifndef BMO_PAIRED_DOOM
        if (out && read.generation) event_published(bmo_audio_stream_head);
#endif
        if (capture_armed && bmo_audio_witness[1]<CAPTURE_BLOCKS) {
            const size_t off=(size_t)bmo_audio_witness[1]*BMO_AUDIO_SAMPLES;
            if (!off) {
                bmo_audio_witness[14]=now;
                bmo_audio_witness[17]=audio_stamp();
            }
            for (unsigned j=0;j<BMO_AUDIO_SAMPLES;++j) bmo_audio_capture[off+j]=pcm[j];
            if (++bmo_audio_witness[1]==CAPTURE_BLOCKS)
                bmo_audio_witness[14]=now-bmo_audio_witness[14];
        }
        if (read.generation && !bmo_pcm_release(&pipe,read)) return;
        bmo_audio_witness[3]=pipe.starved;
        bmo_audio_witness[4]=mixer.clipped;
        bmo_audio_witness[15]=mixer.limited_frames;
    }
}
