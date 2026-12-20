/* Banco acotado: productor Rust -> arena DMA de 32 periodos de 20 ms. */
enum { AC_PERIODS=96, AC_SAMPLES=1920, AC_DEPTH=16,
       AC_HISTORY_BLOCKS=128, AC_BLOCK_SAMPLES=480 };
extern volatile int16_t bmo_audio_stream[AC_HISTORY_BLOCKS][AC_BLOCK_SAMPLES];
extern volatile uint64_t bmo_audio_stream_head,bmo_audio_stream_trigger,bmo_audio_witness[18];
extern volatile uint32_t bmo_doom_frames_after_create;
_Alignas(4096) volatile int16_t bmo_doom_ac97_dma[32][AC_SAMPLES];
volatile int16_t bmo_doom_ac97_audit[AC_PERIODS][AC_SAMPLES];
/* fase, publicados, devueltos, IRQ, origen, controles, cuadro inicial/final,
 * reusos seguros, falta de datos, testigo de IRQ en la ultima vuelta. */
volatile uint64_t bmo_doom_ac97_queue[11];

#ifdef BMO_DOOM_AC97_RECOVER
volatile uint64_t bmo_doom_ac97_retry[8];
static uint64_t ac97_handle=0x2000a;
#else
#define ac97_handle 0x1000a
#endif

static int ac97_fill(unsigned seq,uint64_t start)
{
#ifdef BMO_DOOM_AC97_RECOVER
    const int emit=seq>=AC_DEPTH && seq<AC_PERIODS-2;
    if (emit) start-=4*AC_DEPTH;
#else
    const int emit=seq<AC_PERIODS-2;
#endif
    if (emit &&
        (start+4>bmo_audio_stream_head || bmo_audio_stream_head-start>=AC_HISTORY_BLOCKS))
        return 0;
    for (unsigned block=0;block<4;++block)
        for (unsigned i=0;i<AC_BLOCK_SAMPLES;++i) {
            const unsigned at=block*AC_BLOCK_SAMPLES+i;
            const int16_t v=emit?bmo_audio_stream[(start+block)&127][i]:0;
            bmo_doom_ac97_dma[seq&31][at]=v;
            bmo_doom_ac97_audit[seq][at]=v;
        }
    return 1;
}

static void ac97_queue_step(void)
{
    volatile uint64_t *w=bmo_doom_ac97_queue;
    unsigned sent=w[1],retired=w[2];
    if (w[0]>=2 || !bmo_audio_witness[0]) return;
    if (!w[0]) {
#ifdef BMO_DOOM_AC97_RECOVER
        const volatile struct bmo_audio_event *fresh=&bmo_audio_events[1];
        if (fresh->id!=2 || !fresh->first_block) return;
        w[4]=fresh->first_block-1;
        bmo_doom_ac97_retry[6]=w[4];
        if (w[4]<bmo_doom_ac97_retry[5]) { w[0]=4; return; }
#else
        if (bmo_audio_stream_trigger<64) return;
        w[4]=bmo_audio_stream_trigger-64;
#endif
        for (;sent<AC_DEPTH;++sent)
            if (!ac97_fill(sent,w[4]+4*sent)) { w[0]=4; return; }
        const struct reply stale=bmo_live_call(ac97_handle^0x30000,1,0,1);
        const struct reply invalid=bmo_live_call(ac97_handle,2,32,1);
        const struct reply early=bmo_live_call(ac97_handle,3,0,1);
        w[5]=(stale.status==-2) | ((invalid.status==-3)<<1) | ((early.status==-2)<<2);
        if (w[5]!=7 || bmo_live_call(ac97_handle,1,0,1).status) { w[0]=4; return; }
        w[6]=bmo_doom_frames_after_create;
        w[1]=sent;
        w[0]=1;
        return;
    }
    const struct reply r=bmo_live_call(ac97_handle,0,0,0);
    if (r.status || (r.word & (UINT64_C(16)<<16))) { w[0]=4; return; }
    const unsigned irq=r.word>>32;
    if (irq==w[3]) return;
    unsigned distance=((unsigned)r.word-retired)&31;
    const int halt=(r.word & (UINT64_C(5)<<16))==(UINT64_C(5)<<16);
    if (halt) ++distance;
    if (irq<w[3] || distance>sent-retired ||
        (halt && (sent!=AC_PERIODS || distance!=sent-retired))) { w[0]=4; return; }
    w[3]=irq;
    retired+=distance;
    w[2]=retired;
    if (retired==AC_PERIODS && halt) {
        if (bmo_live_call(ac97_handle,3,0,1).status) { w[0]=4; return; }
        w[7]=bmo_doom_frames_after_create;
        w[0]=2;
        return;
    }
    const unsigned before=sent;
    while (sent<AC_PERIODS && sent-retired<AC_DEPTH) {
        if (!ac97_fill(sent,w[4]+4*sent)) { ++w[9]; break; }
        /* A distancia menor de 32, la generacion anterior ya tiene recibo. */
        if (sent>=32) { ++w[8]; w[10]=irq; }
        ++sent;
    }
    if (sent!=before) {
        if (bmo_live_call(ac97_handle,2,(sent-1)&31,1).status) { w[0]=4; return; }
        w[1]=sent;
    }
}

#ifdef BMO_DOOM_AC97_RECOVER
static uint64_t ac97_deadline;
static void ac97_retry_step(uint64_t now)
{
    volatile uint64_t *r=bmo_doom_ac97_retry;
    const uint64_t old=0x1000a;
    if (r[0]>=2) {
        if (r[0]==2) ac97_queue_step();
        return;
    }
    if (!r[0]) {
        if (!bmo_audio_witness[0]) return;
        const uint64_t start=bmo_audio_stream_trigger;
        if (bmo_audio_stream_head<start+16) return;
        if (bmo_audio_stream_head-start>=AC_HISTORY_BLOCKS) { r[0]=4; return; }
        /* 240 ms de pre-roll silencioso; hay PCM real pendiente detras. */
        unsigned nonzero=0;
        for (unsigned slot=0;slot<AC_DEPTH;++slot)
            for (unsigned i=0;i<AC_SAMPLES;++i) {
                const int16_t v=slot<12?0:
                    bmo_audio_stream[(start+4*(slot-12)+i/AC_BLOCK_SAMPLES)&127][i%AC_BLOCK_SAMPLES];
                nonzero+=v!=0;
                bmo_doom_ac97_dma[slot][i]=v;
            }
        if (!nonzero || bmo_live_call(old,1,0,1).status) { r[0]=4; return; }
        r[1]=bmo_doom_frames_after_create;
        r[2]=nonzero;
        r[3]=now;
        ac97_deadline=now+16000000;
        r[0]=1;
        return;
    }
    if (now<ac97_deadline) return;
    const struct reply kept=bmo_live_call(old,0,0,0);
    if (kept.status || kept.word) { r[0]=4; return; }
    const struct reply stop=bmo_live_call(old,4,0,1);
    if (stop.status || bmo_live_call(old,2,0,1).status!=-2) { r[0]=4; return; }
    r[4]=now;
    r[5]=bmo_audio_stream_head;
    r[7]=stop.word;
    r[0]=2;
}
#endif
