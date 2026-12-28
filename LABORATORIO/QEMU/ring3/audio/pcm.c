#include "pcm.h"

int bmo_pcm_open(struct bmo_pcm_pipe *p,uint32_t generation)
{
    if (generation<=p->generation || p->reading || p->leased) return 0;
    /* La memoria vieja no se publica: cada productor llena el bloque completo. */
    p->generation=generation;
    p->write_seq=p->read_seq=p->leased=p->reading=p->starved=0;
    return 1;
}

int16_t *bmo_pcm_begin(struct bmo_pcm_pipe *p,struct bmo_pcm_ticket *ticket)
{
    if (!p->generation || p->leased || p->write_seq==UINT32_MAX ||
        p->write_seq-p->read_seq==BMO_AUDIO_BLOCKS) return 0;
    p->leased=1;
    *ticket=(struct bmo_pcm_ticket){p->generation,p->write_seq};
    return p->pcm[p->write_seq%BMO_AUDIO_BLOCKS];
}

int bmo_pcm_publish(struct bmo_pcm_pipe *p,struct bmo_pcm_ticket t)
{
    if (!p->leased || t.generation!=p->generation || t.sequence!=p->write_seq) return 0;
    ++p->write_seq;
    p->leased=0;
    return 1;
}

int bmo_pcm_cancel(struct bmo_pcm_pipe *p,struct bmo_pcm_ticket t)
{
    if (!p->leased || t.generation!=p->generation || t.sequence!=p->write_seq) return 0;
    p->leased=0;
    return 1;
}

const int16_t *bmo_pcm_consume(struct bmo_pcm_pipe *p,struct bmo_pcm_ticket *t)
{
    static const int16_t silent[BMO_AUDIO_SAMPLES]={0};
    if (!p->generation || p->reading) return 0;
    *t=(struct bmo_pcm_ticket){p->generation,p->read_seq};
    if (p->write_seq==p->read_seq) {
        ++p->starved;
        t->generation=0; /* El silencio no posee una ranura que liberar. */
        return silent;
    }
    p->reading=1;
    return p->pcm[p->read_seq%BMO_AUDIO_BLOCKS];
}

int bmo_pcm_release(struct bmo_pcm_pipe *p,struct bmo_pcm_ticket t)
{
    if (!p->reading || t.generation!=p->generation || t.sequence!=p->read_seq) return 0;
    ++p->read_seq;
    p->reading=0;
    return 1;
}

/* Referencia C del banco. El invitado mezcla en Rust. */
#ifndef BMO_AUDIO_RUST_MIX
void bmo_audio_gain(struct bmo_audio_mixer *m,unsigned channel,unsigned vol,unsigned pan)
{
    if (channel>=BMO_AUDIO_VOICES || vol>127 || pan>254) return;
    struct bmo_voice *v=&m->voices[channel];
    v->left=vol*(254-pan)*256/(127*254);
    v->right=vol*pan*256/(127*254);
}

int bmo_audio_play(struct bmo_audio_mixer *m,unsigned channel,const uint8_t *bank,size_t bank_bytes,
                   size_t offset,size_t bytes,unsigned volume,unsigned pan)
{
    if (channel>=BMO_AUDIO_VOICES || !bank || offset>bank_bytes ||
        bytes>bank_bytes-offset || bytes<8 || volume>127 || pan>254) return 0;
    const uint8_t *s=bank+offset;
    uint32_t rate=(uint32_t)s[2]|((uint32_t)s[3]<<8);
    uint32_t count=(uint32_t)s[4]|((uint32_t)s[5]<<8)|((uint32_t)s[6]<<16)|((uint32_t)s[7]<<24);
    if (s[0]!=3 || s[1] || rate<8000 || rate>BMO_AUDIO_RATE || count<=48 || count>bytes-8) return 0;
    m->voices[channel]=(struct bmo_voice){.pcm=s+24,.count=count-32,.rate=rate};
    bmo_audio_gain(m,channel,volume,pan);
    return 1;
}

void bmo_audio_stop(struct bmo_audio_mixer *m,unsigned channel)
{
    if (channel<BMO_AUDIO_VOICES) m->voices[channel].pcm=0;
}

static int16_t limit(struct bmo_audio_mixer *m,int32_t value)
{
    if (value>32767) { ++m->clipped; return 32767; }
    if (value< -32768) { ++m->clipped; return -32768; }
    return (int16_t)value;
}

void bmo_audio_mix(struct bmo_audio_mixer *m,int16_t *out)
{
    for (unsigned i=0;i<BMO_AUDIO_FRAMES;++i) {
        int32_t left=0,right=0;
        for (unsigned j=0;j<BMO_AUDIO_VOICES;++j) {
            struct bmo_voice *v=&m->voices[j];
            if (!v->pcm) continue;
            const int32_t a=(int32_t)v->pcm[v->cursor]-128;
            int32_t b=a;
            if (v->cursor+1<v->count) b=(int32_t)v->pcm[v->cursor+1]-128;
            const int32_t sample=a*256+(b-a)*(int32_t)v->phase*2/375;
            left+=sample*(int32_t)v->left/256;
            right+=sample*(int32_t)v->right/256;
            v->phase+=v->rate;
            if (v->phase>=BMO_AUDIO_RATE) {
                v->phase-=BMO_AUDIO_RATE;
                if (++v->cursor==v->count) v->pcm=0;
            }
        }
        out[i*2]=limit(m,left);
        out[i*2+1]=limit(m,right);
    }
}
#endif
